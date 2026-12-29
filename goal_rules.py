# 每週目標的上限，主要是擋打錯數字。10080 分鐘剛好是 7 天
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


# 有問題就回傳錯誤訊息，沒問題回傳 None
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


# in_place：舊目標還沒影響到以前的週，直接改就好
# split：以前的週已經用過舊目標，要結束舊的、另外開一個，歷史才不會跟著變
def plan_goal_change(old_start_week, effective_week):
    if old_start_week >= effective_week:
        return "in_place"
    return "split"
