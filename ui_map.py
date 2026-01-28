import folium
from streamlit_folium import st_folium
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut
import time

# Initialize Geocoder
geolocator = Nominatim(user_agent="school_lunch_app")


def get_coordinates(address):
    """
    Geocode an address string to (lat, lon).
    Returns None if failed.
    """
    try:
        location = geolocator.geocode(address, timeout=5)
        if location:
            return location.latitude, location.longitude
    except (GeocoderTimedOut, Exception):
        return None
    return None


def render_map(schools, center=None, zoom=7):
    """
    Renders a Folium map with markers for the given schools.

    Args:
        schools (list): List of school dictionaries (from NEIS API).
        center (tuple): (lat, lon) for initial map center.
        zoom (int): Initial zoom level.

    Returns:
        dict: Data from st_folium (clicked marker, etc.)
    """
    # Default center (Korea)
    if not center:
        center = [36.5, 127.5]

    m = folium.Map(location=center, zoom_start=zoom)

    for school in schools:
        name = school.get("SCHUL_NM", "Unknown School")
        address = school.get("ORG_RDNMA", "") or school.get("ORG_RDNDA", "")

        # We need coordinates.
        # Since real-time geocoding for many results is slow,
        # we only map if we have cached coords or if it's a single selection.
        # For this demo, we'll try to geocode the first 5 results if they don't have lat/lon keys.

        lat = school.get("LAT")  # Hypothetical key
        lon = school.get("LON")

        if not lat or not lon:
            if address:
                # Note: synchronous geocoding in a loop is bad practice for production
                # but valid for a small demo with limited results.
                # We will limit to first 3 to avoid hanging.
                if schools.index(school) < 3:
                    coords = get_coordinates(address)
                    if coords:
                        lat, lon = coords
                        # Cache it back to the dict (in memory)
                        school["LAT"] = lat
                        school["LON"] = lon
                        time.sleep(1)  # Respect Nominatim rate limit

        if lat and lon:
            folium.Marker(
                [lat, lon], popup=name, tooltip=name, key=school.get("SD_SCHUL_CODE")
            ).add_to(m)

    # Return the map component
    # width=700, height=500 are standard defaults
    return st_folium(m, width=700, height=500)
