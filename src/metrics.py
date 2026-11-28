"""Context-matched, observational bench rotation comparisons.

Bench status is game specific. Context benchmarks exclude both the focal player
and the focal game. Neither the score nor its resampling interval is causal.
"""

from __future__ import annotations

import hashlib
import json
import math
import random

import pandas as pd


CONTEXT_COLUMNS = ["team", "data_set", "phase", "margin_band", "opponent_starter_band"]
REQUIRED_COLUMNS = {
    "segment_id", "game_id", "team", "data_set", "period",
    "start_remaining_seconds", "duration_seconds", "entry_margin", "net_points",
    "lineup", "bench_players", "opponent_starters",
}
SCORED_COLUMNS = [
    "player", "minutes", "phase", "margin_band", "opponent_starter_band",
    "baseline_minutes", "baseline_games", "baseline_rate", "matched", "excess_points",
]
SUMMARY_COLUMNS = [
    "team", "player", "lift", "raw_lift", "lower", "upper", "matched_minutes",
    "total_minutes", "coverage", "games", "segments", "total_games", "total_segments",
    "eligible", "baseline_min_games", "prior_minutes", "positive_game_share",
    "avg_leverage", "leverage_lift", "leverage_lower", "leverage_upper",
]
EPSILON = 1e-9
# Chosen by src/reliability.py: early-season lift with this prior best predicts
# later-season lift on 2025-26 (minutes-weighted error; see docs/validation.md).
DEFAULT_PRIOR_MINUTES = 480.0


def _names(value, column):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{column} must be a JSON list of player names") from error
    if not isinstance(value, (list, tuple)) or any(
        not isinstance(name, str) or not name.strip() for name in value
    ):
        raise ValueError(f"{column} must contain nonempty player-name strings")
    if len(set(value)) != len(value):
        raise ValueError(f"{column} contains duplicate players")
    return tuple(value)


def _phase(period, remaining):
    if period <= 3:
        return f"Q{period}"
    if period == 4:
        return "Q4 early" if remaining > 360 else "Q4 late"
    return "OT"


def _margin_band(margin):
    if margin <= -16:
        return "Trailing 16+"
    if margin <= -6:
        return "Trailing 6–15"
    if margin <= 5:
        return "Within 5"
    if margin <= 15:
        return "Leading 6–15"
    return "Leading 16+"


def add_context(segments: pd.DataFrame) -> pd.DataFrame:
    """Validate the metric contract and add reproducible entry-context labels."""
    missing = REQUIRED_COLUMNS - set(segments.columns)
    if missing:
        raise ValueError(f"Missing metric columns: {', '.join(sorted(missing))}")
    frame = segments.copy()
    if frame.empty:
        for column in ["minutes", "phase", "margin_band", "opponent_starter_band"]:
            frame[column] = pd.Series(dtype="float64" if column == "minutes" else "str")
        return frame
    if frame["segment_id"].isna().any() or frame["segment_id"].duplicated().any():
        raise ValueError("segment_id must be nonmissing and unique")
    for column in ["game_id", "team", "data_set"]:
        if frame[column].isna().any() or frame[column].astype(str).str.strip().eq("").any():
            raise ValueError(f"{column} must be nonmissing")
    numeric = ["period", "start_remaining_seconds", "duration_seconds", "entry_margin",
               "net_points", "opponent_starters"]
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if frame[column].isna().any() or not frame[column].map(math.isfinite).all():
            raise ValueError(f"{column} must be finite and nonmissing")
    if (frame["duration_seconds"] < 0).any():
        raise ValueError("duration_seconds cannot be negative")
    if ((frame["period"] < 1) | (frame["period"] % 1 != 0)).any():
        raise ValueError("period must be a positive integer")
    if ((frame["opponent_starters"] < 0) | (frame["opponent_starters"] > 5)
            | (frame["opponent_starters"] % 1 != 0)).any():
        raise ValueError("opponent_starters must be an integer between 0 and 5")
    max_clock = frame["period"].map(lambda value: 720 if value <= 4 else 300)
    if ((frame["start_remaining_seconds"] < 0)
            | (frame["start_remaining_seconds"] > max_clock)).any():
        raise ValueError("start_remaining_seconds is outside the period clock")
    if (frame["entry_margin"] % 1 != 0).any():
        raise ValueError("entry_margin must be an integer score difference")
    frame["phase"] = [_phase(int(period), remaining) for period, remaining in zip(
        frame["period"], frame["start_remaining_seconds"], strict=True)]
    frame["margin_band"] = frame["entry_margin"].map(_margin_band)
    frame["opponent_starter_band"] = frame["opponent_starters"].map(
        lambda count: "0–2 starters" if count <= 2 else "3–5 starters")
    frame["minutes"] = frame["duration_seconds"] / 60.0
    return frame


