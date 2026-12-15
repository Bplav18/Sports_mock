"""Starting-role marginal upgrade proxy; not a legal XI optimizer."""
import argparse
import numpy as np
import pandas as pd
from franchise_fit import rank_targets
from performance_scoring import score_players
from tactical_fit import ROLES
from team_intelligence import load_evidence

CAPACITY=np.array([2,3,2,2,2,2])
def profiles(frame):
    raw=frame[ROLES].fillna(0).to_numpy(float,copy=True)
    bat=frame.bat_reliability.fillna(0).to_numpy(float,copy=True)*frame.role.ne('Bowler').to_numpy()
    bowl=frame.bowl_reliability.fillna(0).to_numpy(float,copy=True)*frame.role.isin(['Bowler','All-Rounder']).to_numpy()
    rel=np.column_stack([bat]*3+[bowl]*3)
    return raw*rel,rel

def upgrade(roster_vectors,candidates,reliability):
    # Compare each candidate to the weakest incumbent among the top role options.
    ordered=np.sort(roster_vectors,axis=0)[::-1]
    padded=np.vstack([ordered,np.zeros((max(CAPACITY),6))])
    threshold=padded[CAPACITY-1,np.arange(6)]
    gain=np.maximum(candidates-threshold,0).max(axis=1)
    # Unknown profiles are uncertain, not zero ability.
    certainty=reliability.max(axis=1)
    return np.clip(.35*(1-certainty)+gain,0,1)

def main():
    from train_ranker import get_initial_teams_2027
    from engine import role_have_from_squads
    a=argparse.ArgumentParser(); a.add_argument('--top',type=int,default=10); a.add_argument('--cutoff',default='2026-12-16'); a.add_argument('--evidence',default='data/team_evidence_researched.json'); args=a.parse_args()
    from pathlib import Path
    p=pd.read_parquet('players_2027.parquet'); teams=get_initial_teams_2027()
    f=pd.read_csv('data/features/multileague_performance.csv'); t=pd.read_csv('data/features/tactical_profiles.csv'); r=pd.read_csv('data/features/retained_tactical_profiles.csv')
    for x in (f,t,r):
        if set(x.cutoff.astype(str))!={args.cutoff}: raise ValueError('Cutoff mismatch')
    c=p[['player_name','role']].merge(t,on='player_name',how='left',validate='one_to_one'); cv,cr=profiles(c); rv,rr=profiles(r)
    ev=[e for e in load_evidence(Path(args.evidence)) if e['published_at'][:10]<args.cutoff]
    fit=rank_targets(teams,p,role_have_from_squads(),score_players(p,f),ev)
    baseline=pd.read_csv('data/franchise_player_fit_tactical.csv')[['player_id','team_id','tactical_score']]
    fit=fit.merge(baseline,on=['player_id','team_id'],validate='one_to_one')
    rows=[]
    for tid in teams.team_id:
        mask=r.team_id.eq(tid).to_numpy()
        if not mask.any(): raise ValueError('Missing roster '+tid)
        rows.append(pd.DataFrame({'player_id':p.player_id,'team_id':tid,'xi_upgrade':upgrade(rv[mask],cv,cr)}))
    fit=fit.merge(pd.concat(rows),on=['player_id','team_id'],validate='one_to_one')
    fit['fit_score']=100*(.25*fit.xi_upgrade+.20*fit.tactical_score+.15*fit.performance_score+.15*fit.evidence_score+.10*fit.role_need+.10*fit.affordability+.05*fit.domestic_fit)*fit.eligible
    top=fit[fit.eligible].sort_values(['team_id','fit_score','player_id'],ascending=[True,False,True]).groupby('team_id').head(args.top)
    fit.to_csv('data/franchise_player_fit_xi.csv',index=False); top.to_csv('data/franchise_targets_xi.csv',index=False)
    print('Evidence records:',len(ev)); print(top[['team_id','player_name','fit_score','xi_upgrade','tactical_score','evidence_score']].round(3).to_string(index=False))
if __name__=='__main__': main()
