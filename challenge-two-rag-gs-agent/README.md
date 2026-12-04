# Gardening Advisor Multi-Agent System (Google ADK)

A specialized multi-agent gardening advisor built with the **Google Agent Development Kit (ADK)** in Python. The system coordinates specialized agents to provide grounded, localized, and eco-friendly gardening advice, synthesizing personalized garden plans while respecting user constraints (space, sun, soil, experience, and pet/child safety).

---

## Architecture Overview

```
                      +-----------------------------------+
                      |         User / Client             |
                      +-----------------+-----------------+
                                        |
                                        v
                      +-----------------------------------+
                      |         garden_coordinator        |
                      |   (Root LlmAgent / App entry)     |
                      +--------+-----------------+--------+
                               |                 |
                   AgentTool   |                 |   AgentTool
                               v                 v
            +---------------------+   +---------------------+
            |   reference_agent   |   | web_research_agent  |
            | (Gardening Guides)  |   |  (Google Search)    |
            +----------+----------+   +----------+----------+
                       |                         |
                       v                         v
              VertexAiSearchTool           google_search
         (Vertex AI Search Datastore)     (Live Web Data)
```

### Agents
1. **`garden_coordinator` (Root Agent)**:
   - Evaluates user's gardening profile (location/zone, sun exposure, soil, space, goals, experience, constraints like pets or deer).
   - Asks at most 2–3 questions at a time or proceeds with stated assumptions if quick advice is requested.
   - Delegates foundational questions to `reference_agent` and location/timing questions to `web_research_agent`.
   - Synthesizes comprehensive garden plans with prioritized plant lists, spacing, seasonal calendars, care routines, and safety cautions.
2. **`reference_agent` (Data Store Specialist)**:
   - Uses `VertexAiSearchTool` with `data_store_id=DATASTORE_ID` to query the indexed official gardening resource guides (`HG_RackCards_ResourceGuide_*.pdf`).
   - Grounded strictly in guide content; explicitly names source guides and admits when topics are not covered.
3. **`web_research_agent` (Web Specialist)**:
   - Uses `google_search` to find real-time, localized data (USDA hardiness zones, frost dates, regional extension recommendations).
   - Prioritizes university extensions, botanical gardens, and agricultural research stations.
   - Never combines Google Search with other tools in the same agent.

---

## Directory Layout

```
challenge-two-rag-gs-agent/
├── garden_advisor/             # ADK agent package used by the adk commands below
│   ├── __init__.py             # Package exports: app, root_agent, specialists
│   ├── agent.py                # Multi-agent definitions and App export
│   ├── prompts.py              # Prompts with grounding rules and persona
│   ├── .env.example            # Environment variable template
│   └── .adk/                   # Local ADK session storage (runtime)
├── evals/
│   └── garden.evalset.json     # 6 evaluation cases
├── guides/                     # Source PDFs indexed into Vertex AI Search
│   ├── HG_RackCards_ResourceGuide_FeedingYourPlants.pdf
│   ├── HG_RackCards_ResourceGuide_SeedStarting.pdf
│   └── HG_RackCards_ResourceGuide_SustainableSummerTips.pdf
├── scripts/
│   ├── setup_datastore.py      # Creates the data store and imports the guide PDFs
│   └── smoke_test_reference.py # Manual retrieval check for reference_agent
├── tests/
│   ├── unit/
│   ├── integration/            # Requires the app/ deployment entrypoints
│   └── eval/                   # Eval config and response-quality metric
├── app/                        # Currently empty — see note below
├── artifacts/                  # Saved eval traces and grade results
├── .google-agents-cli/         # agents-cli runtime logs
├── Dockerfile                  # Container entrypoint: app.fast_api_app:app
├── GEMINI.md                   # Coding-agent guidance
├── agents-cli-manifest.yaml    # agents-cli project manifest
├── pyproject.toml
├── .env.example                # Root-level environment template
├── uv.lock
├── .gcloudignore
├── .gitignore
└── README.md
```

> **Known gap:** `app/` is currently empty, but the `Dockerfile`, `tests/integration/test_agent.py`, `tests/integration/test_server_e2e.py`, and `agents-cli-manifest.yaml` expect `app/agent.py` and `app/fast_api_app.py`. The `adk` commands below load `garden_advisor/` directly and do not need `app/`; container deployment and the integration tests do.

---

## Setup & Configuration

### Environment Variables
Copy `.env.example` (or `garden_advisor/.env.example`) to `.env` and fill in your values:

```bash
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=global
MODEL_NAME=gemini-2.5-flash
DATASTORE_ID=projects/your-gcp-project-id/locations/global/collections/default_collection/dataStores/your-datastore-id
```

`DATASTORE_ID` defaults to an empty string in `garden_advisor/agent.py`, so `reference_agent` cannot retrieve anything until it is set to the full resource name.

### Provision the Vertex AI Search Datastore
The guide PDFs must be indexed before `reference_agent` works. Run:

```bash
uv run python scripts/setup_datastore.py
```

The script creates/reuses a Cloud Storage bucket `gardening-guides-<GOOGLE_CLOUD_PROJECT>` and uploads `guides/*.pdf`, creates/reuses the `gardening-guides` data store in `default_collection`, imports and indexes the PDFs, then prints the full data-store resource name — paste that value into `DATASTORE_ID` in `.env`.

To verify retrieval manually:

```bash
uv run python scripts/smoke_test_reference.py
```

---

## Running the Agent

### Interactive Web UI (`adk web`)
```bash
uv run adk web garden_advisor
```
Access the interactive web chat at `http://127.0.0.1:8000`.

### CLI Run
```bash
uv run adk run garden_advisor "What's the best way to start tomato seeds indoors?"
```

---

## Evaluation (`adk eval`)

Run the 6-case evaluation set:
```bash
uv run adk eval garden_advisor/__init__.py evals/garden.evalset.json --print_detailed_results
```

Saved traces and grade results from `agents-cli` runs are kept under `artifacts/`. The `tests/eval/` directory holds the `agents-cli` eval configuration and the LLM response-quality metric; see `GEMINI.md` for the `agents-cli` commands.

---

## Testing

```bash
uv run pytest tests/unit tests/integration
```

Unit tests need no cloud access. The integration tests currently fail because `tests/integration/test_agent.py` imports `app.agent` and `test_server_e2e.py` starts `app.fast_api_app:app`, both of which are missing from the empty `app/` directory (see the Directory Layout note).
