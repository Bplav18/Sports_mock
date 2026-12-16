import argparse
import json
import math
import os
import unicodedata
from pathlib import Path
from urllib.request import Request, urlopen

from live_auction_feed import extract_results

API = os.environ.get(
    "AUCTION_API",
    "http://127.0.0.1:8001"
).rstrip("/")


def normalize(name):
    name = unicodedata.normalize("NFKD", name.casefold())
    return "".join(c for c in name if c.isalnum())


def api(path, payload=None):
    headers = {"Accept": "application/json"}

    if payload is not None:
        key = os.environ.get("ADMIN_KEY")

        if not key:
            raise RuntimeError("ADMIN_KEY is missing")

        headers["Content-Type"] = "application/json"
        headers["x-admin-key"] = key

    request = Request(
        API + path,
        data=json.dumps(payload).encode()
        if payload is not None else None,
        headers=headers
    )

    with urlopen(request, timeout=180) as response:
        return json.load(response)


def synchronize(sales, apply=False):
    state = api("/state")
    existing = api("/results")["results"]

    players = {}

    for p in state["remaining_players"]:
        players.setdefault(
            normalize(p["player_name"]), []
        ).append(p)

    processed = {}

    for r in existing:
        processed.setdefault(
            normalize(r["player_name"]), []
        ).append(r)

    teams = {
        t["team_id"]: t.copy()
        for t in state["teams"]
    }

    pending = []
    issues = []

    for sale in sales:
        name = sale["player_name"]
        key = normalize(name)
        team = sale["winning_team"]
        price = sale["price_cr"]

        if key in processed:
            records = processed[key]

            if len(records) == 1 and (
                records[0]["sold"]
                and records[0]["winning_team"] == team
                and math.isclose(
                    records[0]["price_cr"],
                    price,
                    abs_tol=0.00001
                )
            ):
                print("ALREADY PROCESSED:", name)
            else:
                issues.append(f"Conflicting result: {name}")

            continue

        matches = players.get(key, [])

        if len(matches) != 1:
            issues.append(
                f"Missing or ambiguous player: {name}"
            )
            continue

        player = matches[0]
        t = teams.get(team)

        if (
            not t
            or t["open_slots"] <= 0
            or price > t["purse_remaining_cr"] + 1e-9
            or price < player["base_price_lakhs"] / 100 - 1e-9
            or (
                player["is_overseas"]
                and t["overseas_slots_left"] <= 0
            )
        ):
            issues.append(f"Invalid sale: {name}")
            continue

        payload = {
            "player_id": player["player_id"],
            "sold": True,
            "winning_team": team,
            "price_cr": price
        }

        pending.append((name, payload))

        t["purse_remaining_cr"] -= price
        t["open_slots"] -= 1

        if player["is_overseas"]:
            t["overseas_slots_left"] -= 1

        processed[key] = [payload.copy()]

    for issue in issues:
        print("REVIEW REQUIRED:", issue)

    for name, payload in pending:
        print(
            "PENDING:", name,
            payload["winning_team"],
            payload["price_cr"], "Cr"
        )

    if apply and issues:
        raise RuntimeError(
            "Submission blocked by validation issues"
        )

    if apply:
        for name, payload in pending:
            api("/lot-result", payload)
            print("SUBMITTED:", name, flush=True)

    print("\nNew sales:", len(pending))
    print("Issues:", len(issues))
    print("Mode:", "LIVE" if apply else "DRY RUN")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    html = Path(args.file).read_text(encoding="utf-8")
    sales = extract_results(html)

    print("Official confirmed sales:", len(sales))

    synchronize(sales, apply=args.apply)
