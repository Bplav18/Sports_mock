"""AuctionIQ decision engine.

Replaces the random-data LightGBM ranker with a transparent model:

  1. Player value   - how much the market will want a player (0 to 1).
  2. Team need      - what each squad is short of, updated after every sale.
  3. Budget room    - can the team afford it and still fill its other slots.

Each simulated auction walks the real set order. For every lot, each team
decides whether to bid, the highest valuation wins, and the price is just
above the second-highest valuation. Repeat N times to get probabilities.

All the knobs are in PARAMS below.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from team_needs import SQUADS_CSV, TARGET

ROLES = ["Wicketkeeper", "Batter", "All-Rounder", "Bowler"]
ROLE_IDX = {r: i for i, r in enumerate(ROLES)}

PARAMS = {
    # Chance a team bids: logistic(b0 + b_need*need + b_val*value + ...)
    "b0": -5.0,
    "b_need": 4.5,
    "b_val": 2.0,
    "b_prev": 0.9,       # bonus for buying back a player it released
    "b_slots": 1.0,      # teams with many open slots are keener
    "idio": 1.5,         # each team has its own taste: random per lot, per team
    # Price model
    "max_price_cr": 14.0,   # price of a player with value 1.0
    "price_curve": 3.2,
    "sigma": 0.28,          # how much teams disagree on a player's worth
    "common_sigma": 0.35,   # hype: a shock all teams feel for a player
    # "Breakout" bidding wars for uncapped Indians (Veer / Kartik Sharma / Auqib Dar
    # in 2025 went for 28x to 47x their base price)
    "p_breakout_young": 0.16,   # chance per lot, uncapped Indian aged 25 or under
    "p_breakout_other": 0.05,  # same, older uncapped Indians
    "breakout_mult_median": 9.0,
    "breakout_sigma": 0.6,
    "breakout_z": 4.0,          # extra interest from teams when it happens
    # Teams with lots of money per open slot bid harder (KKR 64 Cr in 2025)
    "rich_k": 0.30,
    "rich_per_slot_cr": 3.0,
    "rich_interest": 0.5,
    "reserve_per_slot_cr": 0.30,
}


def role_have_from_squads(squads_csv: str = SQUADS_CSV) -> pd.DataFrame:
  """Retained players per team and role (team x ROLES)."""
  sq = pd.read_csv(squads_csv)
  have = sq.pivot_table(
      index="team_id", columns="role", values="player_name",
      aggfunc="count", fill_value=0,
  )
  return have.reindex(columns=ROLES, fill_value=0)


def player_value(p: pd.DataFrame) -> np.ndarray:
  """0 to 1 score of market demand, from the official auction list fields."""
  price_tier = np.clip(p["base_price_lakhs"] / 200.0, 0, 1)
  intl = p["test_caps"] + p["odi_caps"] + p["t20_caps"]
  exp = (
      0.35 * np.log1p(p["t20_caps"]) / np.log1p(150)
      + 0.35 * np.log1p(p["ipl_caps"]) / np.log1p(150)
      + 0.30 * np.log1p(intl) / np.log1p(300)
  )
  exp = np.clip(exp, 0, 1)
  recent = np.clip(p["ipl_2026_matches"] / 14.0, 0, 1)
  capped = (p["cua"] == "Capped").astype(float)
  young = ((p["age"] <= 23) & (p["cua"] != "Capped")).astype(float)
  age_pen = np.clip((p["age"] - 30) * 0.03, 0, 0.25)
  v = (
      0.50 * price_tier + 0.22 * exp + 0.10 * recent + 0.10 * capped
      + 0.08 * young - age_pen
  )
  return np.clip(v.to_numpy(dtype=float), 0.0, 1.0)


def estimate_price(p: pd.DataFrame, v: np.ndarray) -> np.ndarray:
  """Typical sale price in crore."""
  base = p["base_price_lakhs"].to_numpy(dtype=float) / 100.0
  top = PARAMS["max_price_cr"]
  return base + (top - base) * np.power(v, PARAMS["price_curve"])


VALUE_OVERRIDES = Path("data/value_overrides.csv")
TEAM_INTEREST = Path("data/team_interest.csv")


def load_overrides(pl: pd.DataFrame, teams: list) -> tuple:
  """Your own cricket knowledge, applied on top of the model.

  data/value_overrides.csv   player_name,value_delta
      value_delta is added to the 0-1 value score, e.g. -0.15 = overrated,
      +0.2 = will be a hot ticket.
  data/team_interest.csv     team_id,player_name,boost
      boost is added to that team's bidding odds. +1.5 = keen,
      +3 = this is their man, -5 = not interested.
  """
  delta = np.zeros(len(pl))
  boost = np.zeros((len(pl), len(teams)))
  idx = {n: i for i, n in enumerate(pl["player_name"])}
  tix = {t: i for i, t in enumerate(teams)}
  if VALUE_OVERRIDES.exists():
    for _, r in pd.read_csv(VALUE_OVERRIDES).iterrows():
      if r["player_name"] in idx:
        delta[idx[r["player_name"]]] = float(r["value_delta"])
  if TEAM_INTEREST.exists():
    for _, r in pd.read_csv(TEAM_INTEREST).iterrows():
      if r["player_name"] in idx and r["team_id"] in tix:
        boost[idx[r["player_name"]], tix[r["team_id"]]] = float(r["boost"])
  return delta, boost


def run_auction_simulations(
    teams_df: pd.DataFrame,
    players_df: pd.DataFrame,
    role_have: pd.DataFrame,
    n_simulations: int = 200,
    seed: int = 42,
) -> pd.DataFrame:
  """Monte Carlo over the whole remaining auction.

  teams_df needs: team_id, purse_remaining_cr, open_slots, overseas_slots_left.
  Returns one row per player with P(team), P(UNSOLD), avg_price_cr, value.
  """
  rng = np.random.default_rng(seed)
  P = PARAMS
  teams = teams_df["team_id"].tolist()
  T = len(teams)
  team_idx = {t: i for i, t in enumerate(teams)}

  pl = players_df.reset_index(drop=True)
  n = len(pl)
  delta, boost = load_overrides(pl, teams)
  v = np.clip(player_value(pl) + delta, 0.0, 1.0)
  est = estimate_price(pl, v)
  base = pl["base_price_lakhs"].to_numpy(dtype=float) / 100.0
  is_os = pl["is_overseas"].to_numpy(dtype=int) == 1
  role = pl["role"].map(ROLE_IDX).to_numpy(dtype=int)
  prev = pl["prev_team"].map(team_idx).fillna(-1).to_numpy(dtype=int)
  sets = pl["set_order"].to_numpy(dtype=int)
  unc_in = ((pl["is_overseas"] == 0) & (pl["cua"] != "Capped")).to_numpy()
  young = (pl["age"] <= 25).to_numpy()
  pb = np.where(
      unc_in, np.where(young, P["p_breakout_young"], P["p_breakout_other"]), 0.0
  )
  groups = [np.where(sets == s)[0] for s in sorted(set(sets))]

  purse0 = teams_df["purse_remaining_cr"].to_numpy(dtype=float)
  slots0 = teams_df["open_slots"].to_numpy(dtype=int)
  os0 = teams_df["overseas_slots_left"].to_numpy(dtype=int)
  have0 = role_have.reindex(teams).fillna(0).to_numpy(dtype=float)
  target = np.array([TARGET[r] for r in ROLES], dtype=float)
  team_ids = np.arange(T)

  wins = np.zeros((n, T + 1))  # last column = unsold
  price_sum = np.zeros(n)
  sold_n = np.zeros(n)
  base_n = np.zeros(n)  # sales at exactly the base price
  hi_n = np.zeros(n)    # sales at 5x the base price or more

  for _ in range(n_simulations):
    purse, slots, osl, have = (
        purse0.copy(), slots0.copy(), os0.copy(), have0.copy()
    )
    for g in groups:
      for i in rng.permutation(g):
        need = np.maximum(target - have, 0.0)
        r = role[i]
        if r == ROLE_IDX["All-Rounder"]:
          fit = np.maximum(need[:, r], 0.5 * np.maximum(need[:, 1], need[:, 3]))
        else:
          fit = need[:, r]
        fit = np.minimum(fit, slots)
        nf = np.where(slots > 0, fit / np.maximum(slots, 1), 0.0)

        head = purse - P["reserve_per_slot_cr"] * np.maximum(slots - 1, 0)
        elig = (slots > 0) & (head >= base[i])
        if is_os[i]:
          elig &= osl > 0
        if not elig.any():
          wins[i, T] += 1
          continue

        bo = rng.random() < pb[i]
        rich = np.clip(
            purse / np.maximum(slots, 1) / P["rich_per_slot_cr"] - 1.0, 0.0, 2.0
        )
        z = (
            P["b0"] + P["b_need"] * nf + P["b_val"] * v[i]
            + P["b_prev"] * (team_ids == prev[i])
            + P["b_slots"] * (slots / (slots + 4.0))
            + (P["breakout_z"] if bo else 0.0)
            + P["rich_interest"] * rich
            + boost[i]
            + P["idio"] * rng.standard_normal(T)
        )
        bids = elig & (rng.random(T) < 1.0 / (1.0 + np.exp(-z)))
        if not bids.any():
          wins[i, T] += 1
          continue

        hype = np.exp(P["common_sigma"] * rng.standard_normal())
        val = est[i] * hype * np.exp(P["sigma"] * rng.standard_normal(T))
        val *= (0.8 + 0.5 * nf) * (1.0 + P["rich_k"] * rich)
        if bo:
          val = val * np.exp(
              rng.normal(np.log(P["breakout_mult_median"]), P["breakout_sigma"])
          )
        val = np.minimum(val, head)
        bids &= val >= base[i]
        if not bids.any():
          wins[i, T] += 1
          continue

        masked = np.where(bids, val, -1.0)
        w = int(np.argmax(masked))
        if bids.sum() > 1:
          second = np.partition(masked, -2)[-2]
          price = min(masked[w], max(base[i], second * 1.05))
        else:
          price = base[i]
        price = max(base[i], round(price * 20) / 20.0)
        price = min(price, head[w])

        wins[i, w] += 1
        price_sum[i] += price
        if price <= base[i] + 1e-9:
          base_n[i] += 1
        if price >= 5 * base[i] - 1e-9:
          hi_n[i] += 1
        sold_n[i] += 1
        purse[w] -= price
        slots[w] -= 1
        if is_os[i]:
          osl[w] -= 1
        have[w, r] += 1

  out = pd.DataFrame({
      "player_id": pl["player_id"],
      "player_name": pl["player_name"],
      "value": np.round(v, 3),
  })
  for j, t in enumerate(teams):
    out[f"P({t})"] = np.round(wins[:, j] / n_simulations, 3)
  out["P(UNSOLD)"] = np.round(wins[:, T] / n_simulations, 3)
  out["P_base_price"] = np.round(base_n / n_simulations, 3)
  out["P_5x_base"] = np.round(hi_n / n_simulations, 3)
  out["avg_price_cr"] = np.round(
      np.divide(price_sum, sold_n, out=np.zeros(n), where=sold_n > 0), 2
  )
  return out