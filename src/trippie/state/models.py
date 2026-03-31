"""
models.py — All Pydantic output schemas for every Crew.
Every Task must use output_pydantic pointing to one of these.
"""
from __future__ import annotations
from datetime import date
from pydantic import BaseModel, Field
from typing import Optional, List, Any


# ─────────────────────────────────────────────────────────────
# TRIP CONTEXT — mirrors EXTRACT_SYSTEM_PROMPT fields
# ─────────────────────────────────────────────────────────────

class TripContext(BaseModel):
    source: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    num_days: Optional[int] = None
    relative_date: Optional[str] = None
    month: Optional[str] = None
    trip_type: Optional[str] = None          # solo | couple | family | friends
    occasion: Optional[str] = None           # honeymoon | anniversary | vacation | etc.
    people_count: Optional[int] = None
    kids: bool = False
    kids_ages: List[int] = Field(default_factory=list)
    elders: bool = False
    travelers_summary: Optional[str] = None
    flight_class: Optional[str] = None       # economy | premium_economy | business | first
    flight_priority: Optional[str] = None    # cheapest | fastest | best_experience
    food_preference: Optional[str] = None    # veg | non_veg | both
    interests: List[str] = Field(default_factory=list)
    pace: Optional[str] = None               # slow | moderate | packed
    budget_level: Optional[str] = None       # budget | comfort | luxury
    hotel_class: Optional[str] = None
    budget_value: Optional[float] = None
    budget_type: Optional[str] = None        # total | per_day
    special_requests: List[str] = Field(default_factory=list)
    confirmed_dates: bool = False
    itinerary_confirmed: bool = False
    selected_destinations: List[str] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────
# TRAVEL STATE — shared across all Crew runs in the Flow
# ─────────────────────────────────────────────────────────────

class TravelState(BaseModel):
    # Conversation history
    messages: List[dict] = Field(default_factory=list)
    user_input: str = ""

    # Structured trip data
    trip_context: TripContext = Field(default_factory=TripContext)
    vibe_profile: dict = Field(default_factory=dict)

    # Generated artifacts
    destinations: List[dict] = Field(default_factory=list)
    flights: List[dict] = Field(default_factory=list)
    return_flights: List[dict] = Field(default_factory=list)
    selected_flight: Optional[dict] = None
    selected_return_flight: Optional[dict] = None
    hotels: List[dict] = Field(default_factory=list)
    selected_hotel: Optional[dict] = None
    itinerary: List[dict] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)
    destination_route: List[str] = Field(default_factory=list)
    city_day_plan: List[str] = Field(default_factory=list)
    flight_search_destination: Optional[str] = None
    hotel_search_destination: Optional[str] = None
    planning_insights: dict = Field(default_factory=dict)

    # Routing signals (same field names as original LangGraph state)
    current_step: str = ""
    modification_node: Optional[str] = None
    modification_request: Optional[str] = None
    modification_target_day: Optional[int] = None
    update_fields: List[str] = Field(default_factory=list)

    # Response to stream back to user
    chat_response: str = ""

    @property
    def has_itinerary(self) -> bool:
        return bool(self.itinerary and len(self.itinerary) > 0)

    def to_dict(self) -> dict:
        return self.model_dump()

    def to_crew_inputs(self) -> dict:
        """Flatten state to a simple dict for crew.kickoff(inputs=...)."""
        d = self.model_dump()
        # Flatten trip_context into top-level for easy prompt interpolation
        d.update(self.trip_context.model_dump())
        selected_destinations = self.trip_context.selected_destinations or self.destination_route
        flight_destination = (
            self.flight_search_destination
            or (selected_destinations[0] if selected_destinations else None)
            or self.trip_context.destination
        )
        hotel_destination = (
            self.hotel_search_destination
            or flight_destination
            or self.trip_context.destination
        )
        d["has_itinerary"] = self.has_itinerary
        d["conversation"] = "\n".join(
            f"{m.get('role','user').upper()}: {m.get('content','')}"
            for m in self.messages[-20:]  # last 20 messages only
        )
        d["today"] = date.today().isoformat()
        d["selected_destinations"] = selected_destinations
        d["destination_route"] = self.destination_route or selected_destinations
        d["city_day_plan"] = self.city_day_plan
        d["flight_origin"] = self.trip_context.source
        d["flight_destination"] = flight_destination
        d["hotel_destination"] = hotel_destination
        d["routing_summary"] = self.planning_insights.get("routing_summary", "")
        d["smart_routing_hints"] = self.planning_insights.get("smart_routing_hints", [])
        d["algorithmic_suggestions"] = self.planning_insights.get("smart_suggestions", [])

        # Mandatory fields for a basic trip plan
        mandatory = ["source", "destination", "num_days", "trip_type"]
        missing = [f for f in mandatory if getattr(self.trip_context, f) is None]
        d["missing_fields"] = missing

        return d


# ─────────────────────────────────────────────────────────────
# EXTRACTOR OUTPUT
# ─────────────────────────────────────────────────────────────

class ExtractedFields(BaseModel):
    """Output of ExtractorAgent — parsed fields from user message."""
    source: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    num_days: Optional[int] = None
    trip_type: Optional[str] = None
    occasion: Optional[str] = None
    people_count: Optional[int] = None
    kids: Optional[bool] = None
    kids_ages: Optional[List[int]] = None
    elders: Optional[bool] = None
    travelers_summary: Optional[str] = None
    flight_class: Optional[str] = None
    food_preference: Optional[str] = None
    interests: Optional[List[str]] = None
    pace: Optional[str] = None
    budget_level: Optional[str] = None
    itinerary_confirmed: Optional[bool] = None
    modification_node: Optional[str] = None
    modification_request: Optional[str] = None
    modification_target_day: Optional[int] = None
    selected_destinations: Optional[List[str]] = None
    update_fields: Optional[List[str]] = None


