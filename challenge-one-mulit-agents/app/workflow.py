"""Meal Planning Workflow for recipe-agent.

Orchestrates 7 stages backed by Gemini LLM agents and ADK session state:
1. Research of user request (`research_agent`)
2. Validation of request (`validation_agent`)
3. Refinement of request (`refinement_agent`)
4. Recipe Sub-Agent execution with Google Search & nutrition tools (`recipe_sub_agent`)
5. Kitchen Assistant Sub-Agent execution for substitutions & kitchen hacks (`kitchen_assistant`)
6. Head Chef synthesis into a finalized meal plan with grocery list (`head_chef`)
7. Human-in-the-loop adequacy check (`human_adequacy_check`)

All intermediate data is exchanged strictly via ADK session state (`ctx.state`),
and only the finalized meal plan and HITL prompt/status are emitted to the user.
"""

import asyncio
import json
from typing import Any, AsyncGenerator, Dict, List, Type, Union

from google.adk.agents import Agent
from google.adk.agents.context import Context
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.runners import InMemoryRunner
from google.adk.workflow import START, Workflow, node
from google.genai import types
from pydantic import BaseModel

from app.models import (
    CompleteMealPlan,
    HumanFeedback,
    KitchenAssistantReport,
    RecipePlan,
    RefinedMealRequest,
    ResearchInsights,
    ValidationResult,
)
from app.sub_agents import (
    create_head_chef,
    create_kitchen_assistant,
    create_recipe_agent,
    create_refinement_agent,
    create_research_agent,
    create_validation_agent,
)
from app.tools import estimate_recipe_nutrition


def extract_text_from_input(node_input: Any) -> str:
    """Reliably extract plain string prompt from diverse ADK node inputs."""
    if isinstance(node_input, str):
        return node_input
    if isinstance(node_input, types.Content):
        parts_text = [p.text for p in node_input.parts if p.text]
        if parts_text:
            return " ".join(parts_text)
    if isinstance(node_input, dict):
        return node_input.get("raw_query") or json.dumps(node_input)
    return str(node_input) if node_input is not None else ""


def _coerce_model_dict(raw_value: Any, model_cls: Type[BaseModel]) -> Dict[str, Any]:
    """Normalize an agent output (dict, BaseModel, or JSON string) into a validated dict."""
    if isinstance(raw_value, BaseModel):
        return raw_value.model_dump()
    if isinstance(raw_value, dict):
        return model_cls(**raw_value).model_dump()
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return model_cls.model_validate_json(cleaned).model_dump()
    raise ValueError(f"Cannot coerce {type(raw_value).__name__} into {model_cls.__name__}")


def _state_to_dict(state_obj: Any) -> Dict[str, Any]:
    """Convert an ADK State object or mapping into a plain Python dictionary."""
    if not state_obj:
        return {}
    if hasattr(state_obj, "to_dict"):
        return dict(state_obj.to_dict())
    if isinstance(state_obj, dict):
        return dict(state_obj)
    return {k: state_obj[k] for k in state_obj}


