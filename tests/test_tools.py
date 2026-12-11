import json
import math

import pandas as pd
import pytest
from pydantic import ValidationError

from agent import data
from agent.tools import TOOLS
from config import DATA_DIR, NBA_TEAMS

D = "2026-12-10"  # demo slate is seeded by date, so these tests are deterministic


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setattr(data, "DATA_MODE", "demo")
    data.clear_cache()
    yield
    data.clear_cache()


def run(name, **args):
    return TOOLS[name].run(args)


def raw_game(game_id):
    games, _ = data.load_slate(D)
    return next(g for g in games if g["game_id"] == game_id)


# ---------------------------------------------------------------- registry

def test_every_tool_exposes_an_api_definition():
    for t in TOOLS.values():
        d = t.definition()
        assert d["name"] == t.name
        assert d["input_schema"]["type"] == "object"
        json.dumps(d)


def test_bad_args_fail_validation_before_the_tool_runs():
    with pytest.raises(ValidationError):
        run("get_slate", date="tomorrow")
    with pytest.raises(ValidationError):
        run("get_team_backtest_record", team="Seattle SuperSonics")


# ---------------------------------------------------------------- get_slate

def test_slate_lists_every_game_with_finite_probabilities():
    s = run("get_slate", date=D)
    assert s.source == "demo" and s.as_of == D
    assert s.game_count == len(s.games) == 7
    for g in s.games:
        assert 2 <= g.model_home_pct <= 98
        if g.edge_flag:
            assert abs(g.edge_pp) >= 2.95  # flag uses unrounded diff >= 3pp
    json.loads(s.model_dump_json())


# ---------------------------------------------------------------- get_game_prediction

def test_prediction_breakdown_is_consistent():
    gid = run("get_slate", date=D).games[0].game_id
    p = run("get_game_prediction", date=D, game_id=gid)
    assert p.model_home_pct + p.model_away_pct == pytest.approx(100, abs=0.11)
    assert p.spread_implied_home_pct is not None
    if p.edge:
        assert p.edge.favors in (p.home, p.away)


def test_unknown_game_error_lists_valid_ids():
    with pytest.raises(ValueError, match="Valid game_ids: .*@"):
        run("get_game_prediction", date=D, game_id="does-not-exist")


# ---------------------------------------------------------------- get_game_notes

def test_notes_for_the_pinned_finals_game():
    s = run("get_slate", date=D)
    finals = next(g for g in s.games if (g.away, g.home) == ("SAS", "NYK"))
    n = run("get_game_notes", date=D, game_id=finals.game_id)
    assert n.postseason
    assert "Finals" in n.game_note
    assert n.home_score is None  # not final yet


# ---------------------------------------------------------------- backtest tools

def test_calibration_matches_the_per_game_file():
    bt = pd.read_csv(f"{DATA_DIR}/backtest_games.csv")
    c = run("get_model_calibration")
    assert c.source == "backtest"
    assert c.games_scored == len(bt)
    assert c.accuracy_pct == round(100 * bt["correct"].sum() / len(bt), 1)
    assert sum(b.games for b in c.buckets) == len(bt)
    assert "non-market" in c.scope


def test_team_record_maps_espn_codes_and_nicknames():
    r = run("get_team_backtest_record", team="Knicks")  # file stores Knicks games as "NY"
    assert r.team == "NYK" and r.games > 0
    assert 0 < len(r.recent) <= 5
    assert [g.date for g in r.recent] == sorted((g.date for g in r.recent), reverse=True)
    assert all("NYK" in g.matchup for g in r.recent)


# ---------------------------------------------------------------- yours

TODO = pytest.mark.skip(reason="TODO(you): implement in agent/tools.py, then delete this marker")


@TODO
def test_every_tool_has_a_real_description():
    for t in TOOLS.values():
        assert t.description and "TODO" not in t.description


@TODO
@pytest.mark.parametrize("side", ["home", "away"])
def test_team_form_reads_the_right_side(side):
    line = run("get_slate", date=D).games[0]
    team = line.home if side == "home" else line.away
    other = line.away if side == "home" else line.home
    g = raw_game(line.game_id)

    f = run("get_team_form", team=team, date=D)
    assert f.source == "demo" and f.as_of == D
    assert f.team == team and f.opponent == other
    assert f.is_home is (side == "home")
    assert f.last5_wins == g[f"{side}_last5_w"]
    assert f.last5_losses == g[f"{side}_last5_l"]
    assert f.last5_net_rating == pytest.approx(g[f"{side}_last5_net_rtg"])
    assert f.last5_pts_for == pytest.approx(g[f"{side}_last5_pts_for"])
    assert f.last5_pts_against == pytest.approx(g[f"{side}_last5_pts_against"])
    assert f.rest_days == g.get(f"{side}_rest_days")


@TODO
def test_injuries_lists_players_for_the_team():
    rep = run("get_injuries", team="NYK", date=D)  # NYK is the pinned Finals home team
    g = next(x for x in data.load_slate(D)[0] if x["home_abbr"] == "NYK")
    assert rep.team == "NYK" and rep.source == "demo"
    assert rep.players_out == g["home_players_out"]
    assert rep.players_questionable == g["home_players_questionable"]
    assert "Mitchell Robinson" in {p.player for p in rep.injuries}
    for p in rep.injuries:
        assert p.status and p.player
        assert hasattr(p, "position") and hasattr(p, "injury")


@TODO
@pytest.mark.parametrize("tool", ["get_team_form", "get_injuries"])
def test_idle_team_error_names_who_is_playing(tool):
    s = run("get_slate", date=D)
    playing = {g.home for g in s.games} | {g.away for g in s.games}
    idle = next(t for t in NBA_TEAMS if t not in playing)
    with pytest.raises(ValueError) as e:
        run(tool, team=idle, date=D)
    assert idle in str(e.value)
    assert any(t in str(e.value) for t in playing)


def test_no_nan_leaks_into_any_slate_game():
    for g in run("get_slate", date=D).games:
        for v in g.model_dump().values():
            if isinstance(v, float):
                assert math.isfinite(v)
