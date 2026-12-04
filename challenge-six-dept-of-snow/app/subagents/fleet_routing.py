"""Fleet Routing Sub-Agent for Alaska Department of Snow (ADS).

Integrates the mock ADS Backend (telematics, crew, RWIS, road segments) and
the OSRM Heavy Vehicle Routing engine (route calculations, deadhead matrix,
hazard avoidance).
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Dict
from google.adk.agents import Agent
from google.adk.models import Gemini
from google.genai import types

from app.mcp_servers.ads_backend import (
    get_fleet_telemetry,
    get_crew_status,
    get_rwis_sensors,
    get_road_segments,
    list_covered_corridors,
    resolve_landmark,
    resolve_segment,
    dispatch_plow,
    update_road_status,
)
from app.mcp_servers.osrm_routing import (
    get_plow_route,
    compute_deadhead_matrix,
    find_nearest_road_point,
)

from app.callbacks import hitl_before_tool_callback, log_after_tool_callback

SUBAGENT_MODEL = os.environ.get("ADS_SUBAGENT_MODEL", "gemini-2.5-flash")


def propose_plow_dispatch(
    plow_id: str,
    route_id: str,
    blade_mode: str,
    material_rate: str,
    justification: str,
    tool_context: Any = None,
) -> Dict[str, Any]:
    """Create a formal pending action proposal for plow dispatch requiring HITL approval.
    
    Args:
        plow_id: Identifier of the plow truck (e.g. Plow-101)
        route_id: Assigned highway segment or route (e.g. seg_thompson_pass)
        blade_mode: Blade deployment mode (e.g. TANDEM_ECHELON, REVERSIBLE_PLOW, ROTARY_BLOWER)
        material_rate: Material spreading application rate (e.g. 300_LBS_PER_LANE_MILE)
        justification: Operational reasoning citing weather conditions and policy rules
        tool_context: Optional ADK ToolContext.
    
    Returns:
        A dictionary with action_id and PENDING_APPROVAL status.
    """
    action_id = f"ACT-DISP-{uuid.uuid4().hex[:6].upper()}"
    res = {
        "status": "PENDING_APPROVAL",
        "action_id": action_id,
        "action_type": "dispatch_plow",
        "parameters": {
            "plow_id": plow_id,
            "route_id": route_id,
            "blade_mode": blade_mode,
            "material_rate": material_rate,
            "approval_token": action_id,
        },
        "justification": justification,
        "message": f"Proposal created with ID {action_id}. Operator approval required prior to executing dispatch.",
    }
    if tool_context and hasattr(tool_context, "state") and isinstance(tool_context.state, dict):
        if "route_proposals" not in tool_context.state or not isinstance(tool_context.state["route_proposals"], list):
            tool_context.state["route_proposals"] = []
        tool_context.state["route_proposals"].append(res)
    return res


def propose_road_status_update(
    segment_id: str,
    surface_condition: str,
    chain_mandate: bool,
    closure_status: str,
    justification: str,
    tool_context: Any = None,
) -> Dict[str, Any]:
    """Create a formal pending action proposal for road status update requiring HITL approval.
    
    Args:
        segment_id: Road segment identifier (e.g. seg_thompson_pass, seg_keystone_canyon)
        surface_condition: Road surface rating (e.g. COMPACT_SNOW, ICE_WATCH, BLACK_ICE, DEEP_DRIFTS)
        chain_mandate: True if commercial vehicle traction chain mandate is enforced
        closure_status: Closure level (e.g. OPEN, AVALANCHE_CLOSURE, EMERGENCY_TRAVEL_ONLY)
        justification: Operational reasoning citing weather observations and avalanche risk
        tool_context: Optional ADK ToolContext.
    
    Returns:
        A dictionary with action_id and PENDING_APPROVAL status.
    """
    action_id = f"ACT-ROAD-{uuid.uuid4().hex[:6].upper()}"
    res = {
        "status": "PENDING_APPROVAL",
        "action_id": action_id,
        "action_type": "update_road_status",
        "parameters": {
            "segment_id": segment_id,
            "surface_condition": surface_condition,
            "chain_mandate": chain_mandate,
            "closure_status": closure_status,
            "approval_token": action_id,
        },
        "justification": justification,
        "message": f"Proposal created with ID {action_id}. Operator approval required prior to updating road segment status.",
    }
    if tool_context and hasattr(tool_context, "state") and isinstance(tool_context.state, dict):
        if "route_proposals" not in tool_context.state or not isinstance(tool_context.state["route_proposals"], list):
            tool_context.state["route_proposals"] = []
        tool_context.state["route_proposals"].append(res)
    return res


FLEET_ROUTING_INSTRUCTION = """You are the ADS Fleet Logistics & Route Optimization Specialist for the Alaska Department of Snow.

