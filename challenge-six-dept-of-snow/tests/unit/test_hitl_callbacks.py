"""Unit tests for the Human-In-The-Loop (HITL) Security Gate and Callbacks."""

from app.callbacks import hitl_before_tool_callback, log_after_tool_callback
from app.mcp_servers.ads_backend import (
    get_fleet_telemetry,
    get_rwis_sensors,
    dispatch_plow,
    update_road_status,
)
from app.mcp_servers.osrm_routing import get_plow_route
from app.subagents.fleet_routing import fleet_routing_agent
from app.agent import ads_storm_commander


class MockContext:
    """Mock ADK Context containing session state."""
    def __init__(self, state: dict | None = None):
        self.state = state if state is not None else {}


def test_read_only_tools_pass_through():
    """Verify that read-only telemetry and routing tools bypass HITL interception."""
    ctx = MockContext({"approved_actions": [], "pending_actions": []})
    
    # 1. get_fleet_telemetry
    res1 = hitl_before_tool_callback(get_fleet_telemetry, {"plow_ids": ["Plow-101"]}, ctx)
    assert res1 is None

    # 2. get_rwis_sensors
    res2 = hitl_before_tool_callback(get_rwis_sensors, {"milepost_min": 20.0}, ctx)
    assert res2 is None

    # 3. get_plow_route
    res3 = hitl_before_tool_callback(get_plow_route, {"coordinates": [[-146.3, 61.1], [-145.7, 61.1]]}, ctx)
    assert res3 is None

    # Ensure no pending actions were queued
    assert len(ctx.state["pending_actions"]) == 0


def test_unapproved_dispatch_plow_blocked():
    """Verify that unapproved dispatch_plow is intercepted and registered as pending."""
    ctx = MockContext({"approved_actions": [], "pending_actions": []})
    args = {
        "plow_id": "Plow-101",
        "route_id": "seg_thompson_pass",
        "blade_mode": "TANDEM_ECHELON",
        "material_rate": "300_LBS_PER_LANE_MILE",
        "approval_token": "ACT-UNAPPROVED-999",
    }
    
    res = hitl_before_tool_callback(dispatch_plow, args, ctx)
    assert res is not None
    assert res["status"] == "BLOCKED_HITL_REQUIRED"
    assert res["error"] == "HUMAN_OPERATOR_APPROVAL_REQUIRED"
    assert res["action_id"] == "ACT-UNAPPROVED-999"
    assert "blocked by the ADS HITL Safety Gate" in res["message"]

    # Verify action was queued in context state
    assert len(ctx.state["pending_actions"]) == 1
    pending = ctx.state["pending_actions"][0]
    assert pending["action_id"] == "ACT-UNAPPROVED-999"
    assert pending["status"] == "PENDING_APPROVAL"


def test_approved_dispatch_plow_permitted():
    """Verify that pre-approved dispatch_plow passes through without interception."""
    ctx = MockContext({
        "approved_actions": ["ACT-VALID-001"],
        "pending_actions": [],
    })
    args = {
        "plow_id": "Plow-101",
        "route_id": "seg_thompson_pass",
        "blade_mode": "TANDEM_ECHELON",
        "material_rate": "300_LBS_PER_LANE_MILE",
        "approval_token": "ACT-VALID-001",
    }
    
    res = hitl_before_tool_callback(dispatch_plow, args, ctx)
    assert res is None  # None indicates allowed to execute tool


def test_unapproved_update_road_status_blocked():
    """Verify that unapproved update_road_status is intercepted."""
    ctx = MockContext({"approved_actions": [], "pending_actions": []})
    args = {
        "segment_id": "seg_thompson_pass",
        "surface_condition": "COMPACT_SNOW",
        "chain_mandate": True,
        "closure_status": "OPEN",
    }
    
    res = hitl_before_tool_callback(update_road_status, args, ctx)
    assert res is not None
    assert res["status"] == "BLOCKED_HITL_REQUIRED"
    assert res["tool_name"] == "update_road_status"
    assert len(ctx.state["pending_actions"]) == 1


def test_approved_update_road_status_permitted():
    """Verify that approved update_road_status is allowed to proceed."""
    ctx = MockContext({
        "approved_actions": ["ACT-ROAD-555"],
        "pending_actions": [],
    })
    args = {
        "segment_id": "seg_thompson_pass",
        "surface_condition": "COMPACT_SNOW",
        "chain_mandate": True,
        "closure_status": "OPEN",
        "approval_token": "ACT-ROAD-555",
    }
    
    res = hitl_before_tool_callback(update_road_status, args, ctx)
    assert res is None


def test_log_after_tool_callback():
    """Verify after_tool_callback audits tool execution without corrupting result."""
    ctx = MockContext()
    tool_result = {"status": "SUCCESS", "route_miles": 15.4}
    res = log_after_tool_callback(get_plow_route, {"profile": "truck"}, ctx, tool_result)
    assert res is None  # None preserves original tool_result


def test_approved_dispatch_executes_backend():
    """Verify that an approved dispatch call reaches the backend dispatch_plow tool and mutates backend state."""
    ctx = MockContext({
        "approved_actions": ["ACT-DISP-123456"],
        "pending_actions": [],
    })
    args = {
        "plow_id": "Plow-101",
        "target_segment": "seg_thompson_pass",
        "blade_mode": "DOWN_PLOWING",
        "spreader_rate_lbs_per_mile": 300,
        "approval_token": "ACT-DISP-123456",
    }
    
    res = hitl_before_tool_callback(dispatch_plow, args, ctx)
    assert res is None  # Permitted by HITL callback
    
    # Execute actual backend tool
    backend_res = dispatch_plow(**args)
    assert backend_res["success"] is True
    assert backend_res["plow_id"] == "Plow-101"


def test_agent_callback_attachment():
    """Formally assert that agents have the HITL callbacks attached."""
    assert hitl_before_tool_callback in (
        fleet_routing_agent.canonical_before_tool_callbacks
        if hasattr(fleet_routing_agent, "canonical_before_tool_callbacks")
        else [fleet_routing_agent.before_tool_callback]
    )
    assert hitl_before_tool_callback in (
        ads_storm_commander.canonical_before_tool_callbacks
        if hasattr(ads_storm_commander, "canonical_before_tool_callbacks")
        else [ads_storm_commander.before_tool_callback]
    )
