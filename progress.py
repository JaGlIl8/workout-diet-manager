from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import current_user
from db import get_conn
from goal_rules import UNITS
from progress_rules import days_left, round_amount, summarize
from weeks import require_week_start, today_local, week_start

router = APIRouter(tags=["progress"])

WEEKLY_TOTALS_SQL = """
SELECT a.id, a.name_zh, a.goal_metric,
       SUM(CASE a.goal_metric
               WHEN 'distance' THEN w.distance_km
               WHEN 'minutes'  THEN w.minutes
               WHEN 'reps'     THEN w.sets * w.reps
               WHEN 'volume'   THEN w.weight_kg * w.sets * w.reps
           END) AS total
FROM workouts w
JOIN activities a ON a.id = w.activity_id
WHERE w.user_id = ? AND w.logged_on BETWEEN ? AND ?
GROUP BY a.id, a.name_zh, a.goal_metric
"""

WEEK_GOALS_SQL = """
SELECT g.id, g.activity_id, a.name_zh, g.metric, g.target_value
FROM goals g
JOIN activities a ON a.id = g.activity_id
WHERE g.user_id = ? AND g.start_week <= ? AND (g.end_week IS NULL OR g.end_week > ?)
ORDER BY g.id
"""


@router.get("/progress")
def week_progress(week: Optional[date] = None, user: dict = Depends(current_user)):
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
        cursor.execute(WEEKLY_TOTALS_SQL, (user["id"], week, week_end))
        totals = {r[0]: {"name": r[1], "metric": r[2], "total": float(r[3] or 0)} for r in cursor.fetchall()}
        cursor.execute(WEEK_GOALS_SQL, (user["id"], week, week))
        goal_rows = cursor.fetchall()
    finally:
        conn.close()

    goals = []
    for goal_id, activity_id, name, metric, target in goal_rows:
        target = float(target)
        done = totals.pop(activity_id, {"total": 0})["total"]
        goals.append({
            "goal_id": goal_id,
            "activity_id": activity_id,
            "activity_name": name,
            "metric": metric,
            "unit": UNITS[metric],
            "target": round_amount(metric, target),
            **summarize(metric, target, done),
        })

    without_goal = [
        {
            "activity_id": activity_id,
            "activity_name": t["name"],
            "metric": t["metric"],
            "unit": UNITS[t["metric"]],
            "done": round_amount(t["metric"], t["total"]),
        }
        for activity_id, t in totals.items()
    ]

    return {
        "week_start": str(week),
        "week_end": str(week_end),
        "days_left": days_left(today, week, week_end),
        "all_achieved": bool(goals) and all(g["achieved"] for g in goals),
        "goals": goals,
        "without_goal": without_goal,
    }
