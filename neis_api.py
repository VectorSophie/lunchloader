import requests
import os
import logging
from dotenv import load_dotenv
from datetime import datetime
import pandas as pd

# Load environment variables
load_dotenv()

NEIS_API_KEY = os.getenv("NEIS_API_KEY")
BASE_URL = "https://open.neis.go.kr/hub/"

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_common_params():
    """Returns the common parameters required for NEIS API calls."""
    params = {
        "Type": "json",
        "pIndex": 1,
        "pSize": 100,
    }
    if NEIS_API_KEY:
        params["KEY"] = NEIS_API_KEY
    return params


def _fetch_data(endpoint, params):
    """Helper function to fetch data from NEIS API."""
    url = f"{BASE_URL}{endpoint}"
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        # Check for API error or empty result
        if endpoint not in data:
            if "RESULT" in data:
                # Check for specific error codes
                code = data["RESULT"].get("CODE")
                msg = data["RESULT"].get("MESSAGE")

                # INFO-200 is "No Data" (Normal for weekends/holidays)
                if code == "INFO-200":
                    logger.debug(f"No data found for {endpoint} (INFO-200)")
                else:
                    logger.info(f"API Result for {endpoint}: {code} - {msg}")
                return []
            return []

        # The data structure is typically {endpoint: [{"head": ...}, {"row": ...}]}
        # We need the "row" part.
        result = data.get(endpoint)
        if result and len(result) > 1:
            return result[1].get("row", [])
        return []

    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching data from {endpoint}: {e}")
        return []
    except ValueError:
        logger.error(f"Error parsing JSON response from {endpoint}")
        return []


def get_school_info(school_name=None, region_code=None):
    """
    Search for schools by name.

    Args:
        school_name (str): Partial name of the school.
        region_code (str): Optional education office code (ATPT_OFCDC_SC_CODE).

    Returns:
        list: List of school dictionaries.
    """
    params = get_common_params()
    params["SCHUL_NM"] = school_name
    if region_code:
        params["ATPT_OFCDC_SC_CODE"] = region_code

    return _fetch_data("schoolInfo", params)


def get_meal_info(school_code, office_code, from_date, to_date):
    """
    Get meal information for a specific school and date range.

    Args:
        school_code (str): SD_SCHUL_CODE
        office_code (str): ATPT_OFCDC_SC_CODE
        from_date (str): YYYYMMDD
        to_date (str): YYYYMMDD

    Returns:
        list: List of meal data dictionaries.
    """
    params = get_common_params()
    params["ATPT_OFCDC_SC_CODE"] = office_code
    params["SD_SCHUL_CODE"] = school_code
    params["MLSV_FROM_YMD"] = from_date
    params["MLSV_TO_YMD"] = to_date

    return _fetch_data("mealServiceDietInfo", params)


def get_schedule_info(school_code, office_code, from_date, to_date):
    """
    Get academic schedule (including tests) for a specific school and date range.

    Args:
        school_code (str): SD_SCHUL_CODE
        office_code (str): ATPT_OFCDC_SC_CODE
        from_date (str): YYYYMMDD
        to_date (str): YYYYMMDD

    Returns:
        list: List of schedule event dictionaries.
    """
    params = get_common_params()
    params["ATPT_OFCDC_SC_CODE"] = office_code
    params["SD_SCHUL_CODE"] = school_code
    params["AA_FROM_YMD"] = from_date
    params["AA_TO_YMD"] = to_date

    return _fetch_data("SchoolSchedule", params)
