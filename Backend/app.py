import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import lightgbm as lgb
import numpy as np
import pandas as pd
from pydantic import BaseModel
from simulator import run_monte_carlo_rollouts
from train_ranker import CAT_COLS, FEATURE_COLS, build_candidate_grid, get_initial_teams_2027
from team_intelligence import aggregate_team_needs, load_evidence, rank_players_for_teams

app = FastAPI(title="IPL 2027 Live Auction Predictor API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
EVENTS_PATH = DATA_DIR / "auction_events.jsonl"


class LotResult(BaseModel):
  player_id: str
  sold: bool
  winning_team: Optional[str] = None
  price_cr: float = 0.0


def apply_lot_result(
    state_df: pd.DataFrame,
    player_row: pd.Series,
    sold: bool,
    winning_team: Optional[str],
    price_cr: float,
) -> pd.DataFrame:
  updated = state_df.copy()
  if not sold or not winning_team:
    return updated

  mask = updated["team_id"] == winning_team
  if not mask.any():
    raise HTTPException(status_code=400, detail=f"Unknown team: {winning_team}")

  updated.loc[mask, "purse_remaining_cr"] = round(
      max(0.0, float(updated.loc[mask, "purse_remaining_cr"].iloc[0]) - price_cr),
      2,
  )
  updated.loc[mask, "open_slots"] = max(
      0, int(updated.loc[mask, "open_slots"].iloc[0]) - 1
  )
  if int(player_row["is_overseas"]) == 1:
    updated.loc[mask, "overseas_slots_left"] = max(
        0, int(updated.loc[mask, "overseas_slots_left"].iloc[0]) - 1
    )
  return updated


def compute_predictions(
    booster: lgb.Booster,
    state_df: pd.DataFrame,
    rem_players_df: pd.DataFrame,
    top_k: int = 5,
) -> list[dict]:
  if rem_players_df.empty:
    return []
  grid = build_candidate_grid(state_df, rem_players_df)
  raw_scores = booster.predict(grid[FEATURE_COLS + CAT_COLS])
  grid["live_fit_score"] = np.where(
      grid["can_bid_overseas"] == 1, raw_scores, -999.0
  )
  ranked = (
      grid.sort_values(["team_id", "live_fit_score"], ascending=[True, False])
      .groupby("team_id", observed=False)
      .head(top_k)
  )
  return ranked[[
      "team_id",
      "player_id",
      "player_name",
      "role",
      "is_overseas",
      "base_price_lakhs",
      "live_fit_score",
  ]].to_dict(orient="records")


@app.on_event("startup")
def startup() -> None:
  app.state.booster = lgb.Booster(model_file="ipl_ranker.txt")
  app.state.all_players = pd.read_parquet("players_2027.parquet")
  app.state.teams = get_initial_teams_2027()
  app.state.remaining_players = app.state.all_players.copy()

  if EVENTS_PATH.exists():
    with EVENTS_PATH.open("r", encoding="utf-8") as f:
      for line in f:
        if not line.strip():
          continue
        ev = json.loads(line)
        match = app.state.remaining_players[
            app.state.remaining_players["player_id"] == ev["player_id"]
        ]
        if not match.empty:
          app.state.teams = apply_lot_result(
              app.state.teams,
              match.iloc[0],
              bool(ev["sold"]),
              ev.get("winning_team"),
              float(ev.get("price_cr", 0.0)),
          )
          app.state.remaining_players = app.state.remaining_players[
              app.state.remaining_players["player_id"] != ev["player_id"]
          ]


@app.get("/state")
def get_state():
  return {
      "teams": app.state.teams.to_dict(orient="records"),
      "remaining_players": app.state.remaining_players[[
          "player_id",
          "player_name",
          "role",
          "is_overseas",
          "base_price_lakhs",
      ]].to_dict(orient="records"),
  }


@app.get("/predictions")
def get_predictions(top_k: int = 5):
  return {
      "teams": app.state.teams.to_dict(orient="records"),
      "predictions": compute_predictions(
          app.state.booster,
          app.state.teams,
          app.state.remaining_players,
          top_k=top_k,
      ),
  }


@app.get("/intelligence/teams")
def get_team_intelligence():
  """Show evidence-backed role needs for all franchises."""
  evidence = load_evidence(DATA_DIR / "team_evidence.json")
  team_ids = app.state.teams["team_id"].tolist()
  needs = aggregate_team_needs(evidence, team_ids)
  return {
      "method": "source-weighted evidence aggregation; not a probability model",
      "evidence_records": len(evidence),
      "team_needs": needs,
  }


@app.get("/intelligence/predictions")
def get_intelligence_predictions(top_k: int = 5):
  """Rank eligible players only where evidence of a team need exists."""
  evidence = load_evidence(DATA_DIR / "team_evidence.json")
  needs = aggregate_team_needs(evidence, app.state.teams["team_id"].tolist())
  predictions = rank_players_for_teams(
      app.state.teams, app.state.remaining_players, needs, top_k=top_k
  )
  return {
      "method": "evidence-backed role fit; not calibrated acquisition odds",
      "predictions": predictions,
      "note": "No predictions are returned for roles without evidence records.",
  }


@app.get("/markets")
def get_markets(n_simulations: int = 100):
  teams, remaining = app.state.teams, app.state.remaining_players
  if remaining.empty:
    return {"markets": []}

  # Re-run only when the auction state changes
  key = (
      len(remaining),
      n_simulations,
      int(pd.util.hash_pandas_object(teams, index=False).sum()),
  )
  cache = getattr(app.state, "markets_cache", None)
  if cache and cache["key"] == key:
    return cache["data"]

  mc = run_monte_carlo_rollouts(
      app.state.booster, teams, remaining, n_simulations=n_simulations
  )
  meta = remaining.drop_duplicates("player_name").set_index("player_name")
  team_ids = teams["team_id"].tolist()

  markets = []
  for _, r in mc.iterrows():
    m = meta.loc[r["player_name"]]
    markets.append({
        "player_id": str(m["player_id"]),
        "player_name": r["player_name"],
        "role": str(m["role"]),
        "is_overseas": int(m["is_overseas"]),
        "base_price_lakhs": int(m["base_price_lakhs"]),
        "avg_price_cr": float(r["avg_price_cr"]),
        "odds": {t: round(float(r[f"P({t})"]) * 100, 1) for t in team_ids},
        "unsold": round(float(r["P(UNSOLD)"]) * 100, 1),
    })
  markets.sort(key=lambda x: max(x["odds"].values()), reverse=True)

  data = {"markets": markets}
  app.state.markets_cache = {"key": key, "data": data}
  return data


@app.post("/lot-result")
def post_lot_result(result: LotResult):
  match = app.state.remaining_players[
      app.state.remaining_players["player_id"] == result.player_id
  ]
  if match.empty:
    raise HTTPException(
        status_code=404,
        detail=f"Player {result.player_id} not found or already processed",
    )

  app.state.teams = apply_lot_result(
      app.state.teams,
      match.iloc[0],
      result.sold,
      result.winning_team,
      result.price_cr,
  )
  app.state.remaining_players = app.state.remaining_players[
      app.state.remaining_players["player_id"] != result.player_id
  ]

  with EVENTS_PATH.open("a", encoding="utf-8") as f:
    f.write(json.dumps(result.model_dump()) + "\n")

  return {
      "teams": app.state.teams.to_dict(orient="records"),
      "predictions": compute_predictions(
          app.state.booster, app.state.teams, app.state.remaining_players
      ),
  }


@app.post("/reset")
def reset_state():
  if EVENTS_PATH.exists():
    EVENTS_PATH.unlink()
  app.state.teams = get_initial_teams_2027()
  app.state.remaining_players = app.state.all_players.copy()
  return {"status": "reset", "teams": app.state.teams.to_dict(orient="records")}