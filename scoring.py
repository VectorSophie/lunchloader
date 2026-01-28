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
        return 600.0
    elif grade_level == "Middle":
        return 800.0
    else:  # High
        return 900.0


def calculate_nss(meal_info_list, grade_level="High"):
    """
    Calculates Nutritional Support Score (NSS).
    Now normalized: (Actual Calories / Target Calories) * 100
    This represents the % of recommended energy provided.
    """
    total_cal = 0
    if not meal_info_list:
        return 0

    for meal in meal_info_list:
        if isinstance(meal, dict):
            ntr_info = meal.get("NTR_INFO", "")
            cal_info = meal.get("CAL_INFO", "")
            nutrients = parse_nutrition(ntr_info, cal_info)
            total_cal += nutrients.get("calories", 0)

    target = get_recommended_lunch_calories(grade_level)

    # Calculate Percentage of Target
    if target == 0:
        return 0
    nss = total_cal / target

    return nss


def calculate_cls(schedule_events, manual_tests=None, grade_level="High"):
    """
    Calculates Cognitive Load Score (CLS).
    Base Load = 1.0
    Each hour of testing adds 0.1 (10%) to the load factor.
    """
    base_load = 1.0

    # Grade Multiplier for Stress/Intensity
    # High school tests are more stressful than Elementary
    stress_mult = 1.0
    if grade_level == "Elementary":
        stress_mult = 0.5
    elif grade_level == "Middle":
        stress_mult = 0.8
    elif grade_level == "High":
        stress_mult = 1.0

    total_test_minutes = 0

    # 1. NEIS Events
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
            # Default NEIS exam duration assumption: 4 hours (240 mins)
            total_test_minutes += 240

    # 2. Manual Tests
    if manual_tests:
        for test in manual_tests:
            duration = test.get("duration", 60)
            total_test_minutes += duration

    # Calculation:
    # Add 10% load per hour of testing, scaled by grade stress
    # e.g. 4 hours high school exam = 4 * 0.1 * 1.0 = +0.4 -> CLS 1.4
    hours = total_test_minutes / 60.0
    added_load = hours * 0.1 * stress_mult

    return base_load + added_load


def calculate_score(nss, cls):
    """
    Calculates Sufficiency Score (0-100).
    Formula: (NSS_Ratio / CLS_Factor) * 100

    Example 1 (Normal Day):
      Cal 900 / Target 900 = NSS 1.0
      Load 1.0
      Score = 100

    Example 2 (Test Day):
      Cal 900 / Target 900 = NSS 1.0
      Load 1.4 (4hr exam)
      Score = 1.0 / 1.4 * 100 = 71 (Insufficient)

    Example 3 (Heavy Meal on Test Day):
      Cal 1100 / Target 900 = NSS 1.22
      Load 1.4
      Score = 1.22 / 1.4 * 100 = 87 (Borderline)
    """
    if cls == 0:
        return 0

    ratio = nss / cls
    score = ratio * 100

    # Cap at 100
    return min(100, int(score))


def get_sufficiency_status(score):
    if score < 80:
        return "부족 (Insufficient)", "red"
    elif score < 100:
        return "보통 (Borderline)", "orange"
    else:
        return "충분 (Adequate)", "green"
