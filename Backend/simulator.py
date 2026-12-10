from collections import defaultdict
import lightgbm as lgb
import numpy as np
import pandas as pd
from train_ranker import CAT_COLS, FEATURE_COLS, build_candidate_grid


def run_monte_carlo_rollouts(
    booster: lgb.Booster,
    teams_init_df: pd.DataFrame,
    players_df: pd.DataFrame,
    n_simulations: int = 200,
    temperature: float = 0.15,
    seed: int = 42,
) -> pd.DataFrame:
  rng = np.random.default_rng(seed)
  teams_order = teams_init_df["team_id"].tolist()
  win_counts = defaultdict(lambda: defaultdict(int))
  prices = defaultdict(list)

  for sim in range(n_simulations):
    shuffled_players = players_df.sample(
        frac=1.0, random_state=seed + sim
    ).reset_index(drop=True)
    state_df = teams_init_df.copy().reset_index(drop=True)

    for _, player in shuffled_players.iterrows():
      single_player_df = pd.DataFrame([player])
      lot_df = build_candidate_grid(state_df, single_player_df)
      base_cr = float(player["base_price_lakhs"]) / 100.0

      raw_scores = booster.predict(lot_df[FEATURE_COLS + CAT_COLS])
      gumbel_noise = rng.gumbel(0.0, temperature, size=len(raw_scores))
      lot_df["live_score"] = np.where(
          lot_df["can_bid_overseas"] == 1, raw_scores + gumbel_noise, -999.0
      )

      eligible = lot_df[lot_df["can_bid_overseas"] == 1]
      if eligible.empty:
        win_counts[player["player_name"]]["UNSOLD"] += 1
        continue

      winner_row = lot_df.loc[eligible["live_score"].idxmax()]
      winner_team = winner_row["team_id"]
      comp_mult = rng.uniform(1.0, 1.4)
      purse_mult = 1.0 + max(0.0, float(winner_row["purse_ratio_to_pool_avg"]) - 0.8)
      est_price = round(base_cr * comp_mult * purse_mult, 2)

      if int(player["is_overseas"]) == 1:
        est_price = min(est_price, 18.0)

      max_affordable = max(
          base_cr,
          float(winner_row["purse_remaining_cr"])
          - 0.30 * max(int(winner_row["open_slots"]) - 1, 0),
      )
      est_price = round(min(est_price, max_affordable), 2)

      win_counts[player["player_name"]][winner_team] += 1
      prices[player["player_name"]].append(est_price)

      mask = state_df["team_id"] == winner_team
      state_df.loc[mask, "purse_remaining_cr"] = round(
          max(
              0.0, float(state_df.loc[mask, "purse_remaining_cr"].iloc[0]) - est_price
          ),
          2,
      )
      state_df.loc[mask, "open_slots"] = max(
          0, int(state_df.loc[mask, "open_slots"].iloc[0]) - 1
      )
      if int(player["is_overseas"]) == 1:
        state_df.loc[mask, "overseas_slots_left"] = max(
            0, int(state_df.loc[mask, "overseas_slots_left"].iloc[0]) - 1
        )

  rows = []
  for player_name, counts in win_counts.items():
    item = {"player_name": player_name}
    for team_id in teams_order + ["UNSOLD"]:
      item[f"P({team_id})"] = round(counts[team_id] / n_simulations, 3)
    item["avg_price_cr"] = (
        round(float(np.mean(prices[player_name])), 2)
        if prices[player_name]
        else 0.0
    )
    rows.append(item)
  return pd.DataFrame(rows)