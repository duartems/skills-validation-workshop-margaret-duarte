"""Integration tests for ADS Root Storm Commander, Sub-Agent Hierarchy, and Shared State."""

from app.agent import ads_storm_commander
from app.subagents.fleet_routing import (
    propose_plow_dispatch,
    propose_road_status_update,
)
from app.state import (
    SharedStormState,
    LiveHazard,
    init_default_state,
)
from app.mcp_servers.ads_backend import (
    get_fleet_telemetry,
    get_rwis_sensors,
)
from app.mcp_servers.osrm_routing import get_plow_route


def test_shared_state_contract():
    """Verify shared state contract models and initialization default."""
    state = init_default_state()
    assert "live_hazards" in state
    assert "policy_constraints" in state
    assert "route_proposals" in state
    assert "pending_actions" in state
    assert "approved_actions" in state
    assert "live_weather_alerts" in state

    # Validate Pydantic schema parsing
    hazard = LiveHazard(
        lat=61.1300,
        lon=-145.7350,
        type="WHITEOUT",
        source="NWS Valdez",
        milepost=26.0,
        description="Zero visibility blizzard at Thompson Pass summit",
    )
    state["live_hazards"].append(hazard.model_dump())

    storm_state = SharedStormState(**state)
    assert len(storm_state.live_hazards) == 1
    assert storm_state.live_hazards[0].milepost == 26.0


def test_propose_plow_dispatch_pipeline():
    """Verify that dispatch proposal creates a valid pending action structure."""
    proposal = propose_plow_dispatch(
        plow_id="Plow-101",
        route_id="seg_thompson_pass",
        blade_mode="TANDEM_ECHELON",
        material_rate="300_LBS_PER_LANE_MILE",
        justification="Thompson Pass snow accumulation exceeds 2.0 inches/hr with active drifting.",
    )
    assert proposal["status"] == "PENDING_APPROVAL"
    assert proposal["action_id"].startswith("ACT-DISP-")
    assert proposal["parameters"]["plow_id"] == "Plow-101"
    assert proposal["parameters"]["route_id"] == "seg_thompson_pass"
    assert proposal["parameters"]["blade_mode"] == "TANDEM_ECHELON"


def test_propose_road_status_update_pipeline():
    """Verify that road status proposal creates a valid pending action structure."""
    proposal = propose_road_status_update(
        segment_id="seg_keystone_canyon",
        surface_condition="COMPACT_SNOW",
        chain_mandate=True,
        closure_status="OPEN",
        justification="Mandatory commercial vehicle chain-up declared per ADS-SOP-VEH-501.",
    )
    assert proposal["status"] == "PENDING_APPROVAL"
    assert proposal["action_id"].startswith("ACT-ROAD-")
    assert proposal["parameters"]["segment_id"] == "seg_keystone_canyon"
    assert proposal["parameters"]["chain_mandate"] is True


def test_fleet_and_routing_tool_integration():
    """Verify combined telemetry inspection and hazard-avoidance routing flow."""
    # 1. Inspect fleet telemetry
    fleet_resp = get_fleet_telemetry(["Plow-101"])
    assert "plows" in fleet_resp
    assert len(fleet_resp["plows"]) == 1
    plow_data = fleet_resp["plows"][0]
    origin_lat = plow_data["current_location"]["latitude"]
    origin_lon = plow_data["current_location"]["longitude"]

    # 2. Inspect RWIS conditions
    rwis_resp = get_rwis_sensors(milepost_min=20.0, milepost_max=30.0)
    assert "sensors" in rwis_resp
    assert len(rwis_resp["sensors"]) >= 1
    sensor_data = rwis_resp["sensors"][0]
    dest_lon, dest_lat = sensor_data["coordinates"]

    # 3. Compute route with live hazard avoidance
    route_resp = get_plow_route(
        coordinates=[[origin_lon, origin_lat], [dest_lon, dest_lat]],
        avoid_hazard_coordinates=[[-145.7500, 61.1200]],
        profile="truck",
    )
    assert route_resp["status"] in ("OPTIMAL", "DEGRADED - ESTIMATED_ROUTING")
    assert route_resp["distance_miles"] > 0
    assert route_resp["duration_minutes"] > 0
    assert "truck" in route_resp["profile"]


def test_tri_source_attribution_instructions():
    """Verify instruction prompts enforce [POLICY], [LIVE], and [TELEMETRY] attribution tags."""
    inst = ads_storm_commander.instruction
    assert "[POLICY]" in inst
    assert "[LIVE]" in inst
    assert "[TELEMETRY]" in inst
    assert "Human-In-The-Loop (HITL) Safety Gate" in inst
