from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import get_db
from nutrition_rules import (
    FIBER_PER_1000_KCAL,
    SODIUM_LIMIT_MG,
    check_profile,
    day_targets,
    exercise_kcal,
    workout_minutes,
)
from nutrition_store import (
    load_profile,
    read_targets_for_week,
    refresh_snapshot,
    save_for_week,
    stored_target,
    weight_as_of,
)
from weeks import editable_range, is_editable, today_local, week_start

router = APIRouter(tags=["nutrition"])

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


# 那天運動總共多消耗多少熱量。estimated 代表有些時間是估的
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
    # 沒有更新到任何一列，代表還沒有資料，改成新增
    if cursor.rowcount == 0:
        cursor.execute(
            "INSERT INTO user_profiles (user_id, sex, birth_year, height_cm, objective) VALUES (?, ?, ?, ?, ?)",
            (user["id"], p.sex, p.birth_year, p.height_cm, p.objective),
        )
    if p.weight_kg is not None:
        upsert_weight(cursor, user["id"], today, p.weight_kg)
    refresh_snapshot(cursor, user["id"], week_start(today))
    conn.commit()
    return {"status": "saved"}


# 同一天只留一筆體重，再記一次就是覆蓋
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
    cursor = conn.cursor()
    result = read_targets_for_week(cursor, user["id"], week_start(day))
    if "missing" in result:
        return {"date": str(day), "missing": result["missing"]}

    weight = weight_as_of(cursor, user["id"], day)
    exercise = exercise_for_day(cursor, user["id"], day, weight["weight_kg"]) if weight else {"kcal": 0, "estimated": False, "items": []}
    return {
        "date": str(day),
        "source": result["source"],
        "snapshot": result["snapshot"],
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
        # 自訂只能改熱量和三大營養素，纖維和鈉還是照公式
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
    # 這週才設定的就直接刪掉；更早設定的要留著，過去幾週還會用到
    if row["start_week"] == this_week:
        cursor.execute("DELETE FROM nutrition_targets WHERE id = ?", (row["id"],))
    else:
        cursor.execute("UPDATE nutrition_targets SET end_week = ? WHERE id = ?", (this_week, row["id"]))
    refresh_snapshot(cursor, user["id"], this_week)
    conn.commit()
    return {"status": "cleared"}
