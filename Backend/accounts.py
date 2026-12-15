"""Accounts for AuctionIQ: sign-up, log-in, sessions and per-user portfolios.

Standard library only (sqlite3 + hashlib), so nothing new to install.
Passwords are never stored. Only a salted PBKDF2 hash is.
Session tokens are random; only their hash is stored.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Optional

DB_PATH = Path("data/users.db")
START_BALANCE = 1000.0
MIN_PASSWORD = 8
MAX_PASSWORD = 128
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
REMEMBER_SECONDS = 30 * 24 * 3600   # "Remember me" ticked
SHORT_SECONDS = 24 * 3600           # not ticked
PBKDF2_ROUNDS = 200_000
MAX_FAILS = 5
LOCK_SECONDS = 600

_fails: dict = {}


def connect() -> sqlite3.Connection:
  conn = sqlite3.connect(DB_PATH, timeout=10)
  conn.row_factory = sqlite3.Row
  return conn


def init_db() -> None:
  DB_PATH.parent.mkdir(exist_ok=True)
  with connect() as c:
    c.executescript("""
      CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        display TEXT NOT NULL,
        salt BLOB NOT NULL,
        pw_hash BLOB NOT NULL,
        balance REAL NOT NULL,
        created REAL NOT NULL
      );
      CREATE TABLE IF NOT EXISTS sessions(
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        expires REAL NOT NULL
      );
      CREATE TABLE IF NOT EXISTS positions(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        player_name TEXT NOT NULL,
        team TEXT NOT NULL,
        side TEXT NOT NULL,
        price_cents INTEGER NOT NULL,
        shares REAL NOT NULL,
        cost REAL NOT NULL,
        created REAL NOT NULL,
        done INTEGER NOT NULL DEFAULT 0,
        won INTEGER,
        result TEXT
      );
    """)


def _hash(password: str, salt: bytes) -> bytes:
  return hashlib.pbkdf2_hmac(
      "sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS
  )


def _token_hash(token: str) -> str:
  return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------- limits on repeated wrong passwords ----------
def check_rate_limit(key: str) -> None:
  count, first = _fails.get(key, (0, 0.0))
  if count >= MAX_FAILS and time.time() - first < LOCK_SECONDS:
    raise ValueError("Too many wrong attempts. Try again in 10 minutes.")
  if time.time() - first >= LOCK_SECONDS:
    _fails.pop(key, None)


def record_fail(key: str) -> None:
  count, first = _fails.get(key, (0, time.time()))
  _fails[key] = (count + 1, first)


def clear_fails(key: str) -> None:
  _fails.pop(key, None)


# ---------- accounts ----------
def validate(username: str, password: str) -> None:
  if not USERNAME_RE.match(username):
    raise ValueError(
        "Username must be 3 to 20 characters: letters, numbers or underscore."
    )
  if len(password) < MIN_PASSWORD:
    raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
  if len(password) > MAX_PASSWORD:
    raise ValueError(f"Password can be at most {MAX_PASSWORD} characters.")


def create_user(username: str, password: str) -> int:
  username = username.strip()
  validate(username, password)
  salt = secrets.token_bytes(16)
  try:
    with connect() as c:
      cur = c.execute(
          "INSERT INTO users(username, display, salt, pw_hash, balance, created)"
          " VALUES (?,?,?,?,?,?)",
          (username.lower(), username, salt, _hash(password, salt),
           START_BALANCE, time.time()),
      )
      return int(cur.lastrowid)
  except sqlite3.IntegrityError:
    raise ValueError("That username is taken.")


def verify(username: str, password: str) -> Optional[int]:
  """User id if the password is right, else None. Takes the same time either way."""
  with connect() as c:
    row = c.execute(
        "SELECT id, salt, pw_hash FROM users WHERE username=?",
        (username.strip().lower(),),
    ).fetchone()
  salt = row["salt"] if row else b"\0" * 16
  digest = _hash(password, salt)
  if row and hmac.compare_digest(digest, row["pw_hash"]):
    return int(row["id"])
  return None


def new_session(user_id: int, remember: bool) -> tuple:
  token = secrets.token_urlsafe(32)
  expires = time.time() + (REMEMBER_SECONDS if remember else SHORT_SECONDS)
  with connect() as c:
    c.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
    c.execute(
        "INSERT INTO sessions(token_hash, user_id, expires) VALUES (?,?,?)",
        (_token_hash(token), user_id, expires),
    )
  return token, expires


def user_id_from_token(token: str) -> Optional[int]:
  if not token:
    return None
  with connect() as c:
    row = c.execute(
        "SELECT user_id FROM sessions WHERE token_hash=? AND expires>?",
        (_token_hash(token), time.time()),
    ).fetchone()
  return int(row["user_id"]) if row else None


def delete_session(token: str) -> None:
  with connect() as c:
    c.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))


# ---------- portfolio ----------
def settle(user_id: int, results: list) -> int:
  """Pay out any open positions whose player now has a real result.

  results: [{"player_name","sold","winning_team","price_cr"}, ...]
  A share pays 1 point when the pick is right.
  """
  by_player = {r["player_name"]: r for r in results}
  n = 0
  with connect() as c:
    rows = c.execute(
        "SELECT * FROM positions WHERE user_id=? AND done=0", (user_id,)
    ).fetchall()
    for p in rows:
      r = by_player.get(p["player_name"])
      if not r:
        continue
      if p["team"] == "Unsold":
        hit = not r["sold"]
      else:
        hit = bool(r["sold"]) and r["winning_team"] == p["team"]
      won = hit if p["side"] == "Yes" else not hit
      text = (
          f"Sold to {r['winning_team']} for ₹{r['price_cr']} Cr"
          if r["sold"] else "Unsold"
      )
      c.execute(
          "UPDATE positions SET done=1, won=?, result=? WHERE id=?",
          (1 if won else 0, text, p["id"]),
      )
      if won:
        c.execute(
            "UPDATE users SET balance=balance+? WHERE id=?",
            (p["shares"], user_id),
        )
      n += 1
  return n


def account(user_id: int) -> dict:
  with connect() as c:
    u = c.execute(
        "SELECT display, balance FROM users WHERE id=?", (user_id,)
    ).fetchone()
    rows = c.execute(
        "SELECT * FROM positions WHERE user_id=? ORDER BY id", (user_id,)
    ).fetchall()
  return {
      "username": u["display"],
      "balance": round(u["balance"], 4),
      "positions": [
          {
              "player": r["player_name"],
              "team": r["team"],
              "side": r["side"],
              "price_cents": r["price_cents"],
              "shares": r["shares"],
              "cost": r["cost"],
              "done": bool(r["done"]),
              "won": None if r["won"] is None else bool(r["won"]),
              "result": r["result"],
          }
          for r in rows
      ],
  }


def buy(user_id: int, player: str, team: str, side: str,
        price_cents: int, amount: float) -> None:
  """Charge the amount and record the position, or raise ValueError."""
  amount = round(float(amount), 2)
  if not amount > 0:
    raise ValueError("Enter an amount above 0.")
  price = price_cents / 100.0 if side == "Yes" else (100 - price_cents) / 100.0
  shares = amount / price
  with connect() as c:
    cur = c.execute(
        "UPDATE users SET balance=balance-? WHERE id=? AND balance>=?",
        (amount, user_id, amount),
    )
    if cur.rowcount == 0:
      raise ValueError("You don't have enough points for that.")
    c.execute(
        "INSERT INTO positions(user_id, player_name, team, side, price_cents,"
        " shares, cost, created) VALUES (?,?,?,?,?,?,?,?)",
        (user_id, player, team, side,
         price_cents if side == "Yes" else 100 - price_cents,
         shares, amount, time.time()),
    )