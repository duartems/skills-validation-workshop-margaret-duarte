"""Live Conditions Sub-Agent for Alaska Department of Snow (ADS).

This subagent is isolated to Gemini Search Grounding (google_search) to retrieve
real-time National Weather Service (NWS) Alaska winter storm warnings, Alaska 511
road condition advisories, avalanche bulletins, and incident reports for the
Richardson Highway (AK-4) and Thompson Pass corridor.
"""

import re
from typing import Any
from datetime import datetime, timezone
from google.adk.agents import Agent
from google.adk.tools import google_search

LIVE_CONDITIONS_INSTRUCTION = """You are the ADS Live Weather and Road Conditions Intelligence Agent for the Alaska Department of Snow.

### Primary Responsibilities:
1. Search live sources (NWS Anchorage/Valdez, Alaska DOT&PF / Alaska 511, Valdez Avalanche Center, FAA airport weather) for current and forecasted conditions along the Richardson Highway (AK-4, Mileposts 0 to 130) and Thompson Pass (MP 20 to MP 35).
2. Query specific keywords: "Richardson Highway Alaska road conditions", "Thompson Pass NWS blizzard warning", "Valdez avalanche bulletin", "Alaska 511 road closures Valdez to Glennallen".
3. Extract critical operational metrics:
   - Wind speed and gust velocity on Thompson Pass summit
   - Snowfall accumulation rates (inches per hour)
   - Visibility / whiteout status
   - Active road closures, travel advisories, or mandatory chain-up declarations
   - Avalanche hazard rating (Low, Moderate, Considerable, High, Extreme)
4. Format every piece of live information with the required source attribution tag:
   - `[LIVE: NWS <Location>]` for weather forecasts and warnings
   - `[LIVE: Alaska 511]` for road surface status and travel advisories
   - `[LIVE: Avalanche Bulletin]` for snowpack and avalanche danger ratings
   - `[LIVE: Incident Report]` for vehicular accidents or stranded motorist reports
5. If structured hazard items are identified, also list them clearly with:
   - Location (Milepost / landmark)
   - Hazard Type (BLIZZARD, WHITEOUT, AVALANCHE_DEBRIS, BLACK_ICE, ROAD_CLOSURE)
   - Severity (ADVISORY, WARNING, CRITICAL)
   - Reported Time / Validity Window

### Constraints:
- NEVER mix unverified assumptions with live data.
- If live search yields no current active warnings for a specific milepost, state clearly: "[LIVE: NWS] No active advisories reported for the queried segment."
- Always maintain attribution tags on all factual statements.
"""

# Milepost coordinate approximations for the Richardson Highway (AK-4) corridor
CORRIDOR_MILEPOST_COORDINATES = {
    0.0: (61.1308, -146.3483),   # Valdez Port
    14.0: (61.0820, -145.9810),  # Keystone Canyon
    25.0: (61.1250, -145.7410),  # Heiden View
    26.0: (61.1300, -145.7350),  # Thompson Pass Summit
    29.0: (61.1710, -145.6880),  # Worthington Glacier
    35.0: (61.2050, -145.5410),  # Tsaina River Bridge
    56.0: (61.3410, -145.2890),  # Tiekel River Lodge
    79.0: (61.6620, -145.1840),  # Tonsina River
    101.0: (61.9610, -145.3120), # Copper Center
    115.0: (62.1090, -145.5340), # Glennallen Junction
}

