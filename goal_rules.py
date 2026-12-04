LIMITS = {
    "distance": 1000,
    "minutes": 10080,
    "reps": 100000,
    "volume": 1000000,
}

UNITS = {
    "distance": "km",
    "minutes": "分鐘",
    "reps": "下",
    "volume": "kg",
}

INTEGER_LABELS = {
    "minutes": "分鐘數",
    "reps": "次數",
}


def check_goal(metric, target_value):
    if metric not in LIMITS:
        return "不認識的目標類型"
    if target_value <= 0:
        return "目標要大於 0"
    if target_value > LIMITS[metric]:
        return f"目標不能超過 {LIMITS[metric]} {UNITS[metric]}"
    if metric in INTEGER_LABELS and target_value != int(target_value):
        return f"{INTEGER_LABELS[metric]}要是整數"
    return None


def plan_goal_change(old_start_week, effective_week):
    if old_start_week >= effective_week:
        return "in_place"
    return "split"
