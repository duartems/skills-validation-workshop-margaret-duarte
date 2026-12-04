"""Simplified 3-Stage Meal Planning Workflow for recipe-agent.

Pipeline Architecture:
1. Stage 1: Multi-Agent Meal Plan Generation (`generate_meal_plan`)
   - Analyzes user request and coordinates recipe development, substitutions, and grocery consolidation.
   - Emits the complete, diner-ready meal plan and supermarket-aisle grocery list.
2. Stage 2: Human-in-the-Loop Adequacy Review (`human_adequacy_check`)
   - Uses native ADK `RequestInput` to pause execution and prompt the human diner for feedback.
   - Captures confirmation (`is_adequate=True`) or adjustment requests (`is_adequate=False`).
3. Stage 3: Recipe Regeneration & Finalization (`refine_or_finalize_plan`)
   - If `is_adequate=True`, finalizes and locks the meal plan.
   - If `is_adequate=False`, triggers the chef team to regenerate recipes per user feedback.
"""

import json
import re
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
)
from app.sub_agents import (
    create_kitchen_assistant,
    create_recipe_agent,
    create_root_recipe_agent,
)
from app.tools import estimate_recipe_nutrition, lookup_substitutes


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


def _extract_int(val: Any, default: int = 15) -> int:
    """Extract an integer from a string or number."""
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        match = re.search(r"\d+", val)
        if match:
            return int(match.group(0))
    return default


def _extract_list_of_strings(val: Any) -> List[str]:
    """Convert string or list into list of strings."""
    if isinstance(val, list):
        return [str(x).strip() for x in val if x]
    if isinstance(val, str):
        lines = [line.strip().lstrip("-*0123456789. ") for line in val.split("\n") if line.strip()]
        return [l for l in lines if l]
    return []


