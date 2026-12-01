"""Multi-season checks (organizers allow every supplied season; no external data).

1. Win-probability model: does training on earlier supplied seasons beat the
   single-season cross-fit on the same 2025-26 game states? Reports Brier and log
   loss overall and in close late-game states (last 5 minutes, margin <= 5), where
   leverage is decided.
2. Season-to-season repeatability of the bench lift and trust labels: the same
   reserve's 2024-25 result against their 2025-26 result, both scored with the
   same win-probability grid.

Output: data/processed/multi_season.json (copied to deploy by src.export_navya).
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, log_loss

from src.navya_checks import MIN_GAMES, MIN_MIN, boot_diff, per_player, quadrants, rate
from src.usage import HIGH_LEVERAGE
from src.win_prob import fit, load_states, predict


def _scores(p, y, mask=None):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    if mask is not None:
        p, y = p[mask], y[mask]
    return {"n_states": int(len(y)), "brier": float(brier_score_loss(y, p)), "log_loss": float(log_loss(y, p))}


def _calibration_gap(p, y, bins=10):
    """Largest |predicted - observed| win rate across probability deciles."""
    frame = pd.DataFrame({"p": p, "y": y})
    g = frame.groupby(pd.cut(frame.p, np.linspace(0, 1, bins + 1), include_lowest=True), observed=True).mean()
    return float((g.p - g.y).abs().max())


def compare_win_prob(raw_dir, test="2025-2026", windows=(1, 3, 5, 10, 23), seed=0):
    raw_dir = Path(raw_dir)
    test_states = load_states(raw_dir / f"{test}_combined_stats.csv")
    y = test_states.home_win.to_numpy()
    close = ((test_states.seconds <= 300) & (test_states.margin.abs() <= 5)).to_numpy()
    first = int(test[:4])
    out = {"test_season": test, "subsets": {"all": "every distinct 2025-26 game state",
                                           "close_late": "last 5 minutes of regulation, margin within 5"}}
    # single-season baseline: 2-fold game cross-fit (what the dashboard uses today)
    games = test_states.game_id.drop_duplicates().sample(frac=1, random_state=seed)
    in_a = test_states.game_id.isin(set(games.iloc[::2])).to_numpy()
    p = np.empty(len(y))
    for fold in (in_a, ~in_a):
        tr = test_states[~fold]
        p[fold] = predict(fit(tr), test_states.margin[fold], test_states.seconds[fold])
    rows = [{"model": "2025-26 only (2-fold cross-fit)", "train_seasons": 1, "n_train_states": int(len(test_states) / 2),
             "all": _scores(p, y), "close_late": _scores(p, y, close), "max_calibration_gap": _calibration_gap(p, y)}]
    cache = {}
    for k in windows:
        seasons = [f"{s}-{s + 1}" for s in range(first - k, first) if s >= 2002]
        for s in seasons:
            if s not in cache:
                cache[s] = load_states(raw_dir / f"{s}_combined_stats.csv")
        train = pd.concat([cache[s] for s in seasons])
        p = predict(fit(train), test_states.margin, test_states.seconds)
        rows.append({"model": f"{seasons[0][:4]}-{seasons[-1][-2:]} ({len(seasons)} past seasons)",
                     "train_seasons": len(seasons), "n_train_states": int(len(train)),
                     "all": _scores(p, y), "close_late": _scores(p, y, close), "max_calibration_gap": _calibration_gap(p, y)})
        print(rows[-1]["model"], rows[-1]["all"], rows[-1]["close_late"], flush=True)
    out["models"] = rows
    return out


COLUMNS = ["team", "player", "game_id", "data_set", "minutes", "matched", "excess_adj", "leverage"]


def season_frame(processed_root, season):
    """Matched bench exposures of regular substitutes (bench in >= half their games), as in src.navya_checks."""
    src = Path(processed_root) / season
    s = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str}, usecols=COLUMNS)
    s = s[s.matched & (s.minutes > 0)]
    seg = pd.read_csv(src / "segments.csv", usecols=["team", "game_id", "lineup", "bench_players"], dtype={"game_id": str})
    played = seg.assign(p=seg.lineup.map(json.loads)).explode("p").drop_duplicates(["team", "game_id", "p"])
    bench = seg.assign(p=seg.bench_players.map(json.loads)).explode("p").dropna().drop_duplicates(["team", "game_id", "p"])
    share = (bench.groupby(["team", "p"]).size() / played.groupby(["team", "p"]).size()).fillna(0)
    keep = share[share >= 0.5].rename_axis(["team", "player"]).reset_index()[["team", "player"]]
    return s.merge(keep, on=["team", "player"])


def season_to_season(prev, cur, same_team=False):
    """Label reserves on the whole previous season; check the next season (as the half-season backtest does).

    Players are matched by name; with same_team=False a reserve who changed teams is compared across teams
    (minutes pooled over his teams in each season)."""
    keys = ["team", "player"] if same_team else ["player"]
    if not same_team:
        prev, cur = prev.assign(team="all"), cur.assign(team="all")
    a = quadrants(per_player(prev, MIN_MIN, MIN_GAMES))
    b = per_player(cur, MIN_MIN, MIN_GAMES)
    m = a.merge(b[keys + ["impact", "trust"]], on=keys, suffixes=("_prev", "_cur"))
    out = {"players": int(len(m)), "metric_vs_next": float(m.impact_prev.corr(m.impact_cur)),
           "coach_trust_vs_next": float(m.trust_prev.corr(m.impact_cur)),
           "metric_vs_next_spearman": float(m.impact_prev.rank().corr(m.impact_cur.rank())),
           "sign_agreement": float((np.sign(m.impact_prev) == np.sign(m.impact_cur)).mean())}
    # same labels next season? (labels re-cut on the next season's own trust median)
    b_lab = quadrants(b.copy())
    lab = a[keys + ["quadrant"]].merge(b_lab[keys + ["quadrant"]], on=keys, suffixes=("_prev", "_cur"))
    pa, pb = lab.quadrant_prev.value_counts(normalize=True), lab.quadrant_cur.value_counts(normalize=True)
    out["same_label"] = float((lab.quadrant_prev == lab.quadrant_cur).mean())
    out["same_label_by_chance"] = float(sum(pa.get(k, 0) * pb.get(k, 0) for k in pa.index))
    # close-game minutes next season: did last season's 'play more' beat last season's 'rethink'?
    hl = cur[cur.leverage >= HIGH_LEVERAGE]
    groups = {q: hl.merge(a[a.quadrant == q][keys], on=keys) for q in ("play_more", "rethink")}
    for q, d in groups.items():
        out[f"{q}_players"] = int((a.quadrant == q).sum())
        out[f"{q}_next_close_minutes"] = float(d.minutes.sum())
        out[f"{q}_next_close_rate"] = float(rate(d, 0))
    out["close_diff_lo"], out["close_diff_hi"] = boot_diff(groups["play_more"], groups["rethink"])
    return out


def team_measures(s):
    """Per team (>= 4 regular substitutes): does the coach's close-game trust track help?

    alloc_r: corr of impact and close-game share across the team's reserves; tilt: close-minute-weighted
    minus all-minute-weighted impact; rethink_close_share: share of close bench minutes to 'rethink' reserves."""
    g = quadrants(per_player(s, MIN_MIN, MIN_GAMES))
    rows = {t: {"alloc_r": x.impact.corr(x.trust),
                "tilt": np.average(x.impact, weights=x.hl_min) - np.average(x.impact, weights=x.minutes),
                "rethink_close_share": x.hl_min[x.quadrant == "rethink"].sum() / x.hl_min.sum()}
            for t, x in g.groupby("team") if len(x) >= 4}
    return pd.DataFrame(rows).T.astype(float)


def team_persistence(frames):
    """Season-to-season correlation of each team's measure across the 30 teams (no coach data, so no coach split)."""
    seasons = sorted(frames)
    t = {y: team_measures(frames[y]) for y in seasons}
    out = {f"{a}:{b}": {c: float(t[a][c].corr(t[b][c])) for c in t[a].columns}
           for a, b in zip(seasons, seasons[1:])}
    # league-wide each season: does close-game trust track help across all regular substitutes?
    league = {y: per_player(frames[y], MIN_MIN, MIN_GAMES) for y in seasons}
    out["league_trust_vs_help"] = {y: {"r": float(g.impact.corr(g.trust)), "reserves": int(len(g))}
                                   for y, g in league.items()}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw-dir", default="data/raw/data")
    ap.add_argument("--out", default="data/processed/multi_season.json")
    ap.add_argument("--skip-wp", action="store_true")
    ap.add_argument("--processed-root", default="data/processed")
    ap.add_argument("--pairs", nargs="*", default=[], help="prev:cur season pairs, e.g. 2024-2025:2025-2026")
    args = ap.parse_args()
    report = json.loads(Path(args.out).read_text()) if Path(args.out).exists() else {}
    if not args.skip_wp:
        report["win_prob"] = compare_win_prob(args.raw_dir)
    for pair in args.pairs:
        prev, cur = pair.split(":")
        a, b = season_frame(args.processed_root, prev), season_frame(args.processed_root, cur)
        report.setdefault("season_to_season", {})[pair] = {
            "any_team": season_to_season(a, b), "same_team": season_to_season(a, b, same_team=True)}
        print(pair, json.dumps(report["season_to_season"][pair], indent=1), flush=True)
    if args.pairs:
        seasons = sorted({s for pair in args.pairs for s in pair.split(":")})
        report["team_persistence"] = team_persistence({y: season_frame(args.processed_root, y) for y in seasons})
        print(json.dumps(report["team_persistence"], indent=1))
    Path(args.out).write_text(json.dumps(report, indent=2))
