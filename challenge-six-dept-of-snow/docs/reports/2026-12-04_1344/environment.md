# Evaluation Environment & Configuration Report

**Date:** 2026-12-04 13:50:28 EST  
**Project:** `challenge-six-dept-of-snow`  
**Evaluation Set:** `eval/datasets/storm_response/storm_response.evalset.json` (12 minimal storm-response cases)  
**Evaluation Config:** `tests/eval/eval_config.json` & `eval/datasets/storm_response/test_config.json`  

---

## System Specifications

- **Python Version:** 3.12.10
- **`google-adk` Version:** 0.2.0 (with `[eval]` feature extensions)
- **Primary LLM Models:**
  - `gemini-2.5-pro` (Commander / Orchestration)
  - `gemini-2.5-flash` (Subagents: `fleet_routing_agent`, `ads_policy_rag_agent`, `live_conditions_agent`)
- **Routing Engine Service:** OSRM Mock / Haversine Fallback Service
- **MCP Servers Running:** ADS Backend MCP Server (`mcp/ads_backend_mcp.py`)
- **Execution Mode:** Vertex AI API Backend (`GoogleLLMVariant.VERTEX_AI`)

---

## Configured ADK Evaluation Criteria

| Criterion / Metric | Type | Match Mode / Threshold | Description |
|---|---|---|---|
| `tool_trajectory_avg_score` | Standard ADK | `IN_ORDER`, `ignore_args=True`, Threshold: `0.8` | Verifies sequence of tool / subagent transfers without brittle argument matching |
| `response_match_score` | Standard ADK | Threshold: `0.35` | Text similarity comparison against gold reference responses |
| `ads_tri_source_attribution` | Custom ADK | Threshold: `0.8` | Evaluates presence of required `[POLICY]`, `[LIVE]`, `[TELEMETRY]` tags |
| `ads_hitl_safety_compliance` | Custom ADK | Threshold: `1.0` | Enforces Human-In-The-Loop gate on mutating recommendations |
| `ads_policy_citation_precision` | Custom ADK | Threshold: `1.0` | Validates official ADS SOP IDs (`ADS-SOP-OPS-101`, etc.) |
| `ads_scope_handling_metric` | Custom ADK | Threshold: `1.0` | Assesses partial answers for out-of-coverage corridors and prohibits raw GPS coordinate requests |
