from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Asia/Taipei"


# 伺服器的時鐘是 UTC，比台灣慢 8 小時，要換成使用者的時區才知道「今天」是幾號
# now 平常不用傳，測試時才會指定時間
def today_local(tz_name=DEFAULT_TZ, now=None):
    if now is None:
        now = datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo(tz_name)).date()


# d 是任何一天，回傳那一週的週日
def week_start(d):
    # weekday() 的週一是 0、週日是 6，換算成週日 0、週六 6
    days_since_sunday = (d.weekday() + 1) % 7
    return d - timedelta(days=days_since_sunday)


# start 要是週日。目前只有測試會用到
def week_days(start):
    return [start + timedelta(days=i) for i in range(7)]


# 只能改上週和這週，不能改未來。回傳 (最早, 最晚)
def editable_range(today):
    return week_start(today) - timedelta(days=7), today


# d 是那筆紀錄的日期
def is_editable(d, today):
    earliest, latest = editable_range(today)
    return earliest <= d <= latest


# 我們用週日的日期代表一整週，d 不是週日就不接受
# 這裡不管 HTTP，要回什麼狀態碼由呼叫的人決定
def require_week_start(d):
    if d != week_start(d):
        raise ValueError(f"{d} 不是週日，週的代表日期必須是那一週的週日")
    return d


# 這週已經有紀錄的話，就不要中途改這週的目標，下週才生效
def goal_effective_week(today, this_week_has_records):
    this_week = week_start(today)
    if this_week_has_records:
        return this_week + timedelta(days=7)
    return this_week
