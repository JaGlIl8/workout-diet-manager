import unittest

from meal_rules import MAX_ITEMS, check_item, check_meal, fill_calories, kcal_from_macros, sum_nutrients


def item(**kw):
    values = dict(food_name="便當", calories=700, protein_g=None, fat_g=None, carbs_g=None,
                  sugar_g=None, fiber_g=None, sodium_mg=None)
    values.update(kw)
    return values


class CheckItemTest(unittest.TestCase):
    def test_name_and_calories_is_ok(self):
        self.assertIsNone(check_item(item()))

    def test_blank_name_rejected(self):
        self.assertIsNotNone(check_item(item(food_name="   ")))

    def test_missing_calories_rejected(self):
        self.assertIsNotNone(check_item(item(calories=None)))

    def test_zero_calories_is_ok(self):
        self.assertIsNone(check_item(item(food_name="無糖綠茶", calories=0)))

    def test_sugar_more_than_carbs_rejected(self):
        self.assertIsNotNone(check_item(item(carbs_g=10, sugar_g=12)))

    def test_sugar_equal_to_carbs_is_ok(self):
        self.assertIsNone(check_item(item(food_name="可樂", calories=140, carbs_g=35, sugar_g=35)))

    def test_sugar_without_carbs_is_ok(self):
        self.assertIsNone(check_item(item(sugar_g=5)))


class CheckMealTest(unittest.TestCase):
    def test_empty_meal_rejected(self):
        self.assertIsNotNone(check_meal([]))

    def test_too_many_items_rejected(self):
        self.assertIsNotNone(check_meal([item()] * (MAX_ITEMS + 1)))

    def test_reports_bad_item(self):
        error = check_meal([item(), item(food_name="豆漿", calories=None)])
        self.assertIn("豆漿", error)

    def test_valid_meal_is_ok(self):
        self.assertIsNone(check_meal([item(), item(food_name="豆漿", calories=120)]))


class SumNutrientsTest(unittest.TestCase):
    def test_sums_and_treats_missing_as_zero(self):
        totals = sum_nutrients([
            item(calories=700, protein_g=25.5, carbs_g=90, sodium_mg=1200),
            item(food_name="豆漿", calories=120, protein_g=7.2, sugar_g=8),
        ])
        self.assertEqual(totals["calories"], 820)
        self.assertEqual(totals["protein_g"], 32.7)
        self.assertEqual(totals["fat_g"], 0)
        self.assertEqual(totals["carbs_g"], 90)
        self.assertEqual(totals["sugar_g"], 8)
        self.assertEqual(totals["sodium_mg"], 1200)

    def test_empty_is_all_zero(self):
        self.assertTrue(all(v == 0 for v in sum_nutrients([]).values()))

    def test_integer_fields_are_int(self):
        totals = sum_nutrients([item(calories=100.6, sodium_mg=10.4)])
        self.assertEqual(totals["calories"], 101)
        self.assertIsInstance(totals["calories"], int)
        self.assertEqual(totals["sodium_mg"], 10)

    def test_avoids_float_noise(self):
        totals = sum_nutrients([item(protein_g=0.1), item(protein_g=0.2)])
        self.assertEqual(totals["protein_g"], 0.3)


class FillCaloriesTest(unittest.TestCase):
    def test_computes_from_all_three(self):
        self.assertEqual(kcal_from_macros(item(protein_g=35, fat_g=28, carbs_g=90)), 752)

    def test_missing_macros_count_as_zero(self):
        self.assertEqual(kcal_from_macros(item(protein_g=25)), 100)

    def test_no_macros_gives_none(self):
        self.assertIsNone(kcal_from_macros(item(sugar_g=5, fiber_g=3)))

    def test_rounds_to_integer(self):
        self.assertEqual(kcal_from_macros(item(fat_g=0.5)), 4)

    def test_keeps_given_calories(self):
        self.assertEqual(fill_calories(item(calories=500, protein_g=10))["calories"], 500)

    def test_keeps_zero_calories(self):
        self.assertEqual(fill_calories(item(calories=0, carbs_g=10))["calories"], 0)

    def test_fills_missing_calories(self):
        filled = fill_calories(item(calories=None, protein_g=9, fat_g=5, carbs_g=8))
        self.assertEqual(filled["calories"], 113)
        self.assertIsNone(check_item(filled))

    def test_does_not_change_original(self):
        original = item(calories=None, protein_g=10)
        fill_calories(original)
        self.assertIsNone(original["calories"])

    def test_still_rejected_without_calories_or_macros(self):
        self.assertIsNotNone(check_item(fill_calories(item(calories=None))))
