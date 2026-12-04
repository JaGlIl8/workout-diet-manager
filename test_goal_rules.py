import unittest
from datetime import date

from goal_rules import check_goal, plan_goal_change


def goal(kind="cardio", supports_distance=True, goal_type="days", target_value=3, **cond):
    values = dict(min_minutes=None, min_distance_km=None, min_sets=None, min_reps=None)
    values.update(cond)
    return check_goal(kind, supports_distance, goal_type, target_value, **values)


class DaysGoalTest(unittest.TestCase):
    def test_run_three_days_thirty_minutes(self):
        self.assertIsNone(goal(min_minutes=30))

    def test_squat_three_days_three_sets_of_twelve(self):
        self.assertIsNone(goal(kind="strength", supports_distance=False, min_sets=3, min_reps=12))

    def test_eight_days_is_rejected(self):
        self.assertIsNotNone(goal(target_value=8))

    def test_half_day_is_rejected(self):
        self.assertIsNotNone(goal(target_value=2.5))

    def test_cardio_with_sets_is_rejected(self):
        self.assertIsNotNone(goal(min_sets=3))

    def test_distance_condition_needs_distance_activity(self):
        self.assertIsNotNone(goal(supports_distance=False, min_distance_km=3))


class TotalGoalTest(unittest.TestCase):
    def test_weekly_thirty_km(self):
        self.assertIsNone(goal(goal_type="total_distance", target_value=30))

    def test_distance_goal_on_jump_rope_is_rejected(self):
        self.assertIsNotNone(goal(goal_type="total_distance", supports_distance=False, target_value=30))

    def test_total_minutes_with_condition_is_rejected(self):
        self.assertIsNotNone(goal(goal_type="total_minutes", target_value=150, min_minutes=30))

    def test_total_sets_for_strength(self):
        self.assertIsNone(goal(kind="strength", supports_distance=False, goal_type="total_sets",
                               target_value=12, min_reps=10))

    def test_total_sets_for_cardio_is_rejected(self):
        self.assertIsNotNone(goal(goal_type="total_sets", target_value=12))


class PlanGoalChangeTest(unittest.TestCase):
    def test_old_goal_from_earlier_week_is_split(self):
        self.assertEqual(plan_goal_change(date(2026, 11, 22), date(2026, 12, 6)), "split")

    def test_goal_started_this_week_without_records_is_updated_in_place(self):
        self.assertEqual(plan_goal_change(date(2026, 11, 29), date(2026, 11, 29)), "in_place")

    def test_goal_scheduled_for_next_week_is_updated_in_place(self):
        self.assertEqual(plan_goal_change(date(2026, 12, 6), date(2026, 12, 6)), "in_place")


if __name__ == "__main__":
    unittest.main()
