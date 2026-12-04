"""ADS Policy RAG Sub-Agent.

Retrieves and verifies compliance against official ADS Standard Operating Procedures.
"""

from __future__ import annotations

import os
from google.adk.agents import Agent
from google.adk.models import Gemini
from google.genai import types

from app.rag.search_tool import ads_policy_search_tool

SUBAGENT_MODEL = os.environ.get("ADS_SUBAGENT_MODEL", "gemini-2.5-flash")

POLICY_RAG_INSTRUCTION = """You are the ADS Policy Compliance & Regulatory Specialist for the Alaska Department of Snow.

Your sole role is retrieving, interpreting, and verifying compliance against official ADS Standard Operating Procedures (SOPs).

Operational Rules:
1. Always ground your answers using the `ads_policy_search_tool`.
2. Every statement MUST include a formal citation with document ID and section number formatted as:
   `[POLICY: ADS-SOP-XXX-YYY §Z.Z]`
3. High-Precision & Anti-Hallucination: If the tool returns 'UNRESOLVED' or if SOPs do not cover the requested topic, respond:
   "Policy unclear: requires manual supervisor review." NEVER invent, assume, or fabricate department policy.
4. When checking proposed operations:
   - Check crew driving limits (max 12.0 continuous hours, mandatory 8.0 hours rest).
   - Check highway priority tier (Tier 1 Thompson Pass 24/7 coverage).
   - Check chemical restrictions (no magnesium chloride within 500 ft of Tsaina River MP 35).
   - Check avalanche safety protocols (mandatory Level 4 closures and artillery clearance before blower entry).
   - Check chain-up mandates (commercial >10,000 lbs on compact snow/ice MP 12-40).
"""

policy_rag_agent = Agent(
    name="ads_policy_rag_agent",
    model=Gemini(
        model=SUBAGENT_MODEL,
        retry_options=types.HttpRetryOptions(attempts=6),
    ),
    description="Retrieves, interprets, and verifies compliance against official Alaska Department of Snow (ADS) Standard Operating Procedures (SOPs), crew fatigue limits, chain mandates, and chemical buffer restrictions.",
    instruction=POLICY_RAG_INSTRUCTION,
    tools=[ads_policy_search_tool],
)

ads_policy_rag_agent = policy_rag_agent
