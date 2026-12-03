"""Interactive Runner and Demonstration for Meal Planning Multi-Agent System.

Executes the 7-stage multi-agent workflow and outputs ONLY the clean Final Meal Plan
to the user, followed by the interactive Human-in-the-Loop adequacy check.

Usage:
  python run_demo.py                  # Interactive
  python run_demo.py --auto           # Automated approval
  python run_demo.py --verbose        # Show detailed internal session state diagnostics
"""

import sys
import asyncio
from typing import Optional
from google.genai import types
from google.adk.runners import InMemoryRunner

from app.agent import app


def print_banner(text: str, char: str = "="):
    print("\n" + char * 70)
    print(f" {text}")
    print(char * 70)


def print_section(title: str):
    print(f"\n▶ \033[1;36m{title}\033[0m")


async def run_meal_planner_demo(
    user_query: Optional[str] = None,
    auto_approve: bool = False,
    verbose: bool = False
):
    default_query = "I want a 3-day gluten-free and dairy-free Mediterranean dinner plan for 2 people under 30 minutes with high protein."
    if not user_query:
        if auto_approve:
            user_query = default_query
        else:
            print_banner("MEAL PLANNING MULTI-AGENT SYSTEM")
            print("Enter your meal planning request (or press ENTER for default):")
            print(f"Default: '{default_query}'")
            try:
                inp = input("\nYour request: ").strip()
                user_query = inp if inp else default_query
            except (EOFError, KeyboardInterrupt):
                user_query = default_query

    print(f"\n👨‍🍳 Request: \"{user_query}\"")
    print("⏳ Crafting meal plan across research, validation, recipe & kitchen sub-agents...\n")
    
    runner = InMemoryRunner(app=app)
    user_id = "chef_guest_user"
    session = await runner.session_service.create_session(app_name=app.name, user_id=user_id)
    content = types.Content(parts=[types.Part(text=user_query)])

    hitl_paused = False
    captured_inv_id = None
    hitl_prompt_message = ""

    # Run workflow stages until Human-in-the-Loop pause
    async for event in runner.run_async(user_id=user_id, session_id=session.id, new_message=content):
        if event.invocation_id:
            captured_inv_id = event.invocation_id
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.function_call and part.function_call.name == "adk_request_input":
                    hitl_paused = True
                    hitl_prompt_message = part.function_call.args.get(
                        "message",
                        "Is this plan adequate for your goals?"
                    )
                elif part.text:
                    print(part.text.strip() + "\n")

    # Optional internal state diagnostics (only shown if --verbose is passed)
    if verbose:
        session_snapshot = await runner.session_service.get_session(
            app_name=app.name, user_id=user_id, session_id=session.id
        )
        state = session_snapshot.state
        print_banner("INTERNAL SESSION STATE DIAGNOSTICS (--verbose)", char="-")
        if "research_insights" in state:
            r = state["research_insights"]
            print_section("Stage 1: Research Insights")
            print(f"  • Cuisine: {r.get('detected_cuisine')} | Focus: {r.get('nutritional_focus')}")
        if "validation_result" in state:
            v = state["validation_result"]
            print_section("Stage 2: Validation Result")
            print(f"  • Valid: {v.get('is_valid')} | Allergen Check: {v.get('allergen_safety_check')}")
        if "refined_request" in state:
            rf = state["refined_request"]
            print_section("Stage 3: Refined Request")
            print(f"  • Goal: {rf.get('goal_statement')} | Portions: {rf.get('servings')}")

    # Human-in-the-Loop Adequacy Review
    if hitl_paused:
        print_banner("HUMAN-IN-THE-LOOP ADEQUACY CHECK", char="-")
        print(f"💬 {hitl_prompt_message}\n")
        
        if auto_approve:
            user_decision = "yes, adequate"
            print(f"Your reply: {user_decision}\n")
        else:
            try:
                user_decision = input("Your reply (e.g. 'yes' / 'looks great' / custom feedback): ").strip()
                if not user_decision:
                    user_decision = "yes, adequate"
            except (EOFError, KeyboardInterrupt):
                user_decision = "yes, adequate"

        response_msg = types.Content(parts=[types.Part(
            function_response=types.FunctionResponse(
                name="adk_request_input",
                id="user_adequacy_evaluation",
                response={"response": user_decision}
            )
        )])

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            invocation_id=captured_inv_id,
            new_message=response_msg
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        print(part.text.strip() + "\n")


def main():
    auto = "--auto" in sys.argv
    verbose = "--verbose" in sys.argv
    query = None
    for arg in sys.argv[1:]:
        if not arg.startswith("--"):
            query = arg
            break
    asyncio.run(run_meal_planner_demo(user_query=query, auto_approve=auto, verbose=verbose))


if __name__ == "__main__":
    main()
