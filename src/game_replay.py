"""Game replay: re-run the close games of 2025-26 and score every bench substitution.

For a set of the season's most dramatic close games this builds, from the supplied
play-by-play only:

timeline.csv.gz  one row per score change (plus period edges): elapsed seconds, score,
                 home win chance from the in-season win-probability grid.
subs.csv         one row per reserve check-in (garbage time excluded): who the coach sent
                 in, who our tool would have sent in from the reserves on the bench at that
                 moment, and the win-chance difference over one typical stint.
games.csv        one row per game: teams, final score, date, drama measures, and how often
                 the coach's choice matched ours.

Honesty rules (kept in the page copy too):
- Rankings are leave-one-game-out: a substitute's record never includes the replayed game.
- "Our pick" uses the same measure and thresholds as the in-game card (pages/1_Bench_trust.py):
  leverage-weighted, opponent-adjusted lift, shrunk toward zero (480-minute prior), at least
  15 matched minutes in 3+ games in that kind of moment, widening the moment if too thin.
- The win-chance difference is a model estimate over one 4.3-minute stint, not an observed
  result; association, not proof that a different player would have changed the game.

Run: python -m src.game_replay
"""

from pathlib import Path

import numpy as np
import pandas as pd

from src.cleaning import clean_events
from src.decision_value import STINT_MINUTES, moment_bands, wp_gain
from src.loading import load_events, season_path
from src.metrics import summarize
from src.sub_reasons import _elapsed, tag_substitutions
from src.win_prob import _lookup, game_seconds_remaining

PRIOR, MOMENT_MIN, MOMENT_GAMES = 480.0, 15.0, 3
EDGE = 0.5  # points per 12 minutes: below this, two substitutes are treated as equal
LINEUP_A, LINEUP_H = [f"a{i}" for i in range(1, 6)], [f"h{i}" for i in range(1, 6)]
VERDICTS = ("match", "ours", "no_edge", "no_read")


def drama(timeline):
    """Per-game drama measures from a game's timeline (home perspective)."""
    t = timeline.sort_values("elapsed")
    margin = t.home_score - t.away_score
    sign = np.sign(margin)
    nonzero = sign[sign != 0]
    lead_changes = int((nonzero.diff().abs() == 2).sum())
    late = t[t.elapsed.between(2160, 2880)]  # 4th quarter (overtime counts separately)
    late_swing = float(late.wp_home.diff().abs().sum()) if len(late) > 1 else 0.0
    final = t.iloc[-1]
    return {"lead_changes": lead_changes, "late_swing": round(late_swing, 4),
            "final_margin": int(abs(final.home_score - final.away_score)),
            "overtime": bool(t.elapsed.max() > 2880)}


def game_timeline(game, grid):
    """Score changes and period edges for one cleaned game, with the home win chance."""
    g = game[["period", "remaining_seconds", "away_score", "home_score"]].dropna().copy()
    g["elapsed"] = _elapsed(g.period.astype(int), g.remaining_seconds)
    g = g.sort_values("elapsed", kind="stable")
    change = g[["away_score", "home_score"]].diff().abs().sum(axis=1).ne(0)
    edge = g.period.ne(g.period.shift()) | g.period.ne(g.period.shift(-1))
    g = g[change | edge].drop_duplicates(["elapsed", "away_score", "home_score"], keep="last")
    secs = game_seconds_remaining(g.period.astype(int), g.remaining_seconds)
    g["wp_home"] = _lookup(grid, g.home_score - g.away_score, secs)["wp_home"].to_numpy()
    # the final row: the game is decided
    last = g.iloc[[-1]].copy()
    last["wp_home"] = float(last.home_score.iloc[0] > last.away_score.iloc[0])
    g = pd.concat([g.iloc[:-1], last])
    return g[["elapsed", "period", "remaining_seconds", "away_score", "home_score", "wp_home"]].astype(
        {"period": int, "away_score": int, "home_score": int})