def _normalize_meal_plan_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize synoymous keys and data types into CompleteMealPlan schema."""
    norm: Dict[str, Any] = {}

    # Title
    norm["plan_title"] = (
        data.get("plan_title")
        or data.get("title")
        or data.get("menu_title")
        or data.get("name")
        or data.get("meal_plan_title")
        or "Customized Meal Plan"
    )

    # Overview
    norm["chef_overview"] = (
        data.get("chef_overview")
        or data.get("overview")
        or data.get("summary")
        or data.get("description")
        or data.get("intro")
        or data.get("introduction")
        or "Curated chef meal plan tailored to your preferences."
    )

    # Recipes
    raw_recipes = (
        data.get("recipes")
        or data.get("menu")
        or data.get("dishes")
        or data.get("meal_plan")
        or data.get("meals")
        or data.get("items")
        or []
    )
    if isinstance(raw_recipes, dict):
        raw_recipes = list(raw_recipes.values())

    recipes_list: List[Dict[str, Any]] = []
    if isinstance(raw_recipes, list):
        for idx, rec in enumerate(raw_recipes, 1):
            if isinstance(rec, dict):
                r_dict: Dict[str, Any] = {
                    "meal_slot": rec.get("meal_slot") or rec.get("slot") or rec.get("meal") or rec.get("day") or f"Meal {idx}",
                    "title": rec.get("title") or rec.get("name") or rec.get("dish_name") or rec.get("recipe_name") or f"Dish {idx}",
                    "description": rec.get("description") or rec.get("summary") or rec.get("overview") or "",
                    "prep_time_minutes": _extract_int(rec.get("prep_time_minutes") or rec.get("prep_time"), default=15),
                    "cook_time_minutes": _extract_int(rec.get("cook_time_minutes") or rec.get("cook_time"), default=20),
                    "servings": _extract_int(rec.get("servings") or rec.get("portions"), default=2),
                    "ingredients": _extract_list_of_strings(rec.get("ingredients") or rec.get("ingredient_list")),
                    "instructions": _extract_list_of_strings(rec.get("instructions") or rec.get("steps") or rec.get("directions")),
                    "nutrition_highlights": rec.get("nutrition_highlights") if isinstance(rec.get("nutrition_highlights"), dict) else {},
                }
                recipes_list.append(r_dict)
    norm["recipes"] = recipes_list

    # Substitutions
    raw_subs = (
        data.get("substitutions_matrix")
        or data.get("substitutions")
        or data.get("swaps")
        or data.get("substitution_items")
        or []
    )
    subs_list: List[Dict[str, Any]] = []
    if isinstance(raw_subs, list):
        for item in raw_subs:
            if isinstance(item, dict):
                s_dict: Dict[str, Any] = {
                    "original_ingredient": item.get("original_ingredient") or item.get("original") or item.get("ingredient") or "Ingredient",
                    "substitute": item.get("substitute") or item.get("alternative") or item.get("replacement") or "Alternative",
                    "ratio": str(item.get("ratio") or item.get("amount") or item.get("conversion") or "1:1"),
                    "dietary_benefit": str(item.get("dietary_benefit") or item.get("benefit") or item.get("reason") or ""),
                    "culinary_note": str(item.get("culinary_note") or item.get("note") or item.get("notes") or ""),
                }
                subs_list.append(s_dict)
    norm["substitutions_matrix"] = subs_list

    # Grocery List
    raw_groceries = (
        data.get("consolidated_grocery_list")
        or data.get("grocery_list")
        or data.get("groceries")
        or data.get("shopping_list")
        or {}
    )
    if isinstance(raw_groceries, dict):
        norm["consolidated_grocery_list"] = {
            str(k): _extract_list_of_strings(v) for k, v in raw_groceries.items()
        }
    elif isinstance(raw_groceries, list):
        norm["consolidated_grocery_list"] = {"Pantry & Produce": _extract_list_of_strings(raw_groceries)}
    else:
        norm["consolidated_grocery_list"] = {}

    # Timelines and hacks
    norm["culinary_timeline"] = _extract_list_of_strings(
        data.get("culinary_timeline") or data.get("timeline") or data.get("schedule")
    )
    norm["kitchen_hacks"] = _extract_list_of_strings(
        data.get("kitchen_hacks") or data.get("tips") or data.get("kitchen_tips") or data.get("hacks")
    )
    norm["closing_notes"] = str(
        data.get("closing_notes") or data.get("closing") or data.get("notes") or ""
    )

    return norm


def _coerce_model_dict(raw_value: Any, model_cls: Type[BaseModel]) -> Dict[str, Any]:
    """Normalize an agent output (dict, BaseModel, or JSON string) into a validated dict."""
    if isinstance(raw_value, BaseModel):
        return raw_value.model_dump()

    parsed_data: Optional[Dict[str, Any]] = None

    if isinstance(raw_value, dict):
        parsed_data = raw_value
    elif isinstance(raw_value, str):
        cleaned = raw_value.strip()

        # 1. Try markdown code block extraction (```json ... ```)
        json_matches = re.findall(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
        for candidate in json_matches:
            try:
                loaded = json.loads(candidate.strip())
                if isinstance(loaded, dict):
                    parsed_data = loaded
                    break
            except Exception:
                pass

        # 2. Try raw string as JSON
        if parsed_data is None:
            try:
                loaded = json.loads(cleaned)
                if isinstance(loaded, dict):
                    parsed_data = loaded
            except Exception:
                pass

        # 3. Try finding outermost JSON object `{ ... }`
        if parsed_data is None:
            start_idx = cleaned.find("{")
            end_idx = cleaned.rfind("}")
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                sub = cleaned[start_idx : end_idx + 1]
                try:
                    loaded = json.loads(sub)
                    if isinstance(loaded, dict):
                        parsed_data = loaded
                except Exception:
                    pass

        # 4. Fallback if no valid JSON dictionary was extractable
        if parsed_data is None:
            if model_cls == CompleteMealPlan:
                parsed_data = {
                    "plan_title": "Curated Meal Plan",
                    "chef_overview": cleaned,
                    "recipes": [],
                }
            else:
                parsed_data = {}

    if parsed_data is not None:
        if model_cls == CompleteMealPlan:
            normalized = _normalize_meal_plan_dict(parsed_data)
            return CompleteMealPlan(**normalized).model_dump()
        try:
            return model_cls(**parsed_data).model_dump()
        except Exception:
            # Resilient instantiation with defaults
            return model_cls().model_dump()

    raise ValueError(f"Cannot coerce {type(raw_value).__name__} into {model_cls.__name__}")


def _format_meal_plan_markdown(plan: CompleteMealPlan) -> str:
    """Format CompleteMealPlan into diner-ready Markdown."""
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
# Stage 1: Coordinated Multi-Agent Meal Plan Generation
# ---------------------------------------------------------------------------
@node(name="generate_meal_plan")
async def generate_meal_plan(ctx: Context, node_input: Any) -> Event:
    """Stage 1: Coordinates recipe research, substitutions, and chef synthesis."""
    user_query = extract_text_from_input(node_input)
    if not user_query:
        user_query = ctx.state.get("user_request", "3-day healthy dinner plan")
    ctx.state["user_request"] = user_query

    root_chef = create_root_recipe_agent()
    runner = InMemoryRunner(agent=root_chef, app_name="meal_planner_app")
    session = await runner.session_service.create_session(
        app_name="meal_planner_app",
        user_id="workflow_user",
        state={"user_request": user_query},
    )

    last_text = ""
    async for event in runner.run_async(
        user_id="workflow_user",
        session_id=session.id,
        new_message=types.Content(parts=[types.Part(text=user_query)]),
    ):
        if event.content and event.content.parts:
            texts = [p.text for p in event.content.parts if p.text]
            if texts:
                last_text = "\n".join(texts)

    updated_session = await runner.session_service.get_session(
        app_name="meal_planner_app",
        user_id="workflow_user",
        session_id=session.id,
    )
    stage_state = dict(updated_session.state) if updated_session else {}

    raw_output = stage_state.get("final_meal_plan") or last_text
    plan_dict = _coerce_model_dict(raw_output, CompleteMealPlan)

    # Ensure consolidated_grocery_list is populated
    grocery_list = plan_dict.get("consolidated_grocery_list") or {}
    has_items = any(bool(items) for items in grocery_list.values()) if isinstance(grocery_list, dict) else False
    if not has_items:
        categorized_groceries: Dict[str, List[str]] = {
            "Produce": [],
            "Proteins": [],
            "Pantry & Dry Goods": [],
            "Herbs & Seasonings": [],
        }
        for rec in plan_dict.get("recipes", []):
            for ing in rec.get("ingredients", []):
                ing_lower = str(ing).lower()
                if any(w in ing_lower for w in ["chicken", "beef", "salmon", "shrimp", "tofu", "fish", "turkey", "pork", "egg"]):
                    categorized_groceries["Proteins"].append(str(ing))
                elif any(w in ing_lower for w in ["lemon", "garlic", "onion", "tomato", "spinach", "cucumber", "avocado", "herb", "lettuce", "pepper"]):
                    categorized_groceries["Produce"].append(str(ing))
                elif any(w in ing_lower for w in ["salt", "pepper", "cumin", "paprika", "oregano"]):
                    categorized_groceries["Herbs & Seasonings"].append(str(ing))
                else:
                    categorized_groceries["Pantry & Dry Goods"].append(str(ing))
        plan_dict["consolidated_grocery_list"] = {k: v for k, v in categorized_groceries.items() if v}
        if not plan_dict["consolidated_grocery_list"]:
            plan_dict["consolidated_grocery_list"] = {"Pantry & Produce": ["All recipe ingredients listed in menu"]}

    # Calculate nutrition estimates per dish if not already present
    nutrition_records: Dict[str, Any] = {}
    for recipe in plan_dict.get("recipes", []):
        dish_name = recipe.get("title", "Meal")
        est = estimate_recipe_nutrition(
            recipe_name=dish_name,
            ingredients=recipe.get("ingredients", []),
            servings=recipe.get("servings", 2),
        )
        per_serving = est["data"]["per_serving"]
        nutrition_records[dish_name] = per_serving
        if not recipe.get("nutrition_highlights"):
            recipe["nutrition_highlights"] = {
                "Calories": per_serving["calories"],
                "Protein": per_serving["protein"],
                "Carbohydrates": per_serving["carbohydrates"],
                "Healthy Fats": per_serving["dietary_fat"],
            }

    complete_plan = CompleteMealPlan(**plan_dict)
    ctx.state["final_meal_plan"] = plan_dict
    ctx.state["nutrition_records"] = nutrition_records

    meal_plan_message = _format_meal_plan_markdown(complete_plan)
    state_delta = {
        "user_request": user_query,
        "final_meal_plan": plan_dict,
        "nutrition_records": nutrition_records,
    }

    return Event(
        message=meal_plan_message,
        output=plan_dict,
        state=state_delta,
    )


# ---------------------------------------------------------------------------
# Stage 2: Human-in-the-Loop Adequacy Review Node
# ---------------------------------------------------------------------------
@node(name="human_adequacy_check", rerun_on_resume=True)
async def human_adequacy_check(
    ctx: Context, node_input: Any
) -> AsyncGenerator[Union[RequestInput, Event], None]:
    """Stage 2: Prompts human diner for adequacy confirmation; captures feedback."""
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
        actions = ["User confirmed adequacy. Proceeding to finalize plan."]
        status_msg = "✅ **Feedback Received:** Plan approved by diner."
    else:
        actions = [f"Recorded adjustment notes from user: '{response_str}'"]
        status_msg = f"📝 **Adjustments Requested:** '{response_str}'. Initiating recipe regeneration..."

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
# Stage 3: Recipe Regeneration or Plan Finalization Node
# ---------------------------------------------------------------------------
@node(name="refine_or_finalize_plan")
async def refine_or_finalize_plan(ctx: Context, node_input: Any) -> Event:
    """Stage 3: Regenerates recipes if is_adequate=False, or finalizes plan if is_adequate=True."""
    feedback_dict = ctx.state.get("human_feedback") or {}
    is_adequate = feedback_dict.get("is_adequate", True)
    user_feedback = feedback_dict.get("user_feedback", "")
    current_plan = ctx.state.get("final_meal_plan") or {}
    orig_query = ctx.state.get("user_request", "healthy meal plan")

    if is_adequate:
        final_message = (
            "🎉 **Plan Locked & Approved!**\n\n"
            "Your meal plan is fully finalized and ready for the kitchen. "
            "Enjoy cooking your delicious, tailored meals! Bon Appetit!"
        )
        return Event(
            message=final_message,
            output=current_plan,
            state={"final_meal_plan": current_plan},
        )

    # If is_adequate is False, regenerate recipes incorporating user feedback
    refine_prompt = (
        f"The user reviewed the previously generated meal plan and requested the following modifications:\n"
        f"USER FEEDBACK: \"{user_feedback}\"\n\n"
        f"ORIGINAL REQUEST: \"{orig_query}\"\n"
        f"PREVIOUS OVERVIEW: {current_plan.get('chef_overview', '')}\n"
        f"PREVIOUS DISHES: {[r.get('title') for r in current_plan.get('recipes', [])]}\n\n"
        f"Please regenerate and refine the meal plan and recipes to satisfy the user's feedback while preserving valid dietary constraints. "
        f"Provide the complete updated meal plan in structured JSON format."
    )

    root_chef = create_root_recipe_agent()
    runner = InMemoryRunner(agent=root_chef, app_name="meal_planner_app")
    session = await runner.session_service.create_session(
        app_name="meal_planner_app",
        user_id="workflow_user",
        state={
            "user_request": refine_prompt,
            "previous_plan": current_plan,
            "user_feedback": user_feedback,
        },
    )

    last_text = ""
    async for event in runner.run_async(
        user_id="workflow_user",
        session_id=session.id,
        new_message=types.Content(parts=[types.Part(text=refine_prompt)]),
    ):
        if event.content and event.content.parts:
            texts = [p.text for p in event.content.parts if p.text]
            if texts:
                last_text = "\n".join(texts)

    updated_session = await runner.session_service.get_session(
        app_name="meal_planner_app",
        user_id="workflow_user",
        session_id=session.id,
    )
    stage_state = dict(updated_session.state) if updated_session else {}

    raw_output = stage_state.get("final_meal_plan") or last_text
    plan_dict = _coerce_model_dict(raw_output, CompleteMealPlan)

    # Ensure consolidated_grocery_list is populated
    grocery_list = plan_dict.get("consolidated_grocery_list") or {}
    has_items = any(bool(items) for items in grocery_list.values()) if isinstance(grocery_list, dict) else False
    if not has_items:
        categorized_groceries: Dict[str, List[str]] = {
            "Produce": [],
            "Proteins": [],
            "Pantry & Dry Goods": [],
            "Herbs & Seasonings": [],
        }
        for rec in plan_dict.get("recipes", []):
            for ing in rec.get("ingredients", []):
                ing_lower = str(ing).lower()
                if any(w in ing_lower for w in ["chicken", "beef", "salmon", "shrimp", "tofu", "fish", "turkey", "pork", "egg"]):
                    categorized_groceries["Proteins"].append(str(ing))
                elif any(w in ing_lower for w in ["lemon", "garlic", "onion", "tomato", "spinach", "cucumber", "avocado", "herb", "lettuce", "pepper"]):
                    categorized_groceries["Produce"].append(str(ing))
                elif any(w in ing_lower for w in ["salt", "pepper", "cumin", "paprika", "oregano"]):
                    categorized_groceries["Herbs & Seasonings"].append(str(ing))
                else:
                    categorized_groceries["Pantry & Dry Goods"].append(str(ing))
        plan_dict["consolidated_grocery_list"] = {k: v for k, v in categorized_groceries.items() if v}
        if not plan_dict["consolidated_grocery_list"]:
            plan_dict["consolidated_grocery_list"] = {"Pantry & Produce": ["All recipe ingredients listed in menu"]}

    # Calculate nutrition estimates per dish for regenerated recipes
    nutrition_records: Dict[str, Any] = {}
    for recipe in plan_dict.get("recipes", []):
        dish_name = recipe.get("title", "Meal")
        est = estimate_recipe_nutrition(
            recipe_name=dish_name,
            ingredients=recipe.get("ingredients", []),
            servings=recipe.get("servings", 2),
        )
        per_serving = est["data"]["per_serving"]
        nutrition_records[dish_name] = per_serving
        if not recipe.get("nutrition_highlights"):
            recipe["nutrition_highlights"] = {
                "Calories": per_serving["calories"],
                "Protein": per_serving["protein"],
                "Carbohydrates": per_serving["carbohydrates"],
                "Healthy Fats": per_serving["dietary_fat"],
            }

    complete_plan = CompleteMealPlan(**plan_dict)
    actions = feedback_dict.get("refinement_actions_taken", [])
    actions.append(f"Regenerated recipes and consolidated grocery list based on feedback: '{user_feedback}'")
    feedback_dict["refinement_actions_taken"] = actions

    ctx.state["final_meal_plan"] = plan_dict
    ctx.state["nutrition_records"] = nutrition_records
    ctx.state["human_feedback"] = feedback_dict

    regen_markdown = (
        f"🔄 **Regenerated Meal Plan (Refined per your feedback: \"{user_feedback}\")**\n\n"
        + _format_meal_plan_markdown(complete_plan)
    )

    return Event(
        message=regen_markdown,
        output=plan_dict,
        state={
            "final_meal_plan": plan_dict,
            "nutrition_records": nutrition_records,
            "human_feedback": feedback_dict,
        },
    )


# ---------------------------------------------------------------------------
# Root Meal Planning Workflow Definition
# ---------------------------------------------------------------------------
def create_meal_planning_workflow(name: str = "recipe_agent") -> Workflow:
    """Build and return the 3-step (Generation -> HITL Review -> Refinement/Finalization) Workflow."""
    edges = [
        (START, generate_meal_plan),
        (generate_meal_plan, human_adequacy_check),
        (human_adequacy_check, refine_or_finalize_plan),
    ]
    return Workflow(name=name, edges=edges)
