"""Validate supplied lineup snapshots and allocate each event before forming segments."""

import json
import pandas as pd

from src.validation import lineups, valid_lineups, period_length


def reconstruct_segments(frame):
    result, audits = [], []
    for game_id, game in frame.groupby("game_id", sort=False):
        rows = list(game.itertuples(index=False))
        first = rows[0]
        starters_a, starters_h = map(set, lineups(first))
        current = None
        previous_a_score = previous_h_score = 0
        sequence = 0
        game_start_index = len(result)

        def new_segment(row, a, h):
            return {"a": tuple(sorted(a)), "h": tuple(sorted(h)), "period": int(row.period),
                    "start": int(row.remaining_seconds), "end": int(row.remaining_seconds),
                    "start_row": int(row.source_row), "end_row": int(row.source_row),
                    "points_a": 0, "points_h": 0, "actions": 0,
                    "start_a_score": previous_a_score, "start_h_score": previous_h_score}

        def emit(segment):
            nonlocal sequence
            if segment is None:
                return
            sequence += 1
            duration = segment["start"] - segment["end"]
            if duration < 0:
                raise ValueError(f"Negative reconstructed duration in game {game_id}")
            for side in ("a", "h"):
                is_home = side == "h"
                other = "a" if is_home else "h"
                own_starters, opp_starters = (starters_h, starters_a) if is_home else (starters_a, starters_h)
                pf, pa = segment[f"points_{side}"], segment[f"points_{other}"]
                result.append({"segment_id": f"{game_id}-{sequence:04d}-{side}", "game_id": game_id,
                    "date": first.date_parsed, "data_set": first.data_set,
                    "team": first.home_team if is_home else first.away_team,
                    "opponent": first.away_team if is_home else first.home_team, "is_home": is_home,
                    "period": segment["period"], "start_remaining_seconds": segment["start"],
                    "end_remaining_seconds": segment["end"], "duration_seconds": duration,
                    "entry_margin": segment[f"start_{side}_score"] - segment[f"start_{other}_score"],
                    "net_points": pf - pa, "points_for": pf, "points_against": pa,
                    "lineup": json.dumps(segment[side]), "opponent_lineup": json.dumps(segment[other]),
                    "bench_players": json.dumps(sorted(set(segment[side]) - own_starters)),
                    "opponent_starters": len(set(segment[other]) & opp_starters),
                    "source_start_row": segment["start_row"], "source_end_row": segment["end_row"],
                    "action_count": segment["actions"],
                    "start_team_score": segment[f"start_{side}_score"],
                    "start_opponent_score": segment[f"start_{other}_score"]})

        pending_period = None
        for row in rows:
            a, h = lineups(row)
            valid = valid_lineups(a, h)
            delta_a = int(row.away_score - previous_a_score)
            delta_h = int(row.home_score - previous_h_score)
            if current is None and pending_period == row.period:
                if not valid:
                    if delta_a or delta_h:
                        raise ValueError("Attempt to attribute points under an invalid lineup")
                    continue
                if row.remaining_seconds != period_length(row.period):
                    raise ValueError(f"Clock ran before a complete lineup in game {game_id}")
                current = new_segment(row, a, h)
                pending_period = None
                current["points_a"] += delta_a
                current["points_h"] += delta_h
                current["actions"] += row.event_type in {"shot", "turnover"}
                previous_a_score, previous_h_score = int(row.away_score), int(row.home_score)
                continue
            if current is None or row.period != current["period"]:
                emit(current)
                current = None
                if not valid:
                    # Period-boundary substitutions are logged before the new period's lineup
                    # is complete. They carry no time or points (validation quarantines games
                    # where they do), so the period's first segment starts at its first
                    # complete ten-player snapshot.
                    if delta_a or delta_h:
                        raise ValueError("Attempt to attribute points under an invalid lineup")
                    pending_period = row.period
                    continue
                current = new_segment(row, a, h)
            else:
                # The elapsed interval belongs to the preceding stable lineup, even if this row is a sub exit.
                current["end"] = int(row.remaining_seconds)
                if valid and (tuple(sorted(a)) != current["a"] or tuple(sorted(h)) != current["h"]):
                    current["end_row"] = int(row.source_row) - 1
                    emit(current)
                    current = new_segment(row, a, h)
            if not valid and (delta_a or delta_h):
                raise ValueError("Attempt to attribute points under an invalid lineup")
            current["points_a"] += delta_a
            current["points_h"] += delta_h
            current["actions"] += row.event_type in {"shot", "turnover"}
            current["end_row"] = int(row.source_row)
            previous_a_score, previous_h_score = int(row.away_score), int(row.home_score)
        emit(current)
        home_segments = [x for x in result[game_start_index:] if x["is_home"]]
        expected_seconds = sum(period_length(x) for x in range(1, int(rows[-1].period) + 1))
        actual_seconds = sum(x["duration_seconds"] for x in home_segments)
        scored_home = sum(x["points_for"] for x in home_segments)
        scored_away = sum(x["points_against"] for x in home_segments)
        conserved = actual_seconds == expected_seconds and scored_home == previous_h_score and scored_away == previous_a_score
        if not conserved:
            raise ValueError(f"Score/time conservation failed in {game_id}")
        audits.append({"game_id": game_id, "expected_seconds": expected_seconds,
                       "reconstructed_seconds": actual_seconds, "final_home_score": previous_h_score,
                       "reconstructed_home_points": scored_home, "final_away_score": previous_a_score,
                       "reconstructed_away_points": scored_away, "conserved": conserved})
    return pd.DataFrame(result), pd.DataFrame(audits)
