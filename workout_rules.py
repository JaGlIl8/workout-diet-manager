def check_metrics(kind, supports_distance, minutes, distance_km, sets, reps, weight_kg):
    if distance_km is not None and not supports_distance:
        return "這個項目不能記錄距離"

    if kind == "cardio":
        if sets is not None or reps is not None or weight_kg is not None:
            return "有氧運動不能記錄組數、次數或重量"
        if minutes is None and distance_km is None:
            return "有氧運動至少要填時間或距離"
        return None

    if (sets is None) != (reps is None):
        return "組數和每組次數要一起填"
    if weight_kg is not None and sets is None:
        return "填了重量就要填組數和次數"
    if sets is None and minutes is None:
        return "重量訓練至少要填「組數和次數」或「時間」"
    return None
