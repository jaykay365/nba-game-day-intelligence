"""
Slate loading for the analyst agent.

Loads one day's games from Athena (marts_daily_slate), the local pipeline
CSVs, or the synthetic demo generator; joins odds, form and injuries onto
each game; and attaches the win-probability model's output. Every tool reads
through load_slate(), so all tools in one turn see the same numbers.
"""
import io
import logging
import os
import re
import time
from datetime import datetime

import pandas as pd
import pytz

from config import (
    AWS_REGION, DATA_MODE, ESPN_SHORT_TO_ABBR, GLUE_DATABASE, RAW_DIR,
    S3_ATHENA_RESULTS, TEAM_ABBR_TO_ID, TEAM_ABBR_TO_NAME,
)
from data_demo import generate_demo_slate
from models.win_probability import expected_value, predict_game

log = logging.getLogger(__name__)

EST = pytz.timezone("US/Eastern")
CACHE_TTL_S = 300
_ID_COLS = {"GAME_ID": str, "game_id": str, "game_id_txt": str}
_cache: dict[tuple[str, str], tuple[float, list[dict], str]] = {}


def today_est() -> str:
    return datetime.now(EST).strftime("%Y-%m-%d")


def parse_date(date: str | None) -> str:
    """Normalize to YYYY-MM-DD. Dates come from LLM tool calls and get
    interpolated into Athena SQL, so anything that doesn't parse is rejected."""
    if date is None:
        return today_est()
    return datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d")


