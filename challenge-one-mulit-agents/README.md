# challenge-one-mulit-agents: Multi-Agent Meal Planning System (ADK)

A production-grade multi-agent meal planning workflow built with the **Google Agent Development Kit (ADK 2.11+)**.

---

## 🍽️ System Overview & Architecture

This system processes complex dietary and culinary requests, executing a 7-stage workflow using specialized sub-agents, tool invocations (including **Google Search** grounding), ADK session state data sharing, and Human-In-The-Loop (HITL) adequacy verification.

```mermaid
graph TD
    User([User Request]) --> Stage1[1. Research Node]
    Stage1 -->|ctx.state.research_insights| Stage2[2. Validation Node]
    Stage2 -->|ctx.state.validation_result| Stage3[3. Refinement Node]
    Stage3 -->|ctx.state.refined_request| Stage4[4. Recipe Sub-Agent]
    Stage4 -->|ctx.state.recipe_plan| Stage5[5. Kitchen Assistant Sub-Agent]
    Stage5 -->|ctx.state.substitutes_and_tips| Stage6[6. Head Chef Synthesis]
    Stage6 -->|ctx.state.final_meal_plan| Stage7{7. Human Adequacy Check}
    Stage7 -->|RequestInput Pause & Resume| Approved([Plan Finalized & Locked])
```

### Specialized Agents & Workflow Nodes
1. **Research Node**: Evaluates cuisine style, calorie and macronutrient requirements, feasibility, and time constraints.
2. **Validation Node**: Validates allergens, dietary rule violations (e.g. cross-contact with gluten/dairy), and ingredient compatibility.
3. **Refinement Node**: Formulates precise chef-level parameters (portion sizing, pantry overlap, flavor targets).
4. **Recipe Sub-Agent** (`recipe_subagent`): Researches and crafts balanced multi-course recipes with cook times and macronutrient breakdowns using `estimate_recipe_nutrition`.
5. **Kitchen Assistant Sub-Agent** (`kitchen_assistant`): Identifies smart culinary swaps and substitutions using `lookup_substitutes`.
6. **Head Chef** (`head_chef`): Synthesizes the menu, consolidates pantry and grocery lists by supermarket aisle, and provides culinary finishing tips.
7. **Human-in-the-Loop Adequacy Check** (`human_adequacy_check`): Uses ADK `RequestInput` to pause execution, query the human diner on adequacy, and evaluate their feedback upon resumption.

---

## 📂 Project Structure

```
challenge-one-mulit-agents/
├── app/
│   ├── agent.py               # Root ADK App export (recipe_agent)
│   ├── workflow.py            # Graph workflow connecting research -> validation -> refinement -> subagents -> HITL
│   ├── sub_agents.py          # Head Chef, Recipe Agent (w/ Google Search), and Kitchen Assistant definitions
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

| State Key | Pydantic Model | Description |
| :--- | :--- | :--- |
| `original_request` | `MealPlanRequest` | Raw incoming user request |
| `research_insights` | `ResearchInsights` | Cuisine, macro targets, and feasibility notes |
| `validation_result` | `ValidationResult` | Allergen safety and dietary rule verification |
| `refined_request` | `RefinedMealRequest`| Refined chef directives, servings, exclusions |
| `recipe_plan` | `RecipePlan` | Full recipes, prep/cook times, and macros |
| `substitutes_and_tips` | `KitchenAssistantReport` | Ingredient swaps, ratio guidelines, and rationale |
| `final_meal_plan` | `CompleteMealPlan` | Master consolidated grocery list, chef notes, menu |
| `human_feedback` | `HumanFeedback` | User adequacy confirmation and adjustments |
