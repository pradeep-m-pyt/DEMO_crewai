"""
hotel_search_tool.py — HotelSearchTool
Wraps hotel booking API (Booking.com, Hotels.com, Amadeus Hotels, etc.)
"""
from __future__ import annotations
import os, json
try:
    from crewai.tools import BaseTool
except ImportError:
    BaseTool = object
from pydantic import BaseModel, Field
from typing import Optional


class HotelSearchInput(BaseModel):
    destination: str = Field(description="City name to search hotels in")
    check_in: str = Field(description="Check-in date YYYY-MM-DD")
    check_out: str = Field(description="Check-out date YYYY-MM-DD")
    guests: int = Field(default=2, description="Number of guests")
    star_rating_min: int = Field(default=3, description="Minimum star rating 1-5")
    star_rating_max: int = Field(default=4, description="Maximum star rating 1-5")
    max_results: int = Field(default=10, description="Max hotels to return")


class HotelSearchTool(BaseTool):
    name: str = "hotel_search"
    description: str = (
        "Search for available hotels in a city. "
        "Use this to find hotels for a traveler. "
        "Returns hotels with name, star rating, price per night, location, amenities, review score. "
        "Always defaults to city-center. Never suggests airport hotels unless specified. "
        "Budget=1-2 stars, Comfort=3-4 stars (default), Luxury=5 stars."
    )
    args_schema: type[BaseModel] = HotelSearchInput

    def _run(self, destination: str, check_in: str, check_out: str,
             guests: int = 2, star_rating_min: int = 3,
             star_rating_max: int = 4, max_results: int = 10) -> str:
        try:
            # ── Plug your hotel API here ───────────────────────────────────
            # Example: Amadeus Hotel Search, Booking.com API, Hotels.com API
            # response = your_hotel_api.search(destination=destination, ...)
            # return json.dumps(response)

            # ── STUB ────────────────────────────────────────────────────────
            mock_hotels = [
                {
                    "name": f"Grand City Hotel {destination}",
                    "star_rating": 4.0,
                    "price_per_night": 120.0,
                    "currency": "USD",
                    "location": f"City Center, {destination}",
                    "amenities": ["WiFi", "Pool", "Gym", "Restaurant", "Concierge"],
                    "review_score": 8.4,
                    "review_count": 2341,
                    "image_url": "",
                    "booking_url": "",
                },
                {
                    "name": f"Boutique Stay {destination}",
                    "star_rating": 3.5,
                    "price_per_night": 85.0,
                    "currency": "USD",
                    "location": f"Near Main Street, {destination}",
                    "amenities": ["WiFi", "Breakfast included", "24hr Reception"],
                    "review_score": 8.7,
                    "review_count": 1102,
                    "image_url": "",
                    "booking_url": "",
                },
            ]
            return json.dumps({"hotels": mock_hotels, "destination": destination})
        except Exception as e:
            return json.dumps({"error": str(e), "hotels": []})
