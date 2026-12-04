import unittest

from workout_rules import check_metrics


def cardio(**kw):
    values = dict(minutes=None, distance_km=None, sets=None, reps=None, weight_kg=None)
    values.update(kw)
    return check_metrics("cardio", True, **values)


def strength(**kw):
    values = dict(minutes=None, distance_km=None, sets=None, reps=None, weight_kg=None)
    values.update(kw)
    return check_metrics("strength", False, **values)


class CardioTest(unittest.TestCase):
    def test_minutes_only_is_ok(self):
        self.assertIsNone(cardio(minutes=30))

    def test_distance_only_is_ok(self):
        self.assertIsNone(cardio(distance_km=5))

    def test_nothing_filled_is_rejected(self):
        self.assertIsNotNone(cardio())

    def test_sets_not_allowed(self):
        self.assertIsNotNone(cardio(minutes=30, sets=3))

    def test_distance_on_activity_without_distance(self):
        self.assertIsNotNone(check_metrics("cardio", False, 10, 2.0, None, None, None))


class StrengthTest(unittest.TestCase):
    def test_sets_and_reps_is_ok(self):
        self.assertIsNone(strength(sets=3, reps=12))

    def test_with_weight_is_ok(self):
        self.assertIsNone(strength(sets=3, reps=12, weight_kg=40))

    def test_plank_minutes_only_is_ok(self):
        self.assertIsNone(strength(minutes=2))

    def test_sets_without_reps_is_rejected(self):
        self.assertIsNotNone(strength(sets=3))

    def test_weight_without_sets_is_rejected(self):
        self.assertIsNotNone(strength(minutes=2, weight_kg=10))

    def test_nothing_filled_is_rejected(self):
        self.assertIsNotNone(strength())

    def test_distance_is_rejected(self):
        self.assertIsNotNone(strength(sets=3, reps=10, distance_km=1))


if __name__ == "__main__":
    unittest.main()
