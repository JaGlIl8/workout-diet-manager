import unittest
from datetime import date, datetime, timezone

from weeks import (
    editable_range,
    goal_effective_week,
    is_editable,
    require_week_start,
    today_local,
    week_days,
    week_start,
)


# 2026-11-29 和 2026-12-06 都是週日，看日期時可以對照
class WeekStartTest(unittest.TestCase):
    def test_saturday_goes_back_to_sunday(self):
        self.assertEqual(week_start(date(2026, 12, 5)), date(2026, 11, 29))

    def test_sunday_is_its_own_start(self):
        self.assertEqual(week_start(date(2026, 11, 29)), date(2026, 11, 29))

    def test_monday(self):
        self.assertEqual(week_start(date(2026, 11, 30)), date(2026, 11, 29))

    def test_across_new_year(self):
        self.assertEqual(week_start(date(2027, 1, 2)), date(2026, 12, 27))

    def test_week_days_has_seven_days_from_sunday_to_saturday(self):
        days = week_days(date(2026, 11, 29))
        self.assertEqual(len(days), 7)
        self.assertEqual(days[0], date(2026, 11, 29))
        self.assertEqual(days[-1], date(2026, 12, 5))


class EditableRangeTest(unittest.TestCase):
    def test_saturday_can_reach_back_to_last_sunday(self):
        self.assertEqual(editable_range(date(2026, 12, 5)), (date(2026, 11, 22), date(2026, 12, 5)))

    def test_sunday_still_has_the_whole_previous_week(self):
        self.assertEqual(editable_range(date(2026, 11, 29)), (date(2026, 11, 22), date(2026, 11, 29)))

    def test_boundaries(self):
        today = date(2026, 12, 5)
        self.assertTrue(is_editable(date(2026, 11, 22), today))
        self.assertFalse(is_editable(date(2026, 11, 21), today))
        self.assertTrue(is_editable(date(2026, 12, 5), today))
        self.assertFalse(is_editable(date(2026, 12, 6), today))


class TodayLocalTest(unittest.TestCase):
    def test_utc_evening_is_already_tomorrow_in_taipei(self):
        now = datetime(2026, 12, 3, 23, 30, tzinfo=timezone.utc)
        self.assertEqual(today_local(now=now), date(2026, 12, 4))

    def test_utc_morning_is_same_day_in_taipei(self):
        now = datetime(2026, 12, 3, 1, 0, tzinfo=timezone.utc)
        self.assertEqual(today_local(now=now), date(2026, 12, 3))


class RequireWeekStartTest(unittest.TestCase):
    def test_sunday_passes(self):
        self.assertEqual(require_week_start(date(2026, 11, 29)), date(2026, 11, 29))

    def test_monday_is_rejected(self):
        with self.assertRaises(ValueError):
            require_week_start(date(2026, 11, 30))


class GoalEffectiveWeekTest(unittest.TestCase):
    def test_with_records_starts_next_week(self):
        self.assertEqual(goal_effective_week(date(2026, 12, 3), True), date(2026, 12, 6))

    def test_without_records_starts_this_week(self):
        self.assertEqual(goal_effective_week(date(2026, 12, 3), False), date(2026, 11, 29))


if __name__ == "__main__":
    unittest.main()
