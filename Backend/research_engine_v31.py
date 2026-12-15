"""V3.1 experimental strategic auction model. Run from Backend."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from engine import player_value, estimate_price, role_have_from_squads, ROLES, ROLE_IDX
from team_needs import TARGET
from performance_scoring import score_players


def simulate(teams, players, have, values, simulations=500, seed=42, aggression=1.0):
    p = players.reset_index(drop=True)
    ids = teams.team_id.tolist(); t = len(ids); n = len(p)
    v = np.asarray(values, float)
    base = p.base_price_lakhs.to_numpy(float)/100
    est = estimate_price(p, v)
    roles = p.role.map(ROLE_IDX).to_numpy(int)
    os = p.is_overseas.to_numpy(bool)
    prev = p.prev_team.to_numpy()
    groups = [np.flatnonzero(p.set_order.to_numpy()==s) for s in sorted(p.set_order.unique())]
    initial_purse = teams.purse_remaining_cr.to_numpy(float)
    initial_slots = teams.open_slots.to_numpy(int)
    initial_os = teams.overseas_slots_left.to_numpy(int)
    initial_have = have.reindex(index=ids, columns=ROLES).fillna(0).to_numpy(float)
    target = np.array([TARGET[r] for r in ROLES])
    rng = np.random.default_rng(seed)
    wins = np.zeros((n,t+1),int); prices = np.zeros(n); counts = np.zeros(n,int)
    spend = np.zeros(t); filled = np.zeros(t)
    for _ in range(simulations):
        purse=initial_purse.copy(); slots=initial_slots.copy(); overseas=initial_os.copy(); h=initial_have.copy()
        remaining=np.ones(n,bool); unsold=[]
        taste=rng.normal(0,.10,(t,n)); role_pref=rng.lognormal(0,.20,(t,len(ROLES)))
        # Latent breakout potential is sampled once per auction, not asserted as observed skill.
        breakout=(~os)&(p.cua.to_numpy()!='Capped')&(rng.random(n)<.08)
        market=est*rng.lognormal(0,.30,n)+breakout*rng.uniform(.8,4,n)
        appetite=rng.lognormal(0,.15,t)
        quality=v[None,:]+taste+.08*(np.array(ids)[:,None]==prev[None,:])
        order=np.concatenate([rng.permutation(g) for g in groups]) if n else np.array([],int)
        for round_no in range(2):
            if round_no:
                order=np.array(unsold,int); remaining[:]=False; remaining[order]=True; unsold=[]
            for i in order:
                remaining[i]=False; r=roles[i]
                need=np.maximum(target-h,0)*role_pref
                head=purse-.30*np.maximum(slots-1,0)
                eligible=(slots>0)&(head>=base[i]-1e-9)&(~os[i]|(overseas>0))
                if not eligible.any(): unsold.append(i); continue
                # Rebuild every team's affordable target cohort after every lot.
                affordable=(base[None,:]<=head[:,None])&(~os[None,:]|(overseas[:,None]>0))&(slots[:,None]>0)
                cohort=affordable & remaining[None,:] & (roles[None,:]==r)
                comparable=cohort & (quality>=quality[:,i,None]-.10)
                better=cohort & (quality>quality[:,i,None]+.04)
                demand=np.minimum(need[:,r],slots)
                if os[i]: demand=np.minimum(demand,overseas)
                demand=np.maximum(demand,0)
                # Rival demand consumes shared replacement supply.
                rival=(comparable & (demand[:,None]>0)).sum(axis=0)
                supply=(comparable/np.maximum(rival,1)[None,:]).sum(axis=1)
                scarcity=np.clip((demand+1)/(supply+1),0,3)
                urgency=np.clip(slots/max(remaining.sum()+1,1)*4,0,1)
                patience=.85*(1-urgency)/(1+scarcity)
                if round_no: patience*=.35
                pressure=np.log1p(better.sum(axis=1)/np.maximum(demand,1))
                fit=demand/np.maximum(slots,1)
                # Reserve discretionary budget for other roles with unmet requirements.
                share=(need[:,r]+.5)/(need.sum(axis=1)+.5*len(ROLES))
                allocation=.30+np.maximum(head-.30,0)*np.clip(.25+share,.25,1)
                budget=np.minimum(head, np.maximum(base[i],allocation))
                # Reserve vacancies for materially better affordable alternatives.
                future = affordable & remaining[None,:]
                domestic_required = np.maximum(slots-overseas,0)
                domestic_supply = (future & (~os[None,:]) & (roles[None,:]==r) & (quality>=quality[:,i,None]-.10)).sum(axis=1)
                domestic_bonus = (not os[i]) * .35 * (domestic_required/np.maximum(slots,1)) / (1+domestic_supply/10)
                better_targets = future & (quality>quality[:,i,None]+.12) & (need[:,roles]>0)
                reservation = np.minimum(2,better_targets.sum(axis=1)/np.maximum(slots,1))
                reservation *= (1-urgency) * (1 if round_no==0 else .35)
                # Budget pressure is willingness to pay, not mandatory expenditure.
                per_slot = purse/np.maximum(slots,1)
                quality_gate = np.clip((quality[:,i]-.25)/.5,0,1)
                budget_pressure = aggression * appetite * np.clip(per_slot/3,0,3) * quality_gate
                z=-3.2+3.8*fit+3.0*quality[:,i]+.45*scarcity+1.2*urgency-patience*pressure-1.1*reservation+domestic_bonus+.35*budget_pressure
                bid=eligible&(rng.random(t)<1/(1+np.exp(-np.clip(z,-40,40))))
                val=market[i]*np.clip(.85+.55*fit+.18*scarcity+domestic_bonus,.7,1.65)*rng.lognormal(0,.25,t)
                val += per_slot * budget_pressure * .55
                val *= np.exp(-.18*reservation)
                # Allow quality targets to access more discretionary budget.
                budget=np.minimum(head,np.maximum(budget,per_slot*(1+quality_gate*aggression)))
                val=np.minimum(budget,val); bid &= val>=base[i]-1e-9
                if not bid.any(): unsold.append(i); continue
                masked=np.where(bid,val,-1); w=int(masked.argmax()); price=base[i]
                if bid.sum()>1:
                    second=np.partition(masked,-2)[-2]
                    price=min(masked[w],max(base[i],second+.05))
                price=max(base[i],base[i]+.05*np.floor(max(price-base[i],0)/.05+1e-9))
                price=min(price,head[w],masked[w])
                wins[i,w]+=1; counts[i]+=1; prices[i]+=price
                purse[w]-=price; slots[w]-=1; overseas[w]-=int(os[i]); h[w,r]+=1
            # First-pass unsold players are reconsidered once, in original encountered order.
        wins[unsold,t]+=1
        assert (purse>=-1e-7).all() and (slots>=0).all() and (overseas>=0).all()
        spend+=initial_purse-purse; filled+=initial_slots-slots
    assert (wins.sum(axis=1)==simulations).all()
    out=p[['player_id','player_name']].copy(); out['value']=v
    for j,k in enumerate(ids+['UNSOLD']): out[f'P({k})']=wins[:,j]/simulations
    out['sale_probability']=counts/simulations
    out['avg_price_cr']=np.divide(prices,counts,out=np.full(n,np.nan),where=counts>0)
    out['most_likely_team']=np.where(counts>0,np.array(ids)[wins[:,:t].argmax(axis=1)],'UNSOLD')
    out['most_likely_outcome']=np.array(ids+['UNSOLD'])[wins.argmax(axis=1)]
    return out,pd.DataFrame({'team_id':ids,'expected_spend_cr':spend/simulations,'expected_purchases':filled/simulations,'expected_remaining_purse_cr':initial_purse-spend/simulations})


def main():
    from train_ranker import get_initial_teams_2027
    a=argparse.ArgumentParser(); a.add_argument('--simulations',type=int,default=500); a.add_argument('--seed',type=int,default=42); a.add_argument('--output',default='data/research_predictions_v31.csv'); a.add_argument('--state',help='Optional JSON snapshot with teams, role_have (team -> role -> count), and sold_player_ids'); a.add_argument('--aggression',type=float,default=1.0); args=a.parse_args()
    if not 0<=args.aggression<=3: a.error('aggression must be between 0 and 3')
    if args.simulations<1: a.error('simulations must be positive')
    p=pd.read_parquet('players_2027.parquet'); teams=get_initial_teams_2027(); have=role_have_from_squads()
    if args.state:
        state=json.loads(Path(args.state).read_text()); teams=pd.DataFrame(state['teams']); have=pd.DataFrame.from_dict(state['role_have'],orient='index'); p=p[~p.player_id.isin(state['sold_player_ids'])].copy()
    s=pd.read_csv('data/features/multileague_performance.csv'); scores=score_players(p,s); delta=scores.performance_adjustment.to_numpy(); coverage=scores.performance_coverage.to_numpy(); v=np.clip(player_value(p)+delta,0,1); scores.to_csv('data/features/performance_scores_v31.csv',index=False)
    out,summary=simulate(teams,p,have,v,args.simulations,args.seed,args.aggression); out['performance_coverage']=coverage; out['performance_adjustment']=delta
    out.to_csv(args.output,index=False); summary.to_csv(str(Path(args.output).with_suffix(''))+'_teams.csv',index=False)
    Path(args.output).with_suffix('.json').write_text(json.dumps({'engine':'v31','aggression':args.aggression,'simulations':args.simulations,'seed':args.seed,'state':args.state},indent=2))
    print(summary.to_string(index=False)); print('Expected sales:',out.sale_probability.sum()); print('Expected spend:',summary.expected_spend_cr.sum()); print('Zero observed sales:',(out.sale_probability==0).sum()); print('Wrote',args.output)
if __name__=='__main__': main()
