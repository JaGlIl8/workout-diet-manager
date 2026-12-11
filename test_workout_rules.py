import unittest

from workout_rules import MINUTES_PER_DAY, check_day_minutes, check_metrics, workout_amount


def check(metric, **kw):
    values = dict(minutes=None, distance_km=None, sets=None, reps=None, weight_kg=None)
    values.update(kw)
    return check_metrics(metric, **values)


class DistanceTest(unittest.TestCase):
    def test_distance_only_is_ok(self):
        self.assertIsNone(check("distance", distance_km=5))

    def test_distance_with_minutes_is_ok(self):
        self.assertIsNone(check("distance", distance_km=5, minutes=30))

    def test_minutes_only_is_rejected(self):
        self.assertIsNotNone(check("distance", minutes=30))

    def test_sets_not_allowed(self):
        self.assertIsNotNone(check("distance", distance_km=5, sets=3, reps=10))


class MinutesTest(unittest.TestCase):
    def test_plank_minutes_is_ok(self):
        self.assertIsNone(check("minutes", minutes=3))

    def test_missing_minutes_is_rejected(self):
        self.assertIsNotNone(check("minutes"))

    def test_extra_fields_rejected(self):
        self.assertIsNotNone(check("minutes", minutes=3, sets=3, reps=10))


class RepsTest(unittest.TestCase):
    def test_sets_and_reps_is_ok(self):
        self.assertIsNone(check("reps", sets=3, reps=15))

    def test_sets_without_reps_is_rejected(self):
        self.assertIsNotNone(check("reps", sets=3))

    def test_weight_is_rejected(self):
        self.assertIsNotNone(check("reps", sets=3, reps=15, weight_kg=10))


class VolumeTest(unittest.TestCase):
    def test_weight_sets_reps_is_ok(self):
        self.assertIsNone(check("volume", sets=3, reps=12, weight_kg=40))

    def test_missing_weight_is_rejected(self):
        self.assertIsNotNone(check("volume", sets=3, reps=12))

    def test_zero_weight_is_rejected(self):
        self.assertIsNotNone(check("volume", sets=3, reps=12, weight_kg=0))

    def test_distance_is_rejected(self):
        self.assertIsNotNone(check("volume", sets=3, reps=12, weight_kg=40, distance_km=1))


class AmountTest(unittest.TestCase):
    def test_volume_is_weight_times_sets_times_reps(self):
        self.assertEqual(workout_amount("volume", None, None, 3, 12, 40), 1440)

    def test_reps_is_sets_times_reps(self):
        self.assertEqual(workout_amount("reps", None, None, 3, 15, None), 45)

    def test_distance(self):
        self.assertEqual(workout_amount("distance", 30, 5.5, None, None, None), 5.5)

    def test_minutes(self):
        self.assertEqual(workout_amount("minutes", 3, None, None, None, None), 3)


if __name__ == "__main__":
    unittest.main()


class DayMinutesTest(unittest.TestCase):
    def test_full_day_is_ok(self):
        self.assertIsNone(check_day_minutes(MINUTES_PER_DAY))

    def test_over_a_day_is_rejected(self):
        self.assertIn("2250", check_day_minutes(2250))

    def test_fractional_minutes_just_over_is_rejected(self):
        self.assertIsNotNone(check_day_minutes(MINUTES_PER_DAY + 0.5))
