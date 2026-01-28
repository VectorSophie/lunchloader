import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import time
import os
from streamlit_calendar import calendar

# Import modules
import neis_api
import scoring
import ui_map

# Page Config
st.set_page_config(page_title="LunchLoader", layout="wide")

# Initialize Session State
if "selected_school" not in st.session_state:
    st.session_state.selected_school = None
if "manual_tests" not in st.session_state:
    st.session_state.manual_tests = []
if "search_results" not in st.session_state:
    st.session_state.search_results = []

# --- Sidebar ---
with st.sidebar:
    st.title("설정 (Settings)")

    # 1. School Search
    st.header("1. 학교 찾기")
    search_query = st.text_input("학교명 (School Name)", placeholder="예: 서울고")
    search_btn = st.button("검색 (Search)")

    if search_btn and search_query:
        with st.spinner("학교를 검색하고 있습니다..."):
            results = neis_api.get_school_info(school_name=search_query)
            st.session_state.search_results = results
            if not results:
                st.warning("검색된 학교가 없습니다.")
            else:
                st.success(f"학교 {len(results)}개를 찾았습니다.")

    # School Selection
    if st.session_state.search_results:
        school_options = {
            f"{s['SCHUL_NM']} ({s['ORG_RDNMA']})": s
            for s in st.session_state.search_results
        }
        selected_label = st.selectbox("학교 선택", options=list(school_options.keys()))
        if selected_label:
            st.session_state.selected_school = school_options[selected_label]

    if st.session_state.selected_school:
        st.info(f"선택됨: {st.session_state.selected_school['SCHUL_NM']}")

    st.divider()

    # 2. Date Range
    st.header("2. 날짜 선택")
    today = datetime.now()
    start_date = st.date_input("시작일", today)
    end_date = st.date_input("종료일", today + timedelta(days=7))

    st.divider()

    # 3. Manual Test Entry
    st.header("3. 시험 일정 수동 추가")
    with st.form("test_form"):
        test_date = st.date_input("날짜")
        test_subject = st.text_input("과목", "수학")
        test_duration = st.number_input("시험 시간 (분)", min_value=10, value=60)
        add_test_btn = st.form_submit_button("일정 추가")

        if add_test_btn:
            # Add to session state
            new_test = {
                "date": test_date.strftime("%Y%m%d"),
                "subject": test_subject,
                "duration": test_duration,
            }
            st.session_state.manual_tests.append(new_test)
            st.success(f"{test_date}에 {test_subject} 추가됨")

    # Show added tests
    if st.session_state.manual_tests:
        st.caption("추가된 수동 일정:")
        for t in st.session_state.manual_tests:
            st.text(f"{t['date']}: {t['subject']} ({t['duration']}분)")
        if st.button("초기화"):
            st.session_state.manual_tests = []

# --- Main Area ---
st.title("LunchLoader (급식 분석기)")

# Map View
if st.session_state.search_results:
    st.subheader("학교 위치")
    schools_to_map = st.session_state.search_results
    map_data = ui_map.render_map(schools_to_map)

    if map_data and map_data.get("last_object_clicked_tooltip"):
        clicked_name = map_data["last_object_clicked_tooltip"]
        for s in schools_to_map:
            if s.get("SCHUL_NM") == clicked_name:
                st.session_state.selected_school = s
                st.toast(f"지도에서 {clicked_name} 선택됨!")
                break

