"""
Backtest the form + home-court + rest signal against completed games.

Walks back through ESPN scoreboards, rebuilds each team's rolling last-5
form *as it stood before each game*, predicts the winner, and scores the
prediction against the real result. No betting lines are involved: this
isolates and validates the model's non-market component, since historical
odds aren't stored. Daily scoreboard JSON is cached under
data/backtest_cache/ so re-runs are instant.

    python models/backtest.py --days 200

Outputs:
    data/backtest_games.csv    one row per scored game
    data/backtest_summary.csv  headline metrics
"""
import os
import sys
import json
import argparse
import logging
from collections import defaultdict, deque
from datetime import datetime, timedelta

import requests
import pandas as pd
import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DATA_DIR
from models.win_probability import spread_to_win_probability

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
HEADERS = {"User-Agent": "Mozilla/5.0"}
CACHE_DIR = os.path.join(DATA_DIR, "backtest_cache")

# Calibrated via --fit on the 2025-26 season: the classic ~3 point home
# court advantage was too strong (league home win rate ran ~55%), which
# made every probability bucket overconfident toward the home side.
HCA_PTS = 1.5
# How much of the last-5 net-rating gap translates into expected margin.
# Net rating over 5 games is noisy, so it gets heavily discounted.
NET_RTG_TO_MARGIN = 0.35
B2B_PENALTY_PTS = 1.5
LONG_REST_BONUS_PTS = 0.5
MIN_PRIOR_GAMES = 3