def rank(moments, team, game_id, phase, band, opp_band):
    """Leave-one-game-out ranking of a team's reserves for this kind of moment, widening if thin."""
    sel = moments[(moments.team == team) & (moments.game_id != game_id)]
    tries = [([("phase", phase), ("margin_band", [band]), ("opponent_starter_band", [opp_band])], "exact"),
             ([("phase", phase), ("margin_band", [band])], "any opponent lineup"),
             ([("margin_band", [band])], "any time"),
             ([], "all bench minutes")]
    for filters, scope in tries:
        s = sel
        for col, values in filters:
            s = s[s[col].isin(values)]
        if s.empty:
            continue
        r = summarize(s.assign(excess_points=s.excess_adj.astype(float), minutes=s.minutes.astype(float),
                               matched=True, segment_id=s.index.astype(str)),
                      prior_minutes=PRIOR, min_minutes=MOMENT_MIN, min_games=MOMENT_GAMES,
                      bootstrap_repetitions=0)
        r = r[r.eligible & r.leverage_lift.notna()]
        if not r.empty:
            return r.set_index("player").leverage_lift.sort_values(ascending=False), scope
    return pd.Series(dtype=float), "none"


def judge(coach, ranked, available, rethink=frozenset()):
    """Verdict for one check-in. ranked: player -> lift; available: reserves the coach could have sent.

    rethink: the team's reserves flagged "Rethink close-game minutes" for the season. Same rule as the
    in-game card: they are never our pick, and a coach sending one in never counts as a match.
    """
    pool = ranked[ranked.index.isin(set(available) | {coach})]
    if pool.empty:
        return "no_read", None, np.nan, np.nan
    coach_lift = float(pool[coach]) if coach in pool.index else np.nan
    ok = pool[~pool.index.isin(rethink)]
    if ok.empty or float(ok.iloc[0]) < EDGE:
        return "no_edge", None, coach_lift, np.nan
    best_player, best = ok.index[0], float(ok.iloc[0])
    if best_player == coach or (coach not in rethink and np.isfinite(coach_lift) and best - coach_lift < EDGE):
        return "match", coach, coach_lift, 0.0
    if not np.isfinite(coach_lift):
        return "no_read", best_player, coach_lift, np.nan
    return "ours", best_player, coach_lift, max(best - coach_lift, 0.0)


def rethink_players(nav):
    """(team, player) pairs labelled "Rethink close-game minutes" in the season view (pages/1_Bench_trust.py)."""
    ex = pd.read_csv(nav / "exposures.csv.gz")
    roles = pd.read_csv(nav / "roles.csv")
    ex = ex.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])
    ex = ex.assign(hl_min=ex.minutes.where(ex.hl, 0.0))
    g = ex.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), le=("le", "sum"),
                                          hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact"] = 12 * g["le"] / (g["lm"] + PRIOR)
    g["trust"] = g.hl_min / g.minutes
    g = g[(g.minutes >= 30) & (g.games >= 5)]
    flagged = g[(g.impact <= 0) & (g.trust >= g.trust.median())]
    return set(zip(flagged.team, flagged.player))


def score_subs(game, moments, grid, rethink=frozenset()):
    """Every reserve check-in of one game (excluding garbage time), scored against our pick."""
    subs = tag_substitutions(game, grid)
    subs = subs[subs.in_is_bench & ~subs.garbage_time]
    if subs.empty:
        return pd.DataFrame()
    first = game.iloc[0]
    starters = set(first[LINEUP_A + LINEUP_H])
    game_id = first.game_id
    rows_by_source = game.set_index("source_row")
    roster = {first.away_team: set(game[LINEUP_A].to_numpy().ravel()) - {""},
              first.home_team: set(game[LINEUP_H].to_numpy().ravel()) - {""}}
    batch = subs.groupby(["team", "period", "remaining_seconds"])
    batch_in = batch.player_in.agg(set).to_dict()
    batch_out = batch.player_out.agg(set).to_dict()
    out = []
    cache = {}
    for s in subs.itertuples():
        home = s.team == first.home_team
        row = rows_by_source.loc[s.in_row]
        own = set(row[LINEUP_H if home else LINEUP_A])
        opp = set(row[LINEUP_A if home else LINEUP_H])
        # reserves on the bench at this moment (plus the player who went in)
        # (players swapped at the same stoppage are neither options nor replacements for each other)
        stop = (s.team, s.period, s.remaining_seconds)
        available = (roster[s.team] - own - starters - batch_in[stop] - batch_out[stop]) | {s.player_in}
        secs = float(game_seconds_remaining(np.array([s.period]), np.array([s.remaining_seconds]))[0])
        minutes_left = secs / 60
        phase, band = moment_bands(minutes_left, s.margin)
        phase = ["OT"] if s.period > 4 else phase
        opp_band = "3–5 starters" if len(opp & starters) >= 3 else "0–2 starters"
        key = (s.team, tuple(phase), band, opp_band)
        if key not in cache:
            cache[key] = rank(moments, s.team, game_id, phase, band, opp_band)
        ranked, scope = cache[key]
        team_rethink = {p for t, p in rethink if t == s.team}
        verdict, pick, coach_lift, gap = judge(s.player_in, ranked, available, team_rethink)
        wp_now, dwp = np.nan, np.nan
        if verdict == "ours":
            wp_now, dwp, _ = wp_gain(grid, s.margin, secs, gap)
        out.append({
            "game_id": game_id, "team": s.team, "elapsed": int(_elapsed(np.array([s.period]),
                                                                         np.array([s.remaining_seconds]))[0]),
            "period": int(s.period), "remaining_seconds": float(s.remaining_seconds),
            "margin": int(s.margin), "player_in": s.player_in, "player_out": s.player_out,
            "reason": s.reason, "leverage": round(float(s.leverage), 3), "verdict": verdict,
            "our_pick": pick, "coach_lift": round(coach_lift, 2) if np.isfinite(coach_lift) else np.nan,
            "pick_lift": round(float(ranked[pick]), 2) if pick is not None else np.nan,
            "gap_per_12": round(gap, 2) if np.isfinite(gap) else np.nan,
            "wp_diff": round(float(dwp), 4) if np.isfinite(dwp) else np.nan, "scope": scope,
            "coach_rethink": s.player_in in team_rethink,
            "bench_options": int(len(ranked[ranked.index.isin(available)])),
        })
    return pd.DataFrame(out)


