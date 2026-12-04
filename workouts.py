from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import get_conn
from weeks import editable_range, is_editable, require_week_start, today_local, week_start
from workout_rules import check_metrics

router = APIRouter(tags=["運動"])


class WorkoutIn(BaseModel):
    logged_on: date
    activity_id: int
    minutes: Optional[int] = Field(default=None, gt=0, le=1440)
    distance_km: Optional[float] = Field(default=None, gt=0, le=1000)
    sets: Optional[int] = Field(default=None, gt=0, le=100)
    reps: Optional[int] = Field(default=None, gt=0, le=1000)
    weight_kg: Optional[float] = Field(default=None, ge=0, le=1000)
    note: str = Field(default="", max_length=200)


def to_float(value):
    return float(value) if value is not None else None


def ensure_editable(d, user):
    today = today_local(user["timezone"])
    if not is_editable(d, today):
        earliest, latest = editable_range(today)
        raise HTTPException(status_code=403, detail=f"只能修改 {earliest} 到 {latest} 的紀錄")


def validate_workout(cursor, w: WorkoutIn):
    cursor.execute("SELECT kind, supports_distance FROM activities WHERE id = ?", (w.activity_id,))
    activity = cursor.fetchone()
    if activity is None:
        raise HTTPException(status_code=400, detail="找不到這個運動項目")
    error = check_metrics(
        activity[0], bool(activity[1]), w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg
    )
    if error:
        raise HTTPException(status_code=400, detail=error)


@router.get("/activities")
def list_activities(user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, code, name_zh, kind, supports_distance FROM activities ORDER BY id")
        rows = cursor.fetchall()
    finally:
        conn.close()
    return [
        {"id": r[0], "code": r[1], "name": r[2], "kind": r[3], "supports_distance": bool(r[4])}
        for r in rows
    ]


@router.get("/workouts")
def list_workouts(week: Optional[date] = None, user: dict = Depends(current_user)):
    today = today_local(user["timezone"])
    if week is None:
        week = week_start(today)
    try:
        require_week_start(week)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    week_end = week + timedelta(days=6)

    conn = get_conn()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT w.id, w.logged_on, w.activity_id, a.name_zh, a.kind, "
            "w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note "
            "FROM workouts w JOIN activities a ON a.id = w.activity_id "
            "WHERE w.user_id = ? AND w.logged_on BETWEEN ? AND ? "
            "ORDER BY w.logged_on, w.id",
            (user["id"], week, week_end),
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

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


@router.post("/workouts")
def add_workout(w: WorkoutIn, user: dict = Depends(current_user)):
    ensure_editable(w.logged_on, user)
    conn = get_conn()
    try:
        cursor = conn.cursor()
        validate_workout(cursor, w)
        cursor.execute(
            "INSERT INTO workouts (user_id, activity_id, logged_on, minutes, distance_km, sets, reps, weight_kg, note) "
            "OUTPUT INSERTED.id "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user["id"], w.activity_id, w.logged_on, w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note),
        )
        new_id = cursor.fetchone()[0]
        conn.commit()
    finally:
        conn.close()
    return {"id": new_id}


def load_own_workout_date(cursor, workout_id, user):
    cursor.execute(
        "SELECT logged_on FROM workouts WHERE id = ? AND user_id = ?",
        (workout_id, user["id"]),
    )
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到這筆紀錄")
    return row[0]


@router.put("/workouts/{workout_id}")
def update_workout(workout_id: int, w: WorkoutIn, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        old_date = load_own_workout_date(cursor, workout_id, user)
        ensure_editable(old_date, user)
        ensure_editable(w.logged_on, user)
        validate_workout(cursor, w)
        cursor.execute(
            "UPDATE workouts SET activity_id = ?, logged_on = ?, minutes = ?, distance_km = ?, "
            "sets = ?, reps = ?, weight_kg = ?, note = ? "
            "WHERE id = ? AND user_id = ?",
            (w.activity_id, w.logged_on, w.minutes, w.distance_km, w.sets, w.reps, w.weight_kg, w.note,
             workout_id, user["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "updated"}


@router.delete("/workouts/{workout_id}")
def delete_workout(workout_id: int, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        old_date = load_own_workout_date(cursor, workout_id, user)
        ensure_editable(old_date, user)
        cursor.execute("DELETE FROM workouts WHERE id = ? AND user_id = ?", (workout_id, user["id"]))
        conn.commit()
    finally:
        conn.close()
    return {"status": "deleted"}
