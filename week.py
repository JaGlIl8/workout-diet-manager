from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends

from auth import current_user
from common import resolve_week
from db import get_db
from goals import goals_data
from progress import progress_data
from weeks import week_start
from workouts import week_workouts

router = APIRouter(tags=["week"])


# 運動分頁需要的資料一次給齊，前端換週時只要打這一支
@router.get("/week")
def week_overview(week: Optional[date] = None, user: dict = Depends(current_user), conn=Depends(get_db)):
    week, today = resolve_week(week, user)
    this_week = week_start(today)
    cursor = conn.cursor()
    return {
        "today": str(today),
        "this_week": str(this_week),
        "week_start": str(week),
        "workouts": week_workouts(cursor, user, week, today),
        "progress": progress_data(cursor, user, week, today),
        # 管理目標永遠是看這週的，跟畫面正在看哪一週無關
        "goals": goals_data(cursor, user, this_week, this_week),
    }
