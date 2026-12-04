def check_goal(kind, supports_distance, goal_type, target_value,
               min_minutes, min_distance_km, min_sets, min_reps):
    conditions = {
        "min_minutes": min_minutes,
        "min_distance_km": min_distance_km,
        "min_sets": min_sets,
        "min_reps": min_reps,
    }
    filled = {name for name, value in conditions.items() if value is not None}

    if goal_type == "days":
        if target_value != int(target_value) or not 1 <= target_value <= 7:
            return "天數目標要是 1 到 7 的整數"
        if "min_distance_km" in filled and not supports_distance:
            return "這個項目不能設定距離條件"
        if kind == "cardio" and filled & {"min_sets", "min_reps"}:
            return "有氧運動不能設定組數或次數條件"
        return None

    if goal_type == "total_minutes":
        if filled:
            return "總時間目標不需要額外條件"
        return None

    if goal_type == "total_distance":
        if not supports_distance:
            return "這個項目不能設定距離目標"
        if filled:
            return "總距離目標不需要額外條件"
        return None

    if goal_type == "total_sets":
        if kind != "strength":
            return "總組數目標只能用在重量訓練"
        if target_value != int(target_value):
            return "總組數要是整數"
        if filled - {"min_reps"}:
            return "總組數目標只能額外設定每組最少次數"
        return None

    return "不認識的目標類型"


def plan_goal_change(old_start_week, effective_week):
    if old_start_week >= effective_week:
        return "in_place"
    return "split"