# Data Analysis
if st.session_state.selected_school:
    st.divider()

    school = st.session_state.selected_school
    s_code = school["SD_SCHUL_CODE"]
    o_code = school["ATPT_OFCDC_SC_CODE"]

    # Extend fetch range slightly for month view
    # But for now stick to user range or default month
    s_str = start_date.strftime("%Y%m%d")
    e_str = end_date.strftime("%Y%m%d")

    # Fetch Data
    with st.spinner("급식 및 학사 일정을 가져오는 중입니다..."):
        meals = neis_api.get_meal_info(s_code, o_code, s_str, e_str)
        schedule = neis_api.get_schedule_info(s_code, o_code, s_str, e_str)

    # Process Data into Calendar Events
    calendar_events = []

    # Helper dicts
    meals_map = {
        m.get("MLSV_YMD"): m for m in meals if "중식" in m.get("MMEAL_SC_NM", "중식")
    }
    events_map = {}
    for ev in schedule:
        d = ev.get("AA_YMD")
        if d not in events_map:
            events_map[d] = []
        events_map[d].append(ev)

    # Manual Tests
    manual_map = {}
    for mt in st.session_state.manual_tests:
        d = mt["date"]
        if d not in manual_map:
            manual_map[d] = []
        manual_map[d].append(mt)

    # Determine Grade Level
    school_kind = school.get("SCHUL_KND_SC_NM", "")
    grade_level = "High"
    if "초등" in school_kind:
        grade_level = "Elementary"
    elif "중학" in school_kind:
        grade_level = "Middle"

    # Loop through dates
    curr = start_date
    while curr <= end_date:
        d_key = curr.strftime("%Y%m%d")
        iso_date = curr.strftime("%Y-%m-%d")

        # Get Data
        meal = meals_map.get(d_key)
        day_events = events_map.get(d_key, [])
        day_manual = manual_map.get(d_key, [])

        # Calculate Scores
        ntr = {}
        if meal:
            ntr = scoring.parse_nutrition(meal.get("NTR_INFO"), meal.get("CAL_INFO"))

        meal_list = [meal] if meal else []
        nss = scoring.calculate_nss(meal_list, grade_level=grade_level)
        cls = scoring.calculate_cls(day_events, day_manual, grade_level=grade_level)
        score = scoring.calculate_score(nss, cls)
        status_text, status_color = scoring.get_sufficiency_status(score)

        # Detect Weekend/Holiday
        is_weekend = curr.weekday() >= 5
        holiday_keywords = [
            "휴업",
            "공휴",
            "방학",
            "개교기념",
            "재량휴업",
            "어린이날",
            "광복절",
            "개천절",
            "한글날",
            "추석",
            "설날",
            "석가탄신일",
            "기독탄신일",
        ]
        is_holiday = any(
            any(k in e.get("EVENT_NM", "") for k in holiday_keywords)
            for e in day_events
        )

        # Color Map
        color_hex = "#28a745"  # Green
        if status_color == "orange":
            color_hex = "#fd7e14"
        if status_color == "red":
            color_hex = "#dc3545"

        # Create Summary Event
        cal = ntr.get("calories", 0)

        # PCF String
        pcf_str = ""
        if ntr:
            p_pct, c_pct, f_pct = scoring.get_pcf_ratio(ntr)
            # Short format: P15 C60 F25
            pcf_str = f"탄{int(c_pct)} 단{int(p_pct)} 지{int(f_pct)}"

        # Menu Brief
        menu_brief = ""
        if meal:
            raw_menu = meal.get("DDISH_NM", "").replace("<br/>", " ").replace("\n", " ")
            # Take first 2 items usually separated by space or just truncate
            if len(raw_menu) > 15:
                menu_brief = raw_menu[:15] + ".."
            else:
                menu_brief = raw_menu
        else:
            menu_brief = "급식 없음"

        # Override for Weekend/Holiday
        if is_weekend or is_holiday:
            color_hex = "#0d6efd"  # Blue
            if not meal:
                # If no meal, just show it's a holiday/weekend
                label = "주말" if is_weekend else "휴일"
                if day_events:
                    # Use the event name if available (e.g. "Summer Break")
                    label = day_events[0]["EVENT_NM"]
                title = f"{label}"
            else:
                # If meal exists (boarding school?), show info but keep blue background?
                # Or just keep standard info with blue background.
                title = f"점수:{score} | {int(cal)}kcal\n{pcf_str}\n{menu_brief}"
        else:
            # Standard Title
            title = f"점수:{score} | {int(cal)}kcal\n{pcf_str}\n{menu_brief}"

        calendar_events.append(
            {
                "title": title,
                "start": iso_date,
                "allDay": True,
                "backgroundColor": color_hex,
                "borderColor": color_hex,
                "extendedProps": {
                    "date": d_key,
                    "score": score,
                    "nss": nss,
                    "cls": cls,
                    "calories": cal,
                    "menu": meal.get("DDISH_NM", "").replace("<br/>", "\n")
                    if meal
                    else "급식 정보 없음",
                    "nutrition": ntr,
                    "status": status_text,
                    "events": [e["EVENT_NM"] for e in day_events]
                    + [t["subject"] for t in day_manual],
                },
            }
        )

        curr += timedelta(days=1)

    # Render Calendar
    st.subheader("월간 분석 리포트")

    calendar_options = {
        "editable": False,
        "navLinks": False,
        "headerToolbar": {
            "left": "prev,next today",
            "center": "title",
            "right": "dayGridMonth,dayGridWeek,dayGridDay",
        },
        "initialView": "dayGridMonth",
        "initialDate": start_date.strftime("%Y-%m-%d"),
        "dayMaxEvents": True,
        "contentHeight": "auto",
        "locale": "ko",
    }

    calendar_state = calendar(events=calendar_events, options=calendar_options)

    # Handle Click
    if calendar_state.get("eventClick"):
        event_props = calendar_state["eventClick"]["event"]["extendedProps"]
        d_key = event_props["date"]

        st.divider()
        st.subheader(f"{d_key} 상세 정보")

        c1, c2 = st.columns(2)

        with c1:
            # Check if score exists (it might be missing for holiday events without meal?)
            # Actually we always put extendedProps even for holidays in previous logic?
            # Wait, for holidays without meal, title is just "Holiday", but do we push props?
            # Yes, we pushed props. score is there.

            score_val = event_props.get("score", 0)
            st.markdown(
                f"### 점수: **{score_val}** / 100 ({event_props.get('status', '-')})"
            )
            st.write(f"**인지 부하 (Load):** {event_props.get('cls', 0):.2f}x")
            st.write(f"**영양 충족률 (NSS):** {event_props.get('nss', 0) * 100:.0f}%")

            # Events
            if event_props["events"]:
                st.warning(f"학사 일정: {', '.join(event_props['events'])}")
            else:
                st.info("학사 일정 없음")

        with c2:
            st.markdown("### 식단 메뉴")
            st.text(event_props["menu"])

            # Nutrition & PCF
            ntr = event_props["nutrition"]
            if ntr:
                p_pct, c_pct, f_pct = scoring.get_pcf_ratio(ntr)
                st.write("**영양소 비율 (탄/단/지):**")
                st.progress(c_pct / 100, text=f"탄수화물 {int(c_pct)}%")
                st.progress(p_pct / 100, text=f"단백질 {int(p_pct)}%")
                st.progress(f_pct / 100, text=f"지방 {int(f_pct)}%")

                target_cal = scoring.get_recommended_lunch_calories(grade_level)
                if target_cal > 0:
                    rdi = (ntr.get("calories", 0) / target_cal) * 100
                    st.metric(
                        "칼로리",
                        f"{ntr.get('calories', 0)} kcal",
                        f"권장량의 {int(rdi)}%",
                    )

else:
    st.info("좌측 사이드바에서 학교를 검색하고 선택해주세요.")