def num(v) -> float | None:
    """Float or None. pandas hands back NaN and numpy scalars; tool output
    must be valid JSON, so every numeric field goes through here."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f


def _or(v, default: float) -> float:
    """num(v), or default when missing. Unlike dict.get(k, default), this also
    covers a present-but-NaN value, which a failed mart join produces."""
    n = num(v)
    return default if n is None else n


def text(v) -> str:
    """Stripped string, with None/NaN as "". str(NaN) is "nan", which is truthy."""
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def normalize_series(summary: str) -> str:
    for short, full in ESPN_SHORT_TO_ABBR.items():
        summary = re.sub(rf"\b{short}\b", full, summary)
    return summary


def is_postseason(g: dict) -> bool:
    return num(g.get("season_type")) == 3 or bool(text(g.get("game_note")))


def load_local(date: str, raw_dir: str = RAW_DIR) -> dict | None:
    games_path = os.path.join(raw_dir, f"games_{date}.csv")
    if not os.path.exists(games_path):
        return None
    data = {"games": pd.read_csv(games_path, dtype=_ID_COLS)}
    if data["games"].empty:
        return None
    for key in ("odds", "injuries", "form"):
        path = os.path.join(raw_dir, f"{key}_{date}.csv")
        data[key] = pd.read_csv(path, dtype=_ID_COLS) if os.path.exists(path) else pd.DataFrame()
    return data


def load_athena(date: str) -> pd.DataFrame | None:
    try:
        import boto3
        athena = boto3.client("athena", region_name=AWS_REGION)
        s3 = boto3.client("s3", region_name=AWS_REGION)
        qid = athena.start_query_execution(
            QueryString=(f"SELECT * FROM {GLUE_DATABASE}.marts_daily_slate "
                         f"WHERE game_date = DATE '{date}'"),
            QueryExecutionContext={"Database": GLUE_DATABASE},
            ResultConfiguration={"OutputLocation": f"s3://{S3_ATHENA_RESULTS}/agent/"},
        )["QueryExecutionId"]
        for _ in range(30):
            state = athena.get_query_execution(
                QueryExecutionId=qid)["QueryExecution"]["Status"]["State"]
            if state == "SUCCEEDED":
                body = s3.get_object(Bucket=S3_ATHENA_RESULTS, Key=f"agent/{qid}.csv")["Body"].read()
                df = pd.read_csv(io.BytesIO(body), dtype=_ID_COLS)
                return df if not df.empty else None
            if state in ("FAILED", "CANCELLED"):
                log.warning("athena query %s ended %s", qid, state)
                return None
            time.sleep(1)
    except Exception as e:  # no creds / no network is normal in demo and CI
        log.warning("athena unavailable: %s", e)
    return None


def _load_raw(date: str, mode: str):
    if mode in ("local", "auto"):
        local = load_local(date)
        if local is not None:
            return local, "local"
    if mode in ("live", "auto"):
        df = load_athena(date)
        if df is not None:
            return df, "athena"
    # seeded by date so demo answers (and evals run on them) are reproducible
    return generate_demo_slate(n_games=7, seed=int(date.replace("-", ""))), "demo"


def load_slate(date: str | None = None, mode: str | None = None) -> tuple[list[dict], str]:
    """Enriched games for one date, plus where they came from
    ('athena' | 'local' | 'demo'). Cached for CACHE_TTL_S per (date, mode)."""
    date = parse_date(date)
    mode = (mode or DATA_MODE).lower()
    hit = _cache.get((date, mode))
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
        return hit[1], hit[2]
    data, source = _load_raw(date, mode)
    games = enrich(data, source)
    _cache[(date, mode)] = (time.monotonic(), games, source)
    return games, source


def clear_cache() -> None:
    _cache.clear()


def enrich(data, source: str) -> list[dict]:
    """One dict per game with odds, form, injuries and model output joined in.

    local/demo data arrives as four DataFrames that must be joined here;
    Athena data arrives pre-joined from marts_daily_slate. Raw ESPN CSVs use
    uppercase columns, the demo and the mart use lowercase.
    """
    if source in ("local", "demo"):
        enriched = _join_frames(data)
    else:
        enriched = []
        for _, row in data.iterrows():
            r = dict(row)
            r["home_abbr"] = r.get("home_team_abbr", "")
            r["away_abbr"] = r.get("away_team_abbr", "")
            r["home_team"] = TEAM_ABBR_TO_NAME.get(r["home_abbr"], r["home_abbr"])
            r["away_team"] = TEAM_ABBR_TO_NAME.get(r["away_abbr"], r["away_abbr"])
            r["home_team_id"] = TEAM_ABBR_TO_ID.get(r["home_abbr"], 0)
            r["away_team_id"] = TEAM_ABBR_TO_ID.get(r["away_abbr"], 0)
            # the mart carries injury counts only, not player lists
            r.setdefault("home_injuries", [])
            r.setdefault("away_injuries", [])
            enriched.append(r)

    for row in enriched:
        row["game_id"] = str(row.get("game_id") or row.get("GAME_ID") or "")
        pred = predict_game(
            spread_away=num(row.get("spread_away")),
            ml_home=num(row.get("moneyline_home")),
            ml_away=num(row.get("moneyline_away")),
            home_last5_w=_or(row.get("home_last5_w"), 2),
            home_last5_net_rtg=_or(row.get("home_last5_net_rtg"), 0),
            away_last5_w=_or(row.get("away_last5_w"), 2),
            away_last5_net_rtg=_or(row.get("away_last5_net_rtg"), 0),
            home_players_out=_or(row.get("home_players_out"), 0),
            home_players_questionable=_or(row.get("home_players_questionable"), 0),
            away_players_out=_or(row.get("away_players_out"), 0),
            away_players_questionable=_or(row.get("away_players_questionable"), 0),
            home_rest_days=num(row.get("home_rest_days")),
            away_rest_days=num(row.get("away_rest_days")),
        )
        row["ml_home_pct"] = pred["home_win_pct"]
        row["ml_away_pct"] = pred["away_win_pct"]
        row["ml_confidence"] = pred["confidence"]
        row["ml_signals"] = pred["signals"]
        row["ml_edge"] = pred["edge"]
        p_home = pred["home_win_pct"] / 100.0
        row["ev_home"] = expected_value(p_home, num(row.get("moneyline_home")))
        row["ev_away"] = expected_value(1.0 - p_home, num(row.get("moneyline_away")))

    return enriched


def _join_frames(data: dict) -> list[dict]:
    games_df = data["games"]
    odds_df = data.get("odds", pd.DataFrame())
    injuries_df = data.get("injuries", pd.DataFrame())
    form_df = data.get("form", pd.DataFrame())

    upper = "HOME_TEAM" in games_df.columns
    home_col, away_col = ("HOME_TEAM", "AWAY_TEAM") if upper else ("home_abbr", "away_abbr")
    home_id_col, away_id_col = ("HOME_TEAM_ID", "VISITOR_TEAM_ID") if upper else ("home_team_id", "away_team_id")
    status_col = "GAME_STATUS_TEXT" if upper else "game_status"

    enriched = []
    for _, g in games_df.iterrows():
        row = dict(g)
        ha = str(g.get(home_col, "")).strip()
        aa = str(g.get(away_col, "")).strip()
        row.update({
            "home_abbr": ha,
            "away_abbr": aa,
            "home_team": TEAM_ABBR_TO_NAME.get(ha, ha),
            "away_team": TEAM_ABBR_TO_NAME.get(aa, aa),
            "home_team_id": g.get(home_id_col, TEAM_ABBR_TO_ID.get(ha, 0)),
            "away_team_id": g.get(away_id_col, TEAM_ABBR_TO_ID.get(aa, 0)),
            "game_status": g.get(status_col, "TBD"),
            "season_type": g.get("SEASON_TYPE", g.get("season_type", "")),
            "game_note": g.get("GAME_NOTE", g.get("game_note", "")),
            "series_summary": g.get("SERIES_SUMMARY", g.get("series_summary", "")),
            "home_score": g.get("HOME_SCORE", g.get("home_score", "")),
            "away_score": g.get("AWAY_SCORE", g.get("away_score", "")),
        })

        if not odds_df.empty:
            hc = "home_team" if "home_team" in odds_df.columns else "HOME_TEAM"
            ac = "away_team" if "away_team" in odds_df.columns else "AWAY_TEAM"
            mask = (
                odds_df[hc].astype(str).str.strip().isin([ha, TEAM_ABBR_TO_NAME.get(ha, "")])
                & odds_df[ac].astype(str).str.strip().isin([aa, TEAM_ABBR_TO_NAME.get(aa, "")])
            )
            if mask.any():
                o = odds_df[mask].iloc[0]
                row.update({
                    "moneyline_home": o.get("ml_home", o.get("moneyline_home")),
                    "moneyline_away": o.get("ml_away", o.get("moneyline_away")),
                    "spread_home": o.get("spread_home"),
                    "spread_away": o.get("spread_away"),
                    "total_over": o.get("total_over"),
                    "bookmaker": o.get("bookmaker", "DraftKings"),
                })

        if not form_df.empty:
            fid = "team_id" if "team_id" in form_df.columns else "TEAM_ID"
            for side in ("home", "away"):
                tid = int(row[f"{side}_team_id"] or 0)
                frm = form_df[form_df[fid].astype(int) == tid] if tid else pd.DataFrame()
                if not frm.empty:
                    f = frm.iloc[0]
                    row[f"{side}_last5_w"] = int(f.get("last_5_w", 0))
                    row[f"{side}_last5_l"] = int(f.get("last_5_l", 0))
                    row[f"{side}_last5_pts_for"] = f.get("last_5_pts_for", 0)
                    row[f"{side}_last5_pts_against"] = f.get("last_5_pts_against", 0)
                    row[f"{side}_last5_net_rtg"] = f.get("last_5_net_rtg", 0)
                    row[f"{side}_rest_days"] = f.get("rest_days")

        for side, abbr in (("home", ha), ("away", aa)):
            team_inj = (injuries_df[injuries_df["team_abbr"] == abbr]
                        if "team_abbr" in injuries_df.columns else pd.DataFrame())
            if team_inj.empty:
                row[f"{side}_players_out"] = row[f"{side}_players_questionable"] = 0
                row[f"{side}_injuries"] = []
                continue
            status_col_inj = "Status" if "Status" in team_inj.columns else "injury_status"
            s = team_inj[status_col_inj].astype(str).str.lower()
            row[f"{side}_players_out"] = int(s.str.contains("out", na=False).sum())
            row[f"{side}_players_questionable"] = int(s.str.contains("questionable|doubtful", na=False).sum())
            row[f"{side}_injuries"] = team_inj.rename(columns={
                "Player": "player_name", "Position": "position",
                "Status": "injury_status", "Injury": "injury",
                "injury_description": "injury",
            }).to_dict("records")

        enriched.append(row)
    return enriched
