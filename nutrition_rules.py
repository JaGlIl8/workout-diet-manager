# 公式和比例的出處寫在 app.js 的 SOURCES，畫面最下面的註腳就是那些
# 身體活動等級固定用「低」，運動另外照紀錄加上去
PAL_BASE = 1.3
# 減重少吃 15%、增肌多吃 10%，這是我們自己定的
OBJECTIVE_FACTOR = {"lose": 0.85, "maintain": 1.0, "gain": 1.10}
PROTEIN_PER_KG = {"lose": 1.8, "maintain": 1.4, "gain": 1.6}
FAT_RATIO = 0.25
FAT_RANGE = (0.20, 0.30)
CARB_RANGE = (0.50, 0.65)
CARB_MIN_G = 130
FIBER_PER_1000_KCAL = 14
SODIUM_LIMIT_MG = 2300
MIN_AGE = 19
MAX_AGE = 100
# 沒填時間時用來估算：一組大約 2 分鐘，每公里大約幾分鐘
MINUTES_PER_SET = 2
MINUTES_PER_KM = {"running": 6, "walking": 11, "cycling": 3, "swimming": 25}
DEFAULT_MINUTES_PER_KM = 8


# REE 是安靜熱量消耗，也就是整天躺著也會用掉的熱量
def ree_per_kg(sex, age, weight_kg, height_cm):
    male = 1 if sex == "M" else 0
    return 23.1811 + 2.2589 * male - 0.01807 * age - 0.1448 * weight_kg + 0.03797 * height_cm


def ree(sex, age, weight_kg, height_cm):
    return ree_per_kg(sex, age, weight_kg, height_cm) * weight_kg


def round_to(value, step):
    return int(round(value / step) * step)


# 先把脂肪算成 25%，如果碳水不在 50% 到 65% 之間，再調整脂肪
def split_macros(calories, protein_g):
    protein_kcal = protein_g * 4
    fat_kcal = calories * FAT_RATIO
    carb_share = (calories - protein_kcal - fat_kcal) / calories
    if carb_share < CARB_RANGE[0]:
        fat_kcal = max(calories * FAT_RANGE[0], calories - protein_kcal - calories * CARB_RANGE[0])
    elif carb_share > CARB_RANGE[1]:
        fat_kcal = min(calories * FAT_RANGE[1], calories - protein_kcal - calories * CARB_RANGE[1])
    fat_g = round(fat_kcal / 9)
    carbs_g = max(round((calories - protein_kcal - fat_g * 9) / 4), CARB_MIN_G)
    return fat_g, carbs_g


def base_targets(sex, age, height_cm, weight_kg, objective):
    resting = ree(sex, age, weight_kg, height_cm)
    maintenance = resting * PAL_BASE
    calories = maintenance * OBJECTIVE_FACTOR[objective]
    if objective == "lose":
        # 減重也不能吃得比安靜消耗還少
        calories = max(calories, resting)
    calories = round_to(calories, 10)

    per_kg = PROTEIN_PER_KG[objective]
    protein = round(weight_kg * per_kg)
    fat, carbs = split_macros(calories, protein)
    carb_percent = round(carbs * 4 / calories * 100)
    fat_percent = round(fat * 9 / calories * 100)
    notes = []
    if carb_percent < CARB_RANGE[0] * 100:
        notes.append("carbs_below_amdr")
    return {
        "calories": calories,
        "protein_g": protein,
        "fat_g": fat,
        "carbs_g": carbs,
        "fiber_g": round(calories / 1000 * FIBER_PER_1000_KCAL),
        "sodium_mg": SODIUM_LIMIT_MG,
        "breakdown": {
            "ree": round(resting),
            "ree_per_kg": round(ree_per_kg(sex, age, weight_kg, height_cm), 2),
            "pal": PAL_BASE,
            "maintenance": round(maintenance),
            "objective": objective,
            "protein_per_kg": per_kg,
            "fat_percent": fat_percent,
            "carb_percent": carb_percent,
            "weight_kg": weight_kg,
            "age": age,
            "notes": notes,
        },
    }


# 回傳 (分鐘, 是不是估算的)。有填時間就用填的，沒有才用距離或組數估
def workout_minutes(code, minutes, distance_km, sets):
    if minutes:
        return minutes, False
    if distance_km:
        return distance_km * MINUTES_PER_KM.get(code, DEFAULT_MINUTES_PER_KM), True
    if sets:
        return sets * MINUTES_PER_SET, True
    return 0, False


# 運動完身體還會多消耗一點熱量，強度越高越多
def epee_ratio(met):
    if met >= 6:
        return 0.08
    if met >= 3:
        return 0.05
    return 0


def exercise_kcal(met, weight_kg, minutes):
    hours = minutes / 60
    gross = met * weight_kg * hours
    # 扣掉 1 MET，因為躺著也會消耗的那份已經算在每天的基本量裡了
    above_rest = max(met - 1, 0) * weight_kg * hours
    return above_rest + gross * epee_ratio(met)


# 運動多消耗的熱量全部用碳水補，1 公克 4 大卡
def day_targets(base, extra_kcal):
    extra = round_to(extra_kcal, 10)
    return {
        "calories": base["calories"] + extra,
        "protein_g": base["protein_g"],
        "fat_g": base["fat_g"],
        "carbs_g": base["carbs_g"] + round(extra / 4),
        "fiber_g": base["fiber_g"],
        "sodium_mg": base["sodium_mg"],
    }


# 只有出生年，所以不管生日過了沒
def age_in(year, birth_year):
    return year - birth_year


def check_profile(sex, birth_year, height_cm, objective, current_year):
    if sex not in ("M", "F"):
        return "請選擇性別"
    if objective not in OBJECTIVE_FACTOR:
        return "請選擇目標"
    age = age_in(current_year, birth_year)
    if not MIN_AGE <= age <= MAX_AGE:
        return f"營養目標依照國人膳食營養素參考攝取量的成人標準，只適用 {MIN_AGE} 到 {MAX_AGE} 歲"
    if not 100 <= height_cm <= 250:
        return "身高請輸入 100 到 250 公分"
    return None
