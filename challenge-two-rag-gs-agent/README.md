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
├── garden_advisor/
│   ├── __init__.py           # Package exports
│   ├── agent.py              # Multi-agent definitions and App export
│   ├── prompts.py            # Prompts with grounding rules and persona
│   └── .env.example          # Environment variable template
├── evals/
│   └── garden.evalset.json   # 6 evaluation cases
├── guides/
│   ├── HG_RackCards_ResourceGuide_FeedingYourPlants.pdf
│   ├── HG_RackCards_ResourceGuide_SeedStarting.pdf
│   └── HG_RackCards_ResourceGuide_SustainableSummerTips.pdf
├── app/
│   ├── __init__.py
│   └── agent.py              # CLI bridge to garden_advisor
├── pyproject.toml
└── README.md
```

---

## Setup & Configuration

### Environment Variables
Copy `.env.example` or update `.env`:

```bash
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=global
MODEL_NAME=gemini-2.5-flash
DATASTORE_ID=projects/your-gcp-project-id/locations/global/collections/default_collection/dataStores/your-datastore-id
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
