#!/usr/bin/env python3
"""Smoke test script for testing reference_agent retrieval."""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

from garden_advisor.agent import reference_agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

async def main():
    print("[*] Running smoke test for reference_agent...")
    session_service = InMemorySessionService()
    session = await session_service.create_session(user_id="test_user", app_name="garden_advisor")
    runner = Runner(agent=reference_agent, session_service=session_service, app_name="garden_advisor")

    query = "What are the recommended planting depths and spacing rules for seed starting according to the guides?"
    print(f"[*] Query: '{query}'\n")

    message = types.Content(role="user", parts=[types.Part.from_text(text=query)])
    async for event in runner.run_async(new_message=message, user_id="test_user", session_id=session.id):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    print("Agent Response:\n", part.text)

if __name__ == "__main__":
    asyncio.run(main())
