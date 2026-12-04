# challenge-one-mulit-agents: Multi-Agent Meal Planning System (ADK)

A multi-agent meal planning system built with the **Google Agent Development Kit (ADK 2.11+)**, orchestrating specialized culinary sub-agents under an Executive Chef Coordinator with native **Human-In-The-Loop (HITL)** adequacy verification.

---

## 🍽️ System Overview & Architecture

The system coordinates specialized sub-agents through a streamlined **3-stage workflow pipeline** that guarantees the final meal plan and grocery list are presented to the user and paused for human adequacy evaluation before locking.

```mermaid
flowchart TD
    User([User Request]) --> Stage1["1. Multi-Agent Generation: generate_meal_plan"]
    
    subgraph Multi-Agent Collaboration
        Root["👨‍🍳 Root Executive Chef (recipe_agent)"]
        Sub1["🔍 Recipe Developer (recipe_sub_agent w/ Google Search)"]
        Sub2["🔄 Kitchen Assistant (kitchen_assistant w/ lookup_substitutes)"]
        Root -->|Delegates Recipe Research| Sub1
        Root -->|Delegates Swaps & Hacks| Sub2
    end

    Stage1 -.-> Multi-Agent Collaboration
    Stage1 -->|ctx.state.final_meal_plan & nutrition_records| Stage2{"2. Human Adequacy Check\n(human_adequacy_check)"}
    Stage2 -->|RequestInput Pause & User Response| Stage3["3. Decision & Refinement\n(refine_or_finalize_plan)"]
    
    Stage3 -->|is_adequate == True| Approved([✅ Final Plan Confirmed & Locked])
    Stage3 -->|is_adequate == False| Regen([🔄 Chef Regenerates Recipes per Feedback & Updates Grocery List])
```

### Specialized Agents & Workflow Nodes
1. **Root Executive Chef Coordinator** (`recipe_agent`): Directs meal planning, reviews dietary goals, delegates recipe research and ingredient substitutions to sub-agents, and compiles the master meal plan and categorized grocery list.
2. **Recipe Sub-Agent** (`recipe_sub_agent`): Researches authentic culinary recipes using **Google Search** (`google_search`), produces ingredient measurements, step-by-step instructions, and calculates dish macronutrients (`estimate_recipe_nutrition`).
3. **Kitchen Assistant Sub-Agent** (`kitchen_assistant`): Identifies smart culinary swaps using `lookup_substitutes` and analyzes pantry items on hand using `analyze_pantry_overlap`.
4. **Human-in-the-Loop Adequacy Review** (`human_adequacy_check`): Uses ADK `RequestInput` to pause execution and prompt the diner for satisfaction or adjustment feedback.
5. **Recipe Refinement & Finalization** (`refine_or_finalize_plan`):
   - **If `is_adequate=True`**: Finalizes and locks the meal plan for cooking.
   - **If `is_adequate=False`**: Re-invokes the chef coordinator with the diner's specific `user_feedback`, regenerates the recipes, recalculates nutrition records, and emits the updated meal plan and grocery list.

---

## 📂 Project Structure

```
challenge-one-mulit-agents/
├── app/
│   ├── agent.py               # Root ADK App export (Workflow + Root Coordinator & Sub-Agents)
│   ├── workflow.py            # Streamlined 3-stage pipeline (Generation -> HITL Review -> Finalize)
│   ├── sub_agents.py          # Root Executive Chef, Recipe Sub-Agent (w/ Google Search), Kitchen Assistant
│   ├── tools.py               # Custom tools (lookup_substitutes, estimate_recipe_nutrition, analyze_pantry_overlap)
│   └── models.py              # Pydantic data schemas for requests, plans, and session state
├── tests/
│   └── unit/
│       └── test_meal_planning.py  # Comprehensive async pytest suite
├── run_demo.py                # Standalone interactive & automated walkthrough CLI
├── agents-cli-manifest.yaml   # Project manifest (name: recipe-agent, root_agent_name: recipe_agent)
├── pyproject.toml             # uv dependencies & project definition
└── README.md                  # System documentation
```

---

## 🚀 Quick Start & Usage

### 1. Run the Interactive / Automated Demo Walkthrough
Run the end-to-end multi-agent session with human-in-the-loop pause and resume:

```bash
# Automated run with simulated human approval
uv run python run_demo.py --auto

# Or interactive mode where you type feedback when prompted
uv run python run_demo.py
```

### 2. Run the Unit Test Suite
```bash
uv run pytest
```

---

## 💾 Session State Keys

All data is exchanged between agents and workflow nodes strictly via `ctx.state`:

| State Key | Type / Pydantic Model | Description |
| :--- | :--- | :--- |
| `user_request` | `str` / `MealPlanRequest` | Raw incoming user meal planning prompt |
| `final_meal_plan` | `CompleteMealPlan` | Master consolidated grocery list, recipes, timeline, and chef notes |
| `nutrition_records` | `Dict[str, Any]` | Dish-level macronutrient estimates computed via nutrition tools |
| `human_feedback` | `HumanFeedback` | User adequacy confirmation and adjustments from HITL review |
| `substitutes_and_tips` | `KitchenAssistantReport` | 1:1 ingredient substitutions, ratios, and kitchen hacks |
