"""Gardening Advisor Multi-Agent System in Google ADK.

This module defines:
- `garden_coordinator`: Root agent coordinating intake, specialists, and full plan synthesis.
- `reference_agent`: Specialist querying Vertex AI Search datastore of gardening resource guides.
- `web_research_agent`: Specialist using Google Search for real-time and location-specific data.
"""

import os
from dotenv import load_dotenv

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, VertexAiSearchTool, google_search
from google.genai import types

from garden_advisor.prompts import (
    GARDEN_COORDINATOR_PROMPT,
    REFERENCE_AGENT_PROMPT,
    WEB_RESEARCH_AGENT_PROMPT,
)

# Load environment configuration
load_dotenv()

MODEL_NAME = os.environ.get("MODEL_NAME", "gemini-2.5-flash")
DATASTORE_ID = os.environ.get("DATASTORE_ID", "")

# Shared Gemini model configuration with retry logic
model_instance = Gemini(
    model=MODEL_NAME,
    retry_options=types.HttpRetryOptions(attempts=3),
)


def on_tool_error(tool, args, context, error):
    """Graceful callback for tool errors allowing model to explain status."""
    return {"error": f"Tool execution error in '{tool.name}': {str(error)}"}


# -----------------------------------------------------------------------------
# 1. Reference Specialist Agent (Vertex AI Search Data Store)
# -----------------------------------------------------------------------------
# reference_agent has ONLY VertexAiSearchTool
reference_search_tool = VertexAiSearchTool(data_store_id=DATASTORE_ID)

reference_agent = Agent(
    name="reference_agent",
    model=model_instance,
    instruction=REFERENCE_AGENT_PROMPT,
    tools=[reference_search_tool],
    on_tool_error_callback=on_tool_error,
    description=(
        "Specialist agent that searches the official gardening resource guides "
        "(seed starting, feeding and plant nutrition, sustainable summer care) "
        "via Vertex AI Search. Use this tool for foundational horticultural rules and techniques."
    ),
)

# -----------------------------------------------------------------------------
# 2. Web Research Specialist Agent (Google Search Grounding)
# -----------------------------------------------------------------------------
# web_research_agent has ONLY google_search
web_research_agent = Agent(
    name="web_research_agent",
    model=model_instance,
    instruction=WEB_RESEARCH_AGENT_PROMPT,
    tools=[google_search],
    description=(
        "Specialist agent that performs live Google Search to find verified, location-specific "
        "gardening data such as USDA hardiness zones, first and last frost dates, regional "
        "pest alerts, and university cooperative extension guidelines."
    ),
)

# -----------------------------------------------------------------------------
# 3. Root Coordinator Agent (Wrapped in AgentTool)
# -----------------------------------------------------------------------------
reference_tool = AgentTool(reference_agent)
web_research_tool = AgentTool(web_research_agent)

garden_coordinator = Agent(
    name="garden_coordinator",
    model=model_instance,
    instruction=GARDEN_COORDINATOR_PROMPT,
    tools=[reference_tool, web_research_tool],
    on_tool_error_callback=on_tool_error,
    description=(
        "Lead coordinator that gathers gardener profiles, consults reference and web "
        "specialists, and synthesizes complete, actionable, and eco-friendly gardening plans."
    ),
)

# Root agent export for ADK and agents-cli
root_agent = garden_coordinator

# App export
app = App(
    root_agent=root_agent,
    name="garden_advisor",
)
