"""
flow.py — TrippieFlow

The main orchestrator. Connects all core Crews focused on itinerary creation.
Replaces the 15-node LangGraph StateGraph from the original system.

Architecture:
  @start(intake) → @router(intent_router) → route string
      ↓                                          ↓
  TravelState (shared Pydantic model)    @listen("clarify"|"flights"|...)
      ↓                                          ↓
  Crew.kickoff(inputs) → typed output → state update → suggestions → END

Routing functions are direct ports of LangGraph routing functions:
  route_decision()      → intent_router()
  post_clarify_route()  → post_vibe_router()
  post_flight_route()   → post_flight_router()
  post_hotel_route()    → post_hotel_router()
"""
from __future__ import annotations

import json
import os
import logging
import structlog
from typing import Any

from crewai.flow.flow import Flow, listen, start, router

from .state.models import TravelState, ClarifyOutput, VibeOutput
from .crews.clarify_crew import ClarifyCrew, ClarifyInitCrew
from .crews.vibe_crew import VibeCrew
from .crews.destination_crew import DestinationCrew
from .crews.flight_crew import FlightCrew, FlightModifyCrew, FlightTimeSearchCrew
from .crews.hotel_crew import HotelCrew, HotelModifyCrew
from .crews.itinerary_crew import ItineraryCrew
from .crews.itinerary_patch_crew import ItineraryPatchCrew
from .crews.smart_modification_crew import SmartModificationCrew
from .crews.suggestion_crew import SuggestionCrew
from .planning import build_destination_plan
from .tools.destination_search_tool import DestinationSearchTool

logger = structlog.get_logger()

# Routes that can be returned by the LLM-based RouterAgent
VALID_MOD_NODES = {
    "flights", "hotels", "hotel_modify", "itinerary",
    "itinerary_patch", "flight_time_search",
    "flight_modify", "modification"
}

ROUTABLE_STEPS = {
    "destinations", "flights", "hotels", "itinerary", "modification",
    "clarify", "clarify_init"
}


