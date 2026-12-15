"""Standalone experimental strategic auction model. Run from Backend."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from engine import player_value, estimate_price, role_have_from_squads, ROLES, ROLE_IDX
from team_needs import TARGET
from performance_scoring import score_players
from starting_xi_fit import profiles, upgrade
from tactical_fit import ROLES as TACTICAL_ROLES, TARGET as TACTICAL_TARGET
from team_intelligence import load_evidence


def prepare_intelligence(p, teams, tactical, roster, evidence):
    c=p[['player_name','role']].merge(tactical,on='player_name',how='left',validate='one_to_one')
    cv,cr=profiles(c); rv,rr=profiles(roster)
    squads=[rv[roster.team_id.eq(t).to_numpy()].copy() for t in teams.team_id]
    if any(len(x)==0 for x in squads): raise ValueError('Missing retained squad')
    # Specific claims mapped conservatively; unknown subroles receive no bonus.
    phase={'Death pace':5,'Middle-order depth':1,'Middle-order power':1,
           'Top-order keeper':0,'Domestic middle order':1,'Middle-order finishing':1,
           'Overseas opening':0,'Batting all-rounder cover':1}
    ev=np.zeros((len(teams),len(p)))
    pace=p.bowl_type.eq('Pace').to_numpy(); spin=p.bowl_type.eq('Spin').to_numpy()
    overseas=p.is_overseas.to_numpy(bool)
    for e in evidence:
        if e['team_id'] not in teams.team_id.tolist() or e['claim_type']!='role_need': continue
        j=teams.team_id.tolist().index(e['team_id']); claim=e['statement']
        m=p.role.eq(e['role']).to_numpy(float)
        if claim in phase: m=m*cv[:,phase[claim]]
        elif claim=='New-ball pace and wrist spin': m=m*np.maximum(pace*cv[:,3],spin*.25)
        elif claim=='Spin all-rounder': m=m*spin
        elif 'pace' in claim.lower() or 'seam' in claim.lower(): m=m*pace
        else: continue
        if 'pace' in claim.lower() and claim!='New-ball pace and wrist spin': m=m*pace
        if 'overseas' in claim.lower(): m=m*overseas
        if 'domestic' in claim.lower(): m=m*~overseas
        ev[j]+=m*float(e['confidence'])*{'official':1,'expert':.8,'forum':.35,'model':.5}[e['source_type']]*(1 if e['polarity']=='supports' else -1)
    return cv,cr,squads,np.clip(ev,-1,1)


def dynamic_fit(squads, cv, cr):
    coverage=np.array([x.sum(axis=0) for x in squads])
    need=np.clip(1-coverage/TACTICAL_TARGET,0,1)
    # Unknown profiles produce no directional tactical signal.
    certainty=cr.max(axis=1)
    match=(cv@need.T)/np.maximum(cv.sum(axis=1)[:,None],1e-9)
    tactical=.5+(match-.5)*certainty[:,None]
    xi=np.column_stack([upgrade(x,cv,cr) for x in squads])
    # Center the unknown-profile prior so it does not imply an upgrade.
    xi=xi-.35
    return tactical.T,xi.T



def simulate(teams, players, have, values, simulations=500, seed=42, intelligence=None):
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
    if not np.isfinite(initial_purse).all() or (initial_purse<0).any() or (initial_slots<0).any() or (initial_os<0).any(): raise ValueError("Invalid starting state")
    initial_have = have.reindex(index=ids, columns=ROLES).fillna(0).to_numpy(float)
    target = np.array([TARGET[r] for r in ROLES])
    rng = np.random.default_rng(seed)
    wins = np.zeros((n,t+1),int); prices = np.zeros(n); counts = np.zeros(n,int)
    spend = np.zeros(t); filled = np.zeros(t)
    cv,cr,initial_squads,evidence=intelligence
    for _ in range(simulations):
        squads=[x.copy() for x in initial_squads]; tactical,xi=dynamic_fit(squads,cv,cr); acquired=np.zeros((t,len(ROLES)))
        purse=initial_purse.copy(); slots=initial_slots.copy(); overseas=initial_os.copy(); h=initial_have.copy()
        remaining=np.ones(n,bool); unsold=[]
        taste=rng.normal(0,.10,(t,n)); role_pref=rng.lognormal(0,.20,(t,len(ROLES)))
        # Latent breakout potential is sampled once per auction, not asserted as observed skill.
        breakout=(~os)&(p.cua.to_numpy()!='Capped')&(rng.random(n)<.08)
        market=est*rng.lognormal(0,.30,n)+breakout*rng.uniform(.8,4,n)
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
                expert=evidence[:,i]/(1+acquired[:,r])
                compatibility=.40*fit+.30*tactical[:,i]+.30*np.clip(.5+xi[:,i],0,1)
                z=-3.0+3.8*compatibility+3.0*quality[:,i]+.65*scarcity+1.2*urgency-patience*pressure+expert
                bid=eligible&(rng.random(t)<1/(1+np.exp(-np.clip(z,-40,40))))
                val=market[i]*(.75+.8*compatibility+.35*scarcity+.15*expert)*rng.lognormal(0,.25,t)
                val*=np.clip((purse/np.maximum(slots,1))/3,.65,1.7)**.35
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
                acquired[w,r]+=1; squads[w]=np.vstack([squads[w],cv[i]])
                tactical,xi=dynamic_fit(squads,cv,cr)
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
    a=argparse.ArgumentParser(); a.add_argument('--simulations',type=int,default=500); a.add_argument('--seed',type=int,default=42); a.add_argument('--output',default='data/final_predictions.csv'); a.add_argument('--state',help='JSON snapshot: teams, role_have, sold_player_ids, purchases (player_id/team_id), optional unsold_player_ids'); a.add_argument('--cutoff',default='2026-12-16'); a.add_argument('--evidence',default='data/team_evidence_researched.json'); args=a.parse_args()
    if args.simulations<1: a.error('simulations must be positive')
    p=pd.read_parquet('players_2027.parquet'); all_players=p.copy(); teams=get_initial_teams_2027(); have=role_have_from_squads()
    if args.state:
        state=json.loads(Path(args.state).read_text()); teams=pd.DataFrame(state['teams']); have=pd.DataFrame.from_dict(state['role_have'],orient='index'); p=p[~p.player_id.isin(state['sold_player_ids']+state.get('unsold_player_ids',[]))].copy()
    s=pd.read_csv('data/features/multileague_performance.csv'); tactical=pd.read_csv('data/features/tactical_profiles.csv'); roster=pd.read_csv('data/features/retained_tactical_profiles.csv')
    for frame in (s,tactical,roster):
        if set(frame.cutoff.astype(str))!={args.cutoff}: raise ValueError('Feature cutoff mismatch')
    if args.state:
        purchases=pd.DataFrame(state.get('purchases',[]),columns=['player_id','team_id'])
        if purchases.player_id.duplicated().any() or set(purchases.player_id)!=set(state['sold_player_ids']): raise ValueError('State must identify team for every sold player')
        if not set(purchases.team_id).issubset(teams.team_id) or not set(purchases.player_id).issubset(all_players.player_id): raise ValueError('Unknown purchase')
        added=purchases.merge(all_players[['player_id','player_name','role']],on='player_id').merge(tactical,on='player_name',how='left')
        roster=pd.concat([roster,added],ignore_index=True)
    evidence=[e for e in load_evidence(Path(args.evidence)) if e['published_at'][:10]<args.cutoff]
    intelligence=prepare_intelligence(p,teams,tactical,roster,evidence)
    print('Evidence records:',len(evidence))
    scores=score_players(p,s); delta=scores.performance_adjustment.to_numpy(); coverage=scores.performance_coverage.to_numpy(); v=np.clip(player_value(p)+delta,0,1); scores.to_csv('data/features/performance_scores.csv',index=False)
    out,summary=simulate(teams,p,have,v,args.simulations,args.seed,intelligence); out['performance_coverage']=coverage; out['performance_adjustment']=delta
    out.to_csv(args.output,index=False); summary.to_csv(str(Path(args.output).with_suffix(''))+'_teams.csv',index=False)
    Path(args.output).with_suffix('.json').write_text(json.dumps({'engine':'dynamic_final_v1','simulations':args.simulations,'seed':args.seed,'state':args.state},indent=2))
    print(summary.to_string(index=False)); print('Expected sales:',out.sale_probability.sum()); print('Expected spend:',summary.expected_spend_cr.sum()); print('Zero observed sales:',(out.sale_probability==0).sum()); print('Wrote',args.output)
if __name__=='__main__': main()
