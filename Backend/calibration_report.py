"""Compares the engine with the real December 2025 auction.

    python calibration_report.py

Re-run it after changing PARAMS in engine.py or the override files.
"""
import numpy as np, pandas as pd
from train_ranker import get_initial_teams_2027
from engine import run_auction_simulations, role_have_from_squads
p=pd.read_parquet("players_2027.parquet"); teams=get_initial_teams_2027(); have=role_have_from_squads()
out=run_auction_simulations(teams,p,have,n_simulations=400)
tc=[f"P({t})" for t in teams.team_id]
m=out.merge(p[["player_id","is_overseas","cua","base_price_lakhs","age","role"]],on="player_id")
m["psold"]=m[tc].sum(axis=1)
m["country_group"]=np.where(m.is_overseas==1,"overseas",np.where(m.cua=="Capped","capped Indian","uncapped Indian"))
spend=(m.psold*m.avg_price_cr)
print("== ENGINE 2027 (expected per auction) ==")
print("sold:",round(m.psold.sum(),1),"of",int(teams.open_slots.sum()),"slots | overseas sold:",round(m[m.is_overseas==1].psold.sum(),1),"of",int(teams.overseas_slots_left.sum()))
print("spend:",round(spend.sum(),1),"Cr of",round(teams.purse_remaining_cr.sum(),1),"purse (",round(100*spend.sum()/teams.purse_remaining_cr.sum()),"%)")
for g,d in m.groupby("country_group"):
    sp=(d.psold*d.avg_price_cr).sum(); print(f"  {g:16s} sold {d.psold.sum():5.1f}  avg price {sp/max(d.psold.sum(),1e-9):5.2f} Cr  at-base share {((d.P_base_price).sum()/max(d.psold.sum(),1e-9)):.0%}")
print("share of ALL sales at base price:",f"{m.P_base_price.sum()/m.psold.sum():.0%}")
big=m[(m.cua!='Capped')&(m.is_overseas==0)]; 
print("uncapped Indians expected to sell at 5x base or more:", round(big.P_5x_base.sum(),1), "(real 2025: 8 of 35 base-0.3 sales)")
b2=m[m.base_price_lakhs>=200]; print("base 2 Cr players: expected sold",round(b2.psold.sum(),1),"| at-base share",f"{b2.P_base_price.sum()/b2.psold.sum():.0%}","| avg price",round((b2.psold*b2.avg_price_cr).sum()/b2.psold.sum(),2))
print("\n== REAL 2026 AUCTION (benchmarks) ==")
r=pd.read_csv("data/auction_2026_results.csv"); r["at_base"]=(r.price_cr<=r.base_cr+1e-9)
print("share of the 66 known sales at base:",f"{r.at_base.mean():.0%}","| 77 of 77 slots filled | 29 of 31 overseas slots | spend 215.45 of 237.55 Cr (91%)")
print("overseas avg 4.42 Cr (29 players), Indians avg 1.82 Cr (48 players)")
r2=r[r.base_cr>=2]; print("REAL base>=2 Cr group (n=%d): at base %.0f%%, avg price %.2f Cr"%(len(r2),100*r2.at_base.mean(),r2.price_cr.mean()))
print("base 0.3 group (mostly uncapped): n",(r.base_cr==0.3).sum(),"| at base",f"{r[r.base_cr==0.3].at_base.mean():.0%}","| above 2.5 Cr:",(r[r.base_cr==0.3].price_cr>2.5).sum())
print("\nTOP 15 by engine price:"); print(m.sort_values("avg_price_cr",ascending=False).head(15)[["player_name","country_group","age","base_price_lakhs","value","avg_price_cr","psold"]].to_string(index=False))