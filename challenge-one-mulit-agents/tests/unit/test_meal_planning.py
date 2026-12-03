"""Unit tests for Meal Planning Multi-Agent System in recipe-agent."""

import unittest
from google.genai import types
from google.adk.runners import InMemoryRunner

from app.agent import app, recipe_sub_agent
from app.tools import (
    lookup_substitutes,
    estimate_recipe_nutrition,
    analyze_pantry_overlap,
)
from google.adk.tools import google_search


class TestMealPlanningSystem(unittest.IsolatedAsyncioTestCase):
    """Test suite verifying multi-agent workflow, session state passing, and HITL."""

    def test_recipe_agent_has_google_search_tool(self):
        """Verify the Recipe Sub-Agent incorporates the Google Search tool."""
        self.assertIsNotNone(recipe_sub_agent)
        self.assertEqual(recipe_sub_agent.name, "recipe_sub_agent")
        
        # Check that google_search is present in the agent's tools
        tool_names = []
        for t in recipe_sub_agent.tools:
            if hasattr(t, "name"):
                tool_names.append(t.name)
            elif hasattr(t, "__name__"):
                tool_names.append(t.__name__)
            else:
                tool_names.append(str(t))
                
        self.assertTrue(
            any("google_search" in name.lower() for name in tool_names),
            f"Expected google_search in recipe_sub_agent tools, got: {tool_names}"
        )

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
            servings=2
        )
        self.assertEqual(nutr_res["status"], "success")
        per_serving = nutr_res["data"]["per_serving"]
        self.assertIn("calories", per_serving)
        self.assertIn("protein", per_serving)

        # 3. Test analyze_pantry_overlap
        pantry_res = analyze_pantry_overlap(
            pantry_items=["olive oil", "garlic", "quinoa"],
            recipe_ingredients=["1 cup quinoa", "2 cloves garlic", "1 lb chicken breast", "2 tbsp olive oil"]
        )
        self.assertEqual(pantry_res["status"], "success")
        analysis = pantry_res["pantry_analysis"]
        self.assertTrue(len(analysis["already_in_pantry"]) >= 2)

    async def test_full_workflow_state_passing_and_hitl(self):
        """Test the end-to-end workflow execution, state passing, and human-in-the-loop pause/resume."""
        runner = InMemoryRunner(app=app)
        user_id = "test_foodie_user"
        session = await runner.session_service.create_session(
            app_name=app.name,
            user_id=user_id
        )

        user_query = "I want a 3-day gluten-free and dairy-free Mediterranean dinner plan for 2 people under 30 minutes."
        content = types.Content(parts=[types.Part(text=user_query)])

        # Run Phase 1: Workflow executes research -> validate -> refine -> recipes -> substitutions -> head chef -> HITL pause
        hitl_interrupted = False
        captured_invocation_id = None

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            new_message=content
        ):
            if event.invocation_id:
                captured_invocation_id = event.invocation_id
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call and part.function_call.name == "adk_request_input":
                        hitl_interrupted = True
                        self.assertEqual(part.function_call.id, "user_adequacy_evaluation")

        self.assertTrue(hitl_interrupted, "Workflow should have paused for Human-in-the-Loop review")
        self.assertIsNotNone(captured_invocation_id)

        # Inspect session state after the first execution phase
        current_session = await runner.session_service.get_session(
            app_name=app.name,
            user_id=user_id,
            session_id=session.id
        )
        state = current_session.state

        # Verify state was passed and recorded at each step
        self.assertIn("user_request", state)
        self.assertIn("research_insights", state)
        self.assertIn("validation_result", state)
        self.assertIn("refined_request", state)
        self.assertIn("recipe_plan", state)
        self.assertIn("substitutes_and_tips", state)
        self.assertIn("final_meal_plan", state)

        # Check research insights
        insights = state["research_insights"]
        self.assertIn("mediterranean", insights["detected_cuisine"].lower())
        tags_lower = " ".join(insights["dietary_tags"]).lower()
        self.assertIn("gluten", tags_lower)
        self.assertIn("dairy", tags_lower)

        # Check validation result
        validation = state["validation_result"]
        self.assertTrue(validation["is_valid"])

        # Check recipes generated by Recipe Sub-Agent
        recipe_plan = state["recipe_plan"]
        self.assertEqual(len(recipe_plan["recipes"]), 3)

        # Check substitutions generated by Kitchen Assistant
        sub_report = state["substitutes_and_tips"]
        self.assertTrue(len(sub_report["substitutions"]) > 0)

        # Check final meal plan synthesized by Head Chef
        final_plan = state["final_meal_plan"]
        self.assertTrue(bool(final_plan["plan_title"]))
        self.assertEqual(len(final_plan["recipes"]), 3)
        self.assertTrue(len(final_plan["consolidated_grocery_list"]) > 0)

        # Run Phase 2: Resume workflow with human feedback (Bonus Requirement)
        human_response_msg = types.Content(parts=[types.Part(
            function_response=types.FunctionResponse(
                name="adk_request_input",
                id="user_adequacy_evaluation",
                response={"response": "Yes, this plan is completely adequate and delicious!"}
            )
        )])

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            invocation_id=captured_invocation_id,
            new_message=human_response_msg
        ):
            pass

        # Verify resumed session state now includes human feedback
        updated_session = await runner.session_service.get_session(
            app_name=app.name,
            user_id=user_id,
            session_id=session.id
        )
        final_state = updated_session.state
        self.assertIn("human_feedback", final_state)
        feedback = final_state["human_feedback"]
        self.assertTrue(feedback["is_adequate"])
        self.assertIn("adequate", feedback["user_feedback"].lower())


if __name__ == "__main__":
    unittest.main()
