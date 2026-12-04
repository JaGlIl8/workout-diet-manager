from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import get_conn
from goal_rules import UNITS, check_goal, plan_goal_change
from weeks import goal_effective_week, require_week_start, today_local, week_start

router = APIRouter(tags=["goals"])

GOAL_COLUMNS = (
    "g.id, g.activity_id, a.name_zh, g.metric, g.target_value, "
    "g.start_week, g.end_week, g.source"
)


class GoalIn(BaseModel):
    activity_id: int
    target_value: float = Field(gt=0)


class GoalUpdate(BaseModel):
    target_value: float = Field(gt=0)


def goal_to_dict(r):
    return {
        "id": r[0],
        "activity_id": r[1],
        "activity_name": r[2],
        "metric": r[3],
        "unit": UNITS[r[3]],
        "target_value": float(r[4]),
        "start_week": str(r[5]),
        "end_week": str(r[6]) if r[6] else None,
        "source": r[7],
    }


def ensure_valid_target(metric, target_value):
    error = check_goal(metric, target_value)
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


def insert_goal(cursor, user_id, activity_id, metric, target_value, start_week, source):
    cursor.execute(
        "INSERT INTO goals (user_id, activity_id, metric, target_value, start_week, source) "
        "OUTPUT INSERTED.id "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, activity_id, metric, target_value, start_week, source),
    )
    return cursor.fetchone()[0]


def load_active_goal(cursor, goal_id, user):
    cursor.execute(
        "SELECT activity_id, metric, start_week, end_week FROM goals WHERE id = ? AND user_id = ?",
        (goal_id, user["id"]),
    )
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到這個目標")
    if row[3] is not None:
        raise HTTPException(status_code=409, detail="這個目標已經結束或被取代，不能再修改")
    return {"activity_id": row[0], "metric": row[1], "start_week": row[2]}


def change_goal(cursor, user, goal_id, new_target: Optional[float], source):
    old = load_active_goal(cursor, goal_id, user)
    if new_target is not None:
        ensure_valid_target(old["metric"], new_target)
    effective = effective_week_for(cursor, user)
    plan = plan_goal_change(old["start_week"], effective)

    if plan == "in_place":
        if new_target is None:
            cursor.execute("DELETE FROM goals WHERE id = ? AND user_id = ?", (goal_id, user["id"]))
            return {"status": "deleted", "effective_week": str(effective)}
        cursor.execute(
            "UPDATE goals SET target_value = ?, source = ? WHERE id = ? AND user_id = ?",
            (new_target, source, goal_id, user["id"]),
        )
        return {"status": "updated", "id": goal_id, "effective_week": str(effective)}

    cursor.execute(
        "UPDATE goals SET end_week = ? WHERE id = ? AND user_id = ?",
        (effective, goal_id, user["id"]),
    )
    if new_target is None:
        return {"status": "ended", "effective_week": str(effective)}
    new_id = insert_goal(
        cursor, user["id"], old["activity_id"], old["metric"], new_target, effective, source
    )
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
        cursor.execute("SELECT name_zh, goal_metric FROM activities WHERE id = ?", (g.activity_id,))
        activity = cursor.fetchone()
        if activity is None:
            raise HTTPException(status_code=400, detail="找不到這個運動項目")
        name, metric = activity
        ensure_valid_target(metric, g.target_value)

        cursor.execute(
            "SELECT id FROM goals WHERE user_id = ? AND activity_id = ? AND end_week IS NULL",
            (user["id"], g.activity_id),
        )
        existing = cursor.fetchone()
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"{name}已經有目標了（id {existing[0]}），請修改原本的目標",
            )

        effective = effective_week_for(cursor, user)
        new_id = insert_goal(cursor, user["id"], g.activity_id, metric, g.target_value, effective, "manual")
        conn.commit()
    finally:
        conn.close()
    return {"id": new_id, "metric": metric, "unit": UNITS[metric], "effective_week": str(effective)}


@router.put("/goals/{goal_id}")
def update_goal(goal_id: int, g: GoalUpdate, user: dict = Depends(current_user)):
    conn = get_conn()
    try:
        cursor = conn.cursor()
        result = change_goal(cursor, user, goal_id, g.target_value, "manual")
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
