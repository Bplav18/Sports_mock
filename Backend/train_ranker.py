from pathlib import Path
import lightgbm as lgb
import numpy as np
import pandas as pd

FEATURE_COLS = [
    "base_price_lakhs",
    "is_overseas",
    "is_capped",
    "set_order",
    "t20_bat_sr",
    "t20_bat_avg",
    "t20_bowl_econ",
    "t20_bowl_sr",
    "purse_remaining_cr",
    "purse_share_remaining",
    "open_slots",
    "overseas_slots_left",
    "avg_purse_per_open_slot",
    "can_bid_overseas",
    "base_to_avg_slot_budget",
    "purse_ratio_to_pool_avg",
]
CAT_COLS = ["team_id", "role"]


def get_initial_teams_2027() -> pd.DataFrame:
  return pd.DataFrame([
      {
          "team_id": "LSG",
          "purse_remaining_cr": 47.45,
          "open_slots": 7,
          "overseas_slots_left": 3,
      },
      {
          "team_id": "KKR",
          "purse_remaining_cr": 41.65,
          "open_slots": 8,
          "overseas_slots_left": 3,
      },
      {
          "team_id": "SRH",
          "purse_remaining_cr": 40.15,
          "open_slots": 7,
          "overseas_slots_left": 3,
      },
      {
          "team_id": "DC",
          "purse_remaining_cr": 39.50,
          "open_slots": 9,
          "overseas_slots_left": 4,
      },
      {
          "team_id": "MI",
          "purse_remaining_cr": 32.60,
          "open_slots": 9,
          "overseas_slots_left": 2,
      },
      {
          "team_id": "CSK",
          "purse_remaining_cr": 28.05,
          "open_slots": 6,
          "overseas_slots_left": 2,
      },
      {
          "team_id": "RR",
          "purse_remaining_cr": 27.05,
          "open_slots": 6,
          "overseas_slots_left": 3,
      },
      {
          "team_id": "PBKS",
          "purse_remaining_cr": 18.60,
          "open_slots": 6,
          "overseas_slots_left": 2,
      },
      {
          "team_id": "RCB",
          "purse_remaining_cr": 14.15,
          "open_slots": 5,
          "overseas_slots_left": 1,
      },
      {
          "team_id": "GT",
          "purse_remaining_cr": 8.75,
          "open_slots": 3,
          "overseas_slots_left": 2,
      },
  ])


def get_sample_players_2027() -> pd.DataFrame:
  # Replace or expand this DataFrame with the full 282-player IPL 2027 pool
  return pd.DataFrame([
      {
          "player_id": "P001",
          "player_name": "Ben Stokes",
          "role": "All-Rounder",
          "is_overseas": 1,
          "is_capped": 1,
          "base_price_lakhs": 200,
          "set_order": 2,
          "t20_bat_sr": 141.5,
          "t20_bat_avg": 31.2,
          "t20_bowl_econ": 8.35,
          "t20_bowl_sr": 19.4,
      },
      {
          "player_id": "P002",
          "player_name": "Jake Fraser-McGurk",
          "role": "Batter",
          "is_overseas": 1,
          "is_capped": 1,
          "base_price_lakhs": 200,
          "set_order": 1,
          "t20_bat_sr": 182.4,
          "t20_bat_avg": 28.5,
          "t20_bowl_econ": 10.50,
          "t20_bowl_sr": 36.0,
      },
      {
          "player_id": "P003",
          "player_name": "Trent Boult",
          "role": "Bowler",
          "is_overseas": 1,
          "is_capped": 1,
          "base_price_lakhs": 200,
          "set_order": 4,
          "t20_bat_sr": 105.0,
          "t20_bat_avg": 8.2,
          "t20_bowl_econ": 8.05,
          "t20_bowl_sr": 18.2,
      },
      {
          "player_id": "P004",
          "player_name": "Matheesha Pathirana",
          "role": "Bowler",
          "is_overseas": 1,
          "is_capped": 1,
          "base_price_lakhs": 200,
          "set_order": 4,
          "t20_bat_sr": 85.0,
          "t20_bat_avg": 4.1,
          "t20_bowl_econ": 7.80,
          "t20_bowl_sr": 14.8,
      },
      {
          "player_id": "P005",
          "player_name": "Avesh Khan",
          "role": "Bowler",
          "is_overseas": 0,
          "is_capped": 1,
          "base_price_lakhs": 200,
          "set_order": 4,
          "t20_bat_sr": 95.0,
          "t20_bat_avg": 7.0,
          "t20_bowl_econ": 8.65,
          "t20_bowl_sr": 19.1,
      },
      {
          "player_id": "P006",
          "player_name": "Mahipal Lomror",
          "role": "Batter",
          "is_overseas": 0,
          "is_capped": 0,
          "base_price_lakhs": 40,
          "set_order": 6,
          "t20_bat_sr": 145.6,
          "t20_bat_avg": 26.4,
          "t20_bowl_econ": 8.60,
          "t20_bowl_sr": 22.0,
      },
  ])


