# challenge-six-dept-of-snow

ADK multi-agent storm-response system for the Alaska Department of Snow (ADS). The root agent `ads_storm_commander` coordinates fleet routing and telemetry tools, SOP policy retrieval, and live NWS/Alaska 511 Google Search grounding, with a human-in-the-loop gate for dispatches and road-status changes.

Agent generated with `agents-cli` version `1.8.0`.

## Project Structure

```
challenge-six-dept-of-snow/
├── app/
│   ├── agent.py                  # Root commander and ADK App definition
│   ├── fast_api_app.py           # FastAPI / ADK web / A2A server
│   ├── callbacks.py              # HITL gate and audit callbacks
│   ├── state.py                  # Shared state models
│   ├── subagents/                # fleet_routing, policy_rag, live_conditions
│   ├── mcp_servers/              # ads_backend and osrm_routing tool modules
│   ├── rag/                      # Local SOP corpus and search tool
│   └── app_utils/                # Shared services and A2A routes
├── eval/
│   └── datasets/storm_response/  # ADK eval set and metric config
├── tests/
│   ├── unit/
│   ├── integration/
│   └── eval/
├── docker/                       # Optional OSRM routing container
├── docs/                         # Design plans and evaluation reports
├── agents-cli-manifest.yaml
├── GEMINI.md                     # AI-assisted development guide
└── pyproject.toml
```

The MCP modules define tools and can run as stdio servers; the fleet agent currently imports them as ADK function tools. OSRM routing falls back to local estimates if the container is unavailable.

## Requirements

- **uv**: Python package manager - [Install](https://docs.astral.sh/uv/getting-started/installation/)
- **agents-cli**: `uv tool install google-agents-cli`
- **Google Cloud SDK**: For Vertex AI/GCP services - [Install](https://cloud.google.com/sdk/docs/install)
- **Docker**: Optional, only for live OSRM routing

## Configuration

Copy `.env.example` to `.env` and set the Vertex AI values:

- `GOOGLE_GENAI_USE_VERTEXAI=true`
- `GOOGLE_CLOUD_PROJECT=<your-project-id>`
- `GOOGLE_CLOUD_LOCATION=global`

Alternatively, configure a Gemini API key as shown in `.env.example`. Run `agents-cli info` to verify the detected project settings.

## Quick Start

Install `agents-cli` and its skills if not already installed:

```bash
uvx google-agents-cli setup
```

Install dependencies and launch the local playground:

```bash
agents-cli install
agents-cli playground
```

You can also use the ADK CLI directly with `uv run adk`.

## Commands

| Command | Description |
| --- | --- |
| `agents-cli install` | Install dependencies using uv |
| `agents-cli playground` | Launch the local development environment |
| `agents-cli info` | Show project configuration and detected root agent |
| `agents-cli lint` | Run code quality checks |
| `agents-cli run` | Run the agent with a single prompt |
| `uv run pytest tests/unit tests/integration tests/eval` | Run unit, integration, and evaluation tests |
| `uv run adk eval app eval/datasets/storm_response/storm_response.evalset.json --print_detailed_results` | Run the 12-case ADK evaluation with the auto-discovered metric config |
| `agents-cli eval --help` | List evaluation workflows (generate, grade, compare, analyze) |

## Project Management

| Command | What It Does |
| --- | --- |
| `agents-cli scaffold enhance` | Add a deployment target, CI/CD, and Terraform |
| `agents-cli infra cicd` | Set up CI/CD and infrastructure |
| `agents-cli scaffold upgrade` | Upgrade the scaffold while preserving customizations |

## Development

Agent logic lives in `app/agent.py` and `app/subagents/`. Tools are in `app/mcp_servers/` and `app/rag/`. The playground auto-reloads on save. Mutating tools (`dispatch_plow`, `update_road_status`) require an operator-approved token and are blocked by the HITL callback in `app/callbacks.py`.

See `GEMINI.md` for the full development workflow.

## Deployment

The current manifest has no deployment target. Add one first:

```bash
gcloud config set project <your-project-id>
agents-cli scaffold enhance
agents-cli deploy
```

For production infrastructure, run `agents-cli infra cicd` after enhancing the project.

## Observability

OpenTelemetry instrumentation is wired in `app/fast_api_app.py`. Cloud Trace, BigQuery, and Cloud Logging exporters are available through the project dependencies and require GCP credentials.

## A2A Inspector

This agent supports the [A2A Protocol](https://a2a-protocol.org/). The JSON-RPC endpoint is served at `/a2a/app/` and the agent card at `/a2a/app/.well-known/agent-card.json`. Use the [A2A Inspector](https://github.com/a2aproject/a2a-inspector) to test interoperability.
