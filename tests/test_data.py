import math

import numpy as np
import pandas as pd
import pytest

from agent import data
from agent.data import enrich, is_postseason, load_local, num, parse_date, text


def test_parse_date_accepts_iso_and_defaults_to_today():
    assert parse_date("2026-12-10") == "2026-12-10"
    assert parse_date(None) == data.today_est()


@pytest.mark.parametrize("bad", ["tomorrow", "2026-13-01", "12/10/2026",
                                 "2026-12-10'; DROP TABLE x; --"])
def test_parse_date_rejects_anything_else(bad):
    # dates from tool calls are interpolated into Athena SQL
    with pytest.raises(ValueError):
        parse_date(bad)


def test_num_and_text_treat_nan_as_missing():
    assert num(float("nan")) is None
    assert num(np.float64(3.5)) == 3.5
    assert num("junk") is None
    assert num(True) is None
    assert text(float("nan")) == ""
    assert text(None) == ""
    assert text("  NBA Finals ") == "NBA Finals"


def test_is_postseason_ignores_empty_csv_cells():
    assert not is_postseason({"season_type": 2, "game_note": float("nan")})
    assert is_postseason({"season_type": 3, "game_note": ""})
    assert is_postseason({"season_type": 2, "game_note": "East First Round - Game 1"})


def _write_scraper_day(tmp_path, date):
    """One game in the exact column layout the current scrapers write."""
    pd.DataFrame([{
        "GAME_DATE_EST": date, "GAME_ID": "0022600123", "GAME_STATUS_TEXT": "7:00 PM ET",
        "HOME_TEAM_ID": 1610612762, "VISITOR_TEAM_ID": 1610612764,
        "HOME_TEAM": "UTA", "AWAY_TEAM": "WAS",
        "SEASON_TYPE": 2, "GAME_NOTE": None, "SERIES_SUMMARY": None,
        "HOME_SCORE": 0, "AWAY_SCORE": 0,
    }]).to_csv(tmp_path / f"games_{date}.csv", index=False)
    pd.DataFrame([{
        "game_id_txt": "abc", "commence_time": f"{date}T00:00:00Z",
        "home_team": "Utah Jazz", "away_team": "Washington Wizards", "bookmaker": "DraftKings",
        "ml_home": -150, "ml_away": 130, "spread_home": -3.5, "spread_away": 3.5,
        "total_over": 228.5, "total_under": 228.5,
    }]).to_csv(tmp_path / f"odds_{date}.csv", index=False)
    pd.DataFrame([
        {"team_id": 1610612762, "last_5_w": 3, "last_5_l": 2, "last_5_pts_for": 115.0,
         "last_5_pts_against": 112.0, "last_5_net_rtg": 3.0, "date": date, "rest_days": 0},
        {"team_id": 1610612764, "last_5_w": 1, "last_5_l": 4, "last_5_pts_for": 105.0,
         "last_5_pts_against": 114.0, "last_5_net_rtg": -9.0, "date": date, "rest_days": 2},
    ]).to_csv(tmp_path / f"form_{date}.csv", index=False)
    pd.DataFrame([
        {"team_abbr": "UTA", "Player": "A Player", "Position": "G", "Status": "Out",
         "Injury": "Ankle", "Updated": "", "scrape_date": date},
        {"team_abbr": "WAS", "Player": "B Player", "Position": "F", "Status": "Questionable",
         "Injury": "Knee", "Updated": "", "scrape_date": date},
    ]).to_csv(tmp_path / f"injuries_{date}.csv", index=False)


def test_local_scraper_files_join_into_one_game(tmp_path):
    _write_scraper_day(tmp_path, "2026-12-10")
    [g] = enrich(load_local("2026-12-10", raw_dir=str(tmp_path)), "local")

    assert g["game_id"] == "0022600123"  # leading zeros survive
    assert (g["away_abbr"], g["home_abbr"]) == ("WAS", "UTA")
    assert g["moneyline_home"] == -150
    assert g["home_last5_w"] == 3 and g["away_last5_net_rtg"] == -9.0
    assert g["home_rest_days"] == 0
    assert g["home_players_out"] == 1 and g["away_players_questionable"] == 1
    assert g["home_injuries"][0]["player_name"] == "A Player"
    assert not is_postseason(g)
    assert math.isfinite(g["ml_home_pct"])


def test_load_local_returns_none_when_day_missing(tmp_path):
    assert load_local("2026-12-10", raw_dir=str(tmp_path)) is None


def test_mart_row_with_missing_form_still_predicts():
    # a failed form join in the mart leaves NaN, which dict.get(k, default) passes through
    mart = pd.DataFrame([{
        "game_id": "1", "home_team_abbr": "UTA", "away_team_abbr": "WAS",
        "spread_away": 3.5, "moneyline_home": -150, "moneyline_away": 130,
        "home_last5_w": float("nan"), "home_last5_net_rtg": float("nan"),
        "away_last5_w": float("nan"), "away_last5_net_rtg": float("nan"),
        "home_players_out": float("nan"),
    }])
    [g] = enrich(mart, "athena")
    assert math.isfinite(g["ml_home_pct"])


def test_demo_slate_is_reproducible_per_date():
    data.clear_cache()
    a, src = data.load_slate("2026-12-10", mode="demo")
    data.clear_cache()
    b, _ = data.load_slate("2026-12-10", mode="demo")
    assert src == "demo"
    assert [(g["game_id"], g["ml_home_pct"]) for g in a] == [(g["game_id"], g["ml_home_pct"]) for g in b]
