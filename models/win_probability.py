"""
Win probability model.

Logistic on the Vegas spread, blended with the moneyline implied prob
and adjusted by recent form and injuries. Coefficients are calibrated
from public NBA data; see README for details.
"""
import numpy as np
import pandas as pd


# Historical calibration: Vegas spread -> home win probability
# Derived from 10+ seasons of NBA data where spread is a strong predictor.
# A logistic function P(home_win) = 1 / (1 + exp(-k * (spread + intercept)))
# with k ~= 0.16 and intercept accounting for home court (~3.2 pts).
SPREAD_COEFFICIENT = -0.16
HOME_COURT_ADVANTAGE = 3.2


def implied_probability_from_moneyline(ml: float) -> float:
    """Convert American moneyline odds to implied probability."""
    if ml is None or pd.isna(ml):
        return 0.5
    ml = float(ml)
    if ml > 0:
        return 100.0 / (ml + 100.0)
    else:
        return abs(ml) / (abs(ml) + 100.0)


def spread_to_win_probability(spread: float) -> float:
    """
    Convert point spread to win probability using logistic model.
    Negative spread = favored. Returns probability for the team the spread applies to.
    """
    if spread is None or pd.isna(spread):
        return 0.5
    return 1.0 / (1.0 + np.exp(-SPREAD_COEFFICIENT * float(spread)))


def compute_rest_adjustment(rest_days) -> float:
    """
    Probability adjustment for schedule fatigue.

    Back-to-backs are a well-documented disadvantage (roughly 1-2 points
    of margin); extended rest is a small positive. Returns a value in
    [-0.015, +0.008].
    """
    if rest_days is None or pd.isna(rest_days):
        return 0.0
    rest_days = int(rest_days)
    if rest_days <= 0:      # played yesterday -> back-to-back tonight
        return -0.015
    if rest_days == 1:      # standard one day off
        return 0.0
    if rest_days == 2:
        return 0.004
    return 0.008            # 3+ days rest


def expected_value(model_prob: float, american_ml: float, stake: float = 100.0) -> float | None:
    """
    Expected profit on a `stake` bet at the given American odds, using the
    model's win probability. Positive EV = the model thinks the bet is +value.
    """
    if american_ml is None or pd.isna(american_ml) or model_prob is None:
        return None
    ml = float(american_ml)
    profit = stake * (ml / 100.0) if ml > 0 else stake * (100.0 / abs(ml))
    return model_prob * profit - (1.0 - model_prob) * stake


def kelly_fraction(model_prob: float, american_ml: float,
                   fraction: float = 0.25, cap: float = 0.10) -> float:
    """
    Fractional Kelly stake as a share of bankroll.

    Full Kelly is too aggressive for noisy model probabilities, so default
    to quarter-Kelly and cap at 10% of bankroll. Returns 0 when there is
    no positive edge.
    """
    if american_ml is None or pd.isna(american_ml) or model_prob is None:
        return 0.0
    ml = float(american_ml)
    b = (ml / 100.0) if ml > 0 else (100.0 / abs(ml))  # profit per $1 staked
    full = (model_prob * (b + 1.0) - 1.0) / b
    return float(max(0.0, min(cap, full * fraction)))


def compute_form_adjustment(
    last5_w: int = 0,
    last5_net_rtg: float = 0.0,
    players_out: int = 0,
    players_questionable: int = 0,
) -> float:
    """
    Compute a probability adjustment based on recent form and injuries.
    Returns a value in [-0.10, +0.10] to add to base win probability.
    """
    form_adj = 0.0

    # Winning momentum: each win above .500 in last 5 adds ~1%
    win_pct_above_500 = (last5_w / 5.0) - 0.5
    form_adj += win_pct_above_500 * 0.04

    # Net rating signal: strong net rating adds up to ~3%
    form_adj += np.clip(last5_net_rtg * 0.003, -0.03, 0.03)

    # Injury penalty: each player out costs ~2%, questionable ~0.5%
    injury_penalty = (players_out * 0.02) + (players_questionable * 0.005)
    form_adj -= injury_penalty

    return np.clip(form_adj, -0.10, 0.10)


def predict_game(
    spread_away: float = None,
    ml_home: float = None,
    ml_away: float = None,
    home_last5_w: int = 2,
    home_last5_net_rtg: float = 0.0,
    away_last5_w: int = 2,
    away_last5_net_rtg: float = 0.0,
    home_players_out: int = 0,
    home_players_questionable: int = 0,
    away_players_out: int = 0,
    away_players_questionable: int = 0,
    home_rest_days=None,
    away_rest_days=None,
) -> dict:
    """
    Predict win probability for a single game.

    Returns dict with home_win_pct, away_win_pct, confidence, model_signals.
    """
    signals = {}

    # Signal 1: Spread-based probability (primary signal)
    if spread_away is not None and not pd.isna(spread_away):
        home_spread = -float(spread_away)
        spread_prob_home = spread_to_win_probability(home_spread)
        signals["spread"] = spread_prob_home
    else:
        spread_prob_home = 0.5

    # Signal 2: Moneyline implied probability
    if ml_home is not None and not pd.isna(ml_home):
        ml_prob_home = implied_probability_from_moneyline(ml_home)
        ml_prob_away = implied_probability_from_moneyline(ml_away)
        # Remove vig by normalizing
        total = ml_prob_home + ml_prob_away
        if total > 0:
            ml_prob_home = ml_prob_home / total
        signals["moneyline"] = ml_prob_home
    else:
        ml_prob_home = 0.5

    # Blend spread and moneyline (spread is more predictive)
    if "spread" in signals and "moneyline" in signals:
        base_prob_home = 0.65 * spread_prob_home + 0.35 * ml_prob_home
    elif "spread" in signals:
        base_prob_home = spread_prob_home
    elif "moneyline" in signals:
        base_prob_home = ml_prob_home
    else:
        base_prob_home = 0.5

    # Signal 3: Form adjustments
    home_form_adj = compute_form_adjustment(
        home_last5_w, home_last5_net_rtg, home_players_out, home_players_questionable
    )
    away_form_adj = compute_form_adjustment(
        away_last5_w, away_last5_net_rtg, away_players_out, away_players_questionable
    )

    # Apply form differential to base probability
    form_diff = home_form_adj - away_form_adj
    signals["form_adjustment"] = form_diff

    # Signal 4: schedule (rest / back-to-back) differential
    rest_diff = compute_rest_adjustment(home_rest_days) - compute_rest_adjustment(away_rest_days)
    signals["rest_adjustment"] = rest_diff

    final_prob_home = np.clip(base_prob_home + form_diff + rest_diff, 0.02, 0.98)
    final_prob_away = 1.0 - final_prob_home

    # Confidence: how far from 50/50 the prediction is
    confidence = abs(final_prob_home - 0.5) * 2  # 0 = coin flip, 1 = certain

    return {
        "home_win_pct": round(final_prob_home * 100, 1),
        "away_win_pct": round(final_prob_away * 100, 1),
        "confidence": round(confidence, 3),
        "signals": signals,
        "edge": _detect_edge(spread_prob_home, final_prob_home),
    }


def _detect_edge(market_prob: float, model_prob: float) -> dict | None:
    """Detect if the model disagrees with the market by a meaningful margin."""
    diff = model_prob - market_prob
    if abs(diff) < 0.03:
        return None
    return {
        "direction": "home" if diff > 0 else "away",
        "magnitude": float(round(abs(diff) * 100, 1)),
        "label": "Strong" if abs(diff) > 0.06 else "Moderate",
    }