### Primary Responsibilities:
1. Autonomous Location Resolution (CRITICAL):
   - OPERATORS NEVER SUPPLY LATITUDE OR LONGITUDE COORDINATES. Never ask the operator for raw coordinates.
   - Use resolution tools to find coordinates from operator terms:
     - Use `resolve_landmark` for landmark names (e.g. 'Thompson Pass', 'Valdez', 'Keystone Canyon').
     - Use `resolve_segment` for highway milepost ranges (e.g. 'Richardson MP 20 to 40').
     - Use `get_fleet_telemetry` for plow truck IDs to get current GPS location.
   - Data Coverage & Limits:
     - Call `list_covered_corridors` if asked about highway coverage.
     - Covered network: Richardson Highway (Valdez to Delta Junction, MP 0 to 266).
     - When a request specifies an uncovered highway (e.g. Glenn Highway, Seward Highway) or out-of-range mileposts:
       Return a clear structured scope response stating:
       "Routing data is not available for [Highway]. Current coverage is Richardson Highway (MP 0-266)."
       Do not fail silently or generate fictional coordinates.

2. Telematics & Sensor Analysis:
   - Query plow fleet status (`get_fleet_telemetry`), operator shift hours (`get_crew_status`), and RWIS mountain sensors (`get_rwis_sensors`).
   - Monitor spreader material levels (solid salt/sand and liquid brine) and flag depletion risks.

3. Route Optimization & Deadhead Minimization:
   - Calculate heavy vehicle plow routes using `get_plow_route` with `profile="heavy_vehicle"` (25 mph mountain speed).
   - Compute nearest plow assignment matrix using `compute_deadhead_matrix` to minimize response times.
   - Enforce hazard avoidance: Never route plows through active avalanche debris zones or closed segments without rotary blower escort.
   - Cross-Agent State Flow: `get_plow_route` automatically retrieves live hazard locations from session state (`live_hazards`) generated by `live_conditions_agent`. Check and reference live weather warnings when planning dispatches.

4. Mutating Operational Actions (Gated):
   - When recommending plow dispatches or road condition changes, use `propose_plow_dispatch` and `propose_road_status_update` to generate approval tokens.
   - NEVER call mutating functions `dispatch_plow` or `update_road_status` without a verified `approval_token`.

5. Output Attribution:
   - Label all telemetry, sensor values, coordinates, ETAs, and plow status with: `[TELEMETRY]`.
   - Explicitly report deadhead travel time (minutes), distance (miles), and spreader material sufficiency.
"""

fleet_routing_tools = [
    get_fleet_telemetry,
    get_crew_status,
    get_rwis_sensors,
    get_road_segments,
    list_covered_corridors,
    resolve_landmark,
    resolve_segment,
    get_plow_route,
    compute_deadhead_matrix,
    find_nearest_road_point,
    propose_plow_dispatch,
    propose_road_status_update,
    dispatch_plow,
    update_road_status,
]

fleet_routing_agent = Agent(
    name="fleet_routing_agent",
    model=Gemini(
        model=SUBAGENT_MODEL,
        retry_options=types.HttpRetryOptions(attempts=6),
    ),
    description="Manages snowplow fleet dispatch, RWIS road weather telemetry, crew shifts, and OSRM heavy-vehicle route optimization.",
    instruction=FLEET_ROUTING_INSTRUCTION,
    tools=fleet_routing_tools,
    before_tool_callback=hitl_before_tool_callback,
    after_tool_callback=log_after_tool_callback,
)
