"""
tripadvisor_tool.py — TripAdvisorTool
Searches TripAdvisor for activities and restaurants.
"""
from __future__ import annotations
import os, json
try:
    from crewai.tools import BaseTool
except ImportError:
    BaseTool = object
from pydantic import BaseModel, Field


class TripAdvisorSearchInput(BaseModel):
    query: str = Field(description="Search query e.g. 'best vegetarian restaurants Tokyo family friendly'")
    max_results: int = Field(default=10, description="Max results to return")


class TripAdvisorTool(BaseTool):
    name: str = "tripadvisor_search"
    description: str = (
        "Search TripAdvisor for activities, restaurants, and attractions in a destination. "
        "Use for finding activities (prefix query with activity type) or restaurants "
        "(prefix query with food type). Returns name, rating, review count, location, "
        "description, and coordinates. Always use specific queries matching traveler interests."
    )
    args_schema: type[BaseModel] = TripAdvisorSearchInput

    def _run(self, query: str, max_results: int = 10) -> str:
        try:
            # ── Plug your TripAdvisor API here ─────────────────────────────
            # TripAdvisor Content API: https://tripadvisor-content-api.readme.io
            # import requests
            # headers = {"accept": "application/json", "X-TripAdvisor-API-Key": os.getenv("TRIPADVISOR_API_KEY")}
            # response = requests.get(
            #     "https://api.content.tripadvisor.com/api/v1/location/search",
            #     headers=headers, params={"query": query, "language": "en"}
            # )
            # return response.text

            # ── STUB ────────────────────────────────────────────────────────
            mock_results = [
                {
                    "name": f"Top Attraction for: {query}",
                    "rating": 4.5,
                    "review_count": 5234,
                    "location": "City Center",
                    "description": f"A highly-rated experience matching '{query}'",
                    "latitude": 35.6762,
                    "longitude": 139.6503,
                    "category": "attraction",
                },
            ]
            return json.dumps({"results": mock_results, "query": query})
        except Exception as e:
            return json.dumps({"error": str(e), "results": []})
