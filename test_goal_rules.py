import unittest
from datetime import date

from goal_rules import check_goal, plan_goal_change


class CheckGoalTest(unittest.TestCase):
    def test_weekly_fifteen_km(self):
        self.assertIsNone(check_goal("distance", 15))

    def test_half_km_is_ok(self):
        self.assertIsNone(check_goal("distance", 12.5))

    def test_weekly_volume_from_calculator(self):
        self.assertIsNone(check_goal("volume", 40 * 3 * 12 * 2))

    def test_reps_must_be_integer(self):
        self.assertIsNotNone(check_goal("reps", 100.5))

    def test_minutes_must_be_integer(self):
        self.assertIsNotNone(check_goal("minutes", 30.5))

    def test_zero_is_rejected(self):
        self.assertIsNotNone(check_goal("distance", 0))

    def test_too_large_is_rejected(self):
        self.assertIsNotNone(check_goal("distance", 5000))

    def test_unknown_metric(self):
        self.assertIsNotNone(check_goal("days", 3))


class PlanGoalChangeTest(unittest.TestCase):
    def test_old_goal_from_earlier_week_is_split(self):
        self.assertEqual(plan_goal_change(date(2026, 11, 22), date(2026, 12, 6)), "split")

    def test_goal_started_this_week_without_records_is_updated_in_place(self):
        self.assertEqual(plan_goal_change(date(2026, 11, 29), date(2026, 11, 29)), "in_place")

    def test_goal_scheduled_for_next_week_is_updated_in_place(self):
        self.assertEqual(plan_goal_change(date(2026, 12, 6), date(2026, 12, 6)), "in_place")


if __name__ == "__main__":
    unittest.main()
