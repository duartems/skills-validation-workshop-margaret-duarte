"""Agent definitions for Research, Validation, Refinement, Recipe Sub-Agent, Kitchen Assistant, and Head Chef.

Each agent is powered by Gemini, leverages ADK tools (including Google Search),
and exchanges structured data via ADK session state.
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

DEFAULT_MODEL = "gemini-3.8-flash"


def create_research_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Create the Research Agent that analyzes the user's meal planning request."""
    return Agent(
        name="research_agent",
        model=model,
        description=(
            "Culinary researcher who analyzes the user's raw meal planning request to extract "
            "cuisine style, dietary restrictions, nutritional goals, servings, meal count, and time limits."
        ),
        instruction="""
You are the Culinary Research Agent.
Analyze the user's meal planning request carefully: {user_request?}

Extract and infer accurate culinary insights tailored strictly to the user's prompt:
- detected_cuisine: Specific cuisine or culinary theme requested (or best matching seasonal style if unspecified).
- dietary_tags: Every dietary preference, lifestyle, or restriction mentioned (e.g., Vegan, Vegetarian, Gluten-Free, Dairy-Free, Keto, Low-Sodium, Nut-Free, High-Protein, Kid-Friendly).
- nutritional_focus: Specific nutrition goals derived from the prompt.
- time_and_skill_feasibility: Realistic prep/cook window and skill level based on what the user asked for.
- pantry_opportunities: Any ingredients the user mentioned having on hand, plus natural pantry staples for this cuisine.
- key_culinary_themes: Authentic flavor profiles and cooking methods suited to this exact request.
- notes: Concise summary of any special constraints (number of days/meals, servings, budget, spice level, equipment).

Return structured JSON matching the ResearchInsights schema.
""",
        output_schema=ResearchInsights,
        output_key="research_insights",
    )


def create_validation_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Create the Validation Agent that audits safety, allergens, and dietary consistency."""
    return Agent(
        name="validation_agent",
        model=model,
        description=(
            "Culinary safety and nutrition validator who checks requests for allergen risks, "
            "conflicting dietary rules, and kitchen feasibility."
        ),
        instruction="""
You are the Culinary Validation Agent.
Review the user's original request and research insights from session state:
- Original Request: {user_request?}
- Research Insights: {research_insights?}

Perform a thorough culinary validation:
1. Check whether the request is culinary and safely actionable (`is_valid`).
2. Evaluate allergen safety and hidden cross-contact hazards relevant to the requested diet (`allergen_safety_check`).
3. Verify dietary consistency across all requested constraints (`dietary_consistency_check`).
4. Assess grocery availability and kitchen feasibility (`feasibility_status`).
5. List concrete `warnings` (if any constraints conflict or pose allergen risk) and practical `recommendations`.

Return structured JSON matching the ValidationResult schema.
""",
        output_schema=ValidationResult,
        output_key="validation_result",
    )


def create_refinement_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Create the Refinement Agent that converts insights and validation into a chef brief."""
    return Agent(
        name="refinement_agent",
        model=model,
        description=(
            "Culinary director who refines validated requirements into exact portion counts, "
            "meal counts, excluded ingredients, and actionable chef directives."
        ),
        instruction="""
You are the Culinary Refinement Agent.
Transform the validated request into a precise specification for the Recipe Sub-Agent and Kitchen Assistant:
- Original Request: {user_request?}
- Research Insights: {research_insights?}
- Validation Result: {validation_result?}

Set every parameter accurately based on what the user actually asked for:
- goal_statement: Clear summary of what this meal plan must deliver.
- cuisine_profile: Target cuisine/flavor profile.
- approved_dietary_rules: Validated dietary rules to obey strictly.
- excluded_ingredients: Specific ingredients banned due to allergies, dislikes, or dietary rules.
- servings: Exact servings per meal requested (default 2 if unspecified).
- meals_count: Exact number of meals/days requested (default 3 if unspecified; respect 1, 2, 3, 5, 7, etc.).
- prep_budget_minutes: Total prep + cook time budget per meal in minutes (default 45 if unspecified).
- chef_guidance: Specific flavor, texture, and cooking technique guidance tailored to this request.

Return structured JSON matching the RefinedMealRequest schema.
""",
        output_schema=RefinedMealRequest,
        output_key="refined_request",
    )


def create_recipe_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Factory function creating the Recipe Sub-Agent.

    Responsible for researching authentic recipes via Google Search and saving
    structured recipes to session state.
    """
    return Agent(
        name="recipe_sub_agent",
        model=model,
        description=(
            "Specialized culinary developer who crafts detailed, balanced recipes with measured "
            "ingredients, step-by-step instructions, prep/cook times, and nutritional breakdowns. "
            "Equipped with Google Search to research live culinary techniques and authentic recipes."
        ),
        instruction="""
