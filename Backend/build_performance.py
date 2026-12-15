"""Aggregate pre-auction IPL ball-by-ball JSON from a Cricsheet ZIP.
No fabricated statistics; unmatched or ambiguous names remain missing.
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile
import pandas as pd


def norm(s):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', s).encode('ascii','ignore').decode().lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True, type=Path)
    ap.add_argument('--cutoff', required=True, type=date.fromisoformat, help='Exclusive auction date')
    args = ap.parse_args()
    root = Path(__file__).resolve().parent
    players = pd.read_csv(root/'data/ipl_2027_auction_list.csv')
    stats = defaultdict(lambda: defaultdict(int))
    names = defaultdict(set)
    # Resolve aliases against the complete registry, not just IPL participants.
    for filename, columns in [('people.csv', ('name', 'unique_name')), ('names.csv', ('name',))]:
        registry_df = pd.read_csv(root/'data/raw'/filename, dtype=str, keep_default_na=False)
        for record in registry_df.to_dict('records'):
            ident = record['identifier'].strip()
            for column in columns:
                alias = norm(record[column])
                if ident and alias:
                    names[alias].add(ident)
    matches = 0
    with ZipFile(args.zip) as z:
        for path in z.namelist():
            if not path.endswith('.json'): continue
            m = json.loads(z.read(path)); info = m['info']
            if max(date.fromisoformat(d) for d in info['dates']) >= args.cutoff: continue
            if info.get('match_type') != 'T20' or info.get('gender') != 'male': continue
            registry = info.get('registry', {}).get('people', {})
            def pid(name):
                ident = registry.get(name)
                if ident: names[norm(name)].add(ident)
                return ident
            for name in registry: pid(name)
            matches += 1
            for inn in m['innings']:
                if inn.get('super_over'): continue
                for over in inn['overs']:
                    for d in over['deliveries']:
                        ex = d.get('extras', {}); runs = d['runs']; b = pid(d['batter']); w = pid(d['bowler'])
                        if b:
                            s=stats[b]; s['runs']+=runs['batter']; s['balls_faced']+=int('wides' not in ex); s['boundaries']+=int(runs['batter'] in (4,6) and not runs.get('non_boundary',False))
                        if w:
                            s=stats[w]; s['legal_balls']+=int('wides' not in ex and 'noballs' not in ex); s['runs_conceded']+=runs['batter']+ex.get('wides',0)+ex.get('noballs',0)
                        for wicket in d.get('wickets',[]):
                            kind=wicket['kind']; out=pid(wicket['player_out'])
                            if out and kind not in ('retired hurt','obstructing the field retired hurt'): stats[out]['dismissals']+=1
                            if w and kind in ('bowled','caught','caught and bowled','lbw','stumped','hit wicket'): stats[w]['wickets']+=1
    def ratio(a,b,scale=1): return scale*a/b if b else None
    rows=[]
    for p in players.itertuples():
        ids=names.get(norm(p.player_name),set()); ident=next(iter(ids)) if len(ids)==1 else None
        s=stats.get(ident,{}) if ident else {}; g=lambda k:s.get(k,0)
        rows.append(dict(player_name=p.player_name,cricsheet_id=ident,match_status='matched' if s else ('ambiguous' if len(ids)>1 else ('no_ipl_data' if ident else 'unmatched')),ipl_runs=g('runs') if s else None,ipl_balls_faced=g('balls_faced') if s else None,ipl_dismissals=g('dismissals') if s else None,ipl_wickets=g('wickets') if s else None,ipl_legal_balls=g('legal_balls') if s else None,ipl_runs_conceded=g('runs_conceded') if s else None,ipl_bat_sr=ratio(g('runs'),g('balls_faced'),100),ipl_bat_avg=ratio(g('runs'),g('dismissals')),ipl_bowl_econ=ratio(g('runs_conceded'),g('legal_balls'),6),ipl_bowl_sr=ratio(g('legal_balls'),g('wickets')),ipl_boundary_pct=ratio(g('boundaries'),g('balls_faced'),100),cutoff=args.cutoff.isoformat()))
    out=pd.DataFrame(rows); dest=root/'data/ipl_performance.csv'; out.to_csv(dest,index=False)
    print(f'Matches processed: {matches}; auction players: {len(out)}')
    print(out.match_status.value_counts().to_string()); print(f'Wrote {dest}')
    unresolved = out[out.match_status.isin(['ambiguous', 'unmatched'])]
    unresolved.to_csv(root/'data/ipl_identity_unresolved.csv', index=False)
    print('Unresolved identities:', len(unresolved))

if __name__=='__main__': main()
