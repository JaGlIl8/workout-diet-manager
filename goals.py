from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import get_conn
from goal_rules import check_goal, plan_goal_change
from weeks import goal_effective_week, require_week_start, today_local, week_start

router = APIRouter(tags=["目標"])

GOAL_COLUMNS = (
    "g.id, g.activity_id, a.name_zh, a.kind, g.goal_type, g.target_value, "
    "g.min_minutes, g.min_distance_km, g.min_sets, g.min_reps, "
    "g.start_week, g.end_week, g.source"
)


class GoalIn(BaseModel):
    activity_id: int
    goal_type: Literal["days", "total_minutes", "total_distance", "total_sets"]
    target_value: float = Field(gt=0, le=10000)
    min_minutes: Optional[int] = Field(default=None, gt=0, le=1440)
    min_distance_km: Optional[float] = Field(default=None, gt=0, le=1000)
    min_sets: Optional[int] = Field(default=None, gt=0, le=100)
    min_reps: Optional[int] = Field(default=None, gt=0, le=1000)


def to_float(value):
    return float(value) if value is not None else None


def goal_to_dict(r):
    return {
        "id": r[0],
        "activity_id": r[1],
        "activity_name": r[2],
        "kind": r[3],
        "goal_type": r[4],
        "target_value": to_float(r[5]),
        "min_minutes": r[6],
        "min_distance_km": to_float(r[7]),
        "min_sets": r[8],
        "min_reps": r[9],
        "start_week": str(r[10]),
        "end_week": str(r[11]) if r[11] else None,
        "source": r[12],
    }


def validate_goal(cursor, g: GoalIn):
    cursor.execute("SELECT kind, supports_distance FROM activities WHERE id = ?", (g.activity_id,))
    activity = cursor.fetchone()
    if activity is None:
        raise HTTPException(status_code=400, detail="找不到這個運動項目")
    error = check_goal(
        activity[0], bool(activity[1]), g.goal_type, g.target_value,
        g.min_minutes, g.min_distance_km, g.min_sets, g.min_reps,
    )
    if error:
        raise HTTPException(status_code=400, detail=error)


def effective_week_for(cursor, user):
    today = today_local(user["timezone"])
    this_week = week_start(today)
    cursor.execute(
        "SELECT TOP 1 1 FROM workouts WHERE user_id = ? AND logged_on BETWEEN ? AND ?",
        (user["id"], this_week, this_week + timedelta(days=6)),
    )
    has_records = cursor.fetchone() is not None
    return goal_effective_week(today, has_records)


def insert_goal(cursor, user_id, g: GoalIn, start_week, source):
    cursor.execute(
        "INSERT INTO goals (user_id, activity_id, goal_type, target_value, "
        "min_minutes, min_distance_km, min_sets, min_reps, start_week, source) "
        "OUTPUT INSERTED.id "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, g.activity_id, g.goal_type, g.target_value,
         g.min_minutes, g.min_distance_km, g.min_sets, g.min_reps, start_week, source),
    )
    return cursor.fetchone()[0]


def load_active_goal_start(cursor, goal_id, user):
    cursor.execute(
        "SELECT start_week, end_week FROM goals WHERE id = ? AND user_id = ?",
        (goal_id, user["id"]),
    )
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到這個目標")
    if row[1] is not None:
        raise HTTPException(status_code=409, detail="這個目標已經結束或被取代，不能再修改")
    return row[0]


def change_goal(cursor, user, goal_id, new_goal: Optional[GoalIn], source):
    old_start = load_active_goal_start(cursor, goal_id, user)
    effective = effective_week_for(cursor, user)
    plan = plan_goal_change(old_start, effective)

    if plan == "in_place":
        if new_goal is None:
            cursor.execute("DELETE FROM goals WHERE id = ? AND user_id = ?", (goal_id, user["id"]))
            return {"status": "deleted", "effective_week": str(effective)}
        cursor.execute(
            "UPDATE goals SET activity_id = ?, goal_type = ?, target_value = ?, "
            "min_minutes = ?, min_distance_km = ?, min_sets = ?, min_reps = ?, source = ? "
            "WHERE id = ? AND user_id = ?",
            (new_goal.activity_id, new_goal.goal_type, new_goal.target_value,
             new_goal.min_minutes, new_goal.min_distance_km, new_goal.min_sets, new_goal.min_reps,
             source, goal_id, user["id"]),
        )
        return {"status": "updated", "id": goal_id, "effective_week": str(effective)}

    cursor.execute(
        "UPDATE goals SET end_week = ? WHERE id = ? AND user_id = ?",
        (effective, goal_id, user["id"]),
    )
    if new_goal is None:
        return {"status": "ended", "effective_week": str(effective)}
    new_id = insert_goal(cursor, user["id"], new_goal, effective, source)
    return {"status": "replaced", "id": new_id, "effective_week": str(effective)}


@router.get("/goals")
def list_goals(week: Optional[date] = None, user: dict = Depends(current_user)):
    this_week = week_start(today_local(user["timezone"]))
    if week is None:
        week = this_week
    try:
        require_week_start(week)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    conn = get_conn()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT {GOAL_COLUMNS} FROM goals g JOIN activities a ON a.id = g.activity_id "
            "WHERE g.user_id = ? AND g.start_week <= ? AND (g.end_week IS NULL OR g.end_week > ?) "
            "ORDER BY g.id",
            (user["id"], week, week),
        )
        active = [goal_to_dict(r) for r in cursor.fetchall()]
        cursor.execute(
            f"SELECT {GOAL_COLUMNS} FROM goals g JOIN activities a ON a.id = g.activity_id "
            "WHERE g.user_id = ? AND g.start_week > ? AND g.end_week IS NULL "
            "ORDER BY g.start_week, g.id",
            (user["id"], this_week),
        )
        upcoming = [goal_to_dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()
    return {"week_start": str(week), "goals": active, "upcoming": upcoming}


@router.post("/goals")
def add_goal(g: GoalIn, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        validate_goal(cursor, g)
        effective = effective_week_for(cursor, user)
        new_id = insert_goal(cursor, user["id"], g, effective, "manual")
        conn.commit()
    finally:
        conn.close()
    return {"id": new_id, "effective_week": str(effective)}


@router.put("/goals/{goal_id}")
def update_goal(goal_id: int, g: GoalIn, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        validate_goal(cursor, g)
        result = change_goal(cursor, user, goal_id, g, "manual")
        conn.commit()
    finally:
        conn.close()
    return result


@router.delete("/goals/{goal_id}")
def stop_goal(goal_id: int, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        result = change_goal(cursor, user, goal_id, None, "manual")
        conn.commit()
    finally:
        conn.close()
    return result
