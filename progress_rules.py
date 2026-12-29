def round_amount(metric, value):
    if metric in ("minutes", "reps"):
        return int(round(value))
    return round(value, 1)


def summarize(metric, target, done):
    done = round_amount(metric, done)
    remaining = round_amount(metric, max(target - done, 0))
    # 用 int 無條件捨去，99.9% 才不會顯示成 100%
    percent = int(done / target * 100) if target > 0 else 0
    return {
        "done": done,
        "remaining": remaining,
        "percent": percent,
        "achieved": done >= target,
    }


def days_left(today, week_start, week_end):
    if today < week_start:
        return 7
    if today > week_end:
        return 0
    # +1 是把今天也算進去
    return (week_end - today).days + 1
