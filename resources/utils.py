import math


def distance_miles(lat1, lon1, lat2, lon2):
    """Return the great-circle distance in miles between coordinates in degrees."""
    lat1 = math.radians(float(lat1))
    lon1 = math.radians(float(lon1))
    lat2 = math.radians(float(lat2))
    lon2 = math.radians(float(lon2))

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    haversine = max(0.0, min(1.0, haversine))
    central_angle = 2 * math.atan2(math.sqrt(haversine), math.sqrt(1.0 - haversine))
    return 3958.8 * central_angle
