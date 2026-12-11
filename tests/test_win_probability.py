import pytest

from models.win_probability import (
    implied_probability_from_moneyline,
    spread_to_win_probability,
    compute_form_adjustment,
    compute_rest_adjustment,
    expected_value,
    kelly_fraction,
    predict_game,
)


class TestImpliedProbability:
    def test_even_odds(self):
        assert implied_probability_from_moneyline(100) == pytest.approx(0.5)

    def test_standard_juice(self):
        assert implied_probability_from_moneyline(-110) == pytest.approx(110 / 210)

    def test_underdog(self):
        assert implied_probability_from_moneyline(150) == pytest.approx(0.4)

    def test_favorite_and_dog_are_complementary_before_vig(self):
        # -150 / +150 without vig should mirror around the same number
        fav = implied_probability_from_moneyline(-150)
        dog = implied_probability_from_moneyline(150)
        assert fav + dog == pytest.approx(1.0)

    def test_missing_input_defaults_to_coin_flip(self):
        assert implied_probability_from_moneyline(None) == 0.5


class TestSpreadModel:
    def test_pickem_is_even(self):
        assert spread_to_win_probability(0) == pytest.approx(0.5)

    def test_favorite_monotonicity(self):
        # bigger favorites should always have higher win probability
        p3, p7, p12 = (spread_to_win_probability(-s) for s in (3, 7, 12))
        assert 0.5 < p3 < p7 < p12 < 1.0

    def test_symmetry(self):
        assert spread_to_win_probability(-5) == pytest.approx(
            1 - spread_to_win_probability(5))


class TestAdjustments:
    def test_form_adjustment_clamped(self):
        assert compute_form_adjustment(5, 50.0, 0, 0) <= 0.10
        assert compute_form_adjustment(0, -50.0, 5, 5) >= -0.10

    def test_injuries_reduce_adjustment(self):
        healthy = compute_form_adjustment(3, 2.0, 0, 0)
        hurt = compute_form_adjustment(3, 2.0, 2, 1)
        assert hurt < healthy

    def test_back_to_back_penalty(self):
        assert compute_rest_adjustment(0) < 0

    def test_normal_rest_is_neutral(self):
        assert compute_rest_adjustment(1) == 0.0

    def test_long_rest_bonus(self):
        assert compute_rest_adjustment(4) > compute_rest_adjustment(2) > 0

    def test_missing_rest_is_neutral(self):
        assert compute_rest_adjustment(None) == 0.0


class TestExpectedValue:
    def test_positive_edge_positive_ev(self):
        # 55% to win at even odds is a +$10 bet per $100
        assert expected_value(0.55, 100) == pytest.approx(10.0)

    def test_fair_coin_at_juice_is_negative(self):
        assert expected_value(0.5, -110) < 0

    def test_missing_odds(self):
        assert expected_value(0.6, None) is None


class TestKelly:
    def test_no_edge_means_no_bet(self):
        assert kelly_fraction(0.5, -110) == 0.0

    def test_positive_edge_positive_stake(self):
        assert kelly_fraction(0.60, 100) > 0

    def test_cap(self):
        assert kelly_fraction(0.95, 300) <= 0.10

    def test_quarter_kelly_scaling(self):
        # small enough edge that the 10% bankroll cap doesn't kick in
        full = kelly_fraction(0.53, 100, fraction=1.0)
        quarter = kelly_fraction(0.53, 100, fraction=0.25)
        assert full < 0.10
        assert quarter == pytest.approx(full / 4)


class TestPredictGame:
    def test_vig_removal_neutral_lines(self):
        pred = predict_game(spread_away=0, ml_home=-110, ml_away=-110)
        assert pred["home_win_pct"] == pytest.approx(50.0, abs=0.1)

    def test_home_favorite(self):
        pred = predict_game(spread_away=6.5, ml_home=-260, ml_away=210)
        assert pred["home_win_pct"] > 60

    def test_probabilities_sum_to_100(self):
        pred = predict_game(spread_away=3.5, ml_home=-160, ml_away=140)
        assert pred["home_win_pct"] + pred["away_win_pct"] == pytest.approx(100.0)

    def test_form_moves_the_number(self):
        flat = predict_game(spread_away=2.0, ml_home=-130, ml_away=110)
        hot_home = predict_game(spread_away=2.0, ml_home=-130, ml_away=110,
                                home_last5_w=5, home_last5_net_rtg=10,
                                away_last5_w=0, away_last5_net_rtg=-10)
        assert hot_home["home_win_pct"] > flat["home_win_pct"]

    def test_b2b_hurts_home(self):
        rested = predict_game(spread_away=2.0, ml_home=-130, ml_away=110,
                              home_rest_days=1, away_rest_days=1)
        tired = predict_game(spread_away=2.0, ml_home=-130, ml_away=110,
                             home_rest_days=0, away_rest_days=1)
        assert tired["home_win_pct"] < rested["home_win_pct"]

    def test_edge_detection_thresholds(self):
        # identical signals -> no edge
        pred = predict_game(spread_away=0, ml_home=-110, ml_away=-110)
        assert pred["edge"] is None
        # strong form mismatch on a near-even line -> flagged edge
        pred = predict_game(spread_away=1.0, ml_home=-115, ml_away=-105,
                            home_last5_w=5, home_last5_net_rtg=12,
                            away_last5_w=0, away_last5_net_rtg=-12)
        assert pred["edge"] is not None
        assert pred["edge"]["direction"] == "home"

    def test_no_inputs_is_coin_flip(self):
        pred = predict_game()
        assert pred["home_win_pct"] == pytest.approx(50.0)
