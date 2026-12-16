import json
import re
import math
import argparse
from pathlib import Path

TEAMS = {
    "CSK", "DC", "GT", "KKR", "LSG",
    "MI", "PBKS", "RCB", "RR", "SRH"
}


def extract_results(html):
    chunks = []

    for match in re.finditer(
        r'self\.__next_f\.push\((.*?)\)</script>',
        html,
        re.DOTALL
    ):
        try:
            payload = json.loads(match.group(1))

            if (
                isinstance(payload, list)
                and len(payload) > 1
                and payload[0] == 1
                and isinstance(payload[1], str)
            ):
                chunks.append(payload[1])

        except (ValueError, TypeError):
            continue

    text = "".join(chunks)

    if not text:
        raise ValueError("No Next.js data found")

    decoder = json.JSONDecoder()
    results = {}
    arrays_found = 0

    for match in re.finditer(
        r'"soldPlayers"\s*:\s*', text
    ):
        players, _ = decoder.raw_decode(
            text[match.end():]
        )

        if not isinstance(players, list):
            raise ValueError("Unexpected soldPlayers format")

        arrays_found += 1

        for player in players:
            name = player.get("displayName")
            status = player.get("status")
            team_data = player.get("soldTeam") or {}
            team = team_data.get("shortName")

            if status != "sold":
                raise ValueError(
                    f"Unexpected status for {name}: {status}"
                )

            try:
                price = float(player["winningBid"])
            except (ValueError, TypeError, KeyError):
                raise ValueError(f"Invalid price for {name}")

            if (
                not name
                or team not in TEAMS
                or not math.isfinite(price)
                or not 0 < price < 200
            ):
                raise ValueError(
                    f"Invalid sale: {name}, {team}, {price}"
                )

            result = {
                "source_id": str(player["id"]),
                "player_name": name,
                "sold": True,
                "winning_team": team,
                "price_cr": price
            }

            key = result["source_id"]

            if key in results and results[key] != result:
                raise ValueError(
                    f"Contradictory sale for {name}"
                )

            results[key] = result

    if arrays_found == 0:
        raise ValueError("soldPlayers array not found")

    return list(results.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    args = parser.parse_args()

    html = Path(args.file).read_text(encoding="utf-8")
    results = extract_results(html)

    for result in results:
        print(
            f'{result["player_name"]:30} '
            f'{result["winning_team"]:5} '
            f'Rs {result["price_cr"]:7.2f} Cr'
        )

    print(f"\nTotal unique confirmed sales: {len(results)}")
    print(
        f'Total auction spending: '
        f'Rs {sum(r["price_cr"] for r in results):.2f} Cr'
    )
