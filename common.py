from fastapi import HTTPException

from weeks import editable_range, is_editable, require_week_start, today_local, week_start


# week 是網址帶來的，沒帶就當成這週。回傳 (要看的那一週, 今天)
def resolve_week(week, user):
    today = today_local(user["timezone"])
    if week is None:
        return week_start(today), today
    try:
        require_week_start(week)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return week, today


# DECIMAL 欄位讀出來是 Decimal。0 也是有效的值，所以不能只寫 if value
def to_float(value):
    return float(value) if value is not None else None


# d 是紀錄的日期。可以改就什麼都不做，不能改就丟 403
def ensure_editable(d, user):
    today = today_local(user["timezone"])
    if not is_editable(d, today):
        earliest, latest = editable_range(today)
        raise HTTPException(status_code=403, detail=f"只能修改 {earliest} 到 {latest} 的紀錄")
