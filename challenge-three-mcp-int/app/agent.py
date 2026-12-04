"""Main Agent entrypoint for Dog Match & Local Care multi-agent system."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from google.genai import types
from mcp.client.stdio import StdioServerParameters

from app.prompts import (
    BREED_EXPERT_INSTRUCTION,
    COORDINATOR_INSTRUCTION,
    LOCAL_PLACES_INSTRUCTION,
)

# Load environment variables from .env
load_dotenv()

MODEL = "gemini-2.5-flash"

BASE_DIR = Path(__file__).resolve().parent.parent

# 1. Custom Dog API MCP Server (stdio transport)
DOG_SERVER_PATH = BASE_DIR / "mcp_servers" / "dog_api.py"
dog_mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[str(DOG_SERVER_PATH)],
            env=os.environ.copy(),
        ),
        timeout=30.0,
    )
)

# 2. Custom OSRM & OpenStreetMap MCP Server (stdio) for place search and geocoding
OSRM_SERVER_PATH = BASE_DIR / "mcp_servers" / "osrm_routing.py"
places_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[str(OSRM_SERVER_PATH)],
            env=os.environ.copy(),
        ),
        timeout=30.0,
    )
)

# 3. Third-party OSRM MCP server hosted by Pipeworx (Streamable HTTP transport)
PIPEWORX_OSRM_URL = os.getenv(
    "PIPEWORX_OSRM_URL", "https://gateway.pipeworx.io/osrm/mcp"
)
PIPEWORX_API_KEY = os.getenv("PIPEWORX_API_KEY")
osrm_headers = (
    {"Authorization": f"Bearer {PIPEWORX_API_KEY}"} if PIPEWORX_API_KEY else None
)
osrm_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=PIPEWORX_OSRM_URL,
        headers=osrm_headers,
        timeout=30.0,
        terminate_on_close=False,
    ),
    tool_filter=["osrm_route", "table", "nearest", "osrm_match", "trip"],
)

# Exponential backoff and retry options for rate limit mitigation (429 RESOURCE_EXHAUSTED)
RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=10,
    initial_delay=5.0,
    max_delay=60.0,
    exp_base=2.0,
    http_status_codes=[429, 500, 502, 503, 504],
)

# Specialist Agent 1: Breed Expert Agent
breed_expert_agent = Agent(
    name="breed_expert_agent",
    model=Gemini(
        model=MODEL,
        retry_options=RETRY_OPTIONS,
    ),
    instruction=BREED_EXPERT_INSTRUCTION,
    tools=[dog_mcp_toolset],
)

# Specialist Agent 2: Local Places Agent (OSRM & OpenStreetMap)
local_places_agent = Agent(
    name="local_places_agent",
    model=Gemini(
        model=MODEL,
        retry_options=RETRY_OPTIONS,
    ),
    instruction=LOCAL_PLACES_INSTRUCTION,
    tools=[places_toolset, osrm_toolset],
)

# Root Agent / Dog Coordinator
root_agent = Agent(
    name="challenge_three_mcp_int",
    model=Gemini(
        model=MODEL,
        retry_options=RETRY_OPTIONS,
    ),
    instruction=COORDINATOR_INSTRUCTION,
    tools=[
        AgentTool(agent=breed_expert_agent),
        AgentTool(agent=local_places_agent),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
