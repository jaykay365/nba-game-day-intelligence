"""
Tools the analyst agent can call.

Each tool is a plain function: validated Pydantic args in, Pydantic result
out. The JSON schema the LLM sees is generated from the same args model that
validates its call, so the two cannot drift. A tool's docstring becomes its
description, which makes it part of the prompt: write it for the model.

Every result carries `source` and `as_of`, so the grounding check can trace
each number in an answer back to the tool call that produced it.

Tools raise ValueError for bad input (unknown game, team not playing). The
agent loop returns that message to the model as a tool error so it can fix
its call; messages therefore say what valid input looks like.
"""
import inspect
import os
from dataclasses import dataclass
from typing import Callable, Literal

import pandas as pd
from pydantic import BaseModel, Field, field_validator

from agent.data import is_postseason, load_slate, normalize_series, num, parse_date, text
from config import DATA_DIR, resolve_team_abbr


# ---------------------------------------------------------------- registry

@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: Callable[[BaseModel], BaseModel]

    def definition(self) -> dict:
        """The tool in the shape the Anthropic Messages API expects."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.args_model.model_json_schema(),
        }

    def run(self, args: dict) -> BaseModel:
        return self.fn(self.args_model.model_validate(args))


TOOLS: dict[str, Tool] = {}


def tool(args_model: type[BaseModel]):
    def register(fn):
        TOOLS[fn.__name__] = Tool(fn.__name__, inspect.cleandoc(fn.__doc__), args_model, fn)
        return fn
    return register


# ---------------------------------------------------------------- args

class DateArgs(BaseModel):
    date: str | None = Field(
        None, description="Slate date as YYYY-MM-DD (US/Eastern). Omit for today.")

    @field_validator("date")
    @classmethod
    def _valid_date(cls, v):
        return None if v is None else parse_date(v)


class GameArgs(DateArgs):
    game_id: str = Field(description="game_id exactly as returned by get_slate.")


class TeamArgs(BaseModel):
    team: str = Field(description="Team abbreviation (NYK), full name, city or nickname.")

    @field_validator("team")
    @classmethod
    def _known_team(cls, v):
        abbr = resolve_team_abbr(v)
        if abbr is None:
            raise ValueError(f"unknown team {v!r}; use a 3-letter abbreviation like NYK or BOS")
        return abbr


class TeamOnDateArgs(TeamArgs, DateArgs):
    pass


class NoArgs(BaseModel):
    pass


# ---------------------------------------------------------------- results

class ToolResult(BaseModel):
    source: Literal["athena", "local", "demo", "backtest"] = Field(
        description="Where the numbers came from. 'demo' means synthetic data.")
    as_of: str = Field(description="Slate date, or the date the backtest was generated.")


class GameLine(BaseModel):
    game_id: str
    away: str
    home: str
    status: str = Field(description="Tip-off time, or live/final status.")
    spread_home: float | None = Field(description="Home point spread; negative = home favored.")
    total: float | None = Field(description="Over/under line in points.")
    moneyline_home: int | None
    moneyline_away: int | None
    market_home_pct: float | None = Field(
        description="Home win % implied by the spread; the line edges are measured against.")
    model_home_pct: float = Field(
        description="Model home win %: spread/moneyline blend adjusted for form, injuries, rest.")
    edge_pp: float | None = Field(
        description="model_home_pct minus market_home_pct, in percentage points; + favors home.")
    edge_flag: bool = Field(description="True when the model and market differ by 3+ pp.")


class Slate(ToolResult):
    game_count: int
    games: list[GameLine]


class Edge(BaseModel):
    favors: str = Field(description="Abbreviation of the team the model likes more than the market.")
    magnitude_pp: float
    strength: Literal["Moderate", "Strong"] = Field(description="Strong when 6+ pp.")


class GamePrediction(ToolResult):
    game_id: str
    away: str
    home: str
    model_home_pct: float
    model_away_pct: float
    spread_implied_home_pct: float | None
    moneyline_implied_home_pct: float | None = Field(description="Vig removed.")
    form_injury_adjustment_pp: float = Field(
        description="Home-minus-away adjustment from last-5 form and players out; + favors home.")
    rest_adjustment_pp: float = Field(description="Back-to-back / rest differential; + favors home.")
    home_rest_days: int | None = Field(description="0 = back-to-back tonight.")
    away_rest_days: int | None
    edge: Edge | None
    ev_home_per_100: float | None = Field(
        description="Model's expected profit on $100 at the home moneyline. Not advice.")
    ev_away_per_100: float | None


class GameNotes(ToolResult):
    game_id: str
    away: str
    home: str
    status: str
    postseason: bool
    game_note: str = Field(description="e.g. 'NBA Finals - Game 5'; empty in the regular season.")
    series_summary: str = Field(description="e.g. 'NYK leads series 3-1'.")
    away_score: int | None = Field(description="Set only once the game is final.")
    home_score: int | None


class CalibrationBucket(BaseModel):
    predicted_range: str
    games: int
    mean_predicted_home_pct: float
    actual_home_win_pct: float


class ModelCalibration(ToolResult):
    scope: str
    games_scored: int
    window_days: int
    accuracy_pct: float
    brier_score: float = Field(description="Lower is better; 0.25 = always guessing 50%.")
    baseline_always_home_pct: float
    baseline_better_net_rating_pct: float
    buckets: list[CalibrationBucket]


class BacktestGame(BaseModel):
    date: str
    matchup: str
    model_home_pct: float
    team_won: bool
    model_picked_team: bool
    model_correct: bool


class TeamBacktestRecord(ToolResult):
    team: str
    games: int
    model_correct: int
    accuracy_pct: float
    first_date: str
    last_date: str
    recent: list[BacktestGame] = Field(description="Most recent games first, up to 5.")


# ---------------------------------------------------------------- helpers

BACKTEST_SCOPE = (
    "Scores only the model's non-market signal (last-5 form + home court + rest) "
    "on completed games, replayed chronologically with no lookahead. It does NOT "
    "score the full spread/moneyline blend shown on tonight's slate."
)


def _find_game(games: list[dict], game_id: str) -> dict:
    for g in games:
        if g["game_id"] == game_id:
            return g
    valid = ", ".join(f"{g['game_id']} ({g['away_abbr']} @ {g['home_abbr']})" for g in games)
    raise ValueError(f"no game {game_id!r} on this slate. Valid game_ids: {valid or 'none'}")


def _int(v) -> int | None:
    n = num(v)
    return None if n is None else int(n)


def _spread_home(g: dict) -> float | None:
    s = num(g.get("spread_home"))
    if s is None and num(g.get("spread_away")) is not None:
        s = -num(g.get("spread_away"))
    return s


def _pct(p) -> float | None:
    return None if p is None else round(p * 100, 1)


def _round(v, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)


def _backtest_files() -> tuple[pd.Series, pd.DataFrame]:
    summary_path = os.path.join(DATA_DIR, "backtest_summary.csv")
    games_path = os.path.join(DATA_DIR, "backtest_games.csv")
    if not (os.path.exists(summary_path) and os.path.exists(games_path)):
        raise ValueError("no backtest results on this server; run python models/backtest.py")
    return pd.read_csv(summary_path).iloc[0], pd.read_csv(games_path)


# ---------------------------------------------------------------- tools

@tool(DateArgs)
def get_slate(args: DateArgs) -> Slate:
    """
    List every game on one day's slate with its betting lines, the model's home
    win probability, and how far the model sits from the market. Start here:
    it returns the game_id values the other game tools need.
    """
    games, source = load_slate(args.date)
    lines = []
    for g in games:
        spread_p = g["ml_signals"].get("spread")
        market = _pct(spread_p)
        lines.append(GameLine(
            game_id=g["game_id"],
            away=g["away_abbr"],
            home=g["home_abbr"],
            status=str(g.get("game_status") or "TBD"),
            spread_home=_spread_home(g),
            total=num(g.get("total_over")),
            moneyline_home=_int(g.get("moneyline_home")),
            moneyline_away=_int(g.get("moneyline_away")),
            market_home_pct=market,
            model_home_pct=g["ml_home_pct"],
            edge_pp=None if market is None else round(g["ml_home_pct"] - market, 1),
            # without a spread, predict_game measures "edge" against 50%; not a market edge
            edge_flag=market is not None and g["ml_edge"] is not None,
        ))
    return Slate(source=source, as_of=parse_date(args.date), game_count=len(lines), games=lines)


@tool(GameArgs)
def get_game_prediction(args: GameArgs) -> GamePrediction:
    """
    Break down the model's win probability for one game: the spread- and
    moneyline-implied probabilities it starts from, the form/injury and rest
    adjustments it applies, any edge versus the market, and expected value per
    $100 at each moneyline. EV is a calculation, not a betting recommendation.
    """
    games, source = load_slate(args.date)
    g = _find_game(games, args.game_id)
    s = g["ml_signals"]
    has_spread = "spread" in s
    edge = g["ml_edge"] if has_spread else None
    return GamePrediction(
        source=source,
        as_of=parse_date(args.date),
        game_id=g["game_id"],
        away=g["away_abbr"],
        home=g["home_abbr"],
        model_home_pct=g["ml_home_pct"],
        model_away_pct=g["ml_away_pct"],
        spread_implied_home_pct=_pct(s.get("spread")),
        moneyline_implied_home_pct=_pct(s.get("moneyline")),
        form_injury_adjustment_pp=round(s.get("form_adjustment", 0.0) * 100, 1),
        rest_adjustment_pp=round(s.get("rest_adjustment", 0.0) * 100, 1),
        home_rest_days=_int(g.get("home_rest_days")),
        away_rest_days=_int(g.get("away_rest_days")),
        edge=None if edge is None else Edge(
            favors=g["home_abbr"] if edge["direction"] == "home" else g["away_abbr"],
            magnitude_pp=edge["magnitude"],
            strength=edge["label"],
        ),
        ev_home_per_100=_round(g.get("ev_home")),
        ev_away_per_100=_round(g.get("ev_away")),
    )


@tool(GameArgs)
def get_game_notes(args: GameArgs) -> GameNotes:
    """
    Context for one game: whether it is a playoff game, the round and game
    number, the series score, and the final score once the game has ended.
    """
    games, source = load_slate(args.date)
    g = _find_game(games, args.game_id)
    status = str(g.get("game_status") or "TBD")
    final = "final" in status.lower()  # ESPN reports 0-0 before tip, so gate on status
    return GameNotes(
        source=source,
        as_of=parse_date(args.date),
        game_id=g["game_id"],
        away=g["away_abbr"],
        home=g["home_abbr"],
        status=status,
        postseason=is_postseason(g),
        game_note=text(g.get("game_note")),
        series_summary=normalize_series(text(g.get("series_summary"))),
        away_score=_int(g.get("away_score")) if final else None,
        home_score=_int(g.get("home_score")) if final else None,
    )


@tool(NoArgs)
def get_model_calibration(args: NoArgs) -> ModelCalibration:
    """
    How accurate and how well-calibrated the model's non-market signal has been
    on real completed games: overall accuracy, Brier score, two naive baselines,
    and predicted-vs-actual home win rates per probability bucket. Read `scope`
    before quoting these numbers about tonight's predictions.
    """
    # Metrics are recomputed from per-game rows, not read from the summary CSV:
    # the summary stores 0.6295, pandas' fast float parser can read that a hair
    # high, and *100 then rounds to 63.0 while the true 649/1031 is 62.9.
    s, bt = _backtest_files()
    home_won = bt["home_won"].astype(float)
    bins = [0, 0.4, 0.5, 0.6, 0.7, 1.0]
    labels = ["<40%", "40-50%", "50-60%", "60-70%", ">70%"]
    grouped = bt.groupby(pd.cut(bt["model_home_prob"], bins, labels=labels), observed=True)
    buckets = [
        CalibrationBucket(
            predicted_range=str(label),
            games=len(grp),
            mean_predicted_home_pct=round(grp["model_home_prob"].mean() * 100, 1),
            actual_home_win_pct=round(grp["home_won"].mean() * 100, 1),
        )
        for label, grp in grouped
    ]
    return ModelCalibration(
        source="backtest",
        as_of=str(s["generated_at"]),
        scope=BACKTEST_SCOPE,
        games_scored=len(bt),
        window_days=int(s["window_days"]),
        accuracy_pct=round(100 * bt["correct"].sum() / len(bt), 1),
        brier_score=round(float(((bt["model_home_prob"] - home_won) ** 2).mean()), 4),
        baseline_always_home_pct=round(100 * home_won.mean(), 1),
        baseline_better_net_rating_pct=round(
            100 * ((bt["home_net5"] >= bt["away_net5"]) == bt["home_won"]).mean(), 1),
        buckets=buckets,
    )


@tool(TeamArgs)
def get_team_backtest_record(args: TeamArgs) -> TeamBacktestRecord:
    """
    How the model's non-market signal has done on one team's games in the
    backtest: games scored, how many it called correctly, and the five most
    recent games with who won and whom the model picked.
    """
    s, bt = _backtest_files()
    sides = bt["matchup"].str.split(" @ ", expand=True)
    bt = bt.assign(away=sides[0].map(resolve_team_abbr), home=sides[1].map(resolve_team_abbr))
    team = args.team
    rows = bt[(bt["home"] == team) | (bt["away"] == team)].sort_values("date", ascending=False)
    if rows.empty:
        raise ValueError(f"{team} has no games in the backtest window")

    recent = []
    for _, r in rows.head(5).iterrows():
        is_home = r["home"] == team
        recent.append(BacktestGame(
            date=str(r["date"]),
            matchup=f"{r['away']} @ {r['home']}",
            model_home_pct=round(r["model_home_prob"] * 100, 1),
            team_won=bool(r["home_won"]) if is_home else not bool(r["home_won"]),
            model_picked_team=bool(r["picked_home"]) if is_home else not bool(r["picked_home"]),
            model_correct=bool(r["correct"]),
        ))
    correct = int(rows["correct"].sum())
    return TeamBacktestRecord(
        source="backtest",
        as_of=str(s["generated_at"]),
        team=team,
        games=len(rows),
        model_correct=correct,
        accuracy_pct=round(100 * correct / len(rows), 1),
        first_date=str(rows["date"].min()),
        last_date=str(rows["date"].max()),
        recent=recent,
    )


# ---------------------------------------------------------------- yours

# TODO(you): get_team_form and get_injuries. Spec and tests: tests/test_tools.py
# (the tests marked skip). Steps for each:
#   1. Write the result model, subclassing ToolResult, with the fields the
#      tests read. Give every non-obvious field a Field(description=...);
#      the model reads those descriptions.
#   2. Load the slate for args.date, find the game where args.team is home or
#      away (raise ValueError naming the teams that ARE playing if none), and
#      read the "{side}_..." keys off that game dict. Both tools need that
#      lookup, so write it once as a helper.
#   3. Write the docstring for the model, not for a human.
#   4. Delete the skip markers and run pytest.

@tool(TeamOnDateArgs)
def get_team_form(args: TeamOnDateArgs):
    """TODO(you)"""
    raise NotImplementedError("get_team_form: see TODO(you) in agent/tools.py")


@tool(TeamOnDateArgs)
def get_injuries(args: TeamOnDateArgs):
    """TODO(you)"""
    raise NotImplementedError("get_injuries: see TODO(you) in agent/tools.py")


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        sys.exit(f"usage: python -m agent.tools <tool> ['<json args>']\ntools: {', '.join(TOOLS)}")
    call_args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    print(TOOLS[sys.argv[1]].run(call_args).model_dump_json(indent=2))
