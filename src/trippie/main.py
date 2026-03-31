"""
main.py — Trippie AI Entry Point

Production-grade entry point with:
- AgentOps observability initialized FIRST
- Structured logging
- Environment validation
- API server integration point
"""
from __future__ import annotations

import os
import uuid
import asyncio
import structlog
from dotenv import load_dotenv

load_dotenv()

# ── AgentOps MUST be initialized before any crew or flow ─────────────────────
import agentops
# agentops.init(
#     api_key=os.getenv("AGENTOPS_API_KEY"),
#     tags=["trippie", "production", os.getenv("ENV", "development")],
# )

from .flow import TrippieFlow
from .state.models import TravelState

log = structlog.get_logger()


def run_flow(
    user_input: str,
    messages: list[dict],
    state_dict: dict | None = None,
) -> TravelState:
    """
    Run the TrippieFlow for one user message turn.

    Args:
        user_input: Latest message from the user
        messages: Full conversation history
        state_dict: Existing state dict (None for first message)

    Returns:
        Updated TravelState with chat_response and suggestions populated
    """
    session_id = str(uuid.uuid4())
    log.info("flow.start", session=session_id, input_preview=user_input[:60])

    # ── Build or restore state ────────────────────────────────────────────────
    if state_dict:
        state = TravelState(**state_dict)
    else:
        state = TravelState()

    state.user_input = user_input
    state.messages = messages

    # ── Determine initial route ───────────────────────────────────────────────
    is_first_message = len(messages) <= 1
    if is_first_message:
        state.current_step = "clarify_init"

    # ── Run the flow ──────────────────────────────────────────────────────────
    flow = TrippieFlow()

    try:
        flow.kickoff(inputs=state.to_crew_inputs())
        final_state = flow.state
        log.info("flow.complete", session=session_id,
                 step=final_state.current_step,
                 has_itinerary=final_state.has_itinerary,
                 suggestions_count=len(final_state.suggestions))
        return final_state

    except Exception as e:
        log.error("flow.failed", session=session_id, error=str(e))
        state.chat_response = "Something went wrong on my end. Could you try that again?"
        state.suggestions = ["Try again", "Start over", "Contact support"]
        return state


async def run_flow_async(
    user_input: str,
    messages: list[dict],
    state_dict: dict | None = None,
) -> TravelState:
    """Async version of run_flow for use in async API servers (FastAPI, etc.)."""
    return await asyncio.get_event_loop().run_in_executor(
        None, run_flow, user_input, messages, state_dict
    )


# ── CLI test runner ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Trippie AI — CrewAI Flow")
    print("=" * 40)

    conversation = []
    state_dict = None

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "bye"):
            print("Trippie: Safe travels!")
            break

        conversation.append({"role": "user", "content": user_input})

        final_state = run_flow(user_input, conversation, state_dict)

        print(f"\nTrippie: {final_state.chat_response}")
        if final_state.suggestions:
            print(f"Suggestions: {' | '.join(final_state.suggestions)}")

        conversation.append({"role": "assistant", "content": final_state.chat_response})
        state_dict = final_state.to_dict()