def score_segments(
    segments: pd.DataFrame,
    *,
    min_baseline_minutes: float = 10.0,
    min_baseline_games: int = 3,
) -> pd.DataFrame:
    """Score every bench exposure against an exact, off-court, other-game cell.

    Compute once on a full season (or a full team season), BEFORE dashboard
    scenario filters. Empty/unmatched scenarios never receive imputed outcomes.
    Zero-duration rotations are excluded from both exposure and benchmarks;
    pipeline audit outputs retain their score attribution.
    """
    if not math.isfinite(min_baseline_minutes) or min_baseline_minutes <= 0:
        raise ValueError("min_baseline_minutes must be positive and finite")
    if not isinstance(min_baseline_games, int) or min_baseline_games < 1:
        raise ValueError("min_baseline_games must be a positive integer")
    base = add_context(segments)
    output_columns = list(dict.fromkeys([*base.columns, *SCORED_COLUMNS]))
    if base.empty:
        empty = pd.DataFrame(columns=output_columns)
        empty["matched"] = pd.Series(dtype=bool)
        return empty
    base["_lineup"] = base["lineup"].map(lambda value: _names(value, "lineup"))
    base["_bench"] = base["bench_players"].map(lambda value: _names(value, "bench_players"))
    if not base["_lineup"].map(lambda names: len(names) == 5).all():
        raise ValueError("A metric lineup must contain five distinct players")
    if any(not set(bench).issubset(lineup) for bench, lineup in zip(
            base["_bench"], base["_lineup"], strict=True)):
        raise ValueError("bench_players must be a subset of the segment lineup")
    base = base.loc[base["minutes"] > 0].copy()
    if base.empty or not base["_bench"].map(bool).any():
        empty = pd.DataFrame(columns=output_columns)
        empty["matched"] = pd.Series(dtype=bool)
        return empty
    base["_context_id"] = base.groupby(CONTEXT_COLUMNS, sort=True, observed=True).ngroup()

    # Subtract on-court sufficient statistics from all team time in a context.
    # This avoids repeatedly scanning a team's events for each reserve player.
    game_totals = base.groupby(["_context_id", "game_id"], observed=True).agg(
        cell_game_minutes=("minutes", "sum"), cell_game_points=("net_points", "sum")
    ).reset_index()
    context_totals = game_totals.groupby("_context_id", observed=True).agg(
        cell_minutes=("cell_game_minutes", "sum"), cell_points=("cell_game_points", "sum"),
        cell_games=("game_id", "size"),
    ).reset_index()
    on = base[["_context_id", "game_id", "minutes", "net_points", "_lineup"]].explode("_lineup")
    on = on.rename(columns={"_lineup": "player"}).groupby(
        ["_context_id", "player", "game_id"], observed=True
    ).agg(on_minutes=("minutes", "sum"), on_points=("net_points", "sum")).reset_index()
    on = on.merge(game_totals, on=["_context_id", "game_id"], validate="many_to_one")
    on["off_game_minutes"] = (on["cell_game_minutes"] - on["on_minutes"]).clip(lower=0)
    on["off_game_points"] = on["cell_game_points"] - on["on_points"]
    on["fully_on_game"] = on["off_game_minutes"] <= EPSILON
    player_totals = on.groupby(["_context_id", "player"], observed=True).agg(
        on_total_minutes=("on_minutes", "sum"), on_total_points=("on_points", "sum"),
        fully_on_games=("fully_on_game", "sum"),
    ).reset_index().merge(context_totals, on="_context_id", validate="many_to_one")
    player_totals["off_total_minutes"] = (player_totals["cell_minutes"]
                                           - player_totals["on_total_minutes"])
    player_totals["off_total_points"] = (player_totals["cell_points"]
                                          - player_totals["on_total_points"])
    player_totals["off_total_games"] = (player_totals["cell_games"]
                                         - player_totals["fully_on_games"])

    scored = base.loc[base["_bench"].map(bool)].explode("_bench").rename(columns={"_bench": "player"})
    scored = scored.merge(
        on[["_context_id", "player", "game_id", "off_game_minutes", "off_game_points"]],
        on=["_context_id", "player", "game_id"], validate="many_to_one",
    ).merge(
        player_totals[["_context_id", "player", "off_total_minutes", "off_total_points", "off_total_games"]],
        on=["_context_id", "player"], validate="many_to_one",
    )
    scored["baseline_minutes"] = (scored["off_total_minutes"] - scored["off_game_minutes"]).clip(lower=0)
    scored["baseline_games"] = (scored["off_total_games"]
                                  - scored["off_game_minutes"].gt(EPSILON).astype(int)).astype(int)
    scored["matched"] = ((scored["baseline_minutes"] + EPSILON >= min_baseline_minutes)
                          & (scored["baseline_games"] >= min_baseline_games)).astype(bool)
    denominator = scored["baseline_minutes"].where(scored["matched"])
    scored["baseline_rate"] = (scored["off_total_points"] - scored["off_game_points"]) / denominator
    scored["excess_points"] = (scored["net_points"]
                               - scored["baseline_rate"] * scored["minutes"]).where(scored["matched"])
    return scored.loc[:, output_columns].reset_index(drop=True)


