"""Team-first target rankings; scores are not probabilities. Run from Backend."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from engine import player_value, estimate_price, role_have_from_squads, ROLES
from team_needs import TARGET
from team_intelligence import load_evidence, aggregate_team_needs
from performance_scoring import score_players


def rank_targets(teams, players, have, scores, evidence=()):
    p = players.reset_index(drop=True).copy()
    if p.player_id.duplicated().any() or p.player_name.duplicated().any():
        raise ValueError('Player IDs and names must be unique')
    s = p[['player_name']].merge(scores, on='player_name', how='left', validate='one_to_one')
    delta = s.performance_adjustment.fillna(0).to_numpy(float)
    coverage = s.performance_coverage.fillna(0).to_numpy(float)
    value = np.clip(player_value(p) + delta, 0, 1)
    price = estimate_price(p, value)
    base = p.base_price_lakhs.to_numpy(float)/100
    overseas = p.is_overseas.to_numpy(bool)
    roles = p.role.to_numpy()
    if not set(roles).issubset(ROLES): raise ValueError('Unknown player role')
    ev = {(x['team_id'], x['role']): x for x in aggregate_team_needs(list(evidence), teams.team_id.tolist())}
    # Compare quality within role rather than rewarding reserve price across roles.
    quality = pd.Series(value).groupby(roles).rank(pct=True).to_numpy()
    performance = np.clip(.5 + delta/.30, 0, 1)
    rows = []
    for team in teams.itertuples(index=False):
        tid = team.team_id
        slots = int(team.open_slots); os_slots = int(team.overseas_slots_left)
        purse = float(team.purse_remaining_cr)
        if min(slots, os_slots, purse) < 0: raise ValueError('Negative team state')
        h = have.reindex(index=[tid], columns=ROLES).fillna(0).iloc[0]
        shortages = {r: max(0, TARGET[r]-h[r]) for r in ROLES}
        need = np.array([min(shortages[r], slots)/max(slots,1) for r in roles])
        # Relative priority within this squad, not a universal roster prescription.
        need = need / max(need.max(initial=0), 1e-9)
        evidence_score = [] ; evidence_count = []
        for r in roles:
            e = ev[(tid,r)]; total = e['support_weight']+e['oppose_weight']
            evidence_score.append(.5 + .5*e['net_need_score']*total/(1+total))
            evidence_count.append(e['evidence_count'])
        head = max(0, purse-.30*max(slots-1,0))
        eligible = (slots>0)&(base<=head+1e-9)&(~overseas|(os_slots>0))
        affordability = np.clip(head/np.maximum(price,.01),0,1)
        domestic_need = max(0, slots-os_slots)/max(slots,1)
        domestic_fit = np.where(overseas, 1-domestic_need, .5+.5*domestic_need)
        # Prior-team link is a weak familiarity proxy, not evidence of interest.
        familiarity = np.where(p.prev_team.fillna('').to_numpy()==tid, .65, .5)
        scarcity = np.zeros(len(p))
        for r in ROLES:
            for flag in (False, True):
                mask=(roles==r)&(overseas==flag)
                supply=np.sum(mask & eligible & (quality>=.65))
                demand=min(shortages[r],slots,os_slots if flag else slots)
                scarcity[mask]=demand/(demand+supply+1)
        # Tactical subroles unavailable in retained squad data; no invented scores.
        fit = (.35*need + .20*quality + .15*performance + .10*np.array(evidence_score)
               + .10*affordability + .05*domestic_fit + .03*scarcity + .02*familiarity)
        out=p[['player_id','player_name','role','bowl_type','is_overseas']].copy()
        out['team_id']=tid; out['eligible']=eligible; out['fit_score']=np.where(eligible,100*fit,0)
        out['role_need']=need; out['role_quality']=quality; out['performance_score']=performance
        out['performance_coverage']=coverage; out['evidence_score']=evidence_score; out['evidence_count']=evidence_count
        out['affordability']=affordability; out['domestic_fit']=domestic_fit; out['scarcity']=scarcity
        out['familiarity']=familiarity; out['estimated_price_cr']=price; out['base_price_cr']=base
        out['purse_cr']=purse; out['open_slots']=slots
        rows.append(out)
    return pd.concat(rows,ignore_index=True)


def main():
    from train_ranker import get_initial_teams_2027
    a=argparse.ArgumentParser(); a.add_argument('--top',type=int,default=15); a.add_argument('--state'); a.add_argument('--cutoff',default='2026-12-16'); args=a.parse_args()
    if args.top<1: a.error('--top must be positive')
    p=pd.read_parquet('players_2027.parquet'); teams=get_initial_teams_2027(); have=role_have_from_squads()
    if args.state:
        state=json.loads(Path(args.state).read_text()); teams=pd.DataFrame(state['teams']); have=pd.DataFrame.from_dict(state['role_have'],orient='index'); p=p[~p.player_id.isin(state['sold_player_ids'])].copy()
    features=pd.read_csv('data/features/multileague_performance.csv')
    if set(features.cutoff.astype(str))!={args.cutoff}: raise ValueError('Feature cutoff mismatch')
    scores=score_players(p,features)
    evidence=[e for e in load_evidence() if str(e['published_at'])[:10]<args.cutoff]
    fit=rank_targets(teams,p,have,scores,evidence)
    ranked=fit[fit.eligible].sort_values(['team_id','fit_score','player_id'],ascending=[True,False,True]).copy()
    ranked['rank']=ranked.groupby('team_id').cumcount()+1
    targets=ranked[ranked['rank']<=args.top]
    fit.to_csv('data/franchise_player_fit.csv',index=False); targets.to_csv('data/franchise_targets.csv',index=False)
    print('Pairs:',len(fit),'Eligible:',int(fit.eligible.sum()),'Evidence records:',len(evidence))
    print(targets[['team_id','rank','player_name','role','fit_score','estimated_price_cr']].round(2).to_string(index=False))

if __name__=='__main__': main()
