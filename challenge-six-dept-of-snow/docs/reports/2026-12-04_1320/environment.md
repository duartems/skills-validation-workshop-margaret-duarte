# Test & Evaluation Environment Report

**Timestamp:** 2026-12-04 13:20 EST  
**Target Project:** `challenge-six-dept-of-snow`  

---

## 1. Environment Specifications

| Component | Version / Setting |
| :--- | :--- |
| **Python Runtime** | Python 3.12.10 (`x86_64/arm64 darwin`) |
| **ADK Framework (`google-adk`)** | `v2.11.0` (with `google-adk[eval]` extension) |
| **Root Agent Model** | `gemini-2.5-pro` (`ads_storm_commander`) |
| **Subagent Models** | `gemini-2.5-pro` (`fleet_routing_agent`, `ads_policy_rag_agent`), `gemini-2.5-flash` (`live_conditions_agent`) |
| **GCP / Vertex AI Project** | `qwiklabs-gcp-02-df2b3d18a9ad` (Location: `global` / `us-central1`) |
| **Git Commit Hash** | N/A (Project is not under git version control) |

---

## 2. Microservice & Backend Prerequisites Status

| Service | Endpoint | Operational Status | Fallback Behavior |
| :--- | :--- | :--- | :--- |
| **OSRM Routing Engine** | `http://localhost:5000` | Offline | Geospatial Haversine Mountain Fallback Active (`DEGRADED - ESTIMATED_ROUTING`) |
| **ADS Backend MCP Server** | Stdio Subprocess | Operational | In-process stdio tool execution for telemetry, crew, RWIS, and landmarks |
| **Policy RAG Corpus Engine** | Local BM25 / Cosine | Operational | 5 SOP markdown documents loaded (18 section chunks) |

---

## 3. Total Execution Timings

- **Pytest Suite (`tests/unit/`, `tests/eval/`)**: 1.15 seconds (47 tests passed)
- **ADK Agent Evaluation Suite (`storm_response.evalset.json`)**: 153.8 seconds (12 cases evaluated)
