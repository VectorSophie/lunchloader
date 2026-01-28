import re
import pandas as pd


def parse_nutrition(ntr_info, cal_info=None):
    """
    Parses the NTR_INFO string from NEIS API.
    Also accepts optional CAL_INFO (string like "123.4 Kcal") to override/fallback calories.
    """
    if not ntr_info:
        ntr_info = ""

    # Remove HTML tags
    clean_info = ntr_info.replace("<br/>", " ").replace("<br>", " ")

    nutrition = {}

    def extract_val(keywords, text):
        for kw in keywords:
            # Use raw string for regex to avoid SyntaxWarning
            pattern = re.compile(rf"{kw}[^:]*:\s*([\d\.]+)", re.IGNORECASE)
            match = pattern.search(text)
            if match:
                return float(match.group(1))
        return 0.0

    # 1. Try to get calories from CAL_INFO if provided
    cal_val = 0.0
    if cal_info:
        # cal_info format often "850.2 Kcal"
        cal_match = re.search(r"([\d\.]+)", str(cal_info))
        if cal_match:
            cal_val = float(cal_match.group(1))

    # 2. If not found, try parsing NTR_INFO
    if cal_val == 0.0:
        cal_val = extract_val(["열량", "에너지"], clean_info)

    nutrition["calories"] = cal_val
    nutrition["carbs"] = extract_val(["탄수화물"], clean_info)
    nutrition["protein"] = extract_val(["단백질"], clean_info)
    nutrition["fat"] = extract_val(["지방"], clean_info)

    return nutrition


def get_pcf_ratio(nutrition):
    """
    Returns (Protein%, Carbs%, Fat%) tuple based on calories.
    P: 4kcal/g, C: 4kcal/g, F: 9kcal/g
    """
    p = nutrition.get("protein", 0) * 4
    c = nutrition.get("carbs", 0) * 4
    f = nutrition.get("fat", 0) * 9

    total_cal = p + c + f
    if total_cal == 0:
        return (0, 0, 0)

    return (p / total_cal * 100, c / total_cal * 100, f / total_cal * 100)


def get_recommended_lunch_calories(grade_level):
    """
    Returns approximate recommended lunch calories by school level.
    Based on ~1/3 of daily requirement.
    """
    if grade_level == "Elementary":
        return 600  # ~1800-2000 daily
    elif grade_level == "Middle":
        return 800  # ~2400-2500 daily
    else:  # High
        return 900  # ~2700 daily (active teens)


def calculate_nss(meal_info_list):
    """
    Calculates Nutritional Support Score (NSS).
    Formula: calories * 0.4 + carbs * 0.3 + protein * 0.2
    """
    total_nss = 0
    if not meal_info_list:
        return 0

    for meal in meal_info_list:
        if isinstance(meal, dict):
            ntr_info = meal.get("NTR_INFO", "")
            cal_info = meal.get("CAL_INFO", "")
            nutrients = parse_nutrition(ntr_info, cal_info)

            score = (
                nutrients.get("calories", 0) * 0.4
                + nutrients.get("carbs", 0) * 0.3
                + nutrients.get("protein", 0) * 0.2
            )

            total_nss += score

    return total_nss


def calculate_cls(schedule_events, manual_tests=None, grade_level="High"):
    """
    Calculates Cognitive Load Score (CLS).
    grade_level: Elementary, Middle, High
    """
    grade_mult = 1.0
    if grade_level == "Elementary":
        grade_mult = 0.8
    elif grade_level == "High":
        grade_mult = 1.2

    cls = 0.0
    has_test = False

    # Keywords for tests
    test_keywords = [
        "중간고사",
        "기말고사",
        "고사",
        "시험",
        "평가",
        "학력평가",
        "모의고사",
    ]

    for event in schedule_events:
        event_name = event.get("EVENT_NM", "")
        if any(keyword in event_name for keyword in test_keywords):
            has_test = True
            cls += 240 * 1.0 * grade_mult

    # Manual Tests
    if manual_tests:
        for test in manual_tests:
            has_test = True
            duration = test.get("duration", 60)
            subject = test.get("subject", "Other")

            weight = 1.0
            if any(s in subject.lower() for s in ["math", "science", "수학", "과학"]):
                weight = 1.2
            elif any(
                s in subject.lower()
                for s in ["history", "social", "memorization", "역사", "사회", "암기"]
            ):
                weight = 1.1

            cls += duration * weight * grade_mult

    if cls == 0:
        cls = 1.0

    return cls


def calculate_score(nss, cls):
    """
    Calculates Sufficiency Score (0-100).
    Based on Ratio = NSS / CLS.
    Score = min(100, Ratio * 100)
    """
    if cls == 0:
        return 0

    ratio = nss / cls
    score = ratio * 100

    # Cap at 100 for readability (100 means 100% sufficiency or more)
    return min(100, int(score))


def get_sufficiency_status(score):
    if score < 80:
        return "부족 (Insufficient)", "red"
    elif score < 100:
        return "보통 (Borderline)", "orange"
    else:
        return "충분 (Adequate)", "green"
