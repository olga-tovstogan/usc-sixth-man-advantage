"""Pregame scouting: every reserve check-in of the season, scored against our pick (leave-one-game-out).

Same scoring as the game replay (src/game_replay.score_subs), run on every validated game so the
Pregame card can look back at earlier games against the next opponent.

Run: python -m src.scouting   ->  deploy/<season>/scouting/{games.csv, subs.csv.gz, timeline.csv.gz}
"""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from src.cleaning import clean_events
from src.game_replay import game_timeline, rethink_players, score_subs
from src.loading import load_events, season_path

_STATE = {}


def _init(nav):
    _STATE["grid"] = pd.read_csv(nav / "win_prob_grid.csv.gz")
    _STATE["moments"] = pd.read_parquet(nav / "moments.parquet")
    _STATE["rethink"] = rethink_players(nav)


def _score(game):
    t = game_timeline(game, _STATE["grid"]).assign(game_id=game.game_id.iloc[0])
    return score_subs(game, _STATE["moments"], _STATE["grid"], _STATE["rethink"]), t


def build(season="2025-2026", raw_root="data/raw", deploy_root="deploy", workers=None):
    root = Path(deploy_root) / season
    nav, dst = root / "navya", root / "scouting"
    dst.mkdir(parents=True, exist_ok=True)
    moments_games = set(pd.read_parquet(nav / "moments.parquet", columns=["game_id"]).game_id)
    events = clean_events(load_events(season_path(season, raw_root)))
    events = events[events.game_id.isin(moments_games)]
    events = events[events.data_set.str.contains("Regular Season|Playoffs|Play-In|Tournament", na=False)]

    games, chunks = [], []
    for gid, g in events.groupby("game_id", sort=True):
        f, last = g.iloc[0], g.iloc[-1]
        games.append({"game_id": gid, "date": f.date_parsed, "data_set": f.data_set,
                      "away_team": f.away_team, "home_team": f.home_team,
                      "away_score": int(pd.to_numeric(g.away_score, errors="coerce").max()),
                      "home_score": int(pd.to_numeric(g.home_score, errors="coerce").max())})
        chunks.append(g)
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(nav,)) as pool:
        done = list(pool.map(_score, chunks, chunksize=8))
    subs = pd.concat([s for s, _ in done if not s.empty], ignore_index=True)
    timeline = pd.concat([t for _, t in done], ignore_index=True)
    timeline[["game_id", "elapsed", "period", "remaining_seconds", "away_score", "home_score", "wp_home"]].round(
        {"wp_home": 4}).to_csv(dst / "timeline.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    pd.DataFrame(games).to_csv(dst / "games.csv", index=False)
    subs.to_csv(dst / "subs.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return pd.DataFrame(games), subs


if __name__ == "__main__":
    g, s = build()
    print(f"{len(g)} games, {len(s)} reserve check-ins")
    print(s.verdict.value_counts().to_string())
