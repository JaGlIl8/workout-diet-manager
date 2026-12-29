from meal_rules import INTEGER_FIELDS, NUTRIENT_FIELDS, sum_nutrients

ITEM_COLUMNS = ("food_name", "portion_desc", *NUTRIENT_FIELDS, "confidence")


def number(field, value):
    if value is None:
        return None
    return int(value) if field in INTEGER_FIELDS else float(value)


# 先查有哪幾餐，再一次查完所有食物，不用每一餐都查一次資料庫
def meals_for_day(cursor, user_id, day):
    cursor.execute(
        "SELECT id, eaten_at, source FROM meals WHERE user_id = ? AND eaten_on = ? ORDER BY eaten_at, id",
        (user_id, day),
    )
    meals = [
        {
            "id": r[0],
            "eaten_at": r[1].strftime("%H:%M") if r[1] is not None else None,
            "source": r[2],
            "items": [],
        }
        for r in cursor.fetchall()
    ]
    if not meals:
        return []

    cursor.execute(
        "SELECT i.meal_id, i.id, " + ", ".join(f"i.{c}" for c in ITEM_COLUMNS) + " "
        "FROM meal_items i JOIN meals m ON m.id = i.meal_id "
        "WHERE m.user_id = ? AND m.eaten_on = ? ORDER BY i.id",
        (user_id, day),
    )
    # 用 id 快速找到食物屬於哪一餐
    by_id = {m["id"]: m for m in meals}
    for r in cursor.fetchall():
        item = {"id": r[1], "food_name": r[2], "portion_desc": r[3], "confidence": r[-1]}
        # 前 4 個是 meal_id、id、名稱、份量，最後一個是 confidence，中間就是營養素
        for field, value in zip(NUTRIENT_FIELDS, r[4:-1], strict=True):
            item[field] = number(field, value)
        by_id[r[0]]["items"].append(item)

    for m in meals:
        m["totals"] = sum_nutrients(m["items"])
    return meals


# 不是自己的餐，或根本不存在，都回傳 None
def meal_date(cursor, user_id, meal_id):
    cursor.execute("SELECT eaten_on FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
    row = cursor.fetchone()
    return row[0] if row is not None else None


# 欄位名稱是我們自己寫死的，可以直接接進 SQL；使用者輸入的值一律用 ?
def insert_items(cursor, meal_id, items):
    sql = (
        "INSERT INTO meal_items (meal_id, " + ", ".join(ITEM_COLUMNS) + ") "
        "VALUES (?, " + ", ".join("?" for _ in ITEM_COLUMNS) + ")"
    )
    for item in items:
        cursor.execute(sql, (meal_id, *[item.get(c) for c in ITEM_COLUMNS]))


def insert_meal(cursor, user_id, eaten_on, eaten_at, source, items):
    cursor.execute(
        "INSERT INTO meals (user_id, eaten_on, eaten_at, source) OUTPUT INSERTED.id VALUES (?, ?, ?, ?)",
        (user_id, eaten_on, eaten_at, source),
    )
    meal_id = cursor.fetchone()[0]
    insert_items(cursor, meal_id, items)
    return meal_id


def replace_meal(cursor, user_id, meal_id, eaten_on, eaten_at, source, items):
    cursor.execute(
        "UPDATE meals SET eaten_on = ?, eaten_at = ?, source = ? WHERE id = ? AND user_id = ?",
        (eaten_on, eaten_at, source, meal_id, user_id),
    )
    # 食物整批刪掉再重寫，比一項一項比對簡單
    cursor.execute("DELETE FROM meal_items WHERE meal_id = ?", (meal_id,))
    insert_items(cursor, meal_id, items)


# meal_items 有設 ON DELETE CASCADE，會跟著一起刪
def delete_meal(cursor, user_id, meal_id):
    cursor.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
