"""Unit tests for the Live Conditions Sub-Agent and Hazard Extraction Pipeline."""

from app.subagents.live_conditions import (
    live_conditions_agent,
    estimate_coords_for_milepost,
    parse_live_hazards,
    CORRIDOR_MILEPOST_COORDINATES
)
from google.adk.tools import google_search


def test_live_conditions_agent_properties():
    """Verify live_conditions_agent conforms to naming, model, and output_key contracts."""
    assert live_conditions_agent.name == "live_conditions_agent"
    assert live_conditions_agent.model == "gemini-2.5-flash"
    assert live_conditions_agent.output_key is None
    assert "Live Weather and Road Conditions" in live_conditions_agent.instruction


def test_tool_isolation_contract():
    """Strictly assert that live_conditions_agent contains ONLY google_search.
    
    ADK restricts mixing built-in tools (such as google_search) with custom
    tools or MCP toolsets inside the same agent instance.
    """
    assert len(live_conditions_agent.tools) == 1
    tool = live_conditions_agent.tools[0]
    assert tool == google_search
    # Assert no backend or OSRM MCP tools leaked into this agent
    tool_names = [getattr(t, "name", str(t)) for t in live_conditions_agent.tools]
    assert "dispatch_plow" not in tool_names
    assert "get_plow_route" not in tool_names
    assert "ads_policy_search_tool" not in tool_names


def test_milepost_coordinate_estimation():
    """Verify interpolation and boundary behavior for Richardson Highway coordinates."""
    # Exact known points
    valdez_lat, valdez_lon = estimate_coords_for_milepost(0.0)
    assert valdez_lat == 61.1308
    assert valdez_lon == -146.3483

    summit_lat, summit_lon = estimate_coords_for_milepost(26.0)
    assert summit_lat == 61.1300
    assert summit_lon == -145.7350

    # Interpolation test (MP 20 between MP 14 and MP 25)
    mp20_lat, mp20_lon = estimate_coords_for_milepost(20.0)
    assert 61.0820 < mp20_lat < 61.1250
    assert -145.9810 < mp20_lon < -145.7410

    # Upper boundary cap
    glenn_lat, glenn_lon = estimate_coords_for_milepost(150.0)
    assert (glenn_lat, glenn_lon) == CORRIDOR_MILEPOST_COORDINATES[115.0]


def test_parse_live_hazards_extraction():
    """Verify that textual live briefings are parsed into structured hazard dicts."""
    sample_briefing = """
    [LIVE: NWS Valdez] Blizzard warning in effect for Thompson Pass summit (MP 26) with gusts over 60 mph.
    [LIVE: Alaska 511] Active avalanche debris blocking northbound lane at MP 14.5 in Keystone Canyon.
    [LIVE: Incident Report] Multiple tractor-trailers spun out on black ice near Tsaina River Bridge MP 35.
    [LIVE: NWS Anchorage] Moderate snow showers continuing across Interior corridor.
    """
    
    hazards = parse_live_hazards(sample_briefing)
    assert len(hazards) == 3  # Blizzard, Avalanche, Black ice (4th line has no severe hazard keyword)

    # Hazard 1: Blizzard at MP 26
    h1 = hazards[0]
    assert h1["type"] == "WHITEOUT"
    assert h1["milepost"] == 26.0
    assert h1["source"] == "NWS Valdez"
    assert h1["lat"] == 61.1300
    assert h1["lon"] == -145.7350

    # Hazard 2: Avalanche at MP 14.5
    h2 = hazards[1]
    assert h2["type"] == "AVALANCHE_DEBRIS"
    assert h2["milepost"] == 14.5
    assert h2["source"] == "Alaska 511"

    # Hazard 3: Black ice at MP 35
    h3 = hazards[2]
    assert h3["type"] == "BLACK_ICE"
    assert h3["milepost"] == 35.0
    assert h3["source"] == "Incident Report"
    assert h3["lat"] == 61.2050
    assert h3["lon"] == -145.5410


def test_parse_live_hazards_empty_or_benign():
    """Verify benign weather reports produce an empty hazard list."""
    benign_text = """
    [LIVE: NWS Valdez] Clear skies with light winds of 5 mph across Prince William Sound.
    [LIVE: Alaska 511] Normal winter driving conditions from MP 0 to MP 115.
    """
    hazards = parse_live_hazards(benign_text)
    assert len(hazards) == 0
