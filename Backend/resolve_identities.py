"""Generate auditable identity candidates; never silently accept initials."""
import argparse, json, re, unicodedata
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
import pandas as pd

ROOT=Path(__file__).resolve().parent/'data'
def tokens(s):
    return re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower())
def norm(s): return ''.join(tokens(s))
def signature(s):
    t=tokens(s)
    return (t[0][0], ''.join(t[1:])) if len(t)>1 else None

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--zip',type=Path,default=ROOT/'raw/ipl_json.zip'); a=ap.parse_args()
    people=pd.read_csv(ROOT/'raw/people.csv',dtype=str,keep_default_na=False)
    aliases=pd.read_csv(ROOT/'raw/names.csv',dtype=str,keep_default_na=False)
    players=pd.read_csv(ROOT/'ipl_2027_auction_list.csv',dtype=str,keep_default_na=False)
    byid=defaultdict(set); exact=defaultdict(set); initial=defaultdict(set); reverse=defaultdict(set); ipl=set()
    def add(i,n):
        if not i or not norm(n): return
        byid[i].add(n); exact[norm(n)].add(i)
        t=tokens(n)
        if len(t)>1:
            # All possible surname suffixes, including compound surnames.
            for j in range(1,len(t)):
                initial[(t[0][0], ''.join(t[j:]))].add(i)
            reverse[''.join(t[::-1])].add(i)
    for r in people.to_dict('records'):
        for k in ('name','unique_name'): add(r['identifier'],r[k])
    for r in aliases.to_dict('records'): add(r['identifier'],r['name'])
    with ZipFile(a.zip) as z:
        for f in z.namelist():
            if not f.endswith('.json'): continue
            info=json.loads(z.read(f))['info']; reg=info.get('registry',{}).get('people',{})
            for n in sum(info.get('players',{}).values(),[]):
                if n in reg: add(reg[n],n); ipl.add(reg[n])
    meta=people.set_index('identifier').to_dict('index'); rows=[]; summary=[]
    for n in players.player_name:
        ids=exact.get(norm(n),set()); method='exact'
        if not ids:
            ids=set(reverse.get(norm(n),set())); method='reversed'
        if not ids:
            method='initial_surname'; t=tokens(n); ids=set()
            for j in range(1,len(t)): ids.update(initial.get((t[0][0],''.join(t[j:])),set()))
        status='exact_unique' if method=='exact' and len(ids)==1 else ('review' if ids else 'unmatched')
        summary.append(dict(player_name=n,status=status,candidate_count=len(ids)))
        for i in sorted(ids,key=lambda x:(x not in ipl,x)):
            m=meta.get(i,{})
            rows.append(dict(player_name=n,cricsheet_id=i,method=method,status=status,ipl_participant=i in ipl,registry_name=m.get('name',''),aliases=' | '.join(sorted(byid[i])),espn_id=m.get('key_cricinfo',''),cricbuzz_id=m.get('key_cricbuzz','')))
    pd.DataFrame(rows).to_csv(ROOT/'identity_candidates.csv',index=False)
    s=pd.DataFrame(summary); s.to_csv(ROOT/'identity_summary.csv',index=False); print(s.status.value_counts().to_string()); print('Wrote identity_candidates.csv and identity_summary.csv')
if __name__=='__main__': main()