class ClarifyOutput(BaseModel):
    """Output of ClarifyCrew — what Trippie says + extracted fields."""
    extracted: ExtractedFields
    chat_response: str          # Trippie's reply to stream to user
    missing_fields: List[str]   # which fields still needed
    ready_for_plan: bool        # True when all mandatory fields collected


# ─────────────────────────────────────────────────────────────
# VIBE OUTPUT
# ─────────────────────────────────────────────────────────────

class VibeProfile(BaseModel):
    luxury_preference: Optional[str] = None   # low | med | high
    pace: Optional[str] = None                # slow | moderate | packed
    interests: List[str] = Field(default_factory=list)
    tone: Optional[str] = None                # excited | neutral | anxious | adventurous
    trip_group: Optional[str] = None
    occasion: Optional[str] = None
    travel_style: Optional[str] = None        # budget_backpacker | comfort_traveler | luxury_seeker | adventure_junkie | cultural_explorer
    special_needs: List[str] = Field(default_factory=list)


class VibeOutput(BaseModel):
    profile: VibeProfile
    chat_response: str = ""


# ─────────────────────────────────────────────────────────────
# DESTINATION OUTPUT
# ─────────────────────────────────────────────────────────────

class DestinationRanking(BaseModel):
    index: int
    city_name: str
    suitability_score: float
    is_top_pick: bool
    recommendation_reason: str
    tag: str                    # e.g. "Honeymoon Paradise"
    detailed_description: str
    tips: str
    recommended_days: int
    interest_score: float = 0.0
    route_score: float = 0.0
    airport_score: float = 0.0
    popularity_score: float = 0.0
    estimated_transfer_cost: float = 0.0


class DestinationOutput(BaseModel):
    recommendations: List[DestinationRanking]
    max_cities: int
    max_cities_reason: str
    chat_response: str
    route_order: List[str] = Field(default_factory=list)
    flight_hub_city: Optional[str] = None
    routing_summary: str = ""


# ─────────────────────────────────────────────────────────────
# FLIGHT OUTPUT
# ─────────────────────────────────────────────────────────────

class FlightOption(BaseModel):
    airline: str
    flight_number: str
    departure_time: str
    arrival_time: str
    duration_mins: int
    price: float
    currency: str = "USD"
    stops: int
    cabin_class: str
    origin: str
    destination: str
    detailed_description: str = ""
    insider_tip: str = ""
    raw: dict = Field(default_factory=dict)    # original API response


class FlightOutput(BaseModel):
    outbound_flights: List[FlightOption] = Field(default_factory=list)
    return_flights: List[FlightOption] = Field(default_factory=list)
    selected_outbound: Optional[FlightOption] = None
    selected_return: Optional[FlightOption] = None
    best_flight_index: int = 0
    selection_reasoning: str = ""
    chat_response: str = ""


# ─────────────────────────────────────────────────────────────
# HOTEL OUTPUT
# ─────────────────────────────────────────────────────────────

class HotelOption(BaseModel):
    name: str
    star_rating: Optional[float] = None
    price_per_night: Optional[float] = None
    currency: str = "USD"
    location: str = ""
    amenities: List[str] = Field(default_factory=list)
    review_score: Optional[float] = None
    review_count: Optional[int] = None
    detailed_description: str = ""
    insider_tip: str = ""
    image_url: str = ""
    booking_url: str = ""
    raw: dict = Field(default_factory=dict)


class HotelOutput(BaseModel):
    hotels: List[HotelOption] = Field(default_factory=list)
    selected: Optional[HotelOption] = None
    best_hotel_index: int = 0
    selection_reasoning: str = ""
    chat_response: str = ""


# ─────────────────────────────────────────────────────────────
# ITINERARY OUTPUT
# ─────────────────────────────────────────────────────────────

class ItineraryActivity(BaseModel):
    time: str                    # "09:00" | "13:00" | "16:00" | "20:00"
    name: str
    type: str                    # Sightseeing | Culture | Adventure | Travel | etc.
    time_slot: str               # morning | noon | evening | night
    duration_mins: int
    description: str
    detailed_description: str
    insider_tip: str
    map_url: str = ""


class ItineraryDay(BaseModel):
    day_number: int
    date: Optional[str] = None
    city: str
    is_arrival: bool = False
    is_departure: bool = False
    activities: List[ItineraryActivity]


class ItineraryOutput(BaseModel):
    days: List[ItineraryDay]
    total_days: int
    cities_covered: List[str]
    chat_response: str = ""


class PatchOutput(BaseModel):
    """Output of ItineraryPatchCrew — only the modified day."""
    day_number: int
    updated_activities: List[ItineraryActivity]
    change_summary: str
    chat_response: str = ""


# ─────────────────────────────────────────────────────────────
# SUGGESTION OUTPUT
# ─────────────────────────────────────────────────────────────

class SuggestionOutput(BaseModel):
    suggestions: List[str]      # 3-5 short clickable chips


# ─────────────────────────────────────────────────────────────
# MODIFICATION OUTPUT
# ─────────────────────────────────────────────────────────────

class ModificationOutput(BaseModel):
    modification_type: str      # flight_swap | hotel_swap | add_activity | remove_activity | city_change
    success: bool
    chat_response: str
    updated_data: dict = Field(default_factory=dict)


# ─────────────────────────────────────────────────────────────
# QUERY GENERATOR OUTPUT (internal)
# ─────────────────────────────────────────────────────────────

class SearchQueries(BaseModel):
    activity_queries: List[str]
    hotel_query: str = ""
