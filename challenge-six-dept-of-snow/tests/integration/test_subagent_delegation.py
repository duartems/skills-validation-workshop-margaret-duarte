"""Integration tests for ADS Storm Commander subagent delegation, hierarchy, and state key population."""

from __future__ import annotations

from app.agent import ads_storm_commander, root_agent
from app.subagents.fleet_routing import propose_plow_dispatch, propose_road_status_update
from app.subagents.live_conditions import live_conditions_after_tool_callback
from app.rag.search_tool import ads_policy_search_tool
from google.adk.tools import google_search


class MockToolContext:
    def __init__(self, state: dict | None = None):
        self.state = state if state is not None else {}


def test_subagent_hierarchy_and_descriptions():
    """Verify root coordinator hierarchy and non-empty subagent descriptions."""
    sub_agent_names = {sa.name for sa in ads_storm_commander.sub_agents}
    expected_names = {"fleet_routing_agent", "ads_policy_rag_agent", "live_conditions_agent"}
    assert sub_agent_names == expected_names, f"Unexpected subagents. Found: {sub_agent_names}"
    assert root_agent.name == ads_storm_commander.name

    for sa in ads_storm_commander.sub_agents:
        assert sa.description is not None and len(sa.description.strip()) > 0, f"{sa.name} missing description"
        assert sa.instruction is not None and len(sa.instruction.strip()) > 0, f"{sa.name} missing instruction"
        assert len(sa.tools) > 0, f"{sa.name} has no tools attached"


def test_root_agent_configuration():
    """Verify root agent name and output key."""
    assert ads_storm_commander.name == "ads_storm_commander"
    assert ads_storm_commander.output_key == "briefing_summary"


def test_policy_rag_state_key_population():
    """Verify policy search tool writes results to tool_context.state['policy_constraints']."""
    ctx = MockToolContext({})
    res = ads_policy_search_tool("What is the maximum continuous driving shift allowed for a plow operator during an emergency blizzard?", tool_context=ctx)
    assert res["status"] == "RESOLVED"
    assert "policy_constraints" in ctx.state
    assert ctx.state["policy_constraints"]["status"] == "RESOLVED"
    assert "ADS-SOP-OPS-201" in ctx.state["policy_constraints"]["primary_citation"]


def test_fleet_routing_proposals_state_key_population():
    """Verify fleet routing proposal tools write to tool_context.state['route_proposals']."""
    ctx = MockToolContext({})
    prop1 = propose_plow_dispatch(
        plow_id="Plow-101",
        route_id="seg_thompson_pass",
        blade_mode="DOWN_PLOWING",
        material_rate="300_LBS_PER_LANE_MILE",
        justification="Blizzard warning on pass",
        tool_context=ctx,
    )
    assert prop1["status"] == "PENDING_APPROVAL"
    assert prop1["action_id"].startswith("ACT-DISP-")

    prop2 = propose_road_status_update(
        segment_id="seg_thompson_pass",
        surface_condition="COMPACT_SNOW",
        chain_mandate=True,
        closure_status="OPEN",
        justification="Commercial chain mandate in effect",
        tool_context=ctx,
    )
    assert prop2["action_id"].startswith("ACT-ROAD-")

    assert "route_proposals" in ctx.state
    assert len(ctx.state["route_proposals"]) == 2
    assert ctx.state["route_proposals"][0]["action_id"] == prop1["action_id"]
    assert ctx.state["route_proposals"][1]["action_id"] == prop2["action_id"]


def test_live_conditions_hazards_state_key_population():
    """Verify live conditions callback parses hazards and populates tool_context.state['live_hazards']."""
    ctx = MockToolContext({})
    sample_text = "[LIVE: NWS Anchorage] BLIZZARD warning in effect for Thompson Pass MP 26. High winds and whiteout."
    live_conditions_after_tool_callback(google_search, {}, ctx, sample_text)

    assert "live_hazards" in ctx.state
    hazards = ctx.state["live_hazards"]
    assert len(hazards) > 0
    assert hazards[0]["type"] == "WHITEOUT"
    assert hazards[0]["milepost"] == 26.0


def test_cross_agent_state_flow_live_hazards_to_routing():
    """Verify cross-agent state flow: live hazards in session state flow automatically into get_plow_route."""
    from app.mcp_servers.osrm_routing import get_plow_route
    ctx = MockToolContext({})
    
    # 1. live_conditions_agent populates live_hazards in session state
    sample_text = "[LIVE: NWS Anchorage] AVALANCHE_DEBRIS warning on Thompson Pass MP 26."
    live_conditions_after_tool_callback(google_search, {}, ctx, sample_text)
    assert "live_hazards" in ctx.state

    # 2. fleet_routing_agent calls get_plow_route without passing explicit avoid_hazard_coordinates
    coords = [[-146.3483, 61.1308], [-145.7350, 61.1300]]  # Valdez to Thompson Pass
    res = get_plow_route(coordinates=coords, tool_context=ctx)

    # 3. Assert hazard avoidance was automatically applied using state
    assert res["hazard_avoidance_applied"] is True
