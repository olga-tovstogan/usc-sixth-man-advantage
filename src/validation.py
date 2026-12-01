"""Fail closed on ambiguous games; preserve source evidence for every exclusion."""

from collections import Counter
import math
import pandas as pd

from src.cleaning import LINEUP_A, LINEUP_H


LEGACY_SNAPSHOT_CODES = {"substitution_snapshot_disagreement", "unannounced_lineup_change"}


def lineups(row):
    a = tuple(getattr(row, col) for col in LINEUP_A)
    h = tuple(getattr(row, col) for col in LINEUP_H)
    return a, h


def valid_lineups(a, h):
    return (len(a) == len(h) == 5 and all(a) and all(h)
            and len(set(a)) == len(set(h)) == 5 and not set(a).intersection(h))


def period_length(period):
    return 720 if period <= 4 else 300


def validate_events(frame, season=""):
    issues, coverage_rows = [], []
    warnings = Counter()
    duplicate_keys = frame.duplicated(["game_id", "play_id"])
    warnings["repeated_game_play_keys_retained"] = int(duplicate_keys.sum())
    for game_id, game in frame.groupby("game_id", sort=False):
        rows = list(game.itertuples(index=False))
        first, last = rows[0], rows[-1]

        def issue(row, code, detail):
            # legacy (pre-2025-26) files: lineup snapshots, not sub fields, are the lineup record
            # (see src.cleaning); score/time conservation in reconstruction still guards every game
            if code in LEGACY_SNAPSHOT_CODES and getattr(row, "legacy", False):
                warnings["legacy_" + code] += 1
                return
            issues.append({"game_id": game_id, "source_row": int(row.source_row),
                           "code": code, "detail": detail})

        if not str(game_id).isdigit() or not game.game_id_raw.str.strip().str.isdigit().all():
            issue(first, "invalid_game_id", "Game identifier is not numeric text")
        numeric_cols = ["period", "remaining_seconds", "away_score", "home_score", "play_id"]
        malformed = game[numeric_cols].isna().any(axis=1) | game.date_parsed.isna()
        if malformed.any():
            for row in game.loc[malformed].itertuples(index=False):
                issue(row, "malformed_required_value", "Clock, period, score, play ID, or date could not be parsed")
            coverage_rows.append({"game_id": game_id, "opening": False, "terminal": False, "period_boundaries": False})
            continue
        integral = game[["period", "away_score", "home_score", "play_id"]].mod(1).eq(0).all(axis=1)
        if not integral.all():
            issue(first, "noninteger_required_value", "Period, scoreboard or play ID is noninteger")
            continue
        if game.date_parsed.nunique() != 1 or game.data_set.nunique() != 1:
            issue(first, "inconsistent_game_metadata", "Multiple dates or competition stages within game")
        a_teams, h_teams = set(game.away_team), set(game.home_team)
        if len(a_teams) != 1 or len(h_teams) != 1 or "" in a_teams | h_teams or a_teams == h_teams:
            issue(first, "ambiguous_team_identity", "Home/away team identity unavailable or inconsistent")
        opening = (first.period == 1 and first.remaining_seconds == 720 and first.event_type == "start of period"
                   and first.away_score == first.home_score == 0)
        legacy = bool(first.legacy) if hasattr(first, "legacy") else False
        # legacy files end on "end of period" (no "end of game" row)
        terminal = (last.event_type in ({"end of game", "end of period"} if legacy else {"end of game"})
                    and last.remaining_seconds == 0 and last.period >= 4)
        periods = sorted(game.period.unique())
        period_ok = periods == list(range(1, int(max(periods)) + 1)) and max(periods) >= 4
        for period, group in game.groupby("period", sort=False):
            starts = group.loc[group.event_type.eq("start of period")]
            ends = group.loc[group.event_type.eq("end of period")]
            period_ok = bool(period_ok and len(starts) == len(ends) == 1
                             and starts.iloc[0].remaining_seconds == period_length(period)
                             and ends.iloc[0].remaining_seconds == 0)
        coverage_rows.append({"game_id": game_id, "opening": bool(opening), "terminal": bool(terminal),
                              "period_boundaries": bool(period_ok), "periods": int(max(periods))})
        if not opening or not terminal or not period_ok:
            issue(first, "incomplete_game_boundaries", "Missing opening, terminal, or contiguous complete period boundaries")
        warnings["extra_end_of_game_rows"] += max(0, int(game.event_type.eq("end of game").sum()) - 1)
        prev = None
        batch = None
        for row in rows:
            a, h = lineups(row)
            valid = valid_lineups(a, h)
            if row.period < 1 or not 0 <= row.remaining_seconds <= period_length(row.period):
                issue(row, "invalid_clock", f"Period {row.period}, remaining {row.remaining_seconds}")
            if row.away_score < 0 or row.home_score < 0:
                issue(row, "negative_score", "Negative scoreboard value")
            if row.malformed_points:
                issue(row, "malformed_points", "Nonempty event points field could not be parsed")
            if not valid:
                if row.event_type == "substitution":
                    warnings["transient_invalid_substitution_snapshots"] += 1
                else:
                    issue(row, "invalid_lineup_snapshot", "Non-substitution row lacks ten distinct nonempty players")
            if prev is None:
                prev = row
                continue
            same_period = row.period == prev.period
            delta_a, delta_h = row.away_score - prev.away_score, row.home_score - prev.home_score
            if row.period < prev.period or (same_period and row.remaining_seconds > prev.remaining_seconds):
                issue(row, "clock_reversal", f"Previous row {prev.source_row}: {prev.remaining_time}; current {row.remaining_time}")
            if row.play_id < prev.play_id:
                warnings["decreasing_play_id_source_order_preserved"] += 1
            if delta_a < 0 or delta_h < 0 or delta_a + delta_h > 3 or (delta_a > 0 and delta_h > 0):
                issue(row, "inconsistent_score_delta", f"Away delta {delta_a}, home delta {delta_h}")
            if row.event_type in {"shot", "free throw", "heave"} and not math.isnan(row.points):
                if delta_a + delta_h != row.points:
                    issue(row, "points_score_disagreement", f"Event points {row.points}, scoreboard increase {delta_a + delta_h}")
            if delta_a + delta_h > 0 and row.team in {row.away_team, row.home_team}:
                if (delta_a > 0 and row.team != row.away_team) or (delta_h > 0 and row.team != row.home_team):
                    issue(row, "scoring_team_disagreement", "Scoring event team disagrees with scoreboard side")
            pa, ph = lineups(prev)
            if same_period and not valid_lineups(pa, ph):
                if row.remaining_seconds != prev.remaining_seconds:
                    issue(row, "time_during_incomplete_substitution", "Clock elapsed while previous snapshot was incomplete")
            if not valid and delta_a + delta_h:
                issue(row, "score_during_invalid_lineup", "Cannot attribute scoring to an incomplete snapshot")
            # Substitutions are checked per batch: consecutive substitution rows. The source
            # sometimes stamps the batch's final lineup on every row, so a row-by-row check
            # rejects valid games. Each exit must be on court before the batch (or have
            # entered within it), each entry must be off court, and the lineup after the
            # batch must equal the lineup before it with every exit and entry applied.
            # Batches that open a period are not checked: lineups may change freely there.
            if row.event_type == "substitution":
                if batch is None:
                    batch = {"checked": same_period, "a": set(pa) - {""}, "h": set(ph) - {""}}
                if batch["checked"]:
                    roster = (batch["a"] if row.team == row.away_team else
                              batch["h"] if row.team == row.home_team else None)
                    if roster is None or not (row.left or row.entered):
                        issue(row, "invalid_substitution_fields", "Missing substitution team or entered/left names")
                    else:
                        if row.left:
                            if row.left not in roster:
                                issue(row, "substitution_exit_not_on_court", row.left)
                            roster.discard(row.left)
                        if row.entered:
                            if row.entered in roster:
                                issue(row, "substitution_entry_already_on_court", row.entered)
                            roster.add(row.entered)
            else:
                if batch is not None:
                    if batch["checked"] and same_period and (
                            set(a) - {""} != batch["a"] or set(h) - {""} != batch["h"]):
                        issue(row, "substitution_snapshot_disagreement",
                              "Entered/left fields do not explain the lineup after the substitution batch")
                    batch = None
                elif same_period and row.event_type != "start of period":
                    if set(a) != set(pa) or set(h) != set(ph):
                        issue(row, "unannounced_lineup_change", "Lineup changed without a substitution or period boundary")
            prev = row
    quarantined = set(item["game_id"] for item in issues)
    parsed_dates = frame.date_parsed.dropna()
    coverage = {"season": season, "games": int(frame.game_id.nunique()),
                "date_min": str(parsed_dates.min()) if len(parsed_dates) else None,
                "date_max": str(parsed_dates.max()) if len(parsed_dates) else None,
                "data_sets": {str(k): int(v) for k, v in frame.groupby("data_set").game_id.nunique().items()},
                "all_games_have_opening_and_terminal_events": all(x["opening"] and x["terminal"] for x in coverage_rows),
                "all_period_boundaries_present": all(x["period_boundaries"] for x in coverage_rows),
                "period_count_distribution": dict(Counter(str(x.get("periods", "invalid")) for x in coverage_rows)),
                "evidence_limit": "Internal coverage of supplied games only; no external schedule was consulted or inferred."}
    coverage["internally_complete"] = bool(coverage["all_games_have_opening_and_terminal_events"]
                                           and coverage["all_period_boundaries_present"]
                                           and len(coverage_rows) == coverage["games"])
    report = {"games_total": coverage["games"], "games_accepted": coverage["games"] - len(quarantined),
              "games_quarantined": len(quarantined), "quarantine_reasons": dict(Counter(x["code"] for x in issues)),
              "warnings": dict(warnings), "event_order": "source_row; repeated play IDs retained",
              "raw_rows": len(frame), "accepted_rows": int((~frame.game_id.isin(quarantined)).sum())}
    return coverage, report, pd.DataFrame(issues, columns=["game_id", "source_row", "code", "detail"])
