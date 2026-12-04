def check_metrics(goal_metric, minutes, distance_km, sets, reps, weight_kg):
    has_sets = sets is not None or reps is not None

    if goal_metric == "distance":
        if distance_km is None:
            return "這個項目要填距離"
        if has_sets or weight_kg is not None:
            return "這個項目不能記錄組數、次數或重量"
        return None

    if goal_metric == "minutes":
        if minutes is None:
            return "這個項目要填時間"
        if distance_km is not None or has_sets or weight_kg is not None:
            return "這個項目只能記錄時間"
        return None

    if distance_km is not None:
        return "這個項目不能記錄距離"
    if sets is None or reps is None:
        return "組數和每組次數都要填"

    if goal_metric == "reps":
        if weight_kg is not None:
            return "徒手項目不能填重量，負重請選擇「負重」的項目"
        return None

    if goal_metric == "volume":
        if weight_kg is None or weight_kg <= 0:
            return "負重項目要填重量"
        return None

    return "不認識的項目類型"


def workout_amount(goal_metric, minutes, distance_km, sets, reps, weight_kg):
    if goal_metric == "distance":
        return distance_km or 0
    if goal_metric == "minutes":
        return minutes or 0
    if goal_metric == "reps":
        return (sets or 0) * (reps or 0)
    if goal_metric == "volume":
        return (weight_kg or 0) * (sets or 0) * (reps or 0)
    return 0
