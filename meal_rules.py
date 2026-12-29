# meal_store 和 meal_vision 都照這個順序
NUTRIENT_FIELDS = ("calories", "protein_g", "fat_g", "carbs_g", "sugar_g", "fiber_g", "sodium_mg")
INTEGER_FIELDS = {"calories", "sodium_mg"}
MAX_ITEMS = 20
# 每公克有幾大卡
KCAL_PER_GRAM = {"protein_g": 4, "fat_g": 9, "carbs_g": 4}


# 有問題就回傳錯誤訊息，沒問題回傳 None
def check_item(item):
    name = (item.get("food_name") or "").strip()
    if not name:
        return "每一項都要填名稱"
    if item.get("calories") is None:
        return f"「{name}」要填熱量，或至少填蛋白質、脂肪、碳水其中一項"
    sugar, carbs = item.get("sugar_g"), item.get("carbs_g")
    if sugar is not None and carbs is not None and sugar > carbs:
        return f"「{name}」的糖不能比碳水化合物多"
    return None


def check_meal(items):
    if not items:
        return "至少要有一項食物"
    if len(items) > MAX_ITEMS:
        return f"一餐最多 {MAX_ITEMS} 項"
    for item in items:
        error = check_item(item)
        if error:
            return error
    return None


# 沒填的欄位當成 0
def sum_nutrients(rows):
    totals = {}
    for field in NUTRIENT_FIELDS:
        total = sum(row.get(field) or 0 for row in rows)
        totals[field] = int(round(total)) if field in INTEGER_FIELDS else round(total, 1)
    return totals


# 三大營養素都沒填就算不出來，回傳 None
def kcal_from_macros(item):
    if all(item.get(key) is None for key in KCAL_PER_GRAM):
        return None
    return int(round(sum((item.get(key) or 0) * kcal for key, kcal in KCAL_PER_GRAM.items())))


# 有填熱量就用填的，沒填才用三大營養素推算
def fill_calories(item):
    if item.get("calories") is not None:
        return item
    return {**item, "calories": kcal_from_macros(item)}
