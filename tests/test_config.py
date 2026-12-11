from config import (
    NBA_TEAMS,
    TEAM_ABBR_TO_ID,
    TEAM_ID_TO_ABBR,
    resolve_team_abbr,
)


def test_thirty_teams():
    assert len(NBA_TEAMS) == 30


def test_id_round_trip():
    for abbr, team_id in TEAM_ABBR_TO_ID.items():
        assert TEAM_ID_TO_ABBR[team_id] == abbr


def test_resolve_full_names():
    assert resolve_team_abbr("Los Angeles Lakers") == "LAL"
    assert resolve_team_abbr("San Antonio Spurs") == "SAS"
    assert resolve_team_abbr("New York Knicks") == "NYK"


def test_resolve_odds_api_variant():
    assert resolve_team_abbr("Los Angeles Clippers") == "LAC"


def test_resolve_city_names():
    assert resolve_team_abbr("Golden State") == "GSW"
    assert resolve_team_abbr("Oklahoma City") == "OKC"


def test_resolve_abbreviation_passthrough():
    assert resolve_team_abbr("BOS") == "BOS"


def test_unknown_returns_none():
    assert resolve_team_abbr("Seattle SuperSonics") is None


def test_resolve_espn_short_codes():
    # UTAH and WSH were missing once, which zeroed those teams' ids in the pipeline
    for code, abbr in [("GS", "GSW"), ("NY", "NYK"), ("NO", "NOP"),
                       ("SA", "SAS"), ("UTAH", "UTA"), ("WSH", "WAS")]:
        assert resolve_team_abbr(code) == abbr


def test_resolve_nicknames_case_insensitive():
    assert resolve_team_abbr("Knicks") == "NYK"
    assert resolve_team_abbr("knicks") == "NYK"
    assert resolve_team_abbr("  new york knicks ") == "NYK"
    assert resolve_team_abbr("76ers") == "PHI"
    assert resolve_team_abbr("Trail Blazers") == "POR"


def test_every_espn_code_maps_to_a_real_team():
    from config import ESPN_SHORT_TO_ABBR
    assert set(ESPN_SHORT_TO_ABBR.values()) <= set(NBA_TEAMS)
