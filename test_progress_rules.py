import unittest
from datetime import date

from progress_rules import days_left, summarize


class SummarizeTest(unittest.TestCase):
    def test_half_way_distance(self):
        result = summarize("distance", 15, 7.5)
        self.assertEqual(result["remaining"], 7.5)
        self.assertEqual(result["percent"], 50)
        self.assertFalse(result["achieved"])

    def test_nothing_done(self):
        result = summarize("reps", 300, 0)
        self.assertEqual(result["remaining"], 300)
        self.assertEqual(result["percent"], 0)

    def test_exactly_achieved(self):
        result = summarize("volume", 1440, 1440)
        self.assertEqual(result["remaining"], 0)
        self.assertTrue(result["achieved"])

    def test_over_achieved_keeps_real_percent(self):
        result = summarize("distance", 15, 18)
        self.assertEqual(result["remaining"], 0)
        self.assertEqual(result["percent"], 120)
        self.assertTrue(result["achieved"])

    def test_float_noise_is_rounded(self):
        result = summarize("distance", 15, 0.1 + 0.2)
        self.assertEqual(result["done"], 0.3)
        self.assertEqual(result["remaining"], 14.7)

    def test_minutes_are_integers(self):
        result = summarize("minutes", 60, 25)
        self.assertIsInstance(result["remaining"], int)


class DaysLeftTest(unittest.TestCase):
    def test_friday_has_two_days_left(self):
        self.assertEqual(days_left(date(2026, 12, 4), date(2026, 11, 29), date(2026, 12, 5)), 2)

    def test_sunday_has_seven_days_left(self):
        self.assertEqual(days_left(date(2026, 11, 29), date(2026, 11, 29), date(2026, 12, 5)), 7)

    def test_past_week_has_none_left(self):
        self.assertEqual(days_left(date(2026, 12, 4), date(2026, 11, 22), date(2026, 11, 28)), 0)


if __name__ == "__main__":
    unittest.main()
