import json
import math
import os
from pathlib import Path
from typing import Literal, Optional
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import numpy as np
import pandas as pd
from pydantic import BaseModel
import accounts
from engine import role_have_from_squads
from final_auction_engine import prepare_intelligence, simulate
from engine import player_value
from performance_scoring import score_players
from team_intelligence import load_evidence
from threading import RLock
from functools import wraps

AUCTION_LOCK = RLock()

def synchronized(fn):
  @wraps(fn)
  def wrapped(*args, **kwargs):
    with AUCTION_LOCK:
      return fn(*args, **kwargs)
  return wrapped
from train_ranker import get_initial_teams_2027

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
    booster,
    state_df: pd.DataFrame,
    rem_players_df: pd.DataFrame,
    top_k: int = 5,
) -> list[dict]:
  if rem_players_df.empty:
    return []
  markets = get_markets()["markets"]
  rows = []
  for team in state_df.team_id:
    ranked = sorted(markets, key=lambda m: m["odds"][team], reverse=True)
    for m in [m for m in ranked if m["odds"][team] > 0][:top_k]:
      rows.append({k: m[k] for k in ("player_id", "player_name", "role", "is_overseas", "base_price_lakhs")} | {"team_id": team, "live_fit_score": m["odds"][team] / 100})
  return rows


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
  app.state.booster = None  # Legacy argument retained; final engine supplies rankings.
  app.state.performance = pd.read_csv(DATA_DIR / "features/multileague_performance.csv")
  app.state.tactical = pd.read_csv(DATA_DIR / "features/tactical_profiles.csv")
  app.state.roster = pd.read_csv(DATA_DIR / "features/retained_tactical_profiles.csv")
  for frame in (app.state.performance, app.state.tactical, app.state.roster):
    if set(frame.cutoff.astype(str)) != {"2026-12-16"}:
      raise ValueError("Feature cutoff mismatch")
  app.state.evidence = [e for e in load_evidence(DATA_DIR / "team_evidence_researched.json") if e["published_at"][:10] < "2026-12-16"]
  app.state.all_players = pd.read_parquet("players_2027.parquet")
  rebuild_state()
  accounts.init_db()


@app.get("/state")
@synchronized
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
@synchronized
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


class Credentials(BaseModel):
  username: str
  password: str
  remember: bool = False


class Trade(BaseModel):
  player_name: str
  team: str
  side: Literal["Yes", "No"]
  amount: float


def bearer(authorization: Optional[str]) -> str:
  return (authorization or "").removeprefix("Bearer ").strip()


def current_user_id(authorization: Optional[str] = Header(default=None)) -> int:
  uid = accounts.user_id_from_token(bearer(authorization))
  if uid is None:
    raise HTTPException(status_code=401, detail="Please log in")
  return uid


def session_reply(user_id: int, remember: bool) -> dict:
  token, expires = accounts.new_session(user_id, remember)
  return {"token": token, "expires": expires, **accounts.account(user_id)}


@app.post("/signup")
def signup(c: Credentials):
  try:
    uid = accounts.create_user(c.username, c.password)
  except ValueError as e:
    raise HTTPException(status_code=400, detail=str(e))
  return session_reply(uid, c.remember)


@app.post("/login")
def login(c: Credentials):
  key = c.username.strip().lower()
  try:
    accounts.check_rate_limit(key)
  except ValueError as e:
    raise HTTPException(status_code=429, detail=str(e))
  uid = accounts.verify(c.username, c.password)
  if uid is None:
    accounts.record_fail(key)
    raise HTTPException(status_code=401, detail="Wrong username or password.")
  accounts.clear_fails(key)
  return session_reply(uid, c.remember)


@app.post("/logout")
def logout(authorization: Optional[str] = Header(default=None)):
  accounts.delete_session(bearer(authorization))
  return {"status": "logged out"}


