"""Standalone, reproducible auction research model; no production changes."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from engine import player_value, run_auction_simulations, role_have_from_squads
import engine


def performance_adjustment(players, stats):
    s = stats.set_index('player_name', verify_integrity=True).reindex(players.player_name).reset_index(drop=True)
    def col(k):
        return pd.to_numeric(s.get(k, pd.Series(np.nan,index=s.index)), errors='coerce').to_numpy(float)
    def component(metric, center, scale, count, prior, direction=1):
        x,n=col(metric),col(count)
        valid=np.isfinite(x)&np.isfinite(n)&(n>0)
        weight=np.where(valid,n/(np.maximum(n,0)+prior),0)
        score=np.where(valid,np.clip(direction*(x-center)/scale,-2,2),0)
        return score*weight,weight
    bat,bc=component('ipl_bat_sr',135,25,'ipl_balls_faced',200)
    avg,ac=component('ipl_bat_avg',26,10,'ipl_dismissals',15)
    econ,ec=component('ipl_bowl_econ',8.5,1.5,'ipl_legal_balls',240,-1)
    strike,sc=component('ipl_bowl_sr',22,7,'ipl_wickets',12,-1)
    b=.6*bat+.4*avg; w=.6*econ+.4*strike
    role=players.role.to_numpy()
    delta=np.where(role=='Bowler',w,np.where(role=='All-Rounder',.5*(b+w),b))
    coverage=np.where(role=='Bowler',.6*ec+.4*sc,np.where(role=='All-Rounder',.5*(.6*bc+.4*ac+.6*ec+.4*sc),.6*bc+.4*ac))
    return np.clip(.10*delta,-.15,.15),coverage


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--simulations',type=int,default=500);ap.add_argument('--seed',type=int,default=42);ap.add_argument('--stats',default='data/ipl_performance.csv');ap.add_argument('--output',default='data/research_predictions.csv');args=ap.parse_args()
    if args.simulations<1: ap.error('simulations must be positive')
    from train_ranker import get_initial_teams_2027
    p=pd.read_parquet('players_2027.parquet').reset_index(drop=True)
    s=pd.read_csv(args.stats);s=s[s.match_status=='matched'].copy()
    delta,coverage=performance_adjustment(p,s)
    baseline=player_value(p); adjusted=np.clip(baseline+delta,0,1)
    # Use the installed engine, including its current calibration, without editing it.
    original=engine.player_value
    lookup=dict(zip(p.player_id,adjusted))
    try:
        engine.player_value=lambda frame: frame.player_id.map(lookup).to_numpy(float)
        result=run_auction_simulations(get_initial_teams_2027(),p,role_have_from_squads(),n_simulations=args.simulations,seed=args.seed)
    finally: engine.player_value=original
    result['baseline_value']=baseline;result['performance_adjustment']=adjusted-baseline;result['performance_coverage']=coverage
    cols=[c for c in result if c.startswith('P(') and c!='P(UNSOLD)']
    result['most_likely_team']=result[cols].idxmax(axis=1).str[2:-1]
    result['sale_probability']=1-result['P(UNSOLD)']
    result.to_csv(args.output,index=False)
    print('Players with role-relevant performance:',int((coverage>0).sum()),'/',len(p))
    print(result.sort_values('avg_price_cr',ascending=False).head(20).to_string(index=False))
    print('Expected sales:',result.sale_probability.sum());print('Wrote',args.output)

if __name__=='__main__': main()
