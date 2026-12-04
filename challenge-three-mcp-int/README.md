# challenge-three-mcp-int

Dog Match & Local Care — a multi-agent ADK assistant that matches dog breeds to a user's lifestyle and locates nearby local care services (vets, dog parks, pet stores, grooming salons, routes).
Agent generated with `agents-cli` version `1.8.0`.

## Architecture

The root coordinator (`challenge_three_mcp_int`) collects the user's lifestyle profile and delegates specialized work to two sub-agents via `AgentTool`:

| Agent | Responsibility | Tools |
| ----- | -------------- | ----- |
| `challenge_three_mcp_int` | Intake, breed matching workflow, veterinary disclaimer, final formatting | `AgentTool` delegation |
| `breed_expert_agent` | Breed traits, comparisons, hypoallergenic status, images | `dog_mcp_toolset` (Dog API v2) |
| `local_places_agent` | Nearby places, geocoding, driving/cycling/walking routes | `places_toolset` (custom OpenStreetMap) + `osrm_toolset` (third-party OSRM) |

All three agents use `gemini-3.6-flash` with exponential-backoff retries on rate-limit and server errors (`app/agent.py:77-84`). Their instructions live in `app/prompts.py`.

## Project Structure

```
challenge-three-mcp-int/
├── app/
│   ├── agent.py               # Root agent, specialists, MCP toolsets, retry config
│   ├── prompts.py             # System instructions for all three agents
│   ├── fast_api_app.py        # FastAPI backend (ADK + A2A routes)
│   └── app_utils/
│       ├── a2a.py             # Agent card + JSON-RPC A2A route registration
│       └── services.py        # Shared session/artifact services
├── mcp_servers/
│   ├── dog_api.py             # Dog API v2 MCP server (stdio)
│   └── osrm_routing.py        # Custom OpenStreetMap place-search MCP server (stdio)
├── tests/
│   ├── unit/                  # Unit tests
│   ├── integration/           # Agent, ADK route, and A2A end-to-end tests
│   └── eval/                  # Eval datasets, configs, and custom metric
├── GEMINI.md                  # AI-assisted development guide
├── Dockerfile
└── pyproject.toml             # Project dependencies
```

> 💡 **Tip:** Use [Antigravity CLI](https://antigravity.google/) for AI-assisted development - project context is pre-configured in `GEMINI.md`.

## Requirements

Before you begin, ensure you have:
- **uv**: Python package manager (used for all dependency management in this project) - [Install](https://docs.astral.sh/uv/getting-started/installation/) ([add packages](https://docs.astral.sh/uv/concepts/dependencies/) with `uv add <package>`)
- **agents-cli**: Agents CLI - Install with `uv tool install google-agents-cli`
- **Google Cloud SDK**: For GCP services - [Install](https://cloud.google.com/sdk/docs/install)

No API key is required: both custom MCP servers call public APIs, and the third-party OSRM gateway allows anonymous use (capped at 50 calls/day; set `PIPEWORX_API_KEY` to raise the limit). Required model configuration (`GEMINI_API_KEY` or Vertex AI via `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`) and the optional OSRM settings are shown in `.env.example`.

## MCP Servers

The custom Dog API server is launched as a stdio subprocess by `app/agent.py` using `sys.executable`.

### Dog API v2 (`mcp_servers/dog_api.py`)

Wraps the public [Dog API v2](https://dogapi.dog/api/v2) with a 5-minute in-memory cache over breed and group data. Tools:

- `search_breeds(query)` — keyword search across name, description, aliases, origin, and temperament
- `find_breeds(...)` — filter by trait thresholds (1-5 scale), hypoallergenic status, and group
- `get_breed(breed_id_or_name)` — full details for one breed
- `compare_breeds(breed_identifiers)` — side-by-side trait/size/coat comparison
- `list_groups()` — all breed groups with counts
- `random_dog_facts(limit)` — uncached random facts

Trait ratings use a 1-5 scale where 5 means most of that trait. Breed records include image URLs with full attribution, which the breed expert is instructed to reproduce.

### OpenStreetMap place search (`mcp_servers/osrm_routing.py`)

Custom server wrapping public Nominatim geocoding; no API key required. Tools:

- `search_places(query, location)` — find vets, parks, stores near a city or ZIP code
- `geocode_location(address_or_zip)` — resolve a location to coordinates

### OSRM routing (`https://gateway.pipeworx.io/osrm/mcp`)

Third-party MCP server provided by Pipeworx, connected over Streamable HTTP and consumed by `local_places_agent`. It wraps the public OSRM demo server; no API key is required for anonymous use. The toolset is filtered to the routing tools only:

- `osrm_route` — route between `"longitude,latitude"` waypoints with `car`, `bike`, or `foot` profile
- `table` — distance/duration matrix
- `nearest` — snap a point to the road network
- `osrm_match` — map-match a GPS trace
- `trip` — optimize a multi-stop trip

Named places are resolved to coordinates with the local server's `geocode_location` before calling these tools.

## Quick Start

Install `agents-cli` and its skills if not already installed:

```bash
uvx google-agents-cli setup
```

Install required packages:

```bash
agents-cli install
```

Test the agent with a local web server:

```bash
agents-cli playground
```

You can also use features from the [ADK](https://adk.dev/) CLI with `uv run adk`.

## Commands

| Command              | Description                                                                                 |
| -------------------- | ------------------------------------------------------------------------------------------- |
| `agents-cli install` | Install dependencies using uv                                                         |
| `agents-cli playground` | Launch local development environment                                                  |
| `agents-cli lint`    | Run code quality checks                                                               |
| `agents-cli eval`    | Evaluate agent behavior (generate, grade, analyze, and more — see `agents-cli eval --help`) |
| `uv run pytest tests/unit tests/integration` | Run unit and integration tests                                                        |
| [A2A Inspector](https://github.com/a2aproject/a2a-inspector) | Launch A2A Protocol Inspector                                                        |

## 🛠️ Project Management

| Command | What It Does |
|---------|--------------|
| `agents-cli scaffold enhance` | Add CI/CD pipelines and Terraform infrastructure |
| `agents-cli infra cicd` | One-command setup of entire CI/CD pipeline + infrastructure |
| `agents-cli scaffold upgrade` | Auto-upgrade to latest version while preserving customizations |

---

## Development

Edit the agents in `app/agent.py` and their instructions in `app/prompts.py`, then test with `agents-cli playground` - it auto-reloads on save. Custom MCP server code lives in `mcp_servers/` and is launched fresh per agent session; the third-party OSRM server is reached over Streamable HTTP.

## Evaluation

Eval datasets and a custom LLM-as-judge metric live in `tests/eval/`. Run:

```bash
agents-cli eval run
```

See `tests/eval/datasets/README.md` for dataset formats, custom datasets, and the full eval command surface.

## Deployment

```bash
gcloud config set project <your-project-id>
agents-cli deploy
```

To add CI/CD and Terraform, run `agents-cli scaffold enhance`.
To set up your production infrastructure, run `agents-cli infra cicd`.

## Observability

Built-in telemetry exports to Cloud Trace, BigQuery, and Cloud Logging.

## A2A Inspector

This agent supports the [A2A Protocol](https://a2a-protocol.org/). Use the [A2A Inspector](https://github.com/a2aproject/a2a-inspector) to test interoperability.
See the [A2A Inspector docs](https://github.com/a2aproject/a2a-inspector) for details.
