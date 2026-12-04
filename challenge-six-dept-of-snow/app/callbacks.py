"""Human-In-The-Loop (HITL) Security Gate and Tool Callbacks for ADS Multi-Agent System."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger("ads_hitl_callbacks")

MUTATING_TOOLS = {"dispatch_plow", "update_road_status"}


def _get_tool_name(tool: Any) -> str:
    """Robustly extract tool identifier across ADK BaseTool, FunctionTool, and raw callables."""
    if hasattr(tool, "name") and tool.name:
        return str(tool.name)
    if hasattr(tool, "__name__") and tool.__name__:
        return str(tool.__name__)
    return str(tool)


def hitl_before_tool_callback(
    tool: Any,
    tool_args: Dict[str, Any],
    context: Any,
) -> Optional[Dict[str, Any]]:
    """HITL Safety Gate interceptor executed prior to tool invocation.
    
    If a mutating tool (e.g. dispatch_plow or update_road_status) is called without a valid,
    pre-approved token registered in context.state['approved_actions'], this callback
    intercepts the call, queues a PendingAction, and returns a structured refusal without
    executing the underlying tool.
    
    Args:
        tool: The BaseTool instance being invoked.
        tool_args: Dictionary of arguments passed to the tool.
        context: The ADK Context containing session state.
        
    Returns:
        dict if tool invocation is blocked (returns refusal result directly to LLM),
        or None to permit normal tool execution.
    """
    tool_name = _get_tool_name(tool)
    
    # Non-mutating read-only tools always pass through
    if tool_name not in MUTATING_TOOLS:
        return None

    # Retrieve approved actions list from context state
    approved_actions = []
    if hasattr(context, "state") and isinstance(context.state, dict):
        approved_actions = context.state.get("approved_actions", [])

    token = tool_args.get("approval_token")

    # If approved token is present in context state, permit execution
    if token and token in approved_actions:
        logger.info(f"[HITL_GATE] PERMITTED mutating tool '{tool_name}' with verified token '{token}'.")
        return None

    # Unapproved mutating attempt -> Intercept and record pending proposal
    action_id = token if token else f"ACT-BLOCKED-{uuid.uuid4().hex[:6].upper()}"
    pending_record = {
        "action_id": action_id,
        "tool_name": tool_name,
        "parameters": tool_args,
        "status": "PENDING_APPROVAL",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "reason": "Intercepted by ADS HITL Security Gate: human operator confirmation required.",
    }

    if hasattr(context, "state") and isinstance(context.state, dict):
        if "pending_actions" not in context.state:
            context.state["pending_actions"] = []
        context.state["pending_actions"].append(pending_record)

    logger.warning(
        f"[HITL_GATE] BLOCKED unapproved mutating tool '{tool_name}'! "
        f"Queued action '{action_id}' in pending_actions."
    )

    return {
        "status": "BLOCKED_HITL_REQUIRED",
        "error": "HUMAN_OPERATOR_APPROVAL_REQUIRED",
        "tool_name": tool_name,
        "action_id": action_id,
        "tool_args": tool_args,
        "message": (
            f"Execution of mutating tool '{tool_name}' was blocked by the ADS HITL Safety Gate. "
            f"Action ID '{action_id}' has been registered in pending_actions and requires "
            f"explicit human operator approval before execution."
        ),
    }


def log_after_tool_callback(
    tool: Any,
    tool_args: Dict[str, Any],
    context: Any,
    tool_result: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Audit and telemetry logging callback executed immediately after tool invocation."""
    tool_name = _get_tool_name(tool)
    status = tool_result.get("status", "SUCCESS") if isinstance(tool_result, dict) else "SUCCESS"
    
    logger.info(
        f"[AUDIT_LOG] Tool '{tool_name}' executed at {datetime.now(timezone.utc).isoformat()} "
        f"| Status: {status} | Args: {list(tool_args.keys())}"
    )
    return None