async def _run_stage_agent(
    ctx: Context,
    agent: Agent,
    prompt: str,
    state_key: str,
    model_cls: Type[BaseModel],
    max_retries: int = 4,
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Run an LLM agent in an isolated runner seeded with `ctx.state` and sync state back.

    Suppresses intermediate agent chat output so only the final meal plan reaches the user.
    Includes exponential backoff retry handling for transient 429 quota limits.
    """
    initial_state = _state_to_dict(ctx.state)

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        runner = InMemoryRunner(agent=agent, app_name="meal_planner_stage")
        session = await runner.session_service.create_session(
            app_name="meal_planner_stage",
            user_id="workflow_user",
            state=dict(initial_state),
        )

        last_text = ""
        try:
            async for event in runner.run_async(
                user_id="workflow_user",
                session_id=session.id,
                new_message=types.Content(parts=[types.Part(text=prompt)]),
            ):
                if event.content and event.content.parts:
                    texts = [p.text for p in event.content.parts if p.text]
                    if texts:
                        last_text = "\n".join(texts)
            break
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc)
            is_rate_limited = "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg
            if not is_rate_limited or attempt >= max_retries:
                raise
            await asyncio.sleep(5 * (2**attempt))
    else:
        if last_exc is not None:
            raise last_exc

    updated_session = await runner.session_service.get_session(
        app_name="meal_planner_stage",
        user_id="workflow_user",
        session_id=session.id,
    )
    stage_state = _state_to_dict(updated_session.state) if updated_session else {}

    raw_output = stage_state.get(state_key)
    if raw_output is None and last_text:
        raw_output = last_text
    normalized_output = _coerce_model_dict(raw_output, model_cls)
    stage_state[state_key] = normalized_output

    state_delta: Dict[str, Any] = {}
    for key, value in stage_state.items():
        if key not in initial_state or initial_state[key] != value:
            ctx.state[key] = value
            state_delta[key] = value

    return normalized_output, state_delta


def _format_meal_plan_markdown(plan: CompleteMealPlan) -> str:
    """Format the Head Chef's CompleteMealPlan into clean, diner-ready Markdown."""
    menu_sections: List[str] = []
    for idx, recipe in enumerate(plan.recipes, 1):
        ingredients_str = "\n  - " + "\n  - ".join(recipe.ingredients) if recipe.ingredients else " None listed"
        steps_str = "\n  ".join(
            f"{step_i}. {step}" for step_i, step in enumerate(recipe.instructions, 1)
        )
        nutrition_str = " | ".join(f"{k}: {v}" for k, v in recipe.nutrition_highlights.items())
        total_time = recipe.prep_time_minutes + recipe.cook_time_minutes

        section = (
            f"### 🍽️ Dish {idx}: {recipe.title} ({recipe.meal_slot})\n"
            f"*{recipe.description}*\n"
            f"- **Time:** {recipe.prep_time_minutes}m prep, {recipe.cook_time_minutes}m cook (Total: {total_time}m) | **Servings:** {recipe.servings}\n"
        )
        if nutrition_str:
            section += f"- **Nutrition:** {nutrition_str}\n"
        section += f"- **Ingredients:**{ingredients_str}\n"
        if steps_str:
            section += f"- **Instructions:**\n  {steps_str}"
        menu_sections.append(section)

    subs_sections = [
        f"- **{s.original_ingredient}** ➔ **{s.substitute}** ({s.ratio}): {s.dietary_benefit}"
        for s in plan.substitutions_matrix
    ]

    grocery_sections = [
        f"- **{category}:** {', '.join(items)}"
        for category, items in plan.consolidated_grocery_list.items()
        if items
    ]

    parts = [
        f"# 👨‍🍳 {plan.plan_title}",
        f"> {plan.chef_overview}",
        "## 📋 Your Menu\n\n" + "\n\n".join(menu_sections),
    ]
    if subs_sections:
        parts.append("## 🔄 Kitchen Assistant's Substitutions\n" + "\n".join(subs_sections))
    if grocery_sections:
        parts.append("## 🛒 Master Grocery List\n" + "\n".join(grocery_sections))
    if plan.culinary_timeline:
        parts.append("## ⏱️ Prep Timeline\n" + "\n".join(f"- {t}" for t in plan.culinary_timeline))
    if plan.kitchen_hacks:
        parts.append("## 🔪 Kitchen Hacks\n" + "\n".join(f"- {h}" for h in plan.kitchen_hacks))
    if plan.closing_notes:
        parts.append(f"💡 **Chef's Tip:** {plan.closing_notes}")

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Stage 1: Research Node
# ---------------------------------------------------------------------------
@node(name="research_user_request")
async def research_user_request(ctx: Context, node_input: Any) -> Event:
    """Workflow step 1: Research and analyze the user's meal planning request."""
    raw_text = extract_text_from_input(node_input)
    ctx.state["user_request"] = raw_text

    insights_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_research_agent(),
        prompt=f"Analyze this meal planning request and extract culinary research insights:\n\n{raw_text}",
        state_key="research_insights",
        model_cls=ResearchInsights,
    )
    state_delta["user_request"] = raw_text

    return Event(output=insights_dict, state=state_delta)


# ---------------------------------------------------------------------------
# Stage 2: Validation Node
# ---------------------------------------------------------------------------
@node(name="validate_user_request")
async def validate_user_request(ctx: Context, node_input: Any) -> Event:
    """Workflow step 2: Validate dietary safety, allergens, and feasibility."""
    val_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_validation_agent(),
        prompt="Validate the meal planning request and research insights in session state for allergens, dietary conflicts, and feasibility.",
        state_key="validation_result",
        model_cls=ValidationResult,
    )
    return Event(output=val_dict, state=state_delta)