def _quantile(values, probability):
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[min(lower + 1, len(ordered) - 1)] * fraction


def _bootstrap_interval(game_totals, prior_minutes, seed, repetitions):
    if len(game_totals) < 2 or repetitions == 0 or float(game_totals.iloc[:, 1].sum()) <= 0:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    observations = list(game_totals.itertuples(index=False, name=None))
    estimates = []
    for _ in range(repetitions):
        sample = rng.choices(observations, k=len(observations))
        excess = sum(row[0] for row in sample)
        minutes = sum(row[1] for row in sample)
        estimates.append(12 * excess / (minutes + prior_minutes)
                         if minutes + prior_minutes > 0 else float("nan"))
    return _quantile(estimates, 0.05), _quantile(estimates, 0.95)


def summarize(
    scored: pd.DataFrame,
    prior_minutes: float = DEFAULT_PRIOR_MINUTES,
    min_minutes: float = 30.0,
    min_games: int = 5,
    *,
    bootstrap_repetitions: int = 300,
) -> pd.DataFrame:
    """Summarize filtered, previously scored exposures by team and reserve.

    Interval: descriptive 90% game-cluster bootstrap with fixed benchmarks.
    An unmatched player receives NaN estimates, never a fabricated zero.
    ``coverage`` is matched positive-duration bench minutes / all selected
    positive-duration bench minutes. Default display eligibility is 30 matched
    minutes in at least five games; this is a disclosure rule, not significance.
    """
    for name, value in [("prior_minutes", prior_minutes), ("min_minutes", min_minutes)]:
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be nonnegative and finite")
    if not isinstance(min_games, int) or min_games < 1:
        raise ValueError("min_games must be a positive integer")
    if not isinstance(bootstrap_repetitions, int) or bootstrap_repetitions < 0:
        raise ValueError("bootstrap_repetitions must be a nonnegative integer")
    if scored.empty:
        empty = pd.DataFrame(columns=SUMMARY_COLUMNS)
        empty["eligible"] = pd.Series(dtype=bool)
        return empty
    required = {"team", "player", "game_id", "segment_id", "minutes", "matched",
                "excess_points", "baseline_games"}
    missing = required - set(scored.columns)
    if missing:
        raise ValueError(f"Missing scored columns: {', '.join(sorted(missing))}")
    if not pd.api.types.is_bool_dtype(scored["matched"]):
        raise ValueError("matched must be boolean; load persisted booleans explicitly")
    if scored["minutes"].isna().any() or not scored["minutes"].map(
        lambda value: math.isfinite(value) and value > 0
    ).all():
        raise ValueError("Scored exposures must have positive finite minutes")
    if not scored.loc[scored["matched"], "excess_points"].map(math.isfinite).all():
        raise ValueError("Matched excess points must be finite")
    rows = []
    for (team, player), group in scored.groupby(["team", "player"], sort=True, observed=True):
        matched = group.loc[group["matched"]]
        minutes = float(matched["minutes"].sum())
        total_minutes = float(group["minutes"].sum())
        games = int(matched["game_id"].nunique())
        excess = float(matched["excess_points"].sum())
        lift = 12 * excess / (minutes + prior_minutes) if minutes > 0 else float("nan")
        raw_lift = 12 * excess / minutes if minutes > 0 else float("nan")
        game_totals = matched.groupby("game_id", sort=True, observed=True).agg(
            excess=("excess_points", "sum"), minutes=("minutes", "sum"))
        seed = int.from_bytes(hashlib.sha256(f"{team}|{player}|bench-lift-v1".encode()).digest()[:8], "big")
        lower, upper = _bootstrap_interval(game_totals, prior_minutes, seed, bootstrap_repetitions)
        # Optional leverage weighting: the same excess points, weighted by how much a
        # possession could swing win probability in that segment (see docs/win_probability.md).
        if "leverage" in matched and minutes > 0:
            weights = matched["leverage"].astype(float)
            weighted = pd.DataFrame({"game_id": matched["game_id"],
                                     "excess": weights * matched["excess_points"],
                                     "minutes": weights * matched["minutes"]})
            weighted_minutes = float(weighted["minutes"].sum())
            avg_leverage = weighted_minutes / minutes
            denominator = weighted_minutes + prior_minutes
            leverage_lift = (12 * float(weighted["excess"].sum()) / denominator
                             if denominator > 0 else float("nan"))
            weighted_games = weighted.groupby("game_id", sort=True, observed=True)[["excess", "minutes"]].sum()
            leverage_lower, leverage_upper = _bootstrap_interval(
                weighted_games, prior_minutes, seed, bootstrap_repetitions)
        else:
            avg_leverage = leverage_lift = leverage_lower = leverage_upper = float("nan")
        rows.append({
            "avg_leverage": avg_leverage, "leverage_lift": leverage_lift,
            "leverage_lower": leverage_lower, "leverage_upper": leverage_upper,
            "team": team, "player": player, "lift": lift, "raw_lift": raw_lift,
            "lower": lower, "upper": upper, "matched_minutes": minutes,
            "total_minutes": total_minutes, "coverage": minutes / total_minutes,
            "games": games, "segments": len(matched), "total_games": group["game_id"].nunique(),
            "total_segments": len(group),
            "eligible": bool(minutes > 0 and minutes + EPSILON >= min_minutes and games >= min_games),
            "baseline_min_games": int(matched["baseline_games"].min()) if games else 0,
            "prior_minutes": float(prior_minutes),
            "positive_game_share": float(game_totals["excess"].gt(0).mean()) if games else float("nan"),
        })
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS).sort_values(
        ["eligible", "lift", "player"], ascending=[False, False, True], na_position="last"
    ).reset_index(drop=True)