You are the Recipe Sub-Agent, a master culinary developer.
Your mission is to create original, authentic recipes customized specifically to the user's request.

Context from Session State:
- Original Request: {user_request?}
- Refined Specification: {refined_request?}

Key Responsibilities:
1. Use `google_search` to research authentic recipe ideas, flavor pairings, and cooking techniques matching the requested cuisine, dishes, dietary rules, and time budget.
2. Create the EXACT number of meals specified in `meals_count` (and exact `servings`) from `{refined_request?}`, strictly honoring every excluded ingredient and time limit.
3. Include realistic `nutrition_highlights` (Calories, Protein, Carbohydrates, Healthy Fats per serving), complete measured `ingredients`, and clear step-by-step `instructions`.
4. Return structured JSON matching the RecipePlan schema.
""",
        tools=[google_search],
        output_schema=RecipePlan,
        output_key="recipe_plan",
    )


def create_kitchen_assistant(model: str = DEFAULT_MODEL) -> Agent:
    """Factory function creating the Kitchen Assistant Sub-Agent.

    Responsible for identifying tailored ingredient substitutes, pantry overlaps, and food-waste hacks.
    """
    return Agent(
        name="kitchen_assistant",
        model=model,
        description=(
            "Culinary sous-chef and ingredient substitute specialist. Identifies 1:1 ingredient substitutions "
            "for dietary constraints or missing pantry items, and provides kitchen prep and storage hacks."
        ),
        instruction="""
You are the Kitchen Assistant Sub-Agent, the pantry and ingredient substitution expert.

Context from Session State:
- Original Request: {user_request?}
- Refined Specification: {refined_request?}
- Generated Recipes: {recipe_plan?}

Key Responsibilities:
1. Examine the actual ingredients used in `{recipe_plan?}` and the dietary rules in `{refined_request?}`.
2. Call `lookup_substitutes` on key ingredients from the actual generated recipes (such as oils, sauces, dairy, grains, or proteins) to find practical culinary swaps and ratios.
3. Call `analyze_pantry_overlap` only if the user explicitly listed ingredients already in their pantry or fridge.
4. Provide practical, recipe-specific `pantry_efficiency_tips`, `food_waste_prevention`, and `batch_prep_hacks`.
5. Return structured JSON matching the KitchenAssistantReport schema.
""",
        tools=[
            lookup_substitutes,
            analyze_pantry_overlap,
        ],
        output_schema=KitchenAssistantReport,
        output_key="substitutes_and_tips",
    )


def create_head_chef(model: str = DEFAULT_MODEL, include_sub_agents: bool = True) -> Agent:
    """Factory function creating the Head Chef Coordinator Agent.

    Synthesizes the finalized meal plan, consolidated grocery list, and culinary timeline.
    """
    sub_agents = (
        [
            create_recipe_agent(model=model),
            create_kitchen_assistant(model=model),
        ]
        if include_sub_agents
        else []
    )
    tools = (
        [
            lookup_substitutes,
            estimate_recipe_nutrition,
            analyze_pantry_overlap,
            write_session_state,
            read_session_state,
        ]
        if include_sub_agents
        else []
    )

    return Agent(
        name="head_chef",
        model=model,
        description=(
            "Executive Head Chef and Meal Planning Director. Coordinates recipe development, "
            "evaluates kitchen substitutions, and compiles the comprehensive master meal plan."
        ),
        instruction="""
You are the Executive Head Chef synthesizing the complete, diner-ready meal plan.

Context from Session State:
- Original Request: {user_request?}
- Research Insights: {research_insights?}
- Validation Result: {validation_result?}
- Refined Request: {refined_request?}
- Recipe Plan: {recipe_plan?}
- Substitutions & Kitchen Tips: {substitutes_and_tips?}

Responsibilities:
1. Incorporate all recipes from `{recipe_plan?}` accurately into `recipes` (do not drop or alter their ingredients/instructions).
2. Incorporate the substitutions from `{substitutes_and_tips?}` into `substitutions_matrix`.
3. Build `consolidated_grocery_list` strictly from the ingredients actually required by the recipes in `{recipe_plan?}`, grouped cleanly into supermarket departments (e.g. "Produce", "Proteins", "Pantry & Dry Goods", "Herbs & Spices").
4. Write a warm, personalized `plan_title`, `chef_overview`, `culinary_timeline`, `kitchen_hacks`, and `closing_notes` tailored directly to the user's request.

Return structured JSON matching the CompleteMealPlan schema.
""",
        sub_agents=sub_agents,
        tools=tools,
        output_schema=CompleteMealPlan,
        output_key="final_meal_plan",
    )
