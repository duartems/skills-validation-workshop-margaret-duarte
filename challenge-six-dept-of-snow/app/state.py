"""Shared State Models and Contracts for ADS Multi-Agent Storm Response System."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LiveHazard(BaseModel):
    """Structured representation of a live road/weather hazard."""
    lat: float = Field(..., description="Latitude coordinate")
    lon: float = Field(..., description="Longitude coordinate")
    type: str = Field(..., description="Hazard type: WHITEOUT, AVALANCHE_DEBRIS, BLACK_ICE, ROAD_CLOSURE, HIGH_WIND")
    source: str = Field(..., description="Reporting source (e.g. NWS Valdez, Alaska 511)")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    milepost: float = Field(..., description="Approximate Richardson Highway Milepost")
    description: str = Field(..., description="Detailed textual description of the hazard condition")


class RouteProposal(BaseModel):
    """Plow route proposal with deadhead ETA and hazard avoidance."""
    plow_id: str = Field(..., description="ID of the assigned plow truck (e.g. Plow-101)")
    route_name: str = Field(..., description="Descriptive route segment name")
    origin: tuple[float, float] = Field(..., description="(lat, lon) origin coordinate")
    destination: tuple[float, float] = Field(..., description="(lat, lon) destination coordinate")
    distance_miles: float = Field(..., description="Calculated road distance in miles")
    duration_minutes: float = Field(..., description="Estimated heavy plow deadhead transit duration in minutes")
    hazards_avoided: List[str] = Field(default_factory=list, description="IDs or descriptions of avoided hazards")
    status: str = Field(default="PROPOSED", description="PROPOSED, APPROVED, DISPATCHED, COMPLETED")


class PendingAction(BaseModel):
    """Mutating action awaiting human-in-the-loop operator approval."""
    action_id: str = Field(default_factory=lambda: f"ACT-{uuid.uuid4().hex[:6].upper()}")
    action_type: str = Field(..., description="Tool name, e.g. dispatch_plow or update_road_status")
    target: str = Field(..., description="Target entity ID (e.g. Plow-101, seg_thompson_pass)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Arguments passed to the mutating tool")
    proposed_by: str = Field(default="fleet_routing_agent", description="Sub-agent proposing the action")
    justification: str = Field(..., description="Operational reasoning and policy justification")
    status: str = Field(default="PENDING_APPROVAL", description="PENDING_APPROVAL, APPROVED, REJECTED, EXECUTED")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SharedStormState(BaseModel):
    """Full shared state contract for ADS Storm Commander context."""
    live_hazards: List[LiveHazard] = Field(default_factory=list)
    policy_constraints: Optional[str] = Field(None, description="Retrieved policy constraints and citations")
    route_proposals: List[RouteProposal] = Field(default_factory=list)
    pending_actions: List[PendingAction] = Field(default_factory=list)
    approved_actions: List[str] = Field(default_factory=list, description="List of approved action_id tokens")
    live_weather_alerts: Optional[str] = Field(None, description="Raw live conditions briefing from live_conditions_agent")


def init_default_state() -> Dict[str, Any]:
    """Return an initialized dictionary conforming to the ADS Shared State Contract."""
    return {
        "live_hazards": [],
        "policy_constraints": "",
        "route_proposals": [],
        "pending_actions": [],
        "approved_actions": [],
        "live_weather_alerts": "",
    }
