import unittest

from nutrition_rules import (
    base_targets,
    check_profile,
    day_targets,
    exercise_kcal,
    ree,
    workout_minutes,
)


class ReeTest(unittest.TestCase):
    def test_matches_dri_table_male_19_30(self):
        self.assertAlmostEqual(ree("M", 25, 64, 171), 1421, delta=3)

    def test_matches_dri_table_female_19_30(self):
        self.assertAlmostEqual(ree("F", 25, 52, 159), 1105, delta=3)


class BaseTargetsTest(unittest.TestCase):
    def test_maintenance_close_to_dri_low_activity_male(self):
        t = base_targets("M", 25, 171, 64, "maintain")
        self.assertAlmostEqual(t["calories"], 1850, delta=15)

    def test_maintenance_close_to_dri_low_activity_female(self):
        t = base_targets("F", 25, 159, 52, "maintain")
        self.assertAlmostEqual(t["calories"], 1450, delta=20)

    def test_protein_is_1_1_per_kg(self):
        self.assertEqual(base_targets("M", 25, 171, 64, "maintain")["protein_g"], 70)

    def test_protein_is_1_2_per_kg_from_70(self):
        self.assertEqual(base_targets("F", 72, 150, 50, "maintain")["protein_g"], 60)

    def test_carbs_within_amdr(self):
        for args in [("M", 25, 171, 64), ("F", 25, 159, 52), ("M", 45, 180, 90), ("F", 60, 153, 52)]:
            for objective in ("lose", "maintain", "gain"):
                t = base_targets(*args, objective)
                percent = t["carbs_g"] * 4 / t["calories"] * 100
                self.assertGreaterEqual(percent, 50, (args, objective))
                self.assertLessEqual(percent, 65, (args, objective))
                self.assertGreaterEqual(t["carbs_g"], 130)

    def test_lose_never_below_ree(self):
        t = base_targets("F", 60, 150, 45, "lose")
        self.assertGreaterEqual(t["calories"], t["breakdown"]["ree"] - 5)

    def test_fiber_and_sodium(self):
        t = base_targets("M", 25, 171, 64, "maintain")
        self.assertEqual(t["fiber_g"], round(t["calories"] / 1000 * 14))
        self.assertEqual(t["sodium_mg"], 2300)


class ExerciseTest(unittest.TestCase):
    def test_running_30_minutes_includes_epee(self):
        self.assertAlmostEqual(exercise_kcal(8.0, 70, 30), 245 + 280 * 0.08)

    def test_moderate_activity_uses_5_percent(self):
        self.assertAlmostEqual(exercise_kcal(4.3, 60, 60), 3.3 * 60 + 4.3 * 60 * 0.05)

    def test_minutes_given_are_used(self):
        self.assertEqual(workout_minutes("running", 30, 5, None), (30, False))

    def test_distance_is_estimated(self):
        self.assertEqual(workout_minutes("running", None, 5, None), (30, True))

    def test_sets_are_estimated(self):
        self.assertEqual(workout_minutes("weighted_squat", None, None, 4), (8, True))

    def test_extra_goes_to_carbs(self):
        base = {"calories": 2000, "protein_g": 70, "fat_g": 56, "carbs_g": 304, "fiber_g": 28, "sodium_mg": 2300}
        day = day_targets(base, 247)
        self.assertEqual(day["calories"], 2250)
        self.assertEqual(day["carbs_g"], 304 + 62)


class ProfileCheckTest(unittest.TestCase):
    def test_valid(self):
        self.assertIsNone(check_profile("M", 2000, 175, "maintain", 2026))

    def test_18_is_rejected(self):
        self.assertIsNotNone(check_profile("M", 2008, 170, "maintain", 2026))

    def test_bad_sex(self):
        self.assertIsNotNone(check_profile("X", 2000, 175, "maintain", 2026))


if __name__ == "__main__":
    unittest.main()
