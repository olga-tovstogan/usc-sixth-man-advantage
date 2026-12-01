"""Which prior-season signal of a regular substitute predicts next season's close-game impact?

Candidates: headline impact, unweighted lift, lift vs 3+ opposing starters, raw on-court offense and defense
vs team average, raw plus-minus, bench minutes, close-game rate itself; plus a 2023-25 pool -> 2025-26.
Result (2026-12-01): none does (|r| <= 0.13, n 134-150); see docs/findings_navya.md. Not used on the dashboard.
Run: python -m src.carryover
"""
import json
import numpy as np, pandas as pd
from pathlib import Path
from src.usage import HIGH_LEVERAGE
COLS = ["team","player","game_id","data_set","minutes","matched","excess_adj","leverage","points_for","points_against","opponent_starters"]
def frame(y):
    src = Path("data/processed")/y
    s = pd.read_csv(src/"scored_segments.csv", dtype={"game_id":str}, usecols=COLS)
    s = s[s.minutes > 0]
    seg = pd.read_csv(src/"segments.csv", usecols=["team","game_id","lineup","bench_players"], dtype={"game_id":str})
    played = seg.assign(p=seg.lineup.map(json.loads)).explode("p").drop_duplicates(["team","game_id","p"])
    bench = seg.assign(p=seg.bench_players.map(json.loads)).explode("p").dropna().drop_duplicates(["team","game_id","p"])
    share = (bench.groupby(["team","p"]).size()/played.groupby(["team","p"]).size()).fillna(0)
    keep = share[share>=0.5].rename_axis(["team","player"]).reset_index()[["team","player"]]
    return s.merge(keep, on=["team","player"])
def feats(s, prior=480):
    m = s[s.matched]
    d = m.assign(lm=m.leverage*m.minutes, lex=m.leverage*m.excess_adj, hl=m.leverage>=HIGH_LEVERAGE)
    g = d.groupby("player").agg(minutes=("minutes","sum"), lm=("lm","sum"), lex=("lex","sum"), ex=("excess_adj","sum"),
                                games=("game_id","nunique"))
    g["impact"] = 12*g.lex/(g.lm+prior)
    g["lift_all"] = 12*g.ex/(g.minutes+prior)
    hl = d[d.hl].groupby("player").agg(hm=("minutes","sum"), hlex=("lex","sum"), hlm=("lm","sum"), hex_=("excess_adj","sum"))
    g = g.join(hl)
    g["close_rate"] = 12*g.hlex/(g.hlm+120)          # target: close-game impact (prior 120, as src.usage)
    vs = d[d.opponent_starters>=3].groupby("player").agg(vm=("minutes","sum"), vex=("excess_adj","sum"))
    g = g.join(vs); g["vs_starters"] = 12*g.vex/(g.vm+prior)
    # raw on-court offense/defense per 12, relative to the player's team(s) overall bench average (all minutes, unmatched)
    t = s.groupby("team")[["points_for","points_against","minutes"]].sum()
    s2 = s.join(t, on="team", rsuffix="_t")  # noqa
    s2 = s2.assign(of=s2.points_for - s2.minutes*s2.points_for_t/s2.minutes_t, de=s2.points_against - s2.minutes*s2.points_against_t/s2.minutes_t)
    od = s2.groupby("player")[["of","de","minutes"]].sum()
    g["offense"] = 12*od.of/(od.minutes+prior); g["defense"] = -12*od.de/(od.minutes+prior)
    g["raw_pm"] = g.offense + g.defense
    g["role_minutes"] = g.minutes
    return g[(g.minutes>=30)&(g.games>=5)]
F = {y: feats(frame(y)) for y in ["2023-2024","2024-2025","2025-2026"]}
X = ["impact","lift_all","vs_starters","offense","defense","raw_pm","role_minutes","close_rate"]
res = {}
for a,b in [("2023-2024","2024-2025"),("2024-2025","2025-2026")]:
    m = F[a][X].join(F[b][["close_rate","impact","hm"]], rsuffix="_next", how="inner").dropna(subset=["close_rate_next"])
    m = m[m.hm >= 30]  # enough close minutes next season to judge
    res[f"{a}:{b}"] = {"n": len(m), **{x: (round(m[x].corr(m.close_rate_next),3), round(m[x].corr(m.impact_next),3)) for x in X}}
# two-season pool predicting 2025-26
pool = feats(pd.concat([frame("2023-2024"), frame("2024-2025")]))
m = pool[X].join(F["2025-2026"][["close_rate","impact","hm"]], rsuffix="_next", how="inner"); m = m[m.hm>=30]
res["pool 23-25:2025-2026"] = {"n": len(m), **{x: (round(m[x].corr(m.close_rate_next),3), round(m[x].corr(m.impact_next),3)) for x in X}}
for k,v in res.items(): print(k, v)
# within-season reference: close_rate split-half
for y in ["2023-2024","2024-2025","2025-2026"]:
    s = frame(y); gids = sorted(s.game_id.unique()); odd = set(gids[::2])
    a, b = feats(s[s.game_id.isin(odd)]), feats(s[~s.game_id.isin(odd)])
    m = a.join(b, rsuffix="_b", how="inner"); m = m[(m.hm>=15)&(m.hm_b>=15)]
    print("split-half", y, len(m), "close_rate", round(m.close_rate.corr(m.close_rate_b),3), "impact", round(m.impact.corr(m.impact_b),3))
