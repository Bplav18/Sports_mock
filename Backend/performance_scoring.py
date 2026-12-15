"""Heuristic T20 performance adjustment; no fitted parameters or external API."""
import numpy as np
import pandas as pd

WEIGHTS={'ipl':1.,'t20i':.85,'bbl':.8,'sa20':.8,'cpl':.7,'psl':.8,'ilt20':.7,'smat':.7}

def score_players(players, features):
    f=features.copy()
    if f.duplicated(['player_name','competition','window']).any():
        raise ValueError('Duplicate performance rows')
    if f.cutoff.nunique()!=1: raise ValueError('Expected one feature cutoff')
    f=f[f.has_data.astype(str).str.lower().isin(['true','1']) & f.identity_status.isin(['verified','exact_unique']) & f.competition.isin(WEIGHTS)].copy()
    # Non-overlapping periods: recent year, preceding year, older career.
    cols=['runs','balls_faced','dismissals','wickets','legal_balls','runs_conceded']
    rows=[]
    for (name,league),g in f.groupby(['player_name','competition']):
        windows=g.set_index('window')[cols].apply(pd.to_numeric,errors='raise')
        def get(w): return windows.loc[w].to_numpy(float) if w in windows.index else np.zeros(len(cols))
        recent, two, career=get('12m'),get('24m'),get('career')
        if not np.isfinite(career).all() or (recent<0).any() or (two<recent).any() or (career<two).any(): raise ValueError(f'Invalid nested counts: {name}, {league}')
        counts=(recent+.6*(two-recent)+.25*(career-two))*WEIGHTS[league]
        rows.append([name,*counts])
    agg=pd.DataFrame(rows,columns=['player_name',*cols]).groupby('player_name').sum()
    x=players[['player_name','role']].merge(agg,on='player_name',how='left',validate='many_to_one').fillna({c:0 for c in cols})
    def metric(num,den,center,scale,prior,mult=1,sign=1):
        n=x[num].to_numpy(float); d=x[den].to_numpy(float)
        ratio=np.divide(mult*n,d,out=np.full(len(x),center,dtype=float),where=d>0)
        confidence=d/(d+prior)
        return np.clip(sign*(ratio-center)/scale,-2,2)*confidence,confidence
    sr,sc=metric('runs','balls_faced',135,25,200,100)
    avg,ac=metric('runs','dismissals',26,10,15)
    econ,ec=metric('runs_conceded','legal_balls',8.5,1.5,240,6,-1)
    # Wicket rate per 120 balls handles zero wickets without undefined strike rate.
    wk,wc=metric('wickets','legal_balls',120/22,2,240,120)
    bat=.6*sr+.4*avg; bowl=.6*econ+.4*wk
    bc=.6*sc+.4*ac; boc=.6*ec+.4*wc
    r=x.role.to_numpy(); score=np.where(r=='Bowler',bowl,np.where(r=='All-Rounder',.5*(bat+bowl),bat))
    conf=np.where(r=='Bowler',boc,np.where(r=='All-Rounder',.5*(bc+boc),bc))
    return pd.DataFrame({'player_name':x.player_name,'batting_score':bat,'bowling_score':bowl,'performance_adjustment':np.clip(.10*score,-.15,.15),'performance_coverage':conf})
