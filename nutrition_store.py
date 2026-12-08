from nutrition_rules import age_in, base_targets

TARGET_FIELDS = ("calories", "protein_g", "fat_g", "carbs_g", "fiber_g", "sodium_mg")


def load_profile(cursor, user_id):
    cursor.execute(
        "SELECT sex, birth_year, height_cm, objective FROM user_profiles WHERE user_id = ?",
        (user_id,),
    )
    row = cursor.fetchone()
    if row is None or row[0] is None:
        return None
    return {"sex": row[0], "birth_year": row[1], "height_cm": float(row[2]), "objective": row[3]}


def weight_as_of(cursor, user_id, as_of):
    cursor.execute(
        "SELECT TOP 1 weight_kg, measured_on FROM body_weights "
        "WHERE user_id = ? AND measured_on <= ? ORDER BY measured_on DESC",
        (user_id, as_of),
    )
    row = cursor.fetchone()
    if row is None:
        cursor.execute(
            "SELECT TOP 1 weight_kg, measured_on FROM body_weights "
            "WHERE user_id = ? ORDER BY measured_on ASC",
            (user_id,),
        )
        row = cursor.fetchone()
    if row is None:
        return None
    return {"weight_kg": float(row[0]), "measured_on": str(row[1])}


def stored_target(cursor, user_id, week):
    cursor.execute(
        "SELECT TOP 1 id, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, start_week, source "
        "FROM nutrition_targets "
        "WHERE user_id = ? AND start_week <= ? AND (end_week IS NULL OR end_week > ?) "
        "ORDER BY start_week DESC",
        (user_id, week, week),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    values = dict(zip(TARGET_FIELDS, [int(round(float(v))) if v is not None else None for v in row[1:7]]))
    return {"id": row[0], "values": values, "start_week": row[7], "source": row[8]}


def formula_for_week(cursor, user_id, week):
    profile = load_profile(cursor, user_id)
    if profile is None:
        return None, "profile"
    weight = weight_as_of(cursor, user_id, week)
    if weight is None:
        return None, "weight"
    age = age_in(week.year, profile["birth_year"])
    targets = base_targets(profile["sex"], age, profile["height_cm"], weight["weight_kg"], profile["objective"])
    targets["breakdown"]["weight_measured_on"] = weight["measured_on"]
    return targets, None


def values_of(targets):
    return {k: targets[k] for k in TARGET_FIELDS}


def save_for_week(cursor, user_id, row, values, week, source):
    if row is not None and row["start_week"] == week:
        cursor.execute(
            "UPDATE nutrition_targets SET calories = ?, protein_g = ?, fat_g = ?, carbs_g = ?, "
            "fiber_g = ?, sodium_mg = ?, source = ? WHERE id = ?",
            (*[values[k] for k in TARGET_FIELDS], source, row["id"]),
        )
        return
    if row is not None:
        cursor.execute("UPDATE nutrition_targets SET end_week = ? WHERE id = ?", (week, row["id"]))
    cursor.execute(
        "INSERT INTO nutrition_targets (user_id, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, start_week, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, *[values[k] for k in TARGET_FIELDS], week, source),
    )


def read_targets_for_week(cursor, user_id, week):
    row = stored_target(cursor, user_id, week)
    if row is not None and row["source"] == "manual":
        return {"values": row["values"], "source": "manual", "breakdown": None, "snapshot": True}

    computed, missing = formula_for_week(cursor, user_id, week)
    if row is not None:
        same = computed is not None and values_of(computed) == row["values"]
        return {
            "values": row["values"],
            "source": "formula",
            "breakdown": computed["breakdown"] if same else None,
            "snapshot": True,
        }
    if computed is None:
        return {"missing": missing}
    return {"values": values_of(computed), "source": "formula", "breakdown": computed["breakdown"], "snapshot": False}


def refresh_snapshot(cursor, user_id, week):
    row = stored_target(cursor, user_id, week)
    if row is not None and row["source"] == "manual":
        return "manual"
    computed, missing = formula_for_week(cursor, user_id, week)
    if computed is None:
        return f"missing_{missing}"
    values = values_of(computed)
    if row is not None and row["values"] == values:
        return "unchanged"
    save_for_week(cursor, user_id, row, values, week, "formula")
    return "updated" if row is not None and row["start_week"] == week else "created"