# ---------------------------------------------------------------------------
# Stage 3: Refinement Node
# ---------------------------------------------------------------------------
@node(name="refine_user_request")
async def refine_user_request(ctx: Context, node_input: Any) -> Event:
    """Workflow step 3: Refine research and validation into structured chef parameters."""
    refined_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_refinement_agent(),
        prompt="Refine the user request, research insights, and validation findings into a structured culinary brief.",
        state_key="refined_request",
        model_cls=RefinedMealRequest,
    )
    return Event(output=refined_dict, state=state_delta)


# ---------------------------------------------------------------------------
# Stage 4: Recipe Sub-Agent Node
# ---------------------------------------------------------------------------
@node(name="execute_recipe_sub_agent")
async def execute_recipe_sub_agent(ctx: Context, node_input: Any) -> Event:
    """Workflow step 4: Run Recipe Sub-Agent with Google Search & enrich nutrition estimates."""
    plan_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_recipe_agent(),
        prompt=(
            "Use google_search to find authentic culinary inspiration matching the user's request "
            "and refined specification, then return the complete RecipePlan."
        ),
        state_key="recipe_plan",
        model_cls=RecipePlan,
    )

    nutrition_records: Dict[str, Any] = {}
    for recipe in plan_dict.get("recipes", []):
        est = estimate_recipe_nutrition(
            recipe_name=recipe.get("title", "Meal"),
            ingredients=recipe.get("ingredients", []),
            servings=recipe.get("servings", 2),
        )
        per_serving = est["data"]["per_serving"]
        nutrition_records[recipe.get("title", "Meal")] = per_serving
        if not recipe.get("nutrition_highlights"):
            recipe["nutrition_highlights"] = {
                "Calories": per_serving["calories"],
                "Protein": per_serving["protein"],
                "Carbohydrates": per_serving["carbohydrates"],
                "Healthy Fats": per_serving["dietary_fat"],
            }

    ctx.state["nutrition_records"] = nutrition_records
    ctx.state["recipe_plan"] = plan_dict
    state_delta["nutrition_records"] = nutrition_records
    state_delta["recipe_plan"] = plan_dict

    return Event(output=plan_dict, state=state_delta)


# ---------------------------------------------------------------------------
# Stage 5: Kitchen Assistant Sub-Agent Node
# ---------------------------------------------------------------------------
@node(name="execute_kitchen_assistant")
async def execute_kitchen_assistant(ctx: Context, node_input: Any) -> Event:
    """Workflow step 5: Run Kitchen Assistant Sub-Agent for ingredient swaps & kitchen tips."""
    report_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_kitchen_assistant(),
        prompt=(
            "Inspect the recipes in recipe_plan and dietary constraints in refined_request, "
            "call lookup_substitutes on key ingredients from these recipes, and return a KitchenAssistantReport."
        ),
        state_key="substitutes_and_tips",
        model_cls=KitchenAssistantReport,
    )
    return Event(output=report_dict, state=state_delta)