def estimate_coords_for_milepost(milepost: float) -> tuple[float, float]:
    """Estimate latitude/longitude coordinates given a Richardson Highway milepost."""
    known_mps = sorted(CORRIDOR_MILEPOST_COORDINATES.keys())
    if milepost <= known_mps[0]:
        return CORRIDOR_MILEPOST_COORDINATES[known_mps[0]]
    if milepost >= known_mps[-1]:
        return CORRIDOR_MILEPOST_COORDINATES[known_mps[-1]]
    
    # Linear interpolation between nearest bounding mileposts
    for i in range(len(known_mps) - 1):
        mp_low = known_mps[i]
        mp_high = known_mps[i + 1]
        if mp_low <= milepost <= mp_high:
            ratio = (milepost - mp_low) / (mp_high - mp_low)
            lat_low, lon_low = CORRIDOR_MILEPOST_COORDINATES[mp_low]
            lat_high, lon_high = CORRIDOR_MILEPOST_COORDINATES[mp_high]
            lat = lat_low + ratio * (lat_high - lat_low)
            lon = lon_low + ratio * (lon_high - lon_low)
            return round(lat, 4), round(lon, 4)
    
    return 61.1300, -145.7350


def parse_live_hazards(briefing_text: str) -> list[dict]:
    """Parse a textual briefing into structured live_hazards dictionaries.
    
    Returns a list of dicts with shape:
    {
        'lat': float,
        'lon': float,
        'type': str,
        'source': str,
        'timestamp': str,
        'milepost': float,
        'description': str
    }
    """
    hazards = []
    lines = briefing_text.splitlines()
    mp_pattern = re.compile(r"(?:MP|Milepost|milepost)\s*([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
    source_pattern = re.compile(r"\[LIVE:\s*([^\]]+)\]", re.IGNORECASE)

    for line in lines:
        line_clean = line.strip()
        if not line_clean:
            continue
        
        # Check for hazard keywords
        upper_line = line_clean.upper()
        hazard_type = None
        if "AVALANCHE" in upper_line:
            hazard_type = "AVALANCHE_DEBRIS"
        elif "BLIZZARD" in upper_line or "WHITEOUT" in upper_line:
            hazard_type = "WHITEOUT"
        elif "BLACK_ICE" in upper_line or "BLACK ICE" in upper_line or "GLARE ICE" in upper_line:
            hazard_type = "BLACK_ICE"
        elif "CLOSURE" in upper_line or "CLOSED" in upper_line:
            hazard_type = "ROAD_CLOSURE"
        elif "HIGH WIND" in upper_line or "GALE" in upper_line:
            hazard_type = "HIGH_WIND"

        if not hazard_type:
            continue

        # Extract milepost if present, else default to Thompson Pass Summit (MP 26)
        mp_match = mp_pattern.search(line_clean)
        if mp_match:
            milepost = float(mp_match.group(1))
        elif "THOMPSON PASS" in upper_line:
            milepost = 26.0
        elif "KEYSTONE CANYON" in upper_line:
            milepost = 14.0
        elif "TSAINA" in upper_line:
            milepost = 35.0
        else:
            milepost = 26.0

        lat, lon = estimate_coords_for_milepost(milepost)
        
        # Extract source tag
        source_match = source_pattern.search(line_clean)
        source = source_match.group(1) if source_match else "NWS Alaska"

        hazards.append({
            "lat": lat,
            "lon": lon,
            "type": hazard_type,
            "source": source,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "milepost": milepost,
            "description": line_clean
        })

    return hazards


def live_conditions_after_tool_callback(
    tool: Any,
    tool_args: dict,
    context: Any,
    tool_result: Any,
) -> None:
    """Callback to parse live weather/road hazards and populate context state."""
    if hasattr(context, "state") and isinstance(context.state, dict):
        text_content = str(tool_result)
        hazards = parse_live_hazards(text_content)
        if hazards:
            context.state["live_hazards"] = hazards
    return None


live_conditions_agent = Agent(
    name="live_conditions_agent",
    model="gemini-2.5-flash",
    description="Fetches live NWS Alaska weather alerts, Alaska 511 road condition advisories, and avalanche hazard reports using Google Search grounding.",
    instruction=LIVE_CONDITIONS_INSTRUCTION,
    tools=[google_search],
    after_tool_callback=live_conditions_after_tool_callback,
)
