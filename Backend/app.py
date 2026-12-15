import json
import os
from pathlib import Path
from typing import Optional
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import lightgbm as lgb
import numpy as np
import pandas as pd
from pydantic import BaseModel
from engine import role_have_from_squads, run_auction_simulations
from train_ranker import CAT_COLS, FEATURE_COLS, build_candidate_grid, get_initial_teams_2027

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


# Optional protection for the endpoints that change the auction.
# Locally you can ignore this. Before putting the API online, start it with:
#   ADMIN_KEY=some-secret uvicorn app:app --port 8001
ADMIN_KEY = os.environ.get("ADMIN_KEY")


def require_admin(x_admin_key: Optional[str] = Header(default=None)) -> None:
  if ADMIN_KEY and x_admin_key != ADMIN_KEY:
    raise HTTPException(status_code=401, detail="Wrong or missing admin key")


class LotResult(BaseModel):
  player_id: str
  sold: bool
  winning_team: Optional[str] = None
  price_cr: float = 0.0


def add_to_squad(role_have: pd.DataFrame, team: str, role: str) -> pd.DataFrame:
  """Count a newly bought player in the team's role totals."""
  updated = role_have.copy()
  if team in updated.index and role in updated.columns:
    updated.loc[team, role] += 1
  return updated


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


def read_events() -> list[dict]:
  if not EVENTS_PATH.exists():
    return []
  with EVENTS_PATH.open("r", encoding="utf-8") as f:
    return [json.loads(line) for line in f if line.strip()]


def rebuild_state() -> None:
  """Start from the opening state and replay every recorded lot."""
  app.state.teams = get_initial_teams_2027()
  app.state.remaining_players = app.state.all_players.copy()
  app.state.role_have = role_have_from_squads()

  for ev in read_events():
    match = app.state.remaining_players[
        app.state.remaining_players["player_id"] == ev["player_id"]
    ]
    if match.empty:
      continue
    app.state.teams = apply_lot_result(
        app.state.teams,
        match.iloc[0],
        bool(ev["sold"]),
        ev.get("winning_team"),
        float(ev.get("price_cr", 0.0)),
    )
    if bool(ev["sold"]) and ev.get("winning_team"):
      app.state.role_have = add_to_squad(
          app.state.role_have, ev["winning_team"], match.iloc[0]["role"]
      )
    app.state.remaining_players = app.state.remaining_players[
        app.state.remaining_players["player_id"] != ev["player_id"]
    ]


@app.on_event("startup")
def startup() -> None:
  app.state.booster = lgb.Booster(model_file="ipl_ranker.txt")
  app.state.all_players = pd.read_parquet("players_2027.parquet")
  rebuild_state()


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
          "set_order",
          "set_code",
      ]].to_dict(orient="records"),
  }


@app.get("/results")
def get_results():
  names = app.state.all_players.set_index("player_id")["player_name"]
  return {
      "results": [
          {
              "player_id": ev["player_id"],
              "player_name": names.get(ev["player_id"], ev["player_id"]),
              "sold": bool(ev["sold"]),
              "winning_team": ev.get("winning_team"),
              "price_cr": float(ev.get("price_cr", 0.0)),
          }
          for ev in read_events()
      ]
  }


@app.post("/undo-last", dependencies=[Depends(require_admin)])
def undo_last():
  events = read_events()
  if not events:
    raise HTTPException(status_code=404, detail="Nothing to undo")
  last = events.pop()
  with EVENTS_PATH.open("w", encoding="utf-8") as f:
    for ev in events:
      f.write(json.dumps(ev) + "\n")
  rebuild_state()
  return {"undone": last, "players_left": len(app.state.remaining_players)}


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


@app.get("/markets")
def get_markets(n_simulations: int = 300):
  teams, remaining = app.state.teams, app.state.remaining_players
  if remaining.empty:
    return {"markets": []}

  # Re-run only when the auction state changes
  key = (
      len(remaining),
      n_simulations,
      int(pd.util.hash_pandas_object(teams, index=False).sum()),
      int(app.state.role_have.to_numpy().sum()),
      tuple(app.state.role_have.to_numpy().ravel().tolist()),
      # editing your override files re-runs the odds
      tuple(
          os.path.getmtime(f) if os.path.exists(f) else 0
          for f in ("data/value_overrides.csv", "data/team_interest.csv")
      ),
  )
  cache = getattr(app.state, "markets_cache", None)
  if cache and cache["key"] == key:
    return cache["data"]

  mc = run_auction_simulations(
      teams, remaining, app.state.role_have, n_simulations=n_simulations
  )
  meta = remaining.drop_duplicates("player_id").set_index("player_id")
  team_ids = teams["team_id"].tolist()

  markets = []
  for _, r in mc.iterrows():
    m = meta.loc[r["player_id"]]
    markets.append({
        "player_id": str(r["player_id"]),
        "player_name": r["player_name"],
        "role": str(m["role"]),
        "is_overseas": int(m["is_overseas"]),
        "base_price_lakhs": int(m["base_price_lakhs"]),
        "avg_price_cr": float(r["avg_price_cr"]),
        "value": float(r["value"]),
        "odds": {t: round(float(r[f"P({t})"]) * 100, 1) for t in team_ids},
        "unsold": round(float(r["P(UNSOLD)"]) * 100, 1),
    })
  # Biggest names first
  markets.sort(key=lambda x: x["value"], reverse=True)

  data = {"markets": markets}
  app.state.markets_cache = {"key": key, "data": data}
  return data


@app.post("/lot-result", dependencies=[Depends(require_admin)])
def post_lot_result(result: LotResult):
  if result.sold and (not result.winning_team or result.price_cr <= 0):
    raise HTTPException(
        status_code=400, detail="A sold lot needs a team and a price above 0"
    )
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
  if result.sold and result.winning_team:
    app.state.role_have = add_to_squad(
        app.state.role_have, result.winning_team, match.iloc[0]["role"]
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


@app.post("/reset", dependencies=[Depends(require_admin)])
def reset_state():
  if EVENTS_PATH.exists():
    EVENTS_PATH.unlink()
  app.state.teams = get_initial_teams_2027()
  app.state.remaining_players = app.state.all_players.copy()
  app.state.role_have = role_have_from_squads()
  return {"status": "reset", "teams": app.state.teams.to_dict(orient="records")}