from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import get_db
from nutrition_rules import (
    FIBER_PER_1000_KCAL,
    SODIUM_LIMIT_MG,
    age_in,
    base_targets,
    check_profile,
    day_targets,
    exercise_kcal,
    workout_minutes,
)
from weeks import editable_range, is_editable, today_local, week_start

router = APIRouter(tags=["nutrition"])

TARGET_FIELDS = ("calories", "protein_g", "fat_g", "carbs_g", "fiber_g", "sodium_mg")


class ProfileIn(BaseModel):
    sex: Literal["M", "F"]
    birth_year: int
    height_cm: float = Field(ge=100, le=250)
    objective: Literal["lose", "maintain", "gain"]
    weight_kg: Optional[float] = Field(default=None, ge=30, le=300)


class WeightIn(BaseModel):
    measured_on: date
    weight_kg: float = Field(ge=30, le=300)


class ManualTargetsIn(BaseModel):
    calories: int = Field(ge=800, le=6000)
    protein_g: int = Field(ge=0, le=500)
    fat_g: int = Field(ge=0, le=400)
    carbs_g: int = Field(ge=0, le=1000)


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


def insert_target(cursor, user_id, values, start_week, source):
    cursor.execute(
        "INSERT INTO nutrition_targets (user_id, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, start_week, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, *[values[k] for k in TARGET_FIELDS], start_week, source),
    )


def update_target(cursor, target_id, values, source):
    cursor.execute(
        "UPDATE nutrition_targets SET calories = ?, protein_g = ?, fat_g = ?, carbs_g = ?, "
        "fiber_g = ?, sodium_mg = ?, source = ? WHERE id = ?",
        (*[values[k] for k in TARGET_FIELDS], source, target_id),
    )


def save_for_week(cursor, user_id, row, values, week, source):
    if row is not None and row["start_week"] == week:
        update_target(cursor, row["id"], values, source)
        return
    if row is not None:
        cursor.execute("UPDATE nutrition_targets SET end_week = ? WHERE id = ?", (week, row["id"]))
    insert_target(cursor, user_id, values, week, source)


def targets_for_week(conn, user, week):
    cursor = conn.cursor()
    this_week = week_start(today_local(user["timezone"]))
    row = stored_target(cursor, user["id"], week)

    if row is not None and row["source"] == "manual":
        return {"values": row["values"], "source": "manual", "breakdown": None}

    if week < this_week:
        if row is not None:
            return {"values": row["values"], "source": "formula", "breakdown": None}
        computed, missing = formula_for_week(cursor, user["id"], week)
        if computed is None:
            return {"missing": missing}
        return {"values": {k: computed[k] for k in TARGET_FIELDS}, "source": "formula", "breakdown": computed["breakdown"]}

    computed, missing = formula_for_week(cursor, user["id"], this_week)
    if computed is None:
        return {"missing": missing}
    values = {k: computed[k] for k in TARGET_FIELDS}
    if row is None or row["values"] != values:
        save_for_week(cursor, user["id"], row, values, this_week, "formula")
        conn.commit()
    return {"values": values, "source": "formula", "breakdown": computed["breakdown"]}


def exercise_for_day(cursor, user_id, day, weight_kg):
    cursor.execute(
        "SELECT a.code, a.name_zh, a.met, w.minutes, w.distance_km, w.sets "
        "FROM workouts w JOIN activities a ON a.id = w.activity_id "
        "WHERE w.user_id = ? AND w.logged_on = ?",
        (user_id, day),
    )
    items = []
    estimated = False
    for code, name, met, minutes, distance, sets in cursor.fetchall():
        mins, guessed = workout_minutes(code, minutes, float(distance) if distance else None, sets)
        estimated = estimated or guessed
        items.append({"activity_name": name, "minutes": round(mins), "kcal": round(exercise_kcal(float(met), weight_kg, mins))})
    return {"kcal": sum(i["kcal"] for i in items), "estimated": estimated, "items": items}


