"""Extract recent T20 tactical usage for auction and retained players.
Run from Backend. No network access or changes to existing datasets.
"""
import argparse, json
from collections import defaultdict, Counter
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
import pandas as pd
from build_multileague_performance import norm, LEAGUES

ROOT=Path(__file__).resolve().parent
PHASES=('powerplay','middle','death')
ROLES=('opener','middle_order','lower_order','powerplay_bowler','middle_bowler','death_bowler')

def phase(over):
    return 'powerplay' if over<6 else 'middle' if over<15 else 'death'

def collect(raw, cutoff, days):
    aliases=defaultdict(set); stats=defaultdict(Counter); seen=set(); audit=[]
    for file,cols in [('people.csv',['name','unique_name']),('names.csv',['name'])]:
        for row in pd.read_csv(raw/file,dtype=str,keep_default_na=False).to_dict('records'):
            for col in cols:
                if row['identifier'] and norm(row[col]): aliases[norm(row[col])].add(row['identifier'])
    for stem,league in LEAGUES.items():
        if stem=='vht': continue
        path=raw/f'{stem}_json.zip'; count=0
        if not path.exists(): continue
        with ZipFile(path) as z:
            for member in z.namelist():
                if not member.endswith('.json'): continue
                m=json.loads(z.read(member)); info=m['info']
                if info.get('gender')!='male' or info.get('match_type')!='T20': continue
                day=max(date.fromisoformat(d) for d in info['dates'])
                if not cutoff-timedelta(days=days)<=day<cutoff: continue
                key=Path(member).stem
                if key in seen: continue
                seen.add(key); count+=1
                reg=info.get('registry',{}).get('people',{})
                for name,ident in reg.items():
                    if ident: aliases[norm(name)].add(ident)
                for inn in m.get('innings',[]):
                    if inn.get('super_over'): continue
                    order={}
                    for over in inn.get('overs',[]):
                        ph=phase(over['over'])
                        for d in over['deliveries']:
                            for name in (d['batter'],d['non_striker']):
                                if name not in order: order[name]=len(order)+1
                            b=reg.get(d['batter']); w=reg.get(d['bowler']); ex=d.get('extras',{}); runs=d['runs']['batter']
                            if b:
                                s=stats[b]; s[f'bat_{ph}_balls']+=int('wides' not in ex); s[f'bat_{ph}_runs']+=runs
                            if w:
                                s=stats[w]; s[f'bowl_{ph}_balls']+=int('wides' not in ex and 'noballs' not in ex); s[f'bowl_{ph}_runs']+=runs+ex.get('wides',0)+ex.get('noballs',0)
                                s[f'bowl_{ph}_wickets']+=sum(k['kind'] in {'bowled','caught','caught and bowled','lbw','stumped','hit wicket'} for k in d.get('wickets',[]))
                    for name,pos in order.items():
                        if reg.get(name):
                            s=stats[reg[name]]; s['innings']+=1; s['opener' if pos<=2 else 'middle_order' if pos<=5 else 'lower_order']+=1
        audit.append({'competition':league,'matches':count})
    return aliases,stats,audit

def profile(name,aliases,stats,verified):
    ids=aliases[norm(name)]; ident=verified.get(name) or (next(iter(ids)) if len(ids)==1 else None)
    s=stats.get(ident,Counter()); innings=s['innings']; balls=sum(s[f'bowl_{p}_balls'] for p in PHASES)
    row=dict(player_name=name,cricsheet_id=ident,identity_status='verified' if name in verified else 'exact_unique' if ident else 'ambiguous' if ids else 'unmatched',bat_innings=innings,bowl_balls=balls)
    for r in ROLES[:3]: row[r]=s[r]/innings if innings else None
    for p,r in zip(PHASES,ROLES[3:]):
        bb=s[f'bat_{p}_balls']; wb=s[f'bowl_{p}_balls']
        row[r]=wb/balls if balls else None
        row[f'bat_{p}_balls']=bb; row[f'bat_{p}_sr']=100*s[f'bat_{p}_runs']/bb if bb else None
        row[f'bowl_{p}_balls']=wb; row[f'bowl_{p}_econ']=6*s[f'bowl_{p}_runs']/wb if wb else None
        row[f'bowl_{p}_wickets']=s[f'bowl_{p}_wickets']
    row['bat_reliability']=innings/(innings+10); row['bowl_reliability']=balls/(balls+120)
    return row

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--cutoff',required=True,type=date.fromisoformat); ap.add_argument('--days',type=int,default=730); a=ap.parse_args()
    if a.days<=0: ap.error('days must be positive')
    data=ROOT/'data'; dest=data/'features'; dest.mkdir(exist_ok=True)
    p=pd.read_csv(data/'ipl_2027_auction_list.csv'); sq=pd.read_csv(data/'retained_squads_2027.csv')
    aliases,stats,audit=collect(data/'raw',a.cutoff,a.days)
    if not audit: raise ValueError('No T20 archives found')
    verified={}; vf=data/'verified_identities.csv'
    if vf.exists():
        v=pd.read_csv(vf,dtype=str).dropna(subset=['player_name','cricsheet_id']); verified=dict(zip(v.player_name,v.cricsheet_id))
    names=pd.concat([p.player_name,sq.player_name]).drop_duplicates()
    profiles=pd.DataFrame([profile(n,aliases,stats,verified) for n in names]); profiles['cutoff']=a.cutoff.isoformat(); profiles['window_days']=a.days
    profiles.to_csv(dest/'tactical_profiles.csv',index=False)
    roster=sq.merge(profiles,on='player_name',validate='many_to_one'); roster.to_csv(dest/'retained_tactical_profiles.csv',index=False)
    rows=[]
    # Usage-equivalent coverage, not literal roster vacancies. Unknown players
    # remain unknown; shrink small samples and report coverage explicitly.
    for team,g in roster.groupby('team_id'):
        for r in ROLES:
            rel=g.bat_reliability if r in ROLES[:3] else g.bowl_reliability
            known=g[r].notna(); effective=(g[r]*rel).sum(); rows.append(dict(team_id=team,tactical_role=r,effective_coverage=effective,players_with_usage=int(known.sum()),roster_size=len(g),unknown_players=int((~known).sum())))
    pd.DataFrame(rows).to_csv(dest/'franchise_tactical_coverage.csv',index=False)
    pd.DataFrame(audit).to_csv(dest/'tactical_ingestion_audit.csv',index=False)
    print(pd.DataFrame(audit).to_string(index=False))
    for label,group in [('Auction',profiles[profiles.player_name.isin(p.player_name)]),('Retained',roster)]:
        print(label,'players:',len(group),'batting profiles:',int((group.bat_innings>0).sum()),'bowling profiles:',int((group.bowl_balls>0).sum()))
    print(pd.DataFrame(rows).pivot(index='team_id',columns='tactical_role',values='effective_coverage').round(2).to_string())
if __name__=='__main__': main()
