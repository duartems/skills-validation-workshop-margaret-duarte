"""OpenStreetMap MCP Server wrapping the public Nominatim place-search and geocoding APIs (no API key required)."""

import httpx

try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    from mcp.server.mcpserver import MCPServer as FastMCP

mcp = FastMCP("OpenStreetMap Place Server")

USER_AGENT = "DogMatchLocalCare/1.0 (mcp-osm-server)"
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
            res = client.get(
                f"{NOMINATIM_BASE_URL}/search", params=params, headers=headers
            )
            if res.status_code != 200:
                return {
                    "error": f"OpenStreetMap Nominatim returned status {res.status_code}"
                }

            data = res.json()
            places = []
            for item in data:
                places.append(
                    {
                        "name": item.get("display_name", "").split(",")[0],
                        "full_address": item.get("display_name"),
                        "category": item.get("class"),
                        "type": item.get("type"),
                        "latitude": item.get("lat"),
                        "longitude": item.get("lon"),
                        "source": "OpenStreetMap / Nominatim (Free, No API Key)",
                    }
                )

            return {
                "search_query": search_str,
                "count": len(places),
                "places": places,
            }
    except Exception as e:
        return {"error": f"Failed to search places: {e!s}"}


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
            res = client.get(
                f"{NOMINATIM_BASE_URL}/search", params=params, headers=headers
            )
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
        return {"error": f"Failed to geocode location: {e!s}"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
