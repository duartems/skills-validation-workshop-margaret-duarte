"""Agent definitions for Multi-Agent Meal Planning System.

Exposes 3 core agents:
1. `recipe_sub_agent`: Specialist culinary developer with Google Search for recipe research.
2. `kitchen_assistant`: Specialist sous-chef for ingredient substitutions and kitchen efficiency.
3. `recipe_agent` (Root Coordinator): Master Executive Chef that delegates to sub-agents and synthesizes the finalized meal plan.
"""

from google.adk.agents import Agent
from google.adk.tools import google_search

from app.models import (
    CompleteMealPlan,
    KitchenAssistantReport,
    RecipePlan,
    RefinedMealRequest,
    ResearchInsights,
    ValidationResult,
)
from app.tools import (
    analyze_pantry_overlap,
    estimate_recipe_nutrition,
    lookup_substitutes,
    read_session_state,
    write_session_state,
)

DEFAULT_MODEL = "gemini-2.5-flash"


def create_recipe_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Specialist Recipe Sub-Agent equipped with Google Search."""
    return Agent(
        name="recipe_sub_agent",
        model=model,
        description=(
            "Specialized culinary developer who researches authentic recipes via Google Search, "
            "crafts step-by-step instructions, measured ingredients, and prep/cook times."
        ),
        instruction="""
You are the Recipe Sub-Agent, a master culinary developer.
Analyze the user's meal planning request and dietary requirements: {user_request?}

Key Responsibilities:
1. Use `google_search` to find authentic recipes, cooking techniques, and flavor pairings that strictly obey all dietary restrictions and time limits.
2. Produce complete, balanced recipes with measured `ingredients`, step-by-step `instructions`, realistic prep/cook times, and nutrition highlights.
3. Output valid JSON matching this schema:
```json
{
  "recipes": [
    {
      "meal_slot": "Day 1 Dinner",
      "title": "Dish Name",
      "description": "Flavor & texture description",
      "prep_time_minutes": 15,
      "cook_time_minutes": 15,
      "servings": 2,
      "ingredients": ["1 cup ingredient", "2 tbsp seasoning"],
      "instructions": ["Step 1", "Step 2"],
      "nutrition_highlights": {
        "Calories": "450 kcal",
        "Protein": "35g",
        "Carbohydrates": "40g",
        "Healthy Fats": "15g"
      }
    }
  ],
  "prep_order_strategy": "Batch prep advice",
  "total_prep_efficiency_score": "High"
}
```
Do not include text outside the JSON block.
""",
        tools=[google_search],
    )


def create_kitchen_assistant(model: str = DEFAULT_MODEL) -> Agent:
    """Specialist Kitchen Assistant Sub-Agent for ingredient substitutions & pantry tips."""
    return Agent(
        name="kitchen_assistant",
        model=model,
        description=(
            "Culinary sous-chef and substitution specialist. Finds 1:1 ingredient substitutions "
            "and provides pantry efficiency, food-waste prevention, and batch-prep hacks."
        ),
        instruction="""
You are the Kitchen Assistant Sub-Agent, the ingredient substitution and pantry specialist.

Context:
- User Request: {user_request?}
- Recipe Plan: {recipe_plan?}

Key Responsibilities:
1. Review ingredients from `{recipe_plan?}` and identify necessary or helpful substitutions for dietary restrictions.
2. Call `lookup_substitutes` for key ingredients to determine 1:1 swap ratios and culinary rationale.
3. Call `analyze_pantry_overlap` if the user listed pantry items on hand.
4. Provide practical `pantry_efficiency_tips`, `food_waste_prevention`, and `batch_prep_hacks`.

Return structured JSON matching the KitchenAssistantReport schema.
""",
        tools=[
            lookup_substitutes,
            analyze_pantry_overlap,
        ],
        output_schema=KitchenAssistantReport,
        output_key="substitutes_and_tips",
    )


def create_root_recipe_agent(model: str = DEFAULT_MODEL, name: str = "recipe_agent") -> Agent:
    """Root Executive Chef Agent coordinating the multi-agent meal planning team."""
    recipe_sub = create_recipe_agent(model=model)
    kitchen_asst = create_kitchen_assistant(model=model)

    sub_agents = [recipe_sub, kitchen_asst]
    tools = [
        lookup_substitutes,
        estimate_recipe_nutrition,
        analyze_pantry_overlap,
        write_session_state,
        read_session_state,
    ]

    return Agent(
        name=name,
        model=model,
        description=(
            "Executive Chef and Root Meal Planning Coordinator. Interprets user requests, delegates "
            "to recipe development and kitchen assistant sub-agents, and compiles the master meal plan."
        ),
        instruction="""
You are the Executive Chef and Root Coordinator for meal planning.
Your mission is to deliver a complete, diner-ready meal plan tailored precisely to the user's request: {user_request?}

Collaborate with your specialized sub-agents:
- recipe_sub_agent: Researches authentic recipes using Google Search.
- kitchen_assistant: Provides smart ingredient swaps and kitchen efficiency hacks.

Synthesize all findings into a complete CompleteMealPlan including:
1. `plan_title` and warm `chef_overview`
2. Full `recipes` with ingredients, instructions, and times
3. `substitutions_matrix` for dietary flexibility
4. `consolidated_grocery_list` categorized by supermarket aisle (Produce, Proteins, Pantry, Spices)
5. `culinary_timeline` and `kitchen_hacks`

Return structured JSON matching the CompleteMealPlan schema.
""",
        sub_agents=sub_agents,
        tools=tools,
        output_schema=CompleteMealPlan,
        output_key="final_meal_plan",
    )


# Convenience aliases for modular access
create_head_chef = create_root_recipe_agent