def build_candidate_grid(
    teams_df: pd.DataFrame, players_df: pd.DataFrame, total_cap_cr: float = 157.0
) -> pd.DataFrame:
  grid = (
      teams_df.assign(_k=1)
      .merge(players_df.assign(_k=1), on="_k")
      .drop("_k", axis=1)
  )
  mean_purse = max(float(teams_df["purse_remaining_cr"].mean()), 0.1)

  grid["base_price_cr"] = grid["base_price_lakhs"] / 100.0
  grid["purse_share_remaining"] = grid["purse_remaining_cr"] / total_cap_cr
  grid["avg_purse_per_open_slot"] = np.where(
      grid["open_slots"] > 0,
      grid["purse_remaining_cr"] / np.maximum(grid["open_slots"], 1),
      0.0,
  )
  grid["can_bid_overseas"] = np.where(
      (grid["open_slots"] > 0)
      & (grid["purse_remaining_cr"] >= grid["base_price_cr"])
      & ((grid["is_overseas"] == 0) | (grid["overseas_slots_left"] > 0)),
      1,
      0,
  )
  grid["base_to_avg_slot_budget"] = grid["base_price_cr"] / np.maximum(
      grid["avg_purse_per_open_slot"], 0.2
  )
  grid["purse_ratio_to_pool_avg"] = grid["purse_remaining_cr"] / mean_purse

  for col in CAT_COLS:
    grid[col] = grid[col].astype("category")
  return grid


def train_baseline_ranker(
    output_model_path: str = "ipl_ranker.txt",
    output_players_path: str = "players_2027.parquet",
) -> lgb.Booster:
  rng = np.random.default_rng(42)
  n_rows = 4000
  teams_list = [
      "LSG",
      "KKR",
      "SRH",
      "DC",
      "MI",
      "CSK",
      "RR",
      "PBKS",
      "RCB",
      "GT",
  ]
  roles_list = ["Batter", "All-Rounder", "Wicketkeeper", "Bowler"]

  # Replace synthetic training data below with real historical IPL auction records
  hist = pd.DataFrame({
      "auction_year": rng.choice(
          [2023, 2024, 2025, 2026], p=[0.2, 0.25, 0.3, 0.25], size=n_rows
      ),
      "team_id": rng.choice(teams_list, size=n_rows),
      "role": rng.choice(roles_list, size=n_rows),
      "base_price_lakhs": rng.choice(
          [30, 40, 50, 75, 100, 150, 200], size=n_rows
      ),
      "is_overseas": rng.choice([0, 1], p=[0.65, 0.35], size=n_rows),
      "is_capped": rng.choice([0, 1], p=[0.4, 0.6], size=n_rows),
      "set_order": rng.integers(1, 15, size=n_rows),
      "t20_bat_sr": rng.uniform(110.0, 190.0, size=n_rows),
      "t20_bat_avg": rng.uniform(12.0, 48.0, size=n_rows),
      "t20_bowl_econ": rng.uniform(6.5, 10.5, size=n_rows),
      "t20_bowl_sr": rng.uniform(14.0, 30.0, size=n_rows),
      "purse_remaining_cr": rng.uniform(5.0, 50.0, size=n_rows),
      "purse_share_remaining": rng.uniform(0.05, 0.40, size=n_rows),
      "open_slots": rng.integers(2, 12, size=n_rows),
      "overseas_slots_left": rng.integers(0, 5, size=n_rows),
      "avg_purse_per_open_slot": rng.uniform(1.0, 8.0, size=n_rows),
      "can_bid_overseas": rng.choice([0, 1], p=[0.1, 0.9], size=n_rows),
      "base_to_avg_slot_budget": rng.uniform(0.1, 2.5, size=n_rows),
      "purse_ratio_to_pool_avg": rng.uniform(0.4, 1.8, size=n_rows),
  })

  suitability = (
      hist["t20_bat_sr"] * 0.02
      + (10.5 - hist["t20_bowl_econ"]) * 0.5
      + hist["purse_remaining_cr"] * 0.08
      - hist["base_to_avg_slot_budget"] * 1.2
  )
  hist["target"] = np.where(
      (suitability > np.median(suitability)) & (hist["can_bid_overseas"] == 1),
      1,
      0,
  )
  hist["group_id"] = (
      hist["auction_year"].astype(str) + "_" + hist["team_id"].astype(str)
  )
  hist = hist.sort_values("group_id")

  for col in CAT_COLS:
    hist[col] = hist[col].astype("category")

  train_df = hist[hist["auction_year"] < 2026].sort_values("group_id")
  val_df = hist[hist["auction_year"] == 2026].sort_values("group_id")
  train_groups = train_df.groupby("group_id", sort=False).size().to_numpy()
  val_groups = val_df.groupby("group_id", sort=False).size().to_numpy()

  ranker = lgb.LGBMRanker(
      objective="lambdarank",
      n_estimators=150,
      learning_rate=0.04,
      num_leaves=25,
      random_state=42,
  )
  ranker.fit(
      train_df[FEATURE_COLS + CAT_COLS],
      train_df["target"],
      group=train_groups,
      eval_set=[(val_df[FEATURE_COLS + CAT_COLS], val_df["target"])],
      eval_group=[val_groups],
      eval_at=[3, 5],
      callbacks=[lgb.early_stopping(20, verbose=False)],
  )

  Path(output_model_path).write_text("", encoding="utf-8")
  ranker.booster_.save_model(output_model_path)
  get_sample_players_2027().to_parquet(output_players_path, index=False)
  return ranker.booster_


if __name__ == "__main__":
  booster = train_baseline_ranker()
  grid_2027 = build_candidate_grid(
      get_initial_teams_2027(), get_sample_players_2027()
  )
  grid_2027["fit_score"] = np.where(
      grid_2027["can_bid_overseas"] == 1,
      booster.predict(grid_2027[FEATURE_COLS + CAT_COLS]),
      -999.0,
  )
  top_3 = (
      grid_2027.sort_values(["team_id", "fit_score"], ascending=[True, False])
      .groupby("team_id", observed=False)
      .head(3)
  )
  print(
      top_3[["team_id", "player_name", "role", "base_price_lakhs", "fit_score"]]
  )