from fastapi import HTTPException

from weeks import require_week_start, today_local, week_start


def resolve_week(week, user):
    today = today_local(user["timezone"])
    if week is None:
        return week_start(today), today
    try:
        require_week_start(week)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return week, today


def to_float(value):
    return float(value) if value is not None else None
