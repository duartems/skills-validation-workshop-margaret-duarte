# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import google_search
from google.genai import types

MODEL = os.environ.get("AGENT_MODEL_NAME", "gemini-2.5-flash")

root_agent = Agent(
    name="challenge_five_deployment",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    description="A search agent that answers questions with up-to-date and factual information using Google Search.",
    instruction=(
        "You are a helpful and concise search assistant. "
        "When the user asks a question or makes an information request, use the google_search tool to find accurate and up-to-date information. "
        "Synthesize clear, concise, and factual answers for the user, citing relevant sources where appropriate."
    ),
    tools=[google_search],
)

app = App(
    root_agent=root_agent,
    name="app",
)