class TrippieFlow(Flow[TravelState]):
    """
    Main orchestration flow for Trippie AI.
    Core focus: itinerary creation and patching.

    Usage:
        flow = TrippieFlow()
        result = flow.kickoff(inputs={
            "user_input": "I want to plan a trip to Japan",
            "messages": conversation_history,
        })
        state = flow.state
        reply = state.chat_response
        suggestions = state.suggestions
    """

    # ── ENTRY POINT ──────────────────────────────────────────────────────────

    @start()
    def intake(self) -> str:
        """
        Entry point for every user message.
        Runs the extractor to parse the message, then returns the current_step
        route string for the intent_router to dispatch.

        Direct port of: route_decision() + initial extraction
        """
        logger.info("flow.intake", user_input=self.state.user_input[:50])

        # Run clarify crew to extract fields from user message
        # This updates current_step based on what was said
        try:
            result = ClarifyCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            extracted: ClarifyOutput = result.pydantic
            self._merge_clarify_output(extracted)
            logger.info("flow.intake.extracted", step=self.state.current_step)
        except Exception as e:
            logger.error("flow.intake.error", error=str(e))
            self.state.current_step = "clarify"

        return self.state.current_step

    # ── INTENT ROUTER ─────────────────────────────────────────────────────────

    @router(intake)
    def intent_router(self, step: str) -> str:
        """
        Routes to the correct flow branch based on current_step.
        Direct port of: route_decision() from graph.py

        Returns route string that @listen methods subscribe to.
        """
        route_map = {
            "clarify_init":        "clarify_init",
            "clarify":             "clarify",
            "destinations":        "destinations",
            "flights":             "flights",
            "hotels":              "hotels",
            "hotel_modify":        "hotel_modify",
            "itinerary":           "itinerary",
            "itinerary_confirm":   "itinerary",  
            "itinerary_patch":     "itinerary_patch",
            "flight_time_search":  "flight_time_search",
            "flight_modify":       "flight_modify",
            "modification":        "modification",
            "chat":                "suggestions",
        }
        route = route_map.get(step, "clarify")
        logger.info("flow.intent_router", step=step, route=route)
        return route

    # ── CLARIFY BRANCHES ──────────────────────────────────────────────────────

    @listen("clarify_init")
    def clarify_init_step(self) -> None:
        """First-ever message from a new user. Trippie introduces and asks travel group."""
        logger.info("flow.clarify_init")
        try:
            result = ClarifyInitCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            self._merge_clarify_output(result.pydantic)
        except Exception as e:
            logger.error("flow.clarify_init.error", error=str(e))
            self.state.chat_response = "Hey! I'm Trippie, your travel buddy. Who are you planning to travel with?"

    @listen("clarify")
    def clarify_step(self) -> None:
        """Ongoing conversational data collection."""
        logger.info("flow.clarify_step")
        try:
            result = ClarifyCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            self._merge_clarify_output(result.pydantic)
        except Exception as e:
            logger.error("flow.clarify_step.error", error=str(e))
            self.state.chat_response = "Could you tell me a bit more about your trip?"

    @listen(clarify_step)
    def vibe_step(self) -> None:
        """Always runs after clarify_step. Updates traveler psychology profile."""
        logger.info("flow.vibe_step")
        try:
            result = VibeCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            vibe: VibeOutput = result.pydantic
            self.state.vibe_profile = vibe.profile.model_dump()
        except Exception as e:
            logger.error("flow.vibe_step.error", error=str(e))
            # Non-fatal — continue without vibe update

    @router(vibe_step)
    def post_vibe_router(self) -> str:
        """
        Routes after vibe profiling.
        Direct port of: post_clarify_route() from graph.py

        Priority order (same as original):
        1. Modification short-circuit
        2. Itinerary confirmed
        3. LLM-based routing via RouterAgent
        4. Fallback to suggestions
        """
        state = self.state

        # ── 1. Modification short-circuit ────────────────────────────────────
        if state.modification_node and (state.has_itinerary or state.modification_node == "itinerary"):
            mod = state.modification_node
            logger.info("flow.post_vibe_router.modification", mod=mod)
            if mod in VALID_MOD_NODES:
                return mod
            if mod == "persona_re_rank":
                return "destinations"
        elif state.modification_node and not state.has_itinerary and state.modification_node != "itinerary":
            logger.info("flow.post_vibe_router.ignore_mod", reason="no_itinerary")
            state.modification_node = None

        # ── 2. Itinerary confirmed ────────────────────────────────────────────
        itinerary_confirmed = (
            state.trip_context.itinerary_confirmed
            or state.trip_context.model_dump().get("itinerary_confirmed", False)
        )
        if itinerary_confirmed and state.current_step in ("itinerary", "itinerary_confirm", "chat"):
            logger.info("flow.post_vibe_router.confirmed")
            return "itinerary"

        # ── 3. LLM-based routing (your existing RouterAgent — unchanged) ──────
        try:
            from .agents.router_agent import RouterAgent
            next_step = RouterAgent().route(state.to_dict())
            if next_step in ROUTABLE_STEPS:
                logger.info("flow.post_vibe_router.llm_route", step=next_step)
                return next_step
        except Exception as e:
            logger.error("flow.post_vibe_router.router_error", error=str(e))

        # ── 4. Fallback ───────────────────────────────────────────────────────
        return "suggestions"

    # ── DESTINATION BRANCH ───────────────────────────────────────────────────

    @listen("destinations")
    def destinations_step(self) -> None:
        logger.info("flow.destinations_step")
        try:
            raw_candidates = self._fetch_destination_candidates()
            plan = build_destination_plan(
                raw_candidates,
                self.state.trip_context.model_dump(),
                self.state.vibe_profile,
            )
            self.state.destinations = plan["recommendations"]
            self.state.destination_route = plan["route_order"]
            self.state.city_day_plan = plan["city_day_plan"]
            self.state.flight_search_destination = plan["flight_destination"]
            self.state.hotel_search_destination = plan["flight_destination"]
            self.state.trip_context.selected_destinations = plan["selected_cities"]
            self.state.planning_insights = {
                "routing_summary": plan["routing_summary"],
                "smart_suggestions": plan["smart_suggestions"],
                "smart_routing_hints": plan["smart_routing_hints"],
                "flight_hub_city": plan["flight_hub_city"],
                "max_cities": plan["max_cities"],
                "max_cities_reason": plan["max_cities_reason"],
            }
            self.state.chat_response = plan["chat_response"]
        except Exception as e:
            logger.error("flow.destinations_step.error", error=str(e))
            try:
                result = DestinationCrew().crew().kickoff(
                    inputs=self.state.to_crew_inputs()
                )
                output = result.pydantic
                self.state.destinations = [r.model_dump() for r in output.recommendations]
                self.state.trip_context.selected_destinations = output.route_order or [
                    recommendation.city_name for recommendation in output.recommendations if recommendation.is_top_pick
                ]
                self.state.destination_route = output.route_order or self.state.trip_context.selected_destinations
                if self.state.destination_route:
                    self.state.flight_search_destination = self.state.destination_route[0]
                    self.state.hotel_search_destination = self.state.destination_route[0]
                self.state.planning_insights = {
                    "routing_summary": output.routing_summary,
                    "flight_hub_city": output.flight_hub_city,
                }
                self.state.chat_response = output.chat_response
            except Exception as inner:
                logger.error("flow.destinations_step.fallback_error", error=str(inner))
                self.state.chat_response = "Let me find the best cities for you — one moment."

    # ── FLIGHT BRANCHES ───────────────────────────────────────────────────────

    @listen("flights")
    def flights_step(self) -> None:
        logger.info("flow.flights_step")
        try:
            result = FlightCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            self.state.flights = [f.model_dump() for f in output.outbound_flights]
            self.state.return_flights = [f.model_dump() for f in output.return_flights]
            self.state.selected_flight = output.selected_outbound.model_dump() if output.selected_outbound else None
            self.state.selected_return_flight = output.selected_return.model_dump() if output.selected_return else None
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.flights_step.error", error=str(e))
            self.state.chat_response = "Searching for flights — I'll have options for you shortly."

    @router(flights_step)
    def post_flight_router(self) -> str:
        """
        Direct port of: post_flight_route() from graph.py
        Exploration mode (modification) → suggestions. Standard → hotels.
        """
        if self.state.modification_node == "flights":
            logger.info("flow.post_flight_router → suggestions (exploration)")
            return "suggestions"
        return "hotels"

    @listen("flight_modify")
    def flight_modify_step(self) -> None:
        logger.info("flow.flight_modify_step")
        try:
            result = FlightModifyCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            if output.selected_outbound:
                self.state.selected_flight = output.selected_outbound.model_dump()
            self.state.flights = [f.model_dump() for f in output.outbound_flights]
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.flight_modify_step.error", error=str(e))
            self.state.chat_response = "Let me search for alternative flights for you."

    @listen("flight_time_search")
    def flight_time_search_step(self) -> None:
        logger.info("flow.flight_time_search_step")
        try:
            result = FlightTimeSearchCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            self.state.flights = [f.model_dump() for f in output.outbound_flights]
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.flight_time_search_step.error", error=str(e))

    # ── HOTEL BRANCHES ────────────────────────────────────────────────────────

    @listen("hotels")
    def hotels_step(self) -> None:
        logger.info("flow.hotels_step")
        try:
            result = HotelCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            self.state.hotels = [h.model_dump() for h in output.hotels]
            self.state.selected_hotel = output.selected.model_dump() if output.selected else None
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.hotels_step.error", error=str(e))
            self.state.chat_response = "Finding the best hotels for your stay."

    @router(hotels_step)
    def post_hotel_router(self) -> str:
        """Direct port of: post_hotel_route() from graph.py. Always → itinerary."""
        return "itinerary"

    @listen("hotel_modify")
    def hotel_modify_step(self) -> None:
        logger.info("flow.hotel_modify_step")
        try:
            result = HotelModifyCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            if output.selected:
                self.state.selected_hotel = output.selected.model_dump()
            self.state.hotels = [h.model_dump() for h in output.hotels]
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.hotel_modify_step.error", error=str(e))

    # ── ITINERARY BRANCHES ────────────────────────────────────────────────────

    @listen("itinerary")
    def itinerary_step(self) -> None:
        logger.info("flow.itinerary_step")
        try:
            result = ItineraryCrew().crew(self.state).kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            self.state.itinerary = [d.model_dump() for d in output.days]
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.itinerary_step.error", error=str(e))
            self.state.chat_response = "Building your day-by-day itinerary — this takes a moment for longer trips."

    @listen("itinerary_patch")
    def itinerary_patch_step(self) -> None:
        logger.info("flow.itinerary_patch_step", target_day=self.state.modification_target_day)
        try:
            result = ItineraryPatchCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            # Merge only the changed day back into the itinerary
            day_idx = output.day_number - 1
            if 0 <= day_idx < len(self.state.itinerary):
                self.state.itinerary[day_idx]["activities"] = [
                    a.model_dump() for a in output.updated_activities
                ]
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.itinerary_patch_step.error", error=str(e))

    # ── MODIFICATION BRANCH ───────────────────────────────────────────────────

    @listen("modification")
    def modification_step(self) -> None:
        logger.info("flow.modification_step", request=self.state.modification_request)
        try:
            result = SmartModificationCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            # Apply the modification result to state
            if output.success and output.updated_data:
                self._apply_modification(output.modification_type, output.updated_data)
            self.state.chat_response = output.chat_response
        except Exception as e:
            logger.error("flow.modification_step.error", error=str(e))
            self.state.chat_response = "Let me apply that change for you."

    # ── SUGGESTIONS (TERMINAL — runs after every branch) ─────────────────────

    @listen("suggestions")
    @listen(clarify_init_step)
    @listen(destinations_step)
    @listen(itinerary_step)
    @listen(itinerary_patch_step)
    @listen(flight_time_search_step)
    @listen(flight_modify_step)
    @listen(hotel_modify_step)
    @listen(modification_step)
    def suggestions_step(self) -> TravelState:
        """
        Terminal step — always the last to run.
        Generates UI suggestion chips. Returns final state.
        """
        logger.info("flow.suggestions_step")
        try:
            result = SuggestionCrew().crew().kickoff(
                inputs=self.state.to_crew_inputs()
            )
            output = result.pydantic
            self.state.suggestions = output.suggestions
        except Exception as e:
            logger.error("flow.suggestions_step.error", error=str(e))
            self.state.suggestions = []

        algo_suggestions = self.state.planning_insights.get("smart_suggestions", [])
        if algo_suggestions:
            merged = []
            for suggestion in [*algo_suggestions, *self.state.suggestions]:
                if suggestion and suggestion not in merged:
                    merged.append(suggestion)
            self.state.suggestions = merged[:5]

        return self.state

    # ── PRIVATE HELPERS ───────────────────────────────────────────────────────

    def _merge_clarify_output(self, output: ClarifyOutput) -> None:
        """Merge ClarifyOutput into the shared TravelState."""
        if not output:
            return

        extracted = output.extracted
        ctx = self.state.trip_context

        # Only update non-null extracted fields
        field_map = {
            "source": "source", "destination": "destination",
            "start_date": "start_date", "end_date": "end_date",
            "num_days": "num_days", "trip_type": "trip_type",
            "occasion": "occasion", "people_count": "people_count",
            "kids": "kids", "elders": "elders",
            "travelers_summary": "travelers_summary",
            "flight_class": "flight_class", "food_preference": "food_preference",
            "pace": "pace", "budget_level": "budget_level",
        }
        for state_field, ext_field in field_map.items():
            val = getattr(extracted, ext_field, None)
            if val is not None:
                setattr(ctx, state_field, val)

        if extracted.interests:
            ctx.interests = extracted.interests
        if extracted.kids_ages:
            ctx.kids_ages = extracted.kids_ages
        if extracted.selected_destinations:
            ctx.selected_destinations = extracted.selected_destinations
        if extracted.itinerary_confirmed:
            ctx.itinerary_confirmed = True
        if extracted.modification_node:
            self.state.modification_node = extracted.modification_node
        if extracted.modification_request:
            self.state.modification_request = extracted.modification_request
        if extracted.modification_target_day:
            self.state.modification_target_day = extracted.modification_target_day
        if extracted.update_fields:
            self.state.update_fields = extracted.update_fields

        self.state.chat_response = output.chat_response

    def _apply_modification(self, mod_type: str, updated_data: dict) -> None:
        """Apply SmartModificationCrew result to state."""
        if mod_type == "flight_swap" and "selected_flight" in updated_data:
            self.state.selected_flight = updated_data["selected_flight"]
        elif mod_type == "hotel_swap" and "selected_hotel" in updated_data:
            self.state.selected_hotel = updated_data["selected_hotel"]
        elif mod_type in ("add_activity", "remove_activity", "replace_activity"):
            if "itinerary" in updated_data:
                self.state.itinerary = updated_data["itinerary"]

    def _fetch_destination_candidates(self) -> list[dict[str, Any]]:
        """Fetch city candidates for deterministic ranking, falling back to empty."""
        destination = self.state.trip_context.destination or self.state.user_input
        raw = DestinationSearchTool()._run(country_or_region=destination, max_results=12)
        parsed = json.loads(raw)
        return parsed.get("cities", [])
