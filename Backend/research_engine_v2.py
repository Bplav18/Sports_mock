"""Experimental forward-looking auction simulator; independent of production."""
import argparse
import numpy as np
import pandas as pd
from engine import player_value, estimate_price, role_have_from_squads, ROLES, ROLE_IDX, PARAMS
from team_needs import TARGET
from research_engine import performance_adjustment


def simulate(teams, players, have, values, simulations=500, seed=42, patience=1.5):
    p=players.reset_index(drop=True); n=len(p); ids=teams.team_id.tolist(); t=len(ids)
    rng=np.random.default_rng(seed); v=np.asarray(values,float)
    base=p.base_price_lakhs.to_numpy(float)/100; est=estimate_price(p,v)
    role=p.role.map(ROLE_IDX).to_numpy(int); overseas=p.is_overseas.to_numpy(int)==1
    prev=p.prev_team.map(dict(zip(ids,range(t)))).fillna(-1).to_numpy(int)
    sets=p.set_order.to_numpy(int); groups=[np.flatnonzero(sets==s) for s in sorted(set(sets))]
    purse0=teams.purse_remaining_cr.to_numpy(float); slots0=teams.open_slots.to_numpy(int); os0=teams.overseas_slots_left.to_numpy(int)
    have0=have.reindex(index=ids,columns=ROLES).fillna(0).to_numpy(float); target=np.array([TARGET[r] for r in ROLES])
    wins=np.zeros((n,t+1),int); prices=np.zeros(n); sold=np.zeros(n,int)
    # Compare surplus per crore, with a floor to avoid favoring only cheap players.
    quality=v + .15*np.log1p(np.maximum(est-base,0)) - .10*np.log1p(base)
    for _ in range(simulations):
        purse=purse0.copy(); slots=slots0.copy(); os=os0.copy(); h=have0.copy()
        order=np.concatenate([rng.permutation(g) for g in groups]); remaining=np.ones(n,bool)
        taste=rng.normal(0,.12,(t,n)); utility=quality[None,:]+taste
        unsold=[]
        for round_no in range(2):
            if round_no: order=np.array(unsold,dtype=int); remaining[:]=False; remaining[order]=True; unsold=[]
            for i in order:
                remaining[i]=False; r=role[i]
                need=np.maximum(target-h,0); fit=need[:,r].copy()
                if ROLES[r]=='All-Rounder': fit=np.maximum(fit,.5*np.maximum(need[:,1],need[:,3]))
                nf=np.minimum(fit,slots)/np.maximum(slots,1)
                head=purse-PARAMS.get('reserve_per_slot_cr',.3)*np.maximum(slots-1,0)
                eligible=(slots>0)&(head>=base[i])&(~overseas[i] | (os>0))
                if not eligible.any(): unsold.append(i); continue
                # Opportunity cost: better affordable alternatives competing for the same role or scarce overseas slot.
                alternatives=remaining[None,:] & (base[None,:]<=head[:,None]) & (~overseas[None,:] | (os[:,None]>0))
                same_role=role==r
                alternatives &= same_role[None,:] | (overseas[i] & overseas[None,:] & (os[:,None]<=1))
                better=(alternatives & (utility>utility[:,i,None]+.04)).sum(axis=1)
                capacity=np.maximum(1,np.minimum(slots,np.maximum(fit,1)))
                if overseas[i]: capacity=np.maximum(1,np.minimum(capacity,os))
                pressure=np.log1p(better/capacity)
                z=PARAMS['b0']+PARAMS['b_need']*nf+PARAMS['b_val']*v[i]+PARAMS['b_prev']*(np.arange(t)==prev[i])+PARAMS['b_slots']*slots/(slots+4.)
                z-=patience*pressure
                if round_no: z-=.5
                bids=eligible & (rng.random(t)<1/(1+np.exp(-np.clip(z,-40,40))))
                val=est[i]*np.exp(PARAMS['common_sigma']*rng.normal()+PARAMS['sigma']*rng.normal(size=t))*(.8+.5*nf)
                val=np.minimum(head,val*np.exp(-.12*patience*pressure)); bids &= val>=base[i]
                if not bids.any(): unsold.append(i); continue
                masked=np.where(bids,val,-1); w=int(masked.argmax()); price=base[i]
                if bids.sum()>1: price=min(masked[w],max(base[i],np.partition(masked,-2)[-2]*1.05))
                price=min(head[w],masked[w],max(base[i],round(price*20)/20))
                wins[i,w]+=1; prices[i]+=price; sold[i]+=1; purse[w]-=price; slots[w]-=1; os[w]-=int(overseas[i]); h[w,r]+=1
        wins[unsold,t]+=1
        assert np.all(purse>=-1e-8) and np.all(slots>=0) and np.all(os>=0)
    assert np.all(wins.sum(axis=1)==simulations)
    out=p[['player_id','player_name']].copy(); out['value']=v
    for j,name in enumerate(ids+['UNSOLD']): out[f'P({name})']=wins[:,j]/simulations
    out['sale_probability']=sold/simulations; out['avg_price_cr']=np.divide(prices,sold,out=np.full(n,np.nan),where=sold>0)
    out['most_likely_team']=np.where(sold>0,np.array(ids)[wins[:,:t].argmax(axis=1)],'UNSOLD')
    out['most_likely_outcome']=np.array(ids+['UNSOLD'])[wins.argmax(axis=1)]
    return out


def main():
    from train_ranker import get_initial_teams_2027
    a=argparse.ArgumentParser(); a.add_argument('--simulations',type=int,default=500); a.add_argument('--seed',type=int,default=42); a.add_argument('--patience',type=float,default=1.5); a.add_argument('--output',default='data/research_predictions_v2.csv'); args=a.parse_args()
    if args.simulations<1 or args.patience<0: a.error('invalid simulation settings')
    p=pd.read_parquet('players_2027.parquet'); s=pd.read_csv('data/ipl_performance.csv'); delta,coverage=performance_adjustment(p,s[s.match_status=='matched']); baseline=player_value(p); v=np.clip(baseline+delta,0,1)
    out=simulate(get_initial_teams_2027(),p,role_have_from_squads(),v,args.simulations,args.seed,args.patience); out['performance_coverage']=coverage; out.to_csv(args.output,index=False)
    print('Expected sales:',out.sale_probability.sum()); print('Expected spend:',(out.sale_probability*out.avg_price_cr.fillna(0)).sum()); print('Zero observed sales:',(out.sale_probability==0).sum()); print(out.groupby(np.arange(len(out))//50).sale_probability.mean()); print(out.nlargest(15,'avg_price_cr').to_string(index=False)); print('Wrote',args.output)
if __name__=='__main__': main()
