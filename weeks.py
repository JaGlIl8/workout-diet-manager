from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Asia/Taipei"


def today_local(tz_name=DEFAULT_TZ, now=None):
    if now is None:
        now = datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo(tz_name)).date()


def week_start(d):
    days_since_sunday = (d.weekday() + 1) % 7
    return d - timedelta(days=days_since_sunday)


def week_days(start):
    return [start + timedelta(days=i) for i in range(7)]


def editable_range(today):
    return week_start(today) - timedelta(days=7), today


def is_editable(d, today):
    earliest, latest = editable_range(today)
    return earliest <= d <= latest


def require_week_start(d):
    if d != week_start(d):
        raise ValueError(f"{d} 不是週日，週的代表日期必須是那一週的週日")
    return d


def goal_effective_week(today, this_week_has_records):
    this_week = week_start(today)
    if this_week_has_records:
        return this_week + timedelta(days=7)
    return this_week
