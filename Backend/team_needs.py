"""Turns the retained squads into per-team role needs.

    python team_needs.py        # prints the needs table
Other modules: from team_needs import compute_team_needs
"""
import pandas as pd

SQUADS_CSV = "data/retained_squads_2027.csv"

# Ideal 25-man squad shape. A heuristic, tune it as you like.
TARGET = {"Wicketkeeper": 3, "Batter": 7, "All-Rounder": 6, "Bowler": 9}


def compute_team_needs(squads_csv: str = SQUADS_CSV) -> pd.DataFrame:
  sq = pd.read_csv(squads_csv)
  have = sq.pivot_table(
      index="team_id", columns="role", values="player_name",
      aggfunc="count", fill_value=0,
  ).reindex(columns=list(TARGET), fill_value=0)
  need = (pd.Series(TARGET) - have).clip(lower=0)
  need.columns = [f"need_{c.lower().replace('-', '_')}" for c in need.columns]
  out = have.join(need)
  out["retained"] = have.sum(axis=1)
  out["stars_10cr_plus"] = sq[sq["price_cr"] >= 10].groupby("team_id").size()
  out["stars_10cr_plus"] = out["stars_10cr_plus"].fillna(0).astype(int)
  return out.reset_index()


if __name__ == "__main__":
  print(compute_team_needs().to_string(index=False))