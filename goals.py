from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from common import resolve_week
from db import get_db
from goal_rules import UNITS, check_goal, plan_goal_change
from weeks import goal_effective_week, today_local, week_start

router = APIRouter(tags=["goals"])

# 順序要跟 goal_to_dict 的 r[0] 到 r[7] 對得上
GOAL_COLUMNS = (
    "g.id, g.activity_id, a.name_zh, g.metric, g.target_value, "
    "g.start_week, g.end_week, g.source"
)


class GoalIn(BaseModel):
    activity_id: int
    target_value: float = Field(gt=0)


class GoalUpdate(BaseModel):
    target_value: float = Field(gt=0)


# r 是查詢結果的一列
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


# 現在新增或修改目標的話，會從哪一週開始算
# 有給 activity_id 的話，還會避開同一種運動還沒結束的舊目標，不然同一週會有兩個目標
def effective_week_for(cursor, user, activity_id=None):
    today = today_local(user["timezone"])
    this_week = week_start(today)
    cursor.execute(
        # 只想知道有沒有紀錄，不需要內容
        "SELECT TOP 1 1 FROM workouts WHERE user_id = ? AND logged_on BETWEEN ? AND ?",
        (user["id"], this_week, this_week + timedelta(days=6)),
    )
    has_records = cursor.fetchone() is not None
    effective = goal_effective_week(today, has_records)
    if activity_id is None:
        return effective

    cursor.execute(
        "SELECT MAX(end_week) FROM goals WHERE user_id = ? AND activity_id = ?",
        (user["id"], activity_id),
    )
    latest_end_week = cursor.fetchone()[0]
    if latest_end_week is not None and latest_end_week > effective:
        return latest_end_week
    return effective


def insert_goal(cursor, user_id, activity_id, metric, target_value, start_week, source):
    cursor.execute(
        "INSERT INTO goals (user_id, activity_id, metric, target_value, start_week, source) "
        "OUTPUT INSERTED.id "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, activity_id, metric, target_value, start_week, source),
    )
    return cursor.fetchone()[0]


# 別人的目標也會回 404，不透露那個 id 存在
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


# 修改和刪除都走這裡，new_target 是 None 就代表刪除
# commit 由呼叫的 API 做
def change_goal(cursor, user, goal_id, new_target: Optional[float], source):
    old = load_active_goal(cursor, goal_id, user)
    if new_target is not None:
        ensure_valid_target(old["metric"], new_target)
    effective = effective_week_for(cursor, user, old["activity_id"])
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
        # end_week 是「從這週起就不算了」，最後有效的是前一週
        "UPDATE goals SET end_week = ? WHERE id = ? AND user_id = ?",
        (effective, goal_id, user["id"]),
    )
    if new_target is None:
        return {"status": "ended", "effective_week": str(effective)}
    new_id = insert_goal(
        cursor, user["id"], old["activity_id"], old["metric"], new_target, effective, source
    )
    return {"status": "replaced", "id": new_id, "effective_week": str(effective)}


# week 是正在看的那一週，this_week 是現在這一週
def goals_data(cursor, user, week, this_week):
    cursor.execute(
        f"SELECT {GOAL_COLUMNS} FROM goals g JOIN activities a ON a.id = g.activity_id "
        "WHERE g.user_id = ? AND g.start_week <= ? AND (g.end_week IS NULL OR g.end_week > ?) "
        "ORDER BY g.id",
        (user["id"], week, week),
    )
    active = [goal_to_dict(r) for r in cursor.fetchall()]
    cursor.execute(
        f"SELECT {GOAL_COLUMNS} FROM goals g JOIN activities a ON a.id = g.activity_id "
        # 已經設定好、但還沒開始的目標
        "WHERE g.user_id = ? AND g.start_week > ? AND g.end_week IS NULL "
        "ORDER BY g.start_week, g.id",
        (user["id"], this_week),
    )
    upcoming = [goal_to_dict(r) for r in cursor.fetchall()]
    return {
        "week_start": str(week),
        "goals": active,
        "upcoming": upcoming,
        "change_effective_week": str(effective_week_for(cursor, user)),
    }


@router.get("/goals")
def list_goals(week: Optional[date] = None, user: dict = Depends(current_user), conn=Depends(get_db)):
    week, today = resolve_week(week, user)
    return goals_data(conn.cursor(), user, week, week_start(today))


@router.post("/goals")
def add_goal(g: GoalIn, user: dict = Depends(current_user), conn=Depends(get_db)):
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
    # 資料庫的 uq_goals_active 也會擋，先查一次是為了給看得懂的訊息
    existing = cursor.fetchone()
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail=f"{name}已經有目標了（id {existing[0]}），請修改原本的目標",
        )

    effective = effective_week_for(cursor, user, g.activity_id)
    new_id = insert_goal(cursor, user["id"], g.activity_id, metric, g.target_value, effective, "manual")
    conn.commit()
    return {"id": new_id, "metric": metric, "unit": UNITS[metric], "effective_week": str(effective)}


@router.put("/goals/{goal_id}")
def update_goal(goal_id: int, g: GoalUpdate, user: dict = Depends(current_user), conn=Depends(get_db)):
    result = change_goal(conn.cursor(), user, goal_id, g.target_value, "manual")
    conn.commit()
    return result


@router.delete("/goals/{goal_id}")
def stop_goal(goal_id: int, user: dict = Depends(current_user), conn=Depends(get_db)):
    result = change_goal(conn.cursor(), user, goal_id, None, "manual")
    conn.commit()
    return result
