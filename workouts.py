from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from common import ensure_editable, resolve_week, to_float
from db import get_db
from goal_rules import UNITS
from nutrition_rules import workout_minutes
from weeks import editable_range, is_editable
from workout_rules import check_day_minutes, check_metrics

router = APIRouter(tags=["workouts"])


class WorkoutIn(BaseModel):
    logged_on: date
    activity_id: int
    minutes: Optional[int] = Field(default=None, gt=0, le=1440)
    distance_km: Optional[float] = Field(default=None, gt=0, le=1000)
    sets: Optional[int] = Field(default=None, gt=0, le=100)
    reps: Optional[int] = Field(default=None, gt=0, le=1000)
    weight_kg: Optional[float] = Field(default=None, ge=0, le=1000)
    note: str = Field(default="", max_length=200)


def validate_workout(cursor, user, w: WorkoutIn, workout_id=None):
    cursor.execute("SELECT code, goal_metric FROM activities WHERE id = ?", (w.activity_id,))
    activity = cursor.fetchone()
    if activity is None:
        raise HTTPException(status_code=400, detail="找不到這個運動項目")
    code, goal_metric = activity
    error = check_metrics(goal_metric, w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg)
    if error:
        raise HTTPException(status_code=400, detail=error)

    cursor.execute(
        "SELECT a.code, w.minutes, w.distance_km, w.sets "
        "FROM workouts w JOIN activities a ON a.id = w.activity_id "
        "WHERE w.user_id = ? AND w.logged_on = ? AND w.id <> ?",
        (user["id"], w.logged_on, workout_id or 0),
    )
    total = sum(
        workout_minutes(c, m, float(d) if d is not None else None, s)[0]
        for c, m, d, s in cursor.fetchall()
    )
    total += workout_minutes(code, w.minutes, w.distance_km, w.sets)[0]
    error = check_day_minutes(total)
    if error:
        raise HTTPException(status_code=400, detail=error)


def load_own_workout_date(cursor, workout_id, user):
    cursor.execute(
        "SELECT logged_on FROM workouts WHERE id = ? AND user_id = ?",
        (workout_id, user["id"]),
    )
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到這筆紀錄")
    return row[0]


def week_workouts(cursor, user, week, today):
    week_end = week + timedelta(days=6)
    cursor.execute(
        "SELECT w.id, w.logged_on, w.activity_id, a.name_zh, a.kind, "
        "w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note "
        "FROM workouts w JOIN activities a ON a.id = w.activity_id "
        "WHERE w.user_id = ? AND w.logged_on BETWEEN ? AND ? "
        "ORDER BY w.logged_on, w.id",
        (user["id"], week, week_end),
    )
    rows = cursor.fetchall()
    earliest, latest = editable_range(today)
    return {
        "week_start": str(week),
        "week_end": str(week_end),
        "today": str(today),
        "editable_from": str(earliest),
        "editable_to": str(latest),
        "workouts": [
            {
                "id": r[0],
                "logged_on": str(r[1]),
                "activity_id": r[2],
                "activity_name": r[3],
                "kind": r[4],
                "minutes": r[5],
                "distance_km": to_float(r[6]),
                "sets": r[7],
                "reps": r[8],
                "weight_kg": to_float(r[9]),
                "note": r[10],
                "editable": is_editable(r[1], today),
            }
            for r in rows
        ],
    }


@router.get("/activities")
def list_activities(user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    cursor.execute("SELECT id, code, name_zh, kind, goal_metric FROM activities ORDER BY id")
    return [
        {"id": r[0], "code": r[1], "name": r[2], "kind": r[3], "metric": r[4], "unit": UNITS[r[4]]}
        for r in cursor.fetchall()
    ]


@router.get("/workouts")
def list_workouts(week: Optional[date] = None, user: dict = Depends(current_user), conn=Depends(get_db)):
    week, today = resolve_week(week, user)
    return week_workouts(conn.cursor(), user, week, today)


@router.post("/workouts")
def add_workout(w: WorkoutIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    ensure_editable(w.logged_on, user)
    cursor = conn.cursor()
    validate_workout(cursor, user, w)
    cursor.execute(
        "INSERT INTO workouts (user_id, activity_id, logged_on, minutes, distance_km, sets, reps, weight_kg, note) "
        "OUTPUT INSERTED.id "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user["id"], w.activity_id, w.logged_on, w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note),
    )
    new_id = cursor.fetchone()[0]
    conn.commit()
    return {"id": new_id}


@router.put("/workouts/{workout_id}")
def update_workout(workout_id: int, w: WorkoutIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    old_date = load_own_workout_date(cursor, workout_id, user)
    ensure_editable(old_date, user)
    ensure_editable(w.logged_on, user)
    validate_workout(cursor, user, w, workout_id)
    cursor.execute(
        "UPDATE workouts SET activity_id = ?, logged_on = ?, minutes = ?, distance_km = ?, "
        "sets = ?, reps = ?, weight_kg = ?, note = ? "
        "WHERE id = ? AND user_id = ?",
        (w.activity_id, w.logged_on, w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note,
         workout_id, user["id"]),
    )
    conn.commit()
    return {"status": "updated"}


@router.delete("/workouts/{workout_id}")
def delete_workout(workout_id: int, user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    old_date = load_own_workout_date(cursor, workout_id, user)
    ensure_editable(old_date, user)
    cursor.execute("DELETE FROM workouts WHERE id = ? AND user_id = ?", (workout_id, user["id"]))
    conn.commit()
    return {"status": "deleted"}
