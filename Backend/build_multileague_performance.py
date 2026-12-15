"""Pre-auction cricket ETL. Run from Backend; no network requests.
Optional data/verified_identities.csv: player_name,cricsheet_id (verified only).
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict, Counter
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
import pandas as pd

ROOT = Path(__file__).resolve().parent
LEAGUES = {'ipl':'ipl','smat':'smat','t20s':'t20i','bbl':'bbl','sa20':'sa20','cpl':'cpl','psl':'psl','ilt20':'ilt20','vht':'vijay_hazare'}
KEYS = ['matches','runs','balls_faced','dismissals','boundaries','wickets','legal_balls','runs_conceded']

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower())

def aggregate(raw, cutoff):
    aliases = defaultdict(set)
    for file, cols in [('people.csv',['name','unique_name']),('names.csv',['name'])]:
        for r in pd.read_csv(raw/file,dtype=str,keep_default_na=False).to_dict('records'):
            for c in cols:
                if r['identifier'] and norm(r[c]): aliases[norm(r[c])].add(r['identifier'])
    stats = defaultdict(Counter); audit=[]; seen=set(); competitions=set()
    for stem, league in LEAGUES.items():
        path=raw/f'{stem}_json.zip'
        if not path.exists():
            audit.append(dict(competition=league,status='missing_archive',matches=0)); continue
        count=0
        with ZipFile(path) as z:
            for member in z.namelist():
                if not member.endswith('.json'): continue
                m=json.loads(z.read(member)); info=m['info']
                if info.get('gender')!='male' or info.get('match_type') != ('OD' if stem=='vht' else 'T20'): continue
                day=max(date.fromisoformat(d) for d in info['dates'])
                if day>=cutoff: continue
                match_id=Path(member).stem
                if match_id in seen: continue
                seen.add(match_id); count+=1
                reg=info.get('registry',{}).get('people',{})
                for name, ident in reg.items():
                    if ident: aliases[norm(name)].add(ident)
                local=defaultdict(Counter)
                for roster in info.get('players',{}).values():
                    for name in roster:
                        if reg.get(name): local[reg[name]]['matches']=1
                for inn in m.get('innings',[]):
                    if inn.get('super_over'): continue
                    for over in inn.get('overs',[]):
                        for d in over['deliveries']:
                            ex=d.get('extras',{}); runs=d['runs']; b=reg.get(d['batter']); w=reg.get(d['bowler'])
                            if b:
                                s=local[b]; s['matches']=1; s['runs']+=runs['batter']; s['balls_faced']+=int('wides' not in ex); s['boundaries']+=int(runs['batter'] in (4,6) and not runs.get('non_boundary',False))
                            if w:
                                s=local[w]; s['matches']=1; s['legal_balls']+=int('wides' not in ex and 'noballs' not in ex); s['runs_conceded']+=runs['batter']+ex.get('wides',0)+ex.get('noballs',0)
                            for wk in d.get('wickets',[]):
                                out=reg.get(wk['player_out']); kind=wk['kind']
                                if out and kind!='retired hurt': local[out]['dismissals']+=1
                                if w and kind in {'bowled','caught','caught and bowled','lbw','stumped','hit wicket'}: local[w]['wickets']+=1
                windows=['career']+[label for label,days in [('12m',365),('24m',730)] if day>=cutoff-timedelta(days=days)]
                for ident,s in local.items():
                    for window in windows: stats[ident,league,window].update(s)
        audit.append(dict(competition=league,status='processed',matches=count)); competitions.add(league)
    return aliases,stats,audit,competitions

def ratio(a,b,k=1): return k*a/b if b else None

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--cutoff',required=True,type=date.fromisoformat); args=ap.parse_args()
    data=ROOT/'data'; dest=data/'features'; dest.mkdir(parents=True,exist_ok=True)
    players=pd.read_csv(data/'ipl_2027_auction_list.csv'); aliases,stats,audit,leagues=aggregate(data/'raw',args.cutoff)
    verified={}; vf=data/'verified_identities.csv'
    if vf.exists():
        v=pd.read_csv(vf,dtype=str).dropna(subset=['player_name','cricsheet_id'])
        if v.player_name.duplicated().any() or v.cricsheet_id.duplicated().any(): raise ValueError('Duplicate verified identities')
        verified=dict(zip(v.player_name,v.cricsheet_id))
    if not leagues: raise ValueError('No supported archives found')
    rows=[]; coverage=[]
    for name in players.player_name:
        ids=aliases[norm(name)]; ident=verified.get(name) or (next(iter(ids)) if len(ids)==1 else None)
        status='verified' if name in verified else ('exact_unique' if ident else ('ambiguous' if ids else 'unmatched'))
        found=[]
        for league in sorted(leagues):
            for window in ['career','12m','24m']:
                s=stats.get((ident,league,window)); row=dict(player_name=name,cricsheet_id=ident,identity_status=status,competition=league,window=window,cutoff=args.cutoff.isoformat(),has_data=bool(s))
                row.update({k:s[k] if s else None for k in KEYS})
                for k,a,b,m in [('bat_sr','runs','balls_faced',100),('bat_avg','runs','dismissals',1),('bowl_econ','runs_conceded','legal_balls',6),('bowl_sr','legal_balls','wickets',1),('boundary_pct','boundaries','balls_faced',100)]: row[k]=ratio(s[a],s[b],m) if s else None
                rows.append(row)
                if s and window=='career': found.append(league)
        coverage.append(dict(player_name=name,cricsheet_id=ident,identity_status=status,competitions_with_data=len(found),competitions=';'.join(found)))
    out=pd.DataFrame(rows); cov=pd.DataFrame(coverage); out.to_csv(dest/'multileague_performance.csv',index=False); cov.to_csv(dest/'performance_coverage.csv',index=False); pd.DataFrame(audit).to_csv(dest/'ingestion_audit.csv',index=False)
    print(pd.DataFrame(audit).to_string(index=False)); print('Players with data:',int((cov.competitions_with_data>0).sum()),'/',len(cov)); print(cov.identity_status.value_counts().to_string()); print('Outputs:',dest)

if __name__=='__main__': main()
