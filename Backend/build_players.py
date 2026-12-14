"""Builds players_2027.parquet from the official IPL 2027 auction list (282 players).

Run from inside backend/ AFTER `python train_ranker.py`:
    python build_players.py

train_ranker.py also writes players_2027.parquet (with only 6 sample players),
so always run this script last.
"""
from pathlib import Path

import pandas as pd

LIST_CSV = Path("data/ipl_2027_auction_list.csv")
# Optional: real T20 stats. Columns: player_name,t20_bat_sr,t20_bat_avg,t20_bowl_econ,t20_bowl_sr
STATS_CSV = Path("data/t20_stats.csv")
OUT = Path("players_2027.parquet")

# Must match the category values the model was trained on.
ROLE_MAP = {
    "BATTER": "Batter",
    "ALL-ROUNDER": "All-Rounder",
    "WICKETKEEPER": "Wicketkeeper",
    "BOWLER": "Bowler",
}

# PLACEHOLDER T20 numbers by role (bat SR, bat avg, bowl econ, bowl SR).
# The official list has no T20 averages, so replace these with real stats
# by adding data/t20_stats.csv.
DEFAULTS = {
    "Batter": (135.0, 26.0, 9.5, 30.0),
    "Wicketkeeper": (135.0, 25.0, 9.5, 30.0),
    "All-Rounder": (135.0, 22.0, 8.8, 24.0),
    "Bowler": (100.0, 8.0, 8.3, 20.0),
}


def bowl_type(style: str) -> str:
  s = style.lower()
  if "spin" in s or "orthodox" in s:
    return "Spin"
  if "fast" in s or "medium" in s:
    return "Pace"
  return ""


def main() -> None:
  raw = pd.read_csv(LIST_CSV, keep_default_na=False)
  out = pd.DataFrame({
      "player_id": raw["list_no"].map(lambda n: f"P{n:03d}"),
      "player_name": raw["player_name"],
      "role": raw["specialism"].map(ROLE_MAP),
      "is_overseas": (raw["country"] != "India").astype(int),
      "is_capped": (raw["cua"] == "Capped").astype(int),
      "base_price_lakhs": raw["base_price_lakhs"].astype(int),
      "set_order": raw["set_no"].astype(int),
      "set_code": raw["set_code"],
      "country": raw["country"],
      "age": raw["age"].astype(int),
      "cua": raw["cua"],
      "prev_team": raw["prev_team"],
      "bowl_type": raw["bowl_style"].map(bowl_type),
  })
  # Experience columns used by engine.py (blank in the list means 0)
  for col in ["test_caps", "odi_caps", "t20_caps", "ipl_caps", "ipl_2026_matches"]:
    out[col] = pd.to_numeric(raw[col], errors="coerce").fillna(0).astype(int)
  assert out["role"].notna().all(), "Unknown specialism in list"

  for i, col in enumerate(
      ["t20_bat_sr", "t20_bat_avg", "t20_bowl_econ", "t20_bowl_sr"]
  ):
    out[col] = out["role"].map(lambda r: DEFAULTS[r][i])
  out["stats_are_placeholder"] = True

  if STATS_CSV.exists():
    stats = pd.read_csv(STATS_CSV).set_index("player_name")
    for col in stats.columns:
      real = out["player_name"].map(stats[col])
      out[col] = real.fillna(out[col])
    out["stats_are_placeholder"] = ~out["player_name"].isin(stats.index)

  out.to_parquet(OUT, index=False)
  print(f"Wrote {len(out)} players to {OUT}")
  print(out["role"].value_counts().to_string())
  print(f"Overseas: {out['is_overseas'].sum()}  Capped: {out['is_capped'].sum()}")


if __name__ == "__main__":
  main()