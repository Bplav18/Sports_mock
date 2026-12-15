"""Uncertainty-aware tactical fit. Run from Backend; preserves baseline files."""
import argparse
import numpy as np
import pandas as pd
from franchise_fit import rank_targets
from performance_scoring import score_players

ROLES=['opener','middle_order','lower_order','powerplay_bowler','middle_bowler','death_bowler']
# Provisional usage-equivalent targets, not literal vacancies.
TARGET=np.array([2.,3.,2.,2.,2.5,2.])

def vectors(frame):
    raw=frame[ROLES].to_numpy(float)
    bat=frame.bat_reliability.fillna(0).to_numpy(float)
    bowl=frame.bowl_reliability.fillna(0).to_numpy(float)
    bat = bat * frame.role.isin(
        ['Batter', 'Wicketkeeper', 'All-Rounder']
    ).to_numpy()    
    
    bowl = bowl * frame.role.isin(
        ['Bowler', 'All-Rounder']
    ).to_numpy()    
    reliability=np.column_stack([bat]*3+[bowl]*3)
    return np.nan_to_num(raw)*reliability, reliability

def squad_state(roster, team_ids):
    v,r=vectors(roster)
    out=[]; confidence=[]
    for tid in team_ids:
        mask=roster.team_id.eq(tid).to_numpy()
        if not mask.any(): raise ValueError(f'Missing squad: {tid}')
        g=roster.loc[mask]
        eligible=np.column_stack([g.role.ne('Bowler')]*3+[g.role.isin(['Bowler','All-Rounder'])]*3)
        out.append(v[mask].sum(axis=0))
        confidence.append(np.clip(r[mask].sum(axis=0)/np.maximum(eligible.sum(axis=0),1),0,1))
    return np.array(out),np.array(confidence)

def tactical_scores(
    coverage, confidence, contributions, reliability
):
    # Calculate absolute tactical shortages.
    need = np.clip(1 - coverage / TARGET, 0, 1)

    # Normalize priorities within each franchise.
    peak = need.max(axis=1, keepdims=True)

    relative_need = np.divide(
        need,
        peak,
        out=np.full_like(need, 0.5),
        where=peak > 0
    )

    # Combine absolute and relative requirements.
    priority = 0.4 * need + 0.6 * relative_need

    # Account for uncertainty in retained squads.
    priority = 0.5 + (priority - 0.5) * confidence

    weights = contributions.sum(axis=1)

    match = (
        contributions @ priority.T
        / np.maximum(weights[:, None], 1e-9)
    )

    certainty = np.clip(
        reliability.max(axis=1), 0, 1
    )

    # Conservative prior for unknown tactical profiles.
    prior = 0.35

    return np.clip(
        prior + (match - prior) * certainty[:, None],
        0, 1
    )

def main():
    from train_ranker import get_initial_teams_2027
    from engine import role_have_from_squads
    from team_intelligence import load_evidence
    a=argparse.ArgumentParser(); a.add_argument('--top',type=int,default=10); a.add_argument('--cutoff',default='2026-12-16'); args=a.parse_args()
    p=pd.read_parquet('players_2027.parquet'); teams=get_initial_teams_2027()
    features=pd.read_csv('data/features/multileague_performance.csv')
    profiles=pd.read_csv('data/features/tactical_profiles.csv'); roster=pd.read_csv('data/features/retained_tactical_profiles.csv')
    for f in (features,profiles,roster):
        if set(f.cutoff.astype(str))!={args.cutoff}: raise ValueError('Cutoff mismatch')
    candidates=p[['player_name','role']].merge(profiles,on='player_name',how='left',validate='one_to_one')
    v,r=vectors(candidates); cov,conf=squad_state(roster,teams.team_id.tolist())
    ts=tactical_scores(cov,conf,v,r)
    lookup=pd.DataFrame(ts,index=p.player_name,columns=teams.team_id).stack().rename('tactical_score').rename_axis(['player_name','team_id']).reset_index()
    evidence=[e for e in load_evidence() if str(e['published_at'])[:10]<args.cutoff]
    fit=rank_targets(teams,p,role_have_from_squads(),score_players(p,features),evidence).merge(lookup,on=['player_name','team_id'],validate='one_to_one')
    fit['fit_score']=100*(.30*fit.tactical_score+.15*fit.role_need+.15*fit.role_quality+.15*fit.performance_score+.10*fit.evidence_score+.10*fit.affordability+.05*fit.domestic_fit)*fit.eligible
    ranked=fit[fit.eligible].sort_values(['team_id','fit_score'],ascending=[True,False]).groupby('team_id').head(args.top)
    fit.to_csv('data/franchise_player_fit_tactical.csv',index=False); ranked.to_csv('data/franchise_targets_tactical.csv',index=False)
    print('Role-filtered coverage:'); print(pd.DataFrame(cov,index=teams.team_id,columns=ROLES).round(2).to_string())
    print(ranked[['team_id','player_name','role','fit_score','tactical_score','estimated_price_cr']].round(2).to_string(index=False))
if __name__=='__main__': main()