# ---------------------------------------------------------------------------
# Stage 6: Head Chef Synthesis Node
# ---------------------------------------------------------------------------
@node(name="synthesize_head_chef_plan")
async def synthesize_head_chef_plan(ctx: Context, node_input: Any) -> Event:
    """Workflow step 6: Head Chef compiles the master meal plan from session state."""
    plan_dict, state_delta = await _run_stage_agent(
        ctx=ctx,
        agent=create_head_chef(include_sub_agents=False),
        prompt=(
            "Synthesize the recipes from recipe_plan and substitutions from substitutes_and_tips "
            "into a complete CompleteMealPlan with a consolidated grocery list built from the recipe ingredients."
        ),
        state_key="final_meal_plan",
        model_cls=CompleteMealPlan,
    )

    # Ensure consolidated_grocery_list is never empty
    grocery_list = plan_dict.get("consolidated_grocery_list") or {}
    has_items = any(bool(items) for items in grocery_list.values()) if isinstance(grocery_list, dict) else False

    if not has_items:
        # Fallback extraction from recipes in state or plan
        recipes = plan_dict.get("recipes") or (ctx.state.get("recipe_plan", {}).get("recipes", []))
        categorized_groceries: Dict[str, List[str]] = {
            "Produce": [],
            "Proteins": [],
            "Pantry & Dry Goods": [],
            "Herbs & Seasonings": [],
        }
        for rec in recipes:
            ing_list = rec.get("ingredients", []) if isinstance(rec, dict) else getattr(rec, "ingredients", [])
            for ing in ing_list:
                ing_lower = str(ing).lower()
                if any(w in ing_lower for w in ["chicken", "beef", "salmon", "shrimp", "tofu", "fish", "turkey", "pork", "egg"]):
                    categorized_groceries["Proteins"].append(str(ing))
                elif any(w in ing_lower for w in ["lemon", "garlic", "onion", "tomato", "spinach", "cucumber", "avocado", "herb", "lettuce", "pepper", "cilantro", "parsley", "zucchini"]):
                    categorized_groceries["Produce"].append(str(ing))
                elif any(w in ing_lower for w in ["salt", "black pepper", "cumin", "paprika", "oregano", "cinnamon"]):
                    categorized_groceries["Herbs & Seasonings"].append(str(ing))
                else:
                    categorized_groceries["Pantry & Dry Goods"].append(str(ing))

        # Filter empty lists
        plan_dict["consolidated_grocery_list"] = {k: v for k, v in categorized_groceries.items() if v}
        if not plan_dict["consolidated_grocery_list"]:
            plan_dict["consolidated_grocery_list"] = {"Pantry & Produce": ["All recipe ingredients listed in menu"]}
        ctx.state["final_meal_plan"] = plan_dict
        state_delta["final_meal_plan"] = plan_dict

    complete_plan = CompleteMealPlan(**plan_dict)
    meal_plan_message = _format_meal_plan_markdown(complete_plan)

    return Event(
        message=meal_plan_message,
        output=plan_dict,
        state=state_delta,
    )


# ---------------------------------------------------------------------------
# Stage 7: Human-in-the-Loop Adequacy Check Node (Bonus)
# ---------------------------------------------------------------------------
@node(name="human_adequacy_check", rerun_on_resume=True)
async def human_adequacy_check(
    ctx: Context, node_input: Any
) -> AsyncGenerator[Union[RequestInput, Event], None]:
    """Workflow step 7 (Bonus): Interactive Human-in-the-Loop adequacy check."""
    interrupt_key = "user_adequacy_evaluation"

    if interrupt_key not in ctx.resume_inputs:
        prompt_text = (
            "🍽️ Chef Review: We have generated your tailored meal plan! "
            "Is this response adequate and satisfying for your meal planning goals? "
            "(Reply 'yes' / 'adequate', or specify any adjustments you desire):"
        )
        yield RequestInput(interrupt_id=interrupt_key, message=prompt_text)
        return

    user_response = ctx.resume_inputs[interrupt_key]
    if isinstance(user_response, dict):
        response_str = str(user_response.get("response", user_response)).strip()
    else:
        response_str = str(user_response).strip()
    lower_resp = response_str.lower()

    is_adequate = any(
        ok in lower_resp
        for ok in ["yes", "adequate", "great", "perfect", "looks good", "approved", "love it"]
    )

    if is_adequate:
        actions = ["User confirmed adequacy. Final plan locked and ready for cooking."]
        status_msg = "✅ **Plan Approved:** Your meal plan is finalized and ready to cook! Bon Appetit!"
    else:
        actions = [f"Recorded adjustment notes from user: '{response_str}'"]
        status_msg = f"📝 **Adjustments Recorded:** Chef team has noted your feedback: '{response_str}'."

    feedback = HumanFeedback(
        is_adequate=is_adequate,
        user_feedback=response_str,
        refinement_actions_taken=actions,
    )

    feedback_dict = feedback.model_dump()
    ctx.state["human_feedback"] = feedback_dict

    yield Event(
        message=status_msg,
        output=feedback_dict,
        state={"human_feedback": feedback_dict},
    )


# ---------------------------------------------------------------------------
# Root Meal Planning Workflow Definition
# ---------------------------------------------------------------------------
def create_meal_planning_workflow(name: str = "recipe_agent") -> Workflow:
    """Build and return the complete ADK Meal Planning Workflow graph."""
    edges = [
        (START, research_user_request),
        (research_user_request, validate_user_request),
        (validate_user_request, refine_user_request),
        (refine_user_request, execute_recipe_sub_agent),
        (execute_recipe_sub_agent, execute_kitchen_assistant),
        (execute_kitchen_assistant, synthesize_head_chef_plan),
        (synthesize_head_chef_plan, human_adequacy_check),
    ]

    return Workflow(name=name, edges=edges)