@app.get("/me")
@synchronized
def me(user_id: int = Depends(current_user_id)):
  settled = accounts.settle(user_id, get_results()["results"])
  return {**accounts.account(user_id), "settled_now": settled}


@app.post("/trade")
@synchronized
def trade(t: Trade, user_id: int = Depends(current_user_id)):
  if not math.isfinite(t.amount) or t.amount <= 0:
    raise HTTPException(status_code=400, detail="Amount must be finite and positive")
  markets = get_markets()["markets"]
  m = next((x for x in markets if x["player_name"] == t.player_name), None)
  if m is None:
    raise HTTPException(status_code=404, detail="That market is closed.")
  odds = {**m["odds"], "Unsold": m["unsold"]}
  if t.team not in odds:
    raise HTTPException(status_code=400, detail="Unknown option for that player.")
  cents = min(99, max(1, math.floor(odds[t.team] + 0.5)))
  try:
    accounts.buy(user_id, t.player_name, t.team, t.side, cents, t.amount)
  except ValueError as e:
    raise HTTPException(status_code=400, detail=str(e))
  paid = cents if t.side == "Yes" else 100 - cents
  return {**accounts.account(user_id), "price_cents": paid}


@app.post("/undo-last", dependencies=[Depends(require_admin)])
@synchronized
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
@synchronized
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
@synchronized
def get_markets(n_simulations: int = 300):
  teams, remaining = app.state.teams, app.state.remaining_players
  if remaining.empty:
    return {"markets": []}

  if not 1 <= n_simulations <= 500:
    raise HTTPException(status_code=400, detail="Simulations must be between 1 and 500")
  events = read_events()
  key = (json.dumps(events, sort_keys=True), n_simulations)
  cache = getattr(app.state, "markets_cache", None)
  if cache and cache["key"] == key:
    return cache["data"]
  remaining = remaining.reset_index(drop=True)
  purchases = pd.DataFrame([
      {"player_id": e["player_id"], "team_id": e["winning_team"]}
      for e in events if e["sold"]
  ], columns=["player_id", "team_id"])
  added = purchases.merge(app.state.all_players[["player_id", "player_name", "role"]], on="player_id").merge(app.state.tactical, on="player_name", how="left")
  roster = pd.concat([app.state.roster, added], ignore_index=True)
  intelligence = prepare_intelligence(remaining, teams, app.state.tactical, roster, app.state.evidence)
  scores = score_players(remaining, app.state.performance)
  values = np.clip(player_value(remaining) + scores.performance_adjustment.to_numpy(), 0, 1)
  mc, _ = simulate(teams, remaining, app.state.role_have, values,
                   simulations=n_simulations, seed=42, intelligence=intelligence)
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
        "avg_price_cr": float(r["avg_price_cr"]) if pd.notna(r["avg_price_cr"]) else 0.0,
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
@synchronized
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

  if not math.isfinite(result.price_cr):
    raise HTTPException(status_code=400, detail="Price must be finite")
  if result.sold:
    team = app.state.teams[app.state.teams.team_id == result.winning_team]
    if team.empty:
      raise HTTPException(status_code=400, detail="Unknown team")
    t = team.iloc[0]
    if (t.open_slots <= 0 or result.price_cr > t.purse_remaining_cr + 1e-9
        or result.price_cr < float(match.iloc[0].base_price_lakhs) / 100 - 1e-9
        or (int(match.iloc[0].is_overseas) and t.overseas_slots_left <= 0)):
      raise HTTPException(status_code=400, detail="Sale violates purse, base price or squad limits")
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
@synchronized
def reset_state():
  if EVENTS_PATH.exists():
    EVENTS_PATH.unlink()
  app.state.teams = get_initial_teams_2027()
  app.state.remaining_players = app.state.all_players.copy()
  app.state.role_have = role_have_from_squads()
  return {"status": "reset", "teams": app.state.teams.to_dict(orient="records")}