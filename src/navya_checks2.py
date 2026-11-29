"""Second round of checks on the headline metric (adds keys to deploy/<season>/navya/checks.json).

4. Box scores: does raw plus-minus (net points per 12 with the reserve on court, no context) predict the
   second half as well as our measure? Same Jan split as the backtest.
5. Robustness: main finding and backtest under other close-game thresholds and stricter minutes cutoffs.
A. Teammate quality: adjust each reserve stretch for how good the four teammates were; does it move
   rankings or improve stability?
B. Ahead vs behind: is a reserve's gap between leading and trailing minutes repeatable?
C. Fatigue: does impact fade the longer a reserve has been on court in one stint?

Only supplied 2025-26 play-by-play outputs are used.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.navya_checks import boot_diff, rate

PRIOR = 480.0


def summary(df, hl=1.5, min_min=30.0, min_games=5, prior=PRIOR, excess="excess_adj"):
    d = df.assign(lm=df.leverage * df.minutes, lex=df.leverage * df[excess],
                  hl_min=df.minutes.where(df.leverage >= hl, 0.0))
    g = d.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), lex=("lex", "sum"),
                                         hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact"] = 12 * g.lex / (g.lm + prior)
    g["trust"] = g.hl_min / g.minutes
    g = g[(g.minutes >= min_min) & (g.games >= min_games)].copy()
    cut = g.trust.median()
    good, trusted = g.impact > 0, g.trust >= cut
    g["quadrant"] = np.select([good & trusted, good & ~trusted, ~good & trusted],
                              ["keep", "play_more", "rethink"], "fine")
    return g


def raw_pm(df, min_min, min_games):
    g = df.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), net=("net_points", "sum"),
                                         games=("game_id", "nunique")).reset_index()
    g["pm"] = 12 * g.net / g.minutes
    return g[(g.minutes >= min_min) & (g.games >= min_games)]


def close_gap(h2, labels, hl, outcome="lev"):
    """Second-half close-game rate: minutes to first-half play_more minus minutes to rethink."""
    c = h2[h2.leverage >= hl]
    a = c.merge(labels[labels.quadrant == "play_more"][["team", "player"]], on=["team", "player"])
    b = c.merge(labels[labels.quadrant == "rethink"][["team", "player"]], on=["team", "player"])
    if outcome == "raw":
        f = lambda d: 12 * d.net_points.sum() / d.minutes.sum() if len(d) else np.nan  # noqa: E731
        return float(f(a) - f(b))
    return float(rate(a, 0) - rate(b, 0)), boot_diff(a, b)


def halves(df):
    reg = df[~df.data_set.str.contains("Playoffs|Play-In")]
    mid = pd.to_datetime(reg.drop_duplicates("game_id").date).median()
    return reg[pd.to_datetime(reg.date) <= mid], reg[pd.to_datetime(reg.date) > mid]


def alternating_halves(df):
    order = df.drop_duplicates(["team", "game_id"])[["team", "game_id", "date"]].sort_values("date")
    order["k"] = order.groupby("team").cumcount() % 2
    d = df.merge(order[["team", "game_id", "k"]], on=["team", "game_id"])
    return d[d.k == 0], d[d.k == 1]


def split_r(df, col="impact", **kw):
    a, b = alternating_halves(df)
    m = summary(a, min_min=60, min_games=5, **kw).merge(summary(b, min_min=60, min_games=5, **kw),
                                                      on=["team", "player"])
    return float(m[f"{col}_x"].corr(m[f"{col}_y"])), int(len(m))


def run(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    src, dst = Path(processed_root) / season, Path(deploy_root) / season / "navya"
    s = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str},
                    usecols=["team", "player", "game_id", "date", "data_set", "period", "start_remaining_seconds",
                             "end_remaining_seconds", "minutes", "matched", "excess_adj", "leverage",
                             "net_points", "entry_margin", "lineup"])
    s = s[s.minutes > 0]
    roles = pd.read_csv(dst / "roles.csv")
    s = s.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])
    allm = s  # all minutes, for raw plus-minus
    s = s[s.matched]
    out = json.loads((dst / "checks.json").read_text())

    # ---- 4. Raw plus-minus vs our measure ----
    h1, h2 = halves(s)
    a1, a2 = halves(allm)
    ours1, ours2 = summary(h1, min_min=20, min_games=4), summary(h2, min_min=20, min_games=4)
    pm1, pm2 = raw_pm(a1, 20, 4), raw_pm(a2, 20, 4)
    m = ours1[["team", "player", "impact", "trust"]].merge(pm1[["team", "player", "pm"]], on=["team", "player"]) \
        .merge(ours2[["team", "player", "impact"]], on=["team", "player"], suffixes=("_h1", "_h2")) \
        .merge(pm2[["team", "player", "pm"]], on=["team", "player"], suffixes=("_h1", "_h2"))
    # label the first half with raw plus-minus instead of our measure, same trust split
    pm_lab = ours1[["team", "player", "trust"]].merge(pm1[["team", "player", "pm"]], on=["team", "player"])
    cut = pm_lab.trust.median()
    pm_lab["quadrant"] = np.select([(pm_lab.pm > 0) & (pm_lab.trust < cut), (pm_lab.pm <= 0) & (pm_lab.trust >= cut)],
                                   ["play_more", "rethink"], "other")
    full_o, full_p = summary(s), raw_pm(allm, 30, 5)
    f = full_o.merge(full_p, on=["team", "player"])
    ours_gap, ours_ci = close_gap(h2, ours1, 1.5)
    pm_gap, pm_ci = close_gap(h2, pm_lab, 1.5)
    out["box_score"] = {
        "players": int(len(m)),
        "ours_predicts_ours": float(m.impact_h1.corr(m.impact_h2)),
        "pm_predicts_ours": float(m.pm_h1.corr(m.impact_h2)),
        "ours_predicts_pm": float(m.impact_h1.corr(m.pm_h2)),
        "pm_predicts_pm": float(m.pm_h1.corr(m.pm_h2)),
        "ours_close_gap": ours_gap, "ours_close_ci": ours_ci,
        "pm_close_gap": pm_gap, "pm_close_ci": pm_ci,
        "ours_close_gap_raw_outcome": close_gap(h2, ours1, 1.5, "raw"),
        "pm_close_gap_raw_outcome": close_gap(h2, pm_lab, 1.5, "raw"),
        "season_players": int(len(f)),
        "season_rank_corr": float(f.impact.rank().corr(f.pm.rank())),
        "season_sign_disagree": int(((f.impact > 0) != (f.pm > 0)).sum()),
        "pm_trust_corr": float(f.pm.corr(f.trust)),
    }

    # ---- 5. Robustness ----
    rob = []
    for hl in [1.25, 1.5, 2.0]:
        for mm, mg in [(30, 5), (60, 10), (120, 15)]:
            g = summary(s, hl=hl, min_min=mm, min_games=mg)
            l1 = summary(h1, hl=hl, min_min=mm * 2 / 3, min_games=max(4, mg // 2))
            gap, ci = close_gap(h2, l1, hl)
            b2 = summary(h2, hl=hl, min_min=mm * 2 / 3, min_games=max(4, mg // 2))
            mm_ = l1.merge(b2, on=["team", "player"], suffixes=("_1", "_2"))
            rob.append({"close_threshold": hl, "min_minutes": mm, "min_games": mg, "players": int(len(g)),
                        "trust_impact_corr": float(g.impact.corr(g.trust)),
                        "play_more": int((g.quadrant == "play_more").sum()),
                        "rethink": int((g.quadrant == "rethink").sum()),
                        "backtest_players": int(len(mm_)),
                        "metric_vs_h2": float(mm_.impact_1.corr(mm_.impact_2)),
                        "coach_trust_vs_h2": float(mm_.trust_1.corr(mm_.impact_2)),
                        "close_gap": gap, "close_gap_lo": ci[0], "close_gap_hi": ci[1]})
    out["robustness"] = rob

    # ---- A. Teammate quality ----
    every = pd.read_csv(src / "segments.csv", usecols=["team", "lineup", "net_points", "duration_seconds"])
    every = every[every.duration_seconds > 0]
    on = every.assign(p=every.lineup.map(json.loads)).explode("p")
    rating = on.groupby(["team", "p"]).agg(net=("net_points", "sum"), sec=("duration_seconds", "sum"))
    rating = (rating.net / (rating.sec / 60) * 12).rename("r")  # raw on-court +/- per 12
    rmap = rating.to_dict()
    lu = s.lineup.map(json.loads)
    s["tq"] = [np.mean([rmap.get((t, q), 0.0) for q in l if q != p]) for t, p, l in zip(s.team, s.player, lu)]
    s["tq_c"] = s.tq - s.groupby("team").tq.transform(lambda x: np.average(x, weights=s.loc[x.index, "minutes"]))
    y = s.excess_adj / s.minutes
    beta = float(np.polyfit(s.tq_c, y, 1, w=np.sqrt(s.minutes))[0])
    s["excess_tq"] = s.excess_adj - beta * s.tq_c * s.minutes / 12
    base, adj = summary(s), summary(s, excess="excess_tq")
    j = base.merge(adj, on=["team", "player"], suffixes=("", "_tq"))
    h1t, h2t = halves(s)
    b1, b2 = summary(h1t, min_min=20, min_games=4, excess="excess_tq"), summary(h2t, min_min=20, min_games=4,
                                                                                excess="excess_tq")
    bt_tq = b1.merge(b2, on=["team", "player"])
    gap_tq, ci_tq = close_gap(h2t.assign(excess_adj=h2t.excess_tq), b1, 1.5)
    out["teammates"] = {
        "beta_per_point": beta,
        "rank_corr": float(j.impact.rank().corr(j.impact_tq.rank())),
        "quadrant_changes": int((j.quadrant != j.quadrant_tq).sum()), "players": int(len(j)),
        "trust_impact_corr_tq": float(j.impact_tq.corr(j.trust)),
        "split_half_r": split_r(s)[0], "split_half_r_tq": split_r(s, excess="excess_tq")[0],
        "metric_vs_h2_tq": float(bt_tq.impact_x.corr(bt_tq.impact_y)),
        "close_gap_tq": gap_tq, "close_gap_tq_ci": ci_tq,
    }

    # ---- B. Ahead vs behind ----
    def lead_gap(df):
        a = df[df.entry_margin > 0]
        b = df[df.entry_margin < 0]
        ga = summary(a, min_min=20, min_games=4)
        gb = summary(b, min_min=20, min_games=4)
        x = ga.merge(gb, on=["team", "player"], suffixes=("_ahead", "_behind"))
        x["gap"] = x.impact_ahead - x.impact_behind
        return x
    p1, p2 = alternating_halves(s)
    lg = lead_gap(p1).merge(lead_gap(p2), on=["team", "player"])
    out["ahead_behind"] = {"players": int(len(lg)), "gap_half_r": float(lg.gap_x.corr(lg.gap_y)),
                           "ahead_rate": float(rate(s[s.entry_margin > 0], 0)),
                           "behind_rate": float(rate(s[s.entry_margin < 0], 0))}

    # ---- C. Fatigue within a stint ----
    t = allm.sort_values(["team", "game_id", "player", "period", "start_remaining_seconds"],
                      ascending=[True, True, True, True, False]).copy()
    prev_end = t.groupby(["team", "game_id", "player", "period"]).end_remaining_seconds.shift()
    t["new"] = prev_end.isna() | (prev_end != t.start_remaining_seconds)
    t["stint"] = t.new.cumsum()
    t["into"] = t.groupby("stint").minutes.cumsum() - t.minutes  # minutes already played in this stint
    stint_len = t.groupby("stint").minutes.sum()
    t = t[t.matched]
    bins = [(0, 2), (2, 4), (4, 6), (6, 99)]
    fat = []
    for lo, hi in bins:
        d = t[(t.into >= lo) & (t.into < hi)]
        fat.append({"from": lo, "to": hi, "minutes": float(d.minutes.sum()), "rate": float(rate(d, 0))})
    late, early = t[t.into >= 4], t[t.into < 4]
    out["fatigue"] = {"bins": fat, "late_minus_early": float(rate(late, 0) - rate(early, 0)),
                      "ci": boot_diff(late, early),
                      "median_stint": float(stint_len.median())}
    (dst / "checks.json").write_text(json.dumps(out, indent=2))
    return {k: out[k] for k in ["box_score", "robustness", "teammates", "ahead_behind", "fatigue"]}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
