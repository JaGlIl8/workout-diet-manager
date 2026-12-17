import unittest

from meal_rules import MAX_ITEMS, NUTRIENT_FIELDS
from meal_vision import ITEM_SCHEMA, RESULT_SCHEMA, build_messages, clean_result


def raw_item(**kw):
    values = {"food_name": "雞腿便當", "portion_desc": "1 個", "confidence": "medium"}
    values.update({field: None for field in NUTRIENT_FIELDS})
    values.update(calories=750, protein_g=35, fat_g=28, carbs_g=90)
    values.update(kw)
    return values


def first(**kw):
    return clean_result({"items": [raw_item(**kw)], "note": ""})["items"][0]


class SchemaTest(unittest.TestCase):
    def test_strict_schema_requires_every_property(self):
        for schema in (ITEM_SCHEMA, RESULT_SCHEMA):
            self.assertEqual(set(schema["required"]), set(schema["properties"]))
            self.assertFalse(schema["additionalProperties"])


class BuildMessagesTest(unittest.TestCase):
    def test_label_uses_high_detail(self):
        image = build_messages("label", "data:image/jpeg;base64,AAAA")[1]["content"][1]["image_url"]
        self.assertEqual(image["detail"], "high")
        self.assertEqual(image["url"], "data:image/jpeg;base64,AAAA")

    def test_photo_uses_low_detail(self):
        image = build_messages("photo", "data:image/jpeg;base64,AAAA")[1]["content"][1]["image_url"]
        self.assertEqual(image["detail"], "low")


class CleanResultTest(unittest.TestCase):
    def test_keeps_valid_item(self):
        item = first()
        self.assertEqual(item["food_name"], "雞腿便當")
        self.assertEqual(item["calories"], 750)
        self.assertEqual(item["confidence"], "medium")

    def test_negative_numbers_become_none(self):
        self.assertIsNone(first(fat_g=-3)["fat_g"])

    def test_booleans_and_strings_are_not_numbers(self):
        item = first(fiber_g=True, sodium_mg="500")
        self.assertIsNone(item["fiber_g"])
        self.assertIsNone(item["sodium_mg"])

    def test_numbers_are_rounded(self):
        item = first(calories=750.6, protein_g=35.27)
        self.assertEqual(item["calories"], 751)
        self.assertEqual(item["protein_g"], 35.3)

    def test_huge_values_are_capped(self):
        self.assertEqual(first(calories=999999)["calories"], 10000)

    def test_sugar_is_capped_at_carbs(self):
        self.assertEqual(first(carbs_g=20, sugar_g=25)["sugar_g"], 20)

    def test_missing_calories_are_computed(self):
        self.assertEqual(first(calories=None)["calories"], 752)

    def test_item_without_any_energy_is_dropped(self):
        result = clean_result({"items": [raw_item(calories=None, protein_g=None, fat_g=None, carbs_g=None)], "note": ""})
        self.assertEqual(result["items"], [])

    def test_item_without_name_is_dropped(self):
        result = clean_result({"items": [raw_item(food_name="  ")], "note": ""})
        self.assertEqual(result["items"], [])

    def test_unknown_confidence_becomes_low(self):
        self.assertEqual(first(confidence="very sure")["confidence"], "low")

    def test_long_text_is_trimmed(self):
        self.assertEqual(len(first(food_name="飯" * 300)["food_name"]), 100)

    def test_blank_portion_becomes_none(self):
        self.assertIsNone(first(portion_desc=" ")["portion_desc"])

    def test_too_many_items_are_cut(self):
        result = clean_result({"items": [raw_item()] * (MAX_ITEMS + 5), "note": ""})
        self.assertEqual(len(result["items"]), MAX_ITEMS)

    def test_garbage_input_gives_empty_result(self):
        self.assertEqual(clean_result(None), {"items": [], "note": ""})
        self.assertEqual(clean_result({"items": "便當", "note": 5}), {"items": [], "note": ""})