def fetch_day(date_str: str) -> list:
    """Scoreboard events for one YYYYMMDD day, cached on disk."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f"{date_str}.json")
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            return json.load(f)
    try:
        resp = requests.get(ESPN_SCOREBOARD, params={"dates": date_str},
                            headers=HEADERS, timeout=15)
        resp.raise_for_status()
        events = resp.json().get("events", [])
    except Exception as e:
        log.warning("fetch failed for %s: %s", date_str, e)
        return []
    with open(cache_path, "w") as f:
        json.dump(events, f)
    return events


def collect_games(days: int) -> list:
    """All completed games in the window, oldest first."""
    est = pytz.timezone("US/Eastern")
    today = datetime.now(est)
    games = []
    for days_ago in range(days, 0, -1):
        d = today - timedelta(days=days_ago)
        for event in fetch_day(d.strftime("%Y%m%d")):
            comp = event["competitions"][0]
            if not comp.get("status", {}).get("type", {}).get("completed", False):
                continue
            try:
                home = next(t for t in comp["competitors"] if t["homeAway"] == "home")
                away = next(t for t in comp["competitors"] if t["homeAway"] == "away")
                games.append({
                    "date": d.date(),
                    "home": home["team"]["abbreviation"],
                    "away": away["team"]["abbreviation"],
                    "home_pts": int(home["score"]),
                    "away_pts": int(away["score"]),
                    "home_won": bool(home.get("winner", False)),
                })
            except (StopIteration, KeyError, ValueError, TypeError):
                continue
    log.info("collected %d completed games over %d days", len(games), days)
    return games


def predict_home_prob(home_form: deque, away_form: deque,
                      home_rest: int, away_rest: int,
                      hca: float = HCA_PTS,
                      net_coef: float = NET_RTG_TO_MARGIN) -> float:
    """Expected-margin model: net-rating gap + home court + rest, through
    the same logistic used by the live dashboard."""
    h_net = sum(m for m in home_form) / len(home_form)
    a_net = sum(m for m in away_form) / len(away_form)

    margin = hca + net_coef * (h_net - a_net)
    if home_rest == 0:
        margin -= B2B_PENALTY_PTS
    elif home_rest >= 3:
        margin += LONG_REST_BONUS_PTS
    if away_rest == 0:
        margin += B2B_PENALTY_PTS
    elif away_rest >= 3:
        margin -= LONG_REST_BONUS_PTS

    return float(spread_to_win_probability(-margin))


def run_backtest(days: int, hca: float = HCA_PTS,
                 net_coef: float = NET_RTG_TO_MARGIN) -> pd.DataFrame:
    games = collect_games(days)

    form: dict[str, deque] = defaultdict(lambda: deque(maxlen=5))  # margins
    last_played: dict[str, object] = {}
    rows = []

    for g in games:
        h, a = g["home"], g["away"]

        if len(form[h]) >= MIN_PRIOR_GAMES and len(form[a]) >= MIN_PRIOR_GAMES:
            h_rest = (g["date"] - last_played[h]).days - 1 if h in last_played else 2
            a_rest = (g["date"] - last_played[a]).days - 1 if a in last_played else 2
            prob = predict_home_prob(form[h], form[a], h_rest, a_rest, hca, net_coef)
            rows.append({
                "date": g["date"],
                "matchup": f"{a} @ {h}",
                "model_home_prob": round(prob, 4),
                "picked_home": prob >= 0.5,
                "home_won": g["home_won"],
                "correct": (prob >= 0.5) == g["home_won"],
                "home_net5": round(sum(form[h]) / len(form[h]), 2),
                "away_net5": round(sum(form[a]) / len(form[a]), 2),
                "home_rest": h_rest,
                "away_rest": a_rest,
            })

        # update state AFTER predicting (no lookahead)
        margin = g["home_pts"] - g["away_pts"]
        form[h].append(margin)
        form[a].append(-margin)
        last_played[h] = g["date"]
        last_played[a] = g["date"]

    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    n = len(df)
    acc = df["correct"].mean()
    brier = ((df["model_home_prob"] - df["home_won"].astype(float)) ** 2).mean()

    home_baseline = df["home_won"].mean()  # accuracy of always picking home
    net_pick = ((df["home_net5"] >= df["away_net5"]) == df["home_won"]).mean()

    # calibration: do games called at X% actually land near X%?
    bins = pd.cut(df["model_home_prob"], [0, 0.4, 0.5, 0.6, 0.7, 1.0])
    calib = df.groupby(bins, observed=True).agg(
        games=("home_won", "size"),
        predicted=("model_home_prob", "mean"),
        actual=("home_won", "mean"),
    ).round(3)

    print("\n=== Backtest results ===")
    print(f"games scored:            {n}")
    print(f"model accuracy:          {acc:.1%}")
    print(f"brier score:             {brier:.4f}  (lower is better; 0.25 = coin flip)")
    print(f"always-pick-home:        {home_baseline:.1%}")
    print(f"pick-better-net-rating:  {net_pick:.1%}")
    print("\ncalibration by predicted home-win bucket:")
    print(calib.to_string())

    return pd.DataFrame([{
        "games_scored": n,
        "model_accuracy": round(acc, 4),
        "brier_score": round(brier, 4),
        "baseline_home": round(home_baseline, 4),
        "baseline_net_rtg": round(net_pick, 4),
        "window_days": None,  # filled by caller
        "generated_at": datetime.now().strftime("%Y-%m-%d"),
    }])


def fit(days: int):
    """Grid-search HCA and net-rating coefficient, scored on Brier."""
    results = []
    for hca in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
        for coef in (0.25, 0.35, 0.45):
            df = run_backtest(days, hca, coef)
            brier = ((df["model_home_prob"] - df["home_won"].astype(float)) ** 2).mean()
            results.append({"hca": hca, "net_coef": coef,
                            "accuracy": round(df["correct"].mean(), 4),
                            "brier": round(brier, 4)})
    table = pd.DataFrame(results).sort_values("brier")
    print("\n=== Fit grid (sorted by Brier, best first) ===")
    print(table.to_string(index=False))
    best = table.iloc[0]
    print(f"\nbest: hca={best.hca}, net_coef={best.net_coef} "
          f"(brier {best.brier}, accuracy {best.accuracy:.1%})")


def main():
    parser = argparse.ArgumentParser(description="Backtest the form/rest signal")
    parser.add_argument("--days", type=int, default=200,
                        help="lookback window in days (default 200)")
    parser.add_argument("--fit", action="store_true",
                        help="grid-search calibration params instead of one run")
    args = parser.parse_args()

    if args.fit:
        fit(args.days)
        return

    df = run_backtest(args.days)
    if df.empty:
        log.error("no games scored; window may be too short")
        sys.exit(1)

    games_path = os.path.join(DATA_DIR, "backtest_games.csv")
    df.to_csv(games_path, index=False)
    log.info("per-game results: %s", games_path)

    summary = summarize(df)
    summary["window_days"] = args.days
    summary_path = os.path.join(DATA_DIR, "backtest_summary.csv")
    summary.to_csv(summary_path, index=False)
    log.info("summary: %s", summary_path)


if __name__ == "__main__":
    main()
