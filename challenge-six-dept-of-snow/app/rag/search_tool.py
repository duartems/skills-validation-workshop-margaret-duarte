"""ADK Policy Search Tool for querying official ADS Standard Operating Procedures."""

from __future__ import annotations

import re
from typing import Any
from app.rag.corpus import PolicyCorpusManager

CORPUS_MANAGER = PolicyCorpusManager()


def _decompose_query(query: str) -> list[str]:
    """Split multi-clause queries into focused sub-queries for broader SOP coverage."""
    clauses = re.split(r"\b(?:also|plus|as well as)\b|[;?\n]", query, flags=re.IGNORECASE)
    cleaned = [c.strip() for c in clauses if len(c.strip()) > 5]
    return cleaned if len(cleaned) > 1 else [query]


def ads_policy_search_tool(query: str, tool_context: Any = None) -> dict[str, Any]:
    """Searches official ADS Standard Operating Procedures (SOPs) for highway winter operations.

    Use this tool to find regulations on:
    - Highway priority tiers (Tier 1-4) and service level standards.
    - Crew maximum continuous shift limits, overtime rules, and mandatory rest periods.
    - Environmental restrictions for chemical de-icers (magnesium chloride) and application rates.
    - Avalanche hazard mitigation protocols, Level 4/5 closures, and artillery control.
    - Commercial vehicle chain-up requirements and snowplow operational speed limits.

    Args:
        query: Natural language policy or regulatory question.
        tool_context: Optional ADK ToolContext.

    Returns:
        dict: Matching policy sections with exact citations and confidence scores,
              or an escalation notice if policy is unclear or not found.
    """
    sub_queries = _decompose_query(query)
    seen_citations = set()
    all_matches = []

    for sub_q in sub_queries:
        m_list = CORPUS_MANAGER.search(query=sub_q, top_k=3, min_confidence=0.40)
        for m in m_list:
            if m.full_citation not in seen_citations:
                seen_citations.add(m.full_citation)
                all_matches.append(m)

    # Sort combined matches by score descending
    all_matches.sort(key=lambda x: x.score, reverse=True)

    if not all_matches:
        result = {
            "status": "UNRESOLVED",
            "message": "Policy unclear: requires manual supervisor review. No matching SOP section found.",
            "escalation_required": True,
            "query": query,
        }
    else:
        formatted_matches = []
        for m in all_matches[:5]:
            formatted_matches.append({
                "doc_id": m.doc_id,
                "section": m.section,
                "title": m.title,
                "citation": m.full_citation,
                "confidence": round(m.score, 3),
                "text": m.text,
            })

        result = {
            "status": "RESOLVED",
            "query": query,
            "match_count": len(formatted_matches),
            "primary_citation": formatted_matches[0]["citation"],
            "matches": formatted_matches,
        }

    # Populate ToolContext state if present
    if tool_context and hasattr(tool_context, "state") and isinstance(tool_context.state, dict):
        tool_context.state["policy_constraints"] = result

    return result
