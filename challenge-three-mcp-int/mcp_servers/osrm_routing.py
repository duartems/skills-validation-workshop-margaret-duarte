"""OSRM & OpenStreetMap MCP Server wrapping public OSRM Routing and Nominatim APIs (no API key required)."""

import httpx
try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    from mcp.server.mcpserver import MCPServer as FastMCP

mcp = FastMCP("OSRM & OpenStreetMap Server")

USER_AGENT = "DogMatchLocalCare/1.0 (mcp-osrm-server)"
OSRM_BASE_URL = "http://router.project-osrm.org"
NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org"


@mcp.tool()
def search_places(query: str, location: str = "") -> dict:
    """Searches for places (vets, dog parks, pet stores) near a location or ZIP code using OpenStreetMap Nominatim.

    Args:
        query: What to search for (e.g., 'veterinarian', 'dog park', 'pet store').
        location: City, state, or ZIP code (e.g., '90210' or 'Los Angeles, CA').

    Returns:
        dict: A list of matching places with names, display addresses, latitude, and longitude.
    """
    search_str = f"{query} {location}".strip()
    headers = {"User-Agent": USER_AGENT}
    params = {
        "q": search_str,
        "format": "json",
        "addressdetails": 1,
        "limit": 10,
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.get(f"{NOMINATIM_BASE_URL}/search", params=params, headers=headers)
            if res.status_code != 200:
                return {"error": f"OpenStreetMap Nominatim returned status {res.status_code}"}
            
            data = res.json()
            places = []
            for item in data:
                places.append({
                    "name": item.get("display_name", "").split(",")[0],
                    "full_address": item.get("display_name"),
                    "category": item.get("class"),
                    "type": item.get("type"),
                    "latitude": item.get("lat"),
                    "longitude": item.get("lon"),
                    "source": "OpenStreetMap / Nominatim (Free, No API Key)",
                })
            
            return {
                "search_query": search_str,
                "count": len(places),
                "places": places,
            }
    except Exception as e:
        return {"error": f"Failed to search places: {str(e)}"}


@mcp.tool()
def geocode_location(address_or_zip: str) -> dict:
    """Geocodes an address, city, or ZIP code to geographic coordinates (lat/lon).

    Args:
        address_or_zip: Location string (e.g., '90210' or 'Beverly Hills, CA').

    Returns:
        dict: Geocoded coordinates (latitude, longitude, display_name).
    """
    headers = {"User-Agent": USER_AGENT}
    params = {"q": address_or_zip, "format": "json", "limit": 1}

    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.get(f"{NOMINATIM_BASE_URL}/search", params=params, headers=headers)
            if res.status_code != 200 or not res.json():
                return {"error": f"Could not geocode location '{address_or_zip}'."}
            
            item = res.json()[0]
            return {
                "query": address_or_zip,
                "latitude": float(item["lat"]),
                "longitude": float(item["lon"]),
                "display_name": item.get("display_name"),
            }
    except Exception as e:
        return {"error": f"Failed to geocode location: {str(e)}"}


@mcp.tool()
def compute_route(start_location: str, end_location: str, profile: str = "driving") -> dict:
    """Calculates driving, walking, or cycling route, distance, and duration between two locations using OSRM.

    Args:
        start_location: Origin address or ZIP code (e.g., '90210').
        end_location: Destination address or ZIP code (e.g., 'Santa Monica, CA').
        profile: Mode of transport - 'driving', 'walking', or 'bike'. Default is 'driving'.

    Returns:
        dict: Distance in miles/km, duration in minutes, and routing steps.
    """
    start_geo = geocode_location(start_location)
    if "error" in start_geo:
        return start_geo
    
    end_geo = geocode_location(end_location)
    if "error" in end_geo:
        return end_geo

    profile_map = {"driving": "driving", "walking": "foot", "bike": "biking"}
    osrm_profile = profile_map.get(profile.lower(), "driving")

    coords = f"{start_geo['longitude']},{start_geo['latitude']};{end_geo['longitude']},{end_geo['latitude']}"
    url = f"{OSRM_BASE_URL}/route/v1/{osrm_profile}/{coords}?overview=false&steps=true"

    headers = {"User-Agent": USER_AGENT}

    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.get(url, headers=headers)
            if res.status_code != 200:
                return {"error": f"OSRM routing server returned status {res.status_code}"}
            
            data = res.json()
            if data.get("code") != "Ok" or not data.get("routes"):
                return {"error": "No route found between specified locations."}
            
            route = data["routes"][0]
            distance_meters = route.get("distance", 0)
            duration_seconds = route.get("duration", 0)

            steps = []
            for leg in route.get("legs", []):
                for step in leg.get("steps", []):
                    maneuver = step.get("maneuver", {}).get("type", "continue")
                    name = step.get("name", "road")
                    dist = round(step.get("distance", 0) * 0.000621371, 2)
                    steps.append(f"{maneuver.title()} on {name} ({dist} miles)")

            return {
                "origin": start_geo["display_name"],
                "destination": end_geo["display_name"],
                "mode": osrm_profile,
                "distance_miles": round(distance_meters * 0.000621371, 2),
                "distance_km": round(distance_meters / 1000.0, 2),
                "duration_minutes": round(duration_seconds / 60.0, 1),
                "directions_summary": steps[:5],
                "attribution": "Powered by OSRM (Open Source Routing Machine) & OpenStreetMap - No API Key Required",
            }
    except Exception as e:
        return {"error": f"Failed to compute route: {str(e)}"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
