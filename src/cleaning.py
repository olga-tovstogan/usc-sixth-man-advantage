"""Explicit, reversible normalization of identifiers, clocks and dates."""

import re
import pandas as pd

LINEUP_A = [f"a{i}" for i in range(1, 6)]
LINEUP_H = [f"h{i}" for i in range(1, 6)]
REQUIRED = ["game_id", "data_set", "date", *LINEUP_A, *LINEUP_H, "period",
            "away_score", "home_score", "remaining_time", "play_id", "team",
            "event_type", "entered", "left", "player", "points"]


def clock_seconds(value):
    """Parse source H:MM:SS or MM:SS, rejecting malformed and fractional clocks."""
    if not isinstance(value, str) or not re.fullmatch(r"\d+:\d{2}(?::\d{2})?", value.strip()):
        return float("nan")
    parts = [int(part) for part in value.strip().split(":")]
    if parts[-1] >= 60 or (len(parts) == 3 and parts[-2] >= 60):
        return float("nan")
    return parts[-1] + 60 * parts[-2] + (3600 * parts[0] if len(parts) == 3 else 0)


def player_name(value):
    value = str(value).strip()
    return value.split("/", 1)[1].strip() if re.match(r"^\d+/", value) else value


def _legacy_teams(frame):
    """Infer sides only where event-player membership gives one unambiguous team per side."""
    away, home = {}, {}
    for game_id, game in frame.groupby("game_id", sort=False):
        a_names = set(game[LINEUP_A].to_numpy().ravel()) - {""}
        h_names = set(game[LINEUP_H].to_numpy().ravel()) - {""}
        a_teams, h_teams = set(), set()
        for row in game[["player", "team"]].itertuples(index=False):
            name = player_name(row.player)
            if not row.team:
                continue
            if name in a_names and name not in h_names:
                a_teams.add(row.team)
            if name in h_names and name not in a_names:
                h_teams.add(row.team)
        away[game_id] = next(iter(a_teams)) if len(a_teams) == 1 else ""
        home[game_id] = next(iter(h_teams)) if len(h_teams) == 1 else ""
    frame["away_team"] = frame["game_id"].map(away)
    frame["home_team"] = frame["game_id"].map(home)


def clean_events(raw: pd.DataFrame) -> pd.DataFrame:
    missing = sorted(set(REQUIRED) - set(raw.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")
    frame = raw.copy()
    frame["source_row"] = range(2, len(frame) + 2)  # Logical CSV record number, header is row 1.
    frame["game_id_raw"] = frame["game_id"].astype(str)
    frame["game_id"] = frame["game_id_raw"].str.strip().str.zfill(10)
    aliases = frame[["game_id_raw", "game_id"]].drop_duplicates()
    if aliases["game_id"].duplicated().any():
        raise ValueError("Padding game IDs would merge distinct source IDs; manual review required")
    for column in [*LINEUP_A, *LINEUP_H, "team", "entered", "left", "player", "event_type"]:
        frame[column] = frame[column].str.strip()
    for column in ["period", "away_score", "home_score", "play_id", "points"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["malformed_points"] = raw["points"].str.strip().ne("") & frame["points"].isna()
    frame["remaining_seconds"] = frame["remaining_time"].map(clock_seconds)
    frame["date_parsed"] = pd.to_datetime(frame["date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    if "away_team" not in frame or "home_team" not in frame:
        _legacy_teams(frame)
        frame["team_identity_source"] = "derived from unambiguous event-player roster membership"
    else:
        frame["team_identity_source"] = "provided away_team/home_team"
    return frame
