"""Conservative alias recovery. Initial-only matches remain review candidates."""
import re, unicodedata
from pathlib import Path
from difflib import SequenceMatcher
import pandas as pd

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', str(s)).encode('ascii','ignore').decode().lower())

def recover(c):
    rows=[]
    for name,g in c.groupby('player_name',sort=False):
        for _,r in g.iterrows():
            aliases=[r.registry_name]+r.aliases.split(' | ')
            n=norm(name)
            full=[norm(a) for a in aliases if len(norm(a))>=max(7,len(n)-2)]
            score=max([SequenceMatcher(None,n,a).ratio() for a in full] or [0])
            exact=n in full
            # Require a near-full spelling, not just initials or surname.
            strong=exact or (score>=.94 and bool(r.espn_id) and len(n)>=10)
            rows.append(dict(player_name=name,cricsheet_id=r.cricsheet_id,registry_name=r.registry_name,espn_id=r.espn_id,similarity=score,strong=strong,method=r.method))
    a=pd.DataFrame(rows)
    a['decision']='review'
    for name,g in a.groupby('player_name'):
        s=g[g.strong]
        if len(s)==1 and (len(g)==1 or s.iloc[0].similarity==1): a.loc[s.index,'decision']='accepted_alias'
    chosen=a[a.decision=='accepted_alias']
    conflicts=chosen.cricsheet_id[chosen.cricsheet_id.duplicated(False)]
    a.loc[a.cricsheet_id.isin(conflicts),'decision']='review_conflict'
    return a

def main():
    d=Path(__file__).resolve().parent/'data'
    c=pd.read_csv(d/'identity_candidates.csv',dtype=str,keep_default_na=False)
    p=pd.read_csv(d/'raw/people.csv',dtype=str,keep_default_na=False)
    c=c[c.cricsheet_id.isin(p.identifier)]
    a=recover(c)
    a.to_csv(d/'identity_recovery_audit.csv',index=False)
    v=a[(a.decision=='accepted_alias') & (a.method!='exact')][['player_name','cricsheet_id']]
    dest=d/'verified_identities.csv'
    if dest.exists():
        old=pd.read_csv(dest,dtype=str)
        v=pd.concat([old,v]).drop_duplicates()
    if v.player_name.duplicated().any() or v.cricsheet_id.duplicated().any(): raise ValueError('Conflicting mappings; inspect audit before merging')
    v.to_csv(dest,index=False)
    print(a.decision.value_counts().to_string()); print('Supplementary mappings:',len(v)); print(v.to_string(index=False))
if __name__=='__main__': main()
