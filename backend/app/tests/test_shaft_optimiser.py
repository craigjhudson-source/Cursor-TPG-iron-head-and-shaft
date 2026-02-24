"""Tests for shaft_optimiser: fit score, speed bands, breakdown."""
import unittest
from app.fitting.shaft_optimiser import (
    _fit_score,
    _fit_score_breakdown,
    _speed_fit_score,
    _flex_stiffness_order,
    _launch_spin_match_penalty,
    SPEED_FIT_PENALTY_CAP,
    WEIGHT_PENALTY_CAP,
    CPM_PENALTY_CAP,
    FLEX_PENALTY_CAP,
)


class TestShaftOptimiser(unittest.TestCase):
    def test_flex_stiffness_order(self):
        self.assertEqual(_flex_stiffness_order("R"), 2)
        self.assertEqual(_flex_stiffness_order("S"), 3)
        self.assertEqual(_flex_stiffness_order("X"), 4)
        self.assertEqual(_flex_stiffness_order("L"), 0)
        self.assertEqual(_flex_stiffness_order(None), 2)
        self.assertEqual(_flex_stiffness_order("Stiff"), 3)
        self.assertEqual(_flex_stiffness_order("6.0"), 2)

    def test_speed_fit_score_no_speed(self):
        p = {"weight": 110, "butt_cpm": 290}
        self.assertEqual(_speed_fit_score(p, None), 0.0)

    def test_speed_fit_score_in_band(self):
        p = {"weight": 110, "butt_cpm": 290}
        self.assertEqual(_speed_fit_score(p, 90.0), 0.0)

    def test_speed_fit_score_too_light(self):
        p = {"weight": 100, "butt_cpm": 290}
        self.assertEqual(_speed_fit_score(p, 90.0), 5.0)

    def test_speed_fit_score_too_soft(self):
        p = {"weight": 110, "butt_cpm": 270}
        self.assertAlmostEqual(_speed_fit_score(p, 90.0), 7.5)

    def test_fit_score_gamer_identical(self):
        p = {"weight": 110, "butt_cpm": 290, "flex": "S"}
        score = _fit_score(p, gamer_weight=110, gamer_cpm=290, gamer_flex_order=3, club_speed_mph=90)
        self.assertEqual(score, 100)

    def test_fit_score_breakdown_returns_breakdown(self):
        p = {"weight": 120, "butt_cpm": 300, "flex": "X"}
        score, breakdown = _fit_score_breakdown(
            p, 110, 290, 3, club_speed_mph=90
        )
        self.assertIn("total_penalty", breakdown)
        self.assertIn("speed_fit_penalty", breakdown)
        self.assertIn("weight_penalty", breakdown)
        self.assertIn("cpm_penalty", breakdown)
        self.assertIn("flex_penalty", breakdown)
        self.assertEqual(score, int(100 - breakdown["total_penalty"]))
        self.assertEqual(breakdown["weight_penalty"], min(10 / 5.0, WEIGHT_PENALTY_CAP))
        self.assertEqual(breakdown["cpm_penalty"], min(10 / 10.0, CPM_PENALTY_CAP))
        self.assertLessEqual(breakdown["flex_penalty"], FLEX_PENALTY_CAP)


    def test_fit_score_caps(self):
        p = {"weight": 50, "butt_cpm": 200, "flex": "L"}
        score, breakdown = _fit_score_breakdown(
            p, gamer_weight=120, gamer_cpm=320, gamer_flex_order=4, club_speed_mph=95
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertLessEqual(breakdown["weight_penalty"], WEIGHT_PENALTY_CAP)
        self.assertLessEqual(breakdown["cpm_penalty"], CPM_PENALTY_CAP)
        self.assertLessEqual(breakdown["flex_penalty"], FLEX_PENALTY_CAP)
        self.assertLessEqual(breakdown["speed_fit_penalty"], SPEED_FIT_PENALTY_CAP)

    def test_launch_spin_match_penalty_no_target(self):
        p = {"launch": 1.0, "spin": 1.2}
        self.assertEqual(_launch_spin_match_penalty(p, None, None), 0.0)

    def test_launch_spin_match_penalty_match(self):
        p = {"launch": 1.0, "spin": 1.2}
        self.assertEqual(_launch_spin_match_penalty(p, "mid", "mid"), 0.0)

    def test_launch_spin_match_penalty_mismatch(self):
        p = {"launch": 0.4, "spin": 0.5}
        self.assertGreater(_launch_spin_match_penalty(p, "high", "high"), 0)


if __name__ == "__main__":
    unittest.main()