def build(season="2025-2026", raw_root="data/raw", deploy_root="deploy", n_games=40):
    root = Path(deploy_root) / season
    nav, dst = root / "navya", root / "replay"
    dst.mkdir(parents=True, exist_ok=True)
    grid = pd.read_csv(nav / "win_prob_grid.csv.gz")
    moments = pd.read_parquet(nav / "moments.parquet")
    rethink = rethink_players(nav)
    events = clean_events(load_events(season_path(season, raw_root)))
    events = events[events.game_id.isin(set(moments.game_id))]  # games that passed validation
    events = events[events.data_set.str.contains("Regular Season|Playoffs|Play-In|Tournament", na=False)]

    games, timelines = [], []
    for game_id, g in events.groupby("game_id", sort=True):
        t = game_timeline(g, grid)
        if t.empty:
            continue
        f = g.iloc[0]
        info = {"game_id": game_id, "date": f.date_parsed, "data_set": f.data_set,
                "away_team": f.away_team, "home_team": f.home_team,
                "away_score": int(t.away_score.iloc[-1]), "home_score": int(t.home_score.iloc[-1]), **drama(t)}
        games.append(info)
        timelines.append(t.assign(game_id=game_id))
    games = pd.DataFrame(games)
    close = games[games.final_margin <= 5].copy()
    close["drama"] = close.late_swing + 0.05 * close.lead_changes + 0.5 * close.overtime
    picked = close.sort_values(["drama", "game_id"], ascending=[False, True]).head(n_games)

    keep = set(picked.game_id)
    timeline = pd.concat(timelines)
    timeline = timeline[timeline.game_id.isin(keep)]
    subs = pd.concat([score_subs(g, moments, grid, rethink) for gid, g in events.groupby("game_id", sort=True)
                      if gid in keep], ignore_index=True)
    tally = subs.groupby("game_id").verdict.value_counts().unstack(fill_value=0).reindex(
        columns=list(VERDICTS), fill_value=0)
    picked = picked.join(tally, on="game_id").fillna({v: 0 for v in VERDICTS})
    picked["wp_left"] = picked.game_id.map(subs.groupby("game_id").wp_diff.sum()).fillna(0).round(4)

    picked.drop(columns="drama").to_csv(dst / "games.csv", index=False)
    timeline[["game_id", "elapsed", "period", "remaining_seconds", "away_score", "home_score", "wp_home"]].round(
        {"wp_home": 4}).to_csv(dst / "timeline.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    subs.to_csv(dst / "subs.csv", index=False)
    return picked, timeline, subs


if __name__ == "__main__":
    g, t, s = build()
    print(f"{len(g)} games, {len(t)} timeline rows, {len(s)} reserve check-ins")
    print(s.verdict.value_counts().to_string())
