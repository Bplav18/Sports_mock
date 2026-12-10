# Evidence-led team intelligence (first implementation)

This adds two endpoints without replacing the existing ranker or frontend:

- `GET /intelligence/teams` — source-weighted role-need evidence for all 10 teams.
- `GET /intelligence/predictions?top_k=5` — ranks eligible auction players only for roles with evidence.

## Add evidence

Edit `data/team_evidence.json`. Each record is a sourced claim. Example structure:

```json
[
  {
    "evidence_id": "ESPN-2026-001",
    "team_id": "CSK",
    "role": "Bowler",
    "claim_type": "role_need",
    "statement": "The report says the franchise is looking for additional pace depth.",
    "source_type": "expert",
    "publisher": "Publisher name",
    "source_url": "https://example.com/article",
    "published_at": "2026-12-01",
    "confidence": 0.8,
    "polarity": "supports"
  }
]
```

Use `source_type` values `official`, `expert`, `forum`, or `model`; confidence must be from 0 to 1; polarity must be `supports` or `opposes`. Use the actual article's wording and URL. Do not add a claim unless you have read the source. For a counterclaim, add a separate record with `polarity: "opposes"` rather than deleting disagreement.

## Important limitations

- The current `get_initial_teams_2027()` purse/slot figures are hardcoded in `train_ranker.py`; verify and date them against official sources before using them live.
- `build_players.py` currently marks role-level default statistics as placeholders. Predictions report this and do not treat them as real performance data.
- The existing LightGBM ranker is trained on synthetic labels. This new endpoint intentionally does not use it and does not present scores as probabilities.
- This first version works at broad role level. Specialist needs (opener, finisher, death bowler, wrist spinner, etc.) require reliable player-role and squad data before they can be scored.
- Evidence records are manually curated in this first step. Automated source collection, deduplication, corroboration, and historical backtesting are subsequent milestones.

Run from `Backend/` with the existing environment:

```bash
uvicorn app:app --reload
```
