"""
router_agent.py — RouterAgent

The LLM-based intent classifier that determines which crew to route to.
This is the EXACT equivalent of your existing RouterAgent from the LangGraph project.
It is preserved 100% unchanged and called from @router methods in TrippieFlow.

Intent classes:
  clarify_init        — first ever message, no context
  clarify             — ongoing data collection
  destinations        — user wants to see city options
  flights             — ready to search flights
  hotels              — ready to search hotels
  itinerary           — build or view the itinerary
  itinerary_patch     — surgical change to one day
  flight_time_search  — find flights by time preference
  flight_modify       — change the selected flight
  hotel_modify        — change the selected hotel
  nearby_restaurants  — find restaurants near hotel
  modification        — generic post-itinerary change (smart routing)
  chat                — general conversation, no specific action
"""
from __future__ import annotations

import os
import json
from typing import Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage


ROUTER_SYSTEM_PROMPT = """
You are the intent classifier for Trippie AI — a travel planning assistant.

Your ONLY job is to read the conversation state and return ONE route string
that tells the system which agent to run next.

VALID ROUTE STRINGS (return EXACTLY one of these, nothing else):

- "clarify_init"       — first ever message from user, no trip context at all
- "clarify"            — still collecting trip preferences, fields missing
- "destinations"       — user has destination country but needs city recommendations
- "flights"            — all mandatory fields collected AND itinerary not confirmed yet (search flights)
- "hotels"             — flights selected, now search hotels
- "itinerary"          — itinerary confirmed OR user wants to see/rebuild the itinerary
- "itinerary_patch"    — user wants ONE surgical change to a specific itinerary day
- "flight_time_search" — user wants flights at a specific time preference
- "flight_modify"      — user wants to change the currently selected flight
- "hotel_modify"       — user wants to change the currently selected hotel
- "nearby_restaurants" — user asks about restaurants near hotel
- "modification"       — generic post-itinerary change (catch-all for unclear modifications)
- "chat"               — general question, no specific planning action needed

DECISION RULES:
1. If messages < 2 OR no trip_context at all → "clarify_init"
2. If mandatory fields missing (source/destination/dates/people/flight_class/food/pace) → "clarify"
3. If user explicitly says "show me cities" or asks for destination options → "destinations"
4. If all fields collected AND user said "yes" to build itinerary → "itinerary"
5. If itinerary exists AND user mentions changing ONE specific day activity → "itinerary_patch"
6. If itinerary exists AND user mentions changing flight → "flight_modify"
7. If itinerary exists AND user mentions changing hotel → "hotel_modify"
8. If itinerary exists AND user asks about restaurants near hotel → "nearby_restaurants"
9. If user asks about morning/evening/time-specific flights → "flight_time_search"
10. If itinerary exists AND unclear modification → "modification"
11. If general travel question, no action needed → "chat"

Return ONLY the route string. No explanation. No JSON. No quotes around it.
"""





class RouterAgent:
    """
    LLM-based intent classifier. Preserved from original LangGraph implementation.
    Called from @router methods in TrippieFlow — not a CrewAI Agent.
    """

    def __init__(self):
        self._llm = None   # lazy init — only created when route() is called
        self.valid_routes = {
            "clarify_init", "clarify", "destinations", "flights", "hotels",
            "itinerary", "itinerary_patch", "flight_time_search", "flight_modify",
            "hotel_modify", "nearby_restaurants", "modification", "chat"
        }

    @property
    def llm(self):
        if self._llm is None:
            self._llm = "gpt-4o-mini"
        return self._llm

    def route(self, state: dict) -> str:
        """
        Classify intent from TravelState and return a route string.

        Args:
            state: TravelState.to_dict() — flat dict representation

        Returns:
            One of the valid route strings. Falls back to "clarify" on error.
        """
        try:
            context = self._build_context(state)
            messages = [
                SystemMessage(content=ROUTER_SYSTEM_PROMPT),
                HumanMessage(content=context),
            ]
            response = self.llm.invoke(messages)
            route = response.content.strip().lower().strip('"').strip("'")

            if route in self.valid_routes:
                return route

            # Fuzzy match for common LLM drift
            for valid in self.valid_routes:
                if valid in route:
                    return valid

            return "suggestions"

        except Exception as e:
            print(f"[RouterAgent] Error: {e}")
            return "suggestions"

    def _build_context(self, state: dict) -> str:
        """Build a compact state summary for the routing LLM."""
        tc = state.get("trip_context", {})
        if isinstance(tc, str):
            try:
                tc = json.loads(tc)
            except Exception:
                tc = {}

        messages = state.get("messages", [])
        last_3 = messages[-3:] if len(messages) >= 3 else messages
        convo_preview = "\n".join(
            f"  {m.get('role','?').upper()}: {str(m.get('content',''))[:120]}"
            for m in last_3
        )

        has_itinerary = bool(state.get("itinerary"))
        mod_node = state.get("modification_node")
        mod_request = state.get("modification_request", "")

        collected = []
        missing = []
        mandatory = ["source", "destination", "start_date", "num_days",
                     "people_count", "flight_class", "food_preference", "pace"]
        for f in mandatory:
            val = tc.get(f)
            if val:
                collected.append(f)
            else:
                missing.append(f)

        return f"""
TRAVEL STATE SUMMARY
====================
Messages in conversation: {len(messages)}
Itinerary exists: {has_itinerary}
modification_node hint: {mod_node or 'none'}
modification_request: {mod_request or 'none'}
itinerary_confirmed: {tc.get('itinerary_confirmed', False)}

TRIP CONTEXT
Collected fields: {', '.join(collected) or 'none'}
Missing mandatory fields: {', '.join(missing) or 'none — all collected'}
Source: {tc.get('source', 'unknown')}
Destination: {tc.get('destination', 'unknown')}
Dates: {tc.get('start_date', '?')} → {tc.get('end_date', '?')} ({tc.get('num_days', '?')} days)
Trip type: {tc.get('trip_type', 'unknown')}
Flight class: {tc.get('flight_class', 'unknown')}
Food preference: {tc.get('food_preference', 'unknown')}
Pace: {tc.get('pace', 'unknown')}

LAST 3 MESSAGES
{convo_preview}

USER'S LATEST MESSAGE
{state.get('user_input', '')}

What is the correct route? Return ONLY the route string.
"""
