"""Unit tests for Meal Planning Multi-Agent System in recipe-agent."""

import json
import unittest
from google.adk.agents import Agent, LlmAgent
from google.adk.tools import google_search
from google.adk.workflow import Workflow

from app.agent import (
    app,
    kitchen_assistant,
    meal_planning_workflow,
    recipe_agent,
    recipe_sub_agent,
    root_agent,
    workflow,
)
from app.models import CompleteMealPlan, HumanFeedback, RecipePlan
from app.tools import (
    analyze_pantry_overlap,
    estimate_recipe_nutrition,
    lookup_substitutes,
)
from app.workflow import _coerce_model_dict, refine_or_finalize_plan


class TestMealPlanningSystem(unittest.IsolatedAsyncioTestCase):
    """Test suite verifying root agent, sub-agents, workflow orchestration, and tools."""

    def test_human_feedback_model_and_aliases(self):
        """Verify HumanFeedback handles both standard fields and aliases like is_adequete."""
        hf1 = HumanFeedback(is_adequate=True, user_feedback="looks great")
        self.assertTrue(hf1.is_adequate)
        self.assertEqual(hf1.user_feedback, "looks great")

        # Test alias is_adequete and feedback
        hf2 = HumanFeedback.model_validate({"is_adequete": False, "feedback": "swap salmon for chicken"})
        self.assertFalse(hf2.is_adequate)
        self.assertEqual(hf2.user_feedback, "swap salmon for chicken")

    def test_coerce_complete_meal_plan_synonyms_and_types(self):
        """Verify _coerce_model_dict normalizes synonym keys and coercible types into CompleteMealPlan."""
        # Simulated LLM output with synonymous keys and string prep/cook times
        llm_output_synonyms = {
            "title": "3-Day High-Protein Mediterranean Plan",
            "overview": "A wholesome meal plan focused on fresh herbs and lean proteins.",
            "dishes": [
                {
                    "slot": "Day 1 Dinner",
                    "dish_name": "Mediterranean Lemon Salmon",
                    "description": "Pan-seared salmon with asparagus",
                    "prep_time": "15 min",
                    "cook_time": "20 mins",
                    "servings": "2",
                    "ingredient_list": ["salmon fillet", "lemon", "asparagus", "olive oil"],
                    "steps": ["Season salmon", "Sear in pan for 4 mins each side"],
                }
            ],
            "substitutions": [
                {
                    "ingredient": "heavy cream",
                    "alternative": "coconut cream",
                    "ratio": "1:1",
                    "reason": "dairy-free",
                }
            ],
            "grocery_list": {
                "Produce": ["lemon", "asparagus"],
                "Proteins": ["salmon fillet"],
            },
            "timeline": ["Day 1: Prep lemon marinade"],
            "tips": ["Sear on high heat for crispy skin"],
        }

        # Test markdown-wrapped string with synonyms
        md_text = f"```json\n{json.dumps(llm_output_synonyms)}\n```"
        result = _coerce_model_dict(md_text, CompleteMealPlan)

        self.assertEqual(result["plan_title"], "3-Day High-Protein Mediterranean Plan")
        self.assertEqual(result["chef_overview"], "A wholesome meal plan focused on fresh herbs and lean proteins.")
        self.assertEqual(len(result["recipes"]), 1)
        self.assertEqual(result["recipes"][0]["title"], "Mediterranean Lemon Salmon")
        self.assertEqual(result["recipes"][0]["prep_time_minutes"], 15)
        self.assertEqual(result["recipes"][0]["cook_time_minutes"], 20)
        self.assertEqual(result["recipes"][0]["servings"], 2)
        self.assertEqual(len(result["substitutions_matrix"]), 1)
        self.assertEqual(result["substitutions_matrix"][0]["substitute"], "coconut cream")
        self.assertIn("Produce", result["consolidated_grocery_list"])

    def test_recipe_agent_search_and_schema_compatibility(self):
        """Verify recipe_sub_agent uses google_search without output_schema to avoid Gemini 400 error."""
        self.assertIsNotNone(recipe_sub_agent)
        self.assertEqual(recipe_sub_agent.name, "recipe_sub_agent")
        # google_search must be present
        recipe_tools = [getattr(t, "name", getattr(t, "__name__", str(t))) for t in recipe_sub_agent.tools]
        self.assertTrue(
            any("google_search" in name.lower() for name in recipe_tools),
            f"Expected google_search in recipe_sub_agent tools, got: {recipe_tools}",
        )
        # output_schema must be None so that Gemini controlled generation conflict is avoided
        self.assertIsNone(
            recipe_sub_agent.output_schema,
            "recipe_sub_agent must not set output_schema when using google_search tool (Gemini 400 conflict)",
        )

    def test_coerce_model_dict_handles_json_formats(self):
        """Verify _coerce_model_dict correctly parses raw JSON, markdown JSON, and embedded text."""
        valid_json = {
            "recipes": [
                {
                    "meal_slot": "Day 1 Dinner",
                    "title": "Lemon Herb Grilled Chicken",
                    "description": "Zesty and tender chicken breast with fresh oregano",
                    "prep_time_minutes": 10,
                    "cook_time_minutes": 15,
                    "servings": 2,
                    "ingredients": ["1 lb chicken breast", "2 tbsp olive oil", "1 lemon"],
                    "instructions": ["Marinate chicken", "Grill for 6-8 mins each side"],
                    "nutrition_highlights": {"Calories": "350 kcal", "Protein": "40g"},
                }
            ],
            "prep_order_strategy": "Prep marinade ahead",
            "total_prep_efficiency_score": "High",
        }

        # 1. Plain dictionary
        d1 = _coerce_model_dict(valid_json, RecipePlan)
        self.assertEqual(len(d1["recipes"]), 1)
        self.assertEqual(d1["recipes"][0]["title"], "Lemon Herb Grilled Chicken")

        # 2. Markdown fenced JSON string
        md_json = f"```json\n{json.dumps(valid_json)}\n```"
        d2 = _coerce_model_dict(md_json, RecipePlan)
        self.assertEqual(len(d2["recipes"]), 1)

        # 3. Text with surrounding preamble/postamble
        text_wrapped = f"Here is the generated recipe plan based on Google Search:\n\n```json\n{json.dumps(valid_json)}\n```\nEnjoy cooking!"
        d3 = _coerce_model_dict(text_wrapped, RecipePlan)
        self.assertEqual(len(d3["recipes"]), 1)

    def test_root_llm_agent_with_genuine_sub_agents(self):
        """Verify recipe_agent is an LlmAgent instance with genuine sub-agents."""
        self.assertIsNotNone(recipe_agent)
        self.assertIsInstance(recipe_agent, (Agent, LlmAgent))
        self.assertEqual(recipe_agent.name, "recipe_agent_coordinator")

        # Verify genuine sub_agents are configured on the root LLM coordinator
        sub_agent_names = [sa.name for sa in recipe_agent.sub_agents]
        self.assertIn("recipe_sub_agent", sub_agent_names)
        self.assertIn("kitchen_assistant", sub_agent_names)

        # Verify tools on coordinator
        tool_names = [getattr(t, "name", getattr(t, "__name__", str(t))) for t in recipe_agent.tools]
        self.assertTrue(any("lookup_substitutes" in n for n in tool_names))
        self.assertTrue(any("estimate_recipe_nutrition" in n for n in tool_names))

    def test_workflow_orchestration_and_app_structure(self):
        """Verify workflow is an ADK Workflow root on App to ensure HITL prompts."""
        self.assertIsNotNone(meal_planning_workflow)
        self.assertIsInstance(meal_planning_workflow, Workflow)
        self.assertIs(workflow, meal_planning_workflow)
        self.assertIs(root_agent, meal_planning_workflow)
        self.assertEqual(meal_planning_workflow.name, "recipe_agent")

        # Verify App root_agent is the workflow (enabling native HITL pause)
        self.assertEqual(app.root_agent, meal_planning_workflow)

        # Verify workflow contains the 3 execution stages
        node_names = set()
        for src, dst in meal_planning_workflow.edges:
            if hasattr(src, "name"):
                node_names.add(src.name)
            if hasattr(dst, "name"):
                node_names.add(dst.name)
        self.assertIn("generate_meal_plan", node_names)
        self.assertIn("human_adequacy_check", node_names)
        self.assertIn("refine_or_finalize_plan", node_names)

    def test_specialized_sub_agents(self):
        """Verify sub-agents are properly configured with their respective tools."""
        # 1. Recipe Sub-Agent
        self.assertIsNotNone(recipe_sub_agent)
        self.assertEqual(recipe_sub_agent.name, "recipe_sub_agent")
        recipe_tools = [getattr(t, "name", getattr(t, "__name__", str(t))) for t in recipe_sub_agent.tools]
        self.assertTrue(any("google_search" in name.lower() for name in recipe_tools))

        # 2. Kitchen Assistant
        self.assertIsNotNone(kitchen_assistant)
        self.assertEqual(kitchen_assistant.name, "kitchen_assistant")
        ka_tools = [getattr(t, "name", getattr(t, "__name__", str(t))) for t in kitchen_assistant.tools]
        self.assertTrue(any("lookup_substitutes" in n for n in ka_tools))
        self.assertTrue(any("analyze_pantry_overlap" in n for n in ka_tools))

    async def test_tools_functionality(self):
        """Test substitution, nutrition estimation, and pantry analysis tools."""
        # 1. Test lookup_substitutes
        sub_res = lookup_substitutes("heavy cream", dietary_restriction="dairy-free")
        self.assertEqual(sub_res["status"], "success")
        self.assertTrue(len(sub_res["found_substitutions"]) > 0)
        first_sub = sub_res["found_substitutions"][0]
        self.assertIn("coconut milk", first_sub["substitute"].lower())

        # 2. Test estimate_recipe_nutrition
        nutr_res = estimate_recipe_nutrition(
            "Grilled Chicken & Quinoa",
            ["chicken breast", "quinoa", "olive oil", "spinach"],
            servings=2,
        )
        self.assertEqual(nutr_res["status"], "success")
        per_serving = nutr_res["data"]["per_serving"]
        self.assertIn("calories", per_serving)
        self.assertIn("protein", per_serving)

        # 3. Test analyze_pantry_overlap
        pantry_res = analyze_pantry_overlap(
            pantry_items=["olive oil", "garlic", "quinoa"],
            recipe_ingredients=["1 cup quinoa", "2 cloves garlic", "1 lb chicken breast", "2 tbsp olive oil"],
        )
        self.assertEqual(pantry_res["status"], "success")
        analysis = pantry_res["pantry_analysis"]
        self.assertTrue(len(analysis["already_in_pantry"]) >= 2)


if __name__ == "__main__":
    unittest.main()
