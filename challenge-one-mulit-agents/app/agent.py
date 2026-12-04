"""Root agent, sub-agents, Workflow orchestration, and App definitions for recipe-agent.

Exposes:
- `root_agent`: The primary Workflow graph (`meal_planning_workflow`) for seamless multi-agent execution & HITL prompts.
- `recipe_agent`: The Gemini-powered LlmAgent Executive Chef configured with genuine sub_agents (`recipe_sub_agent`, `kitchen_assistant`).
- `recipe_sub_agent`: Specialist culinary developer with Google Search grounding.
- `kitchen_assistant`: Specialist sous-chef for ingredient substitutions and pantry efficiency.
- `app`: The ADK App wrapper with ResumabilityConfig enabled.
"""

from dotenv import load_dotenv

# Load local environment variables (.env)
load_dotenv()

from google.adk.apps import App, ResumabilityConfig
from app.workflow import create_meal_planning_workflow
from app.sub_agents import (
    create_root_recipe_agent,
    create_recipe_agent,
    create_kitchen_assistant,
)

# 1. Instantiate specialized sub-agents
recipe_sub_agent = create_recipe_agent()
kitchen_assistant = create_kitchen_assistant()

# 2. Instantiate Root Executive Chef LlmAgent with genuine sub-agents
recipe_agent = create_root_recipe_agent(name="recipe_agent_coordinator")

# 3. Instantiate primary Workflow matching agents-cli-manifest.yaml ('recipe_agent')
meal_planning_workflow = create_meal_planning_workflow(name="recipe_agent")
root_agent = meal_planning_workflow
workflow = meal_planning_workflow

# 4. Expose ADK App with ResumabilityConfig enabled for Human-in-the-Loop review
app = App(
    root_agent=root_agent,
    name="app",
    resumability_config=ResumabilityConfig(is_resumable=True),
)
