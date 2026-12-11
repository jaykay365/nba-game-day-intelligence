"""The demo slate must mirror the real pipeline's CSV schemas, so the
dashboard's local/demo code path is exercised the same way in both modes."""
import pandas as pd

from data_demo import generate_demo_slate

SCRAPER_ODDS_COLUMNS = [
    "game_id_txt", "commence_time", "home_team", "away_team", "bookmaker",
    "ml_home", "ml_away", "spread_home", "spread_away",
    "total_over", "total_under",
]


def _slate():
    return generate_demo_slate(n_games=7, seed=42)


def test_slate_shape():
    data = _slate()
    assert set(data.keys()) == {"games", "odds", "injuries", "form"}
    assert len(data["games"]) == 7


def test_odds_schema_matches_scraper():
    odds = _slate()["odds"]
    for col in SCRAPER_ODDS_COLUMNS:
        assert col in odds.columns, f"odds missing scraper column {col}"


def test_spread_and_moneyline_signs_agree():
    odds = _slate()["odds"]
    for _, row in odds.iterrows():
        if abs(row["spread_away"]) < 1:
            continue
        if row["spread_away"] > 0:   # home favored
            assert row["ml_home"] < 0, f"home favorite must have negative ML: {row.to_dict()}"
            assert row["ml_away"] > 0
        else:                         # away favored
            assert row["ml_away"] < 0
            assert row["ml_home"] > 0


def test_spreads_are_half_point_increments():
    odds = _slate()["odds"]
    assert ((odds["spread_away"] * 2) % 1 == 0).all()


def test_finals_game_pinned_first():
    games = _slate()["games"]
    first = games.iloc[0]
    assert {first["home_abbr"], first["away_abbr"]} == {"NYK", "SAS"}
    assert first["season_type"] == 3
    assert "Finals" in first["game_note"]


def test_form_covers_every_playing_team():
    data = _slate()
    playing = set(data["games"]["home_team_id"]) | set(data["games"]["away_team_id"])
    assert playing <= set(data["form"]["team_id"])


def test_form_rest_days_in_valid_range():
    form = _slate()["form"]
    assert form["rest_days"].between(0, 5).all()


def test_deterministic_for_a_seed():
    a = generate_demo_slate(n_games=5, seed=7)["games"]
    b = generate_demo_slate(n_games=5, seed=7)["games"]
    pd.testing.assert_frame_equal(a, b)
