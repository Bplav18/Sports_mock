"""Merge curated registry candidates; validate registry IDs and preserve existing mappings.
Candidate selections are based on supplied registry output, not external verification.
"""
from pathlib import Path
import pandas as pd

CANDIDATES = '''Ruturaj Gaikwad|45a43fe2|1060380
Rahul Chahar|2ed569a0|1064812
Anshul Kamboj|fcc21ace|1175428
Jack Edwards|f787e0eb|1088610
Jamie Overton|59559bc2|510530
Ayush Mhatre|b2b4f545|1452455
Raj Bawa|ba6b2f91|1292502
Jordan Cox|ff154ecd|1112537
Phil Salt|3d284ca3|669365
Kanishk Chouhan|4014f320|1490396
Jacob Duffy|dadbdb68|547766
Vicky Ostwal|996e8568|1292520
Nuwan Thushara|ee1b6c27|955235
Krunal Pandya|5b8c830e|471342
Romario Shepherd|c5aef772|677077
Eshan Malinga|5750bcb4|1306214
Brydon Carse|cad40f5e|596417
Smaran Ravichandran|9f2be73d|1338607
Praful Hinge|ece7b6b3|1216167
Krains Fuletra|49c05e35|1467631
Angkrish Raghuvanshi|d7017798|1292495
Finn Allen|bf74b130|959759
Vaibhav Arora|7c3b3b78|1209292
Rovman Powell|650d5e49|820351
Tim Seifert|4663bd23|625964
Prashant Solanki|c695b423|1252337
Prasidh Krishna|85e0cf10|917159
Sai Sudharsan|d5130a30|1151288
Rahul Tewatia|39a2dfa8|423838
Sai Kishore|c7a995d3|1048739
Nishant Sindhu|3cea23da|1292506
Manav Suthar|025c4400|1175426
Yashasvi Jaiswal|6c19c6e5|1151278
Nandre Burger|465aa633|971349
Madhav Tiwari|fb5f69e4|1460385
Vipraj Nigam|5ffc0565|1449074
Tripurana Vijay|51ec3919|1292527
Abdul Samad|8e514b4c|1175485
Arshin Kulkarni|2d140b79|1403153
Digvesh Rathi|13fc5c6d|1460529
Cooper Connolly|fe366f34|1210488'''
# Known ESPN identifiers provide additional registry lookups, not live verification.
EXTRA = {'Rohit Sharma':'34102','Suryakumar Yadav':'446507','Rashid Khan':'793463','Sarfaraz Khan':'642525','Varun Chakravarthy':'1108375','Khaleel Ahmed':'942645'}
def main():
    d=Path(__file__).resolve().parent/'data'
    p=pd.read_csv(d/'raw/people.csv',dtype=str).fillna('')
    s=pd.read_csv(d/'retained_squads_2027.csv')
    dest=d/'verified_identities.csv'
    old=pd.read_csv(dest,dtype=str) if dest.exists() else pd.DataFrame(columns=['player_name','cricsheet_id'])
    if old.player_name.duplicated().any() or old.cricsheet_id.duplicated().any(): raise ValueError('Existing mappings conflict')
    mapping=dict(zip(old.player_name,old.cricsheet_id)); audit=[]
    rows=[line.split('|') for line in CANDIDATES.splitlines()]+[[n,None,e] for n,e in EXTRA.items()]
    for name,ident,espn in rows:
        matches=p[p.key_cricinfo.eq(espn)]
        if ident: matches=matches[matches.identifier.eq(ident)]
        status='registry_mismatch'
        if name not in set(s.player_name): status='not_retained'
        elif len(matches)==1:
            ident=matches.iloc[0].identifier
            if name in mapping: status='existing' if mapping[name]==ident else 'conflict'
            elif ident in mapping.values(): status='conflict'
            else: mapping[name]=ident; status='accepted_candidate'
        audit.append(dict(player_name=name,cricsheet_id=ident,espn_id=espn,status=status))
    a=pd.DataFrame(audit); a.to_csv(d/'retained_identity_recovery_audit.csv',index=False)
    if dest.exists(): dest.with_suffix('.csv.bak').write_bytes(dest.read_bytes())
    pd.DataFrame(mapping.items(),columns=['player_name','cricsheet_id']).to_csv(dest,index=False)
    print(a.to_string(index=False)); print(a.status.value_counts().to_string())
if __name__=='__main__': main()
