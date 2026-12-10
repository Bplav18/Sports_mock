"""Evidence-led franchise needs and player-fit scoring.

This module deliberately does not invent team needs or auction probabilities.
It only uses evidence records supplied in data/team_evidence.json and the
current team/player state passed by the API.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_EVIDENCE_PATH = Path("data/team_evidence.json")
SOURCE_RELIABILITY = {
    "official": 1.00,
    "expert": 0.80,
    "forum": 0.35,
    "model": 0.50,
}
VALID_POLARITIES = {"supports", "opposes"}
VALID_ROLES = {"Batter", "All-Rounder", "Wicketkeeper", "Bowler"}


def load_evidence(path: Path = DEFAULT_EVIDENCE_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise ValueError(f"{path} must contain a JSON array of evidence records")

    valid: list[dict[str, Any]] = []
    required = {"evidence_id", "team_id", "role", "claim_type", "statement",
                "source_type", "publisher", "source_url", "published_at",
                "confidence", "polarity"}
    for index, item in enumerate(payload):
        missing = required - set(item)
        if missing:
            raise ValueError(f"Evidence record {index} missing: {sorted(missing)}")
        if item["role"] not in VALID_ROLES:
            raise ValueError(f"Evidence record {index} has unsupported role: {item['role']}")
        if item["polarity"] not in VALID_POLARITIES:
            raise ValueError(f"Evidence record {index} polarity must be supports/opposes")
        if item["source_type"] not in SOURCE_RELIABILITY:
            raise ValueError(f"Evidence record {index} has unsupported source_type")
        confidence = float(item["confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError(f"Evidence record {index} confidence must be between 0 and 1")
        valid.append(item)
    return valid


def _recency_factor(published_at: str) -> float:
    """Gentle time decay; future/invalid dates are not silently rewarded."""
    try:
        published = date.fromisoformat(published_at[:10])
        age_days = max(0, (date.today() - published).days)
        return math.exp(-age_days / 240.0)
    except (TypeError, ValueError):
        return 0.65


def aggregate_team_needs(
    evidence: list[dict[str, Any]], team_ids: list[str]
) -> list[dict[str, Any]]:
    """Return transparent role-level support/opposition, not probabilities."""
    rows: list[dict[str, Any]] = []
    for team_id in team_ids:
        for role in sorted(VALID_ROLES):
            relevant = [e for e in evidence if e["team_id"] == team_id
                        and e["role"] == role and e["claim_type"] == "role_need"]
            support = 0.0
            oppose = 0.0
            for item in relevant:
                weight = (SOURCE_RELIABILITY[item["source_type"]]
                          * float(item["confidence"])
                          * _recency_factor(item["published_at"]))
                if item["polarity"] == "supports":
                    support += weight
                else:
                    oppose += weight
            total = support + oppose
            net = (support - oppose) / total if total else 0.0
            rows.append({
                "team_id": team_id,
                "role": role,
                "support_weight": round(support, 3),
                "oppose_weight": round(oppose, 3),
                "net_need_score": round(net, 3),
                "evidence_count": len(relevant),
                "status": "evidence_available" if relevant else "no_evidence",
                "evidence": [{
                    "evidence_id": e["evidence_id"],
                    "statement": e["statement"],
                    "source_type": e["source_type"],
                    "publisher": e["publisher"],
                    "source_url": e["source_url"],
                    "published_at": e["published_at"],
                    "confidence": e["confidence"],
                    "polarity": e["polarity"],
                } for e in relevant],
            })
    return rows


def rank_players_for_teams(
    teams_df,
    players_df,
    team_needs: list[dict[str, Any]],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Rank role matches using evidence + roster constraints; never emit odds."""
    needs = {(n["team_id"], n["role"]): n for n in team_needs}
    results: list[dict[str, Any]] = []
    for _, team in teams_df.iterrows():
        team_rows = []
        for _, player in players_df.iterrows():
            role_need = needs.get((team["team_id"], player["role"]))
            if not role_need or role_need["status"] != "evidence_available":
                continue
            base_price_cr = float(player["base_price_lakhs"]) / 100.0
            eligible = (
                int(team["open_slots"]) > 0
                and float(team["purse_remaining_cr"]) >= base_price_cr
                and (int(player["is_overseas"]) == 0
                     or int(team["overseas_slots_left"]) > 0)
            )
            if not eligible:
                continue
            # A negative net score means opposition outweighs support.
            # This is a ranking index, not a probability of being bought.
            need_score = max(0.0, float(role_need["net_need_score"]))
            stats_placeholder = bool(player.get("stats_are_placeholder", False))
            fit_score = 100.0 * need_score
            team_rows.append({
                "team_id": str(team["team_id"]),
                "player_id": str(player["player_id"]),
                "player_name": str(player["player_name"]),
                "role": str(player["role"]),
                "base_price_lakhs": int(player["base_price_lakhs"]),
                "is_overseas": int(player["is_overseas"]),
                "need_score": round(need_score, 3),
                "fit_score": round(fit_score, 1),
                "evidence_count": role_need["evidence_count"],
                "stats_quality": "placeholder" if stats_placeholder else "provided",
                "interpretation": "Evidence-backed role fit; not an acquisition probability.",
            })
        team_rows.sort(key=lambda row: (row["fit_score"], -row["base_price_lakhs"]), reverse=True)
        results.extend(team_rows[:max(1, int(top_k))])
    return results
