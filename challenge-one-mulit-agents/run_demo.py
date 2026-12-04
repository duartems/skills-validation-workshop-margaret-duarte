"""Interactive Runner and Demonstration for Meal Planning Multi-Agent System.

Executes the 3-stage multi-agent workflow:
1. Stage 1: Initial meal plan generation via coordinated sub-agents.
2. Stage 2: Human-in-the-Loop adequacy check (pauses for feedback).
3. Stage 3: Decision logic (plan locking on approval, or automated recipe regeneration on feedback).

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

from app.agent import app, root_agent, recipe_agent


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
        if "user_request" in state:
            print_section("User Request in State")
            print(f"  • {state['user_request']}")
        if "final_meal_plan" in state:
            p = state["final_meal_plan"]
            print_section("Final Meal Plan Generated")
            print(f"  • Title: {p.get('plan_title')}")
            print(f"  • Recipes Count: {len(p.get('recipes', []))}")
            print(f"  • Grocery Aisles: {list((p.get('consolidated_grocery_list') or {}).keys())}")
        if "nutrition_records" in state:
            print_section("Macronutrient Estimates")
            for dish, macros in state["nutrition_records"].items():
                print(f"  • {dish}: {macros}")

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
