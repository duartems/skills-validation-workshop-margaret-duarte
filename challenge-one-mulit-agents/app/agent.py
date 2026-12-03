"""Root agent and App definition for recipe-agent.

Exposes:
- `root_agent`: The comprehensive ADK Meal Planning Workflow encompassing:
    1. Research stage
    2. Validation stage
    3. Refinement stage
    4. Recipe Sub-Agent stage
    5. Kitchen Assistant Sub-Agent stage (ingredient substitutions)
    6. Head Chef Synthesis stage
    7. Human-in-the-loop adequacy check (Bonus)
- `app`: The ADK App wrapper with ResumabilityConfig enabled for interactive HITL.
- `head_chef`: Standalone Head Chef agent with Recipe Sub-Agent and Kitchen Assistant as sub_agents.
"""

from dotenv import load_dotenv

# Load local environment variables (.env)
load_dotenv()

from google.adk.apps import App, ResumabilityConfig
from app.workflow import create_meal_planning_workflow
from app.sub_agents import (
    create_head_chef,
    create_recipe_agent,
    create_kitchen_assistant,
)

# 1. Instantiate root multi-agent workflow (named recipe_agent to match agents-cli-manifest.yaml)
root_agent = create_meal_planning_workflow(name="recipe_agent")

# 2. Expose individual sub-agents for direct reference
head_chef = create_head_chef()
recipe_sub_agent = create_recipe_agent()
kitchen_assistant = create_kitchen_assistant()

# 3. Expose ADK App with resumability enabled for Human-in-the-loop pauses
app = App(
    root_agent=root_agent,
    name="app",
    resumability_config=ResumabilityConfig(is_resumable=True),
)