@router.get("/profile")
def get_profile(user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    profile = load_profile(cursor, user["id"])
    if profile is None:
        return None
    today = today_local(user["timezone"])
    profile["latest_weight"] = weight_as_of(cursor, user["id"], today)
    return profile


@router.put("/profile")
def put_profile(p: ProfileIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    error = check_profile(p.sex, p.birth_year, p.height_cm, p.objective, today.year)
    if error:
        raise HTTPException(status_code=400, detail=error)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE user_profiles SET sex = ?, birth_year = ?, height_cm = ?, objective = ?, "
        "updated_at = SYSUTCDATETIME() WHERE user_id = ?",
        (p.sex, p.birth_year, p.height_cm, p.objective, user["id"]),
    )
    if cursor.rowcount == 0:
        cursor.execute(
            "INSERT INTO user_profiles (user_id, sex, birth_year, height_cm, objective) VALUES (?, ?, ?, ?, ?)",
            (user["id"], p.sex, p.birth_year, p.height_cm, p.objective),
        )
    if p.weight_kg is not None:
        upsert_weight(cursor, user["id"], today, p.weight_kg)
    conn.commit()
    return {"status": "saved"}


def upsert_weight(cursor, user_id, measured_on, weight_kg):
    cursor.execute(
        "UPDATE body_weights SET weight_kg = ? WHERE user_id = ? AND measured_on = ?",
        (weight_kg, user_id, measured_on),
    )
    if cursor.rowcount == 0:
        cursor.execute(
            "INSERT INTO body_weights (user_id, measured_on, weight_kg) VALUES (?, ?, ?)",
            (user_id, measured_on, weight_kg),
        )


@router.get("/weights")
def list_weights(user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    cursor = conn.cursor()
    cursor.execute(
        "SELECT TOP 20 id, measured_on, weight_kg FROM body_weights WHERE user_id = ? ORDER BY measured_on DESC",
        (user["id"],),
    )
    return [
        {"id": r[0], "measured_on": str(r[1]), "weight_kg": float(r[2]), "editable": is_editable(r[1], today)}
        for r in cursor.fetchall()
    ]


@router.post("/weights")
def add_weight(w: WeightIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    if not is_editable(w.measured_on, today):
        earliest, latest = editable_range(today)
        raise HTTPException(status_code=403, detail=f"只能記錄 {earliest} 到 {latest} 的體重")
    upsert_weight(conn.cursor(), user["id"], w.measured_on, w.weight_kg)
    conn.commit()
    return {"status": "saved"}


@router.delete("/weights/{weight_id}")
def delete_weight(weight_id: int, user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    cursor = conn.cursor()
    cursor.execute("SELECT measured_on FROM body_weights WHERE id = ? AND user_id = ?", (weight_id, user["id"]))
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到這筆體重")
    if not is_editable(row[0], today):
        raise HTTPException(status_code=403, detail="這筆體重已經不能修改")
    cursor.execute("DELETE FROM body_weights WHERE id = ? AND user_id = ?", (weight_id, user["id"]))
    conn.commit()
    return {"status": "deleted"}


@router.get("/nutrition/day")
def nutrition_day(day: Optional[date] = None, user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    if day is None or day > today:
        day = today
    result = targets_for_week(conn, user, week_start(day))
    if "missing" in result:
        return {"date": str(day), "missing": result["missing"]}

    cursor = conn.cursor()
    weight = weight_as_of(cursor, user["id"], day)
    exercise = exercise_for_day(cursor, user["id"], day, weight["weight_kg"]) if weight else {"kcal": 0, "estimated": False, "items": []}
    return {
        "date": str(day),
        "source": result["source"],
        "base": result["values"],
        "breakdown": result["breakdown"],
        "exercise": exercise,
        "day": day_targets(result["values"], exercise["kcal"]),
    }


@router.put("/nutrition/targets")
def set_manual_targets(t: ManualTargetsIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    this_week = week_start(today_local(user["timezone"]))
    cursor = conn.cursor()
    values = {
        "calories": t.calories,
        "protein_g": t.protein_g,
        "fat_g": t.fat_g,
        "carbs_g": t.carbs_g,
        "fiber_g": round(t.calories / 1000 * FIBER_PER_1000_KCAL),
        "sodium_mg": SODIUM_LIMIT_MG,
    }
    save_for_week(cursor, user["id"], stored_target(cursor, user["id"], this_week), values, this_week, "manual")
    conn.commit()
    return {"status": "saved", "effective_week": str(this_week)}


@router.delete("/nutrition/targets/manual")
def clear_manual_targets(user: dict = Depends(current_user), conn=Depends(get_db)):
    this_week = week_start(today_local(user["timezone"]))
    cursor = conn.cursor()
    row = stored_target(cursor, user["id"], this_week)
    if row is None or row["source"] != "manual":
        return {"status": "unchanged"}
    if row["start_week"] == this_week:
        cursor.execute("DELETE FROM nutrition_targets WHERE id = ?", (row["id"],))
    else:
        cursor.execute("UPDATE nutrition_targets SET end_week = ? WHERE id = ?", (this_week, row["id"]))
    conn.commit()
    return {"status": "cleared"}
