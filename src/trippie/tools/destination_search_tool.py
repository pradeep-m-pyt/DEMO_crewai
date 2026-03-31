"""
destination_search_tool.py — DestinationSearchTool
Fetches candidate destination cities with metadata for a country/region.
"""
from __future__ import annotations
import os, json
try:
    from crewai.tools import BaseTool
except ImportError:
    BaseTool = object
from pydantic import BaseModel, Field


class DestinationSearchInput(BaseModel):
    country_or_region: str = Field(description="Country or region name e.g. 'Japan', 'Southeast Asia'")
    max_results: int = Field(default=15, description="Max cities to return")


class DestinationSearchTool(BaseTool):
    name: str = "destination_search"
    description: str = (
        "Search for destination cities in a country or region. "
        "Returns city metadata: name, popularity_rank (1=most popular), "
        "ideal_nights, activities_count, has_airport, budget_level, and highlights. "
        "Use this first before ranking destinations. Never filter here — return all candidates."
    )
    args_schema: type[BaseModel] = DestinationSearchInput

    def _run(self, country_or_region: str, max_results: int = 15) -> str:
        try:
            # ── Plug your destinations database here ───────────────────────
            # Could be a PostgreSQL query, Elasticsearch, or a curated JSON dataset.
            # Each city needs: name, popularity_rank, ideal_nights, activities_count,
            # has_airport (bool), budget_level, key_highlights (list)

            # ── STUB ────────────────────────────────────────────────────────
            mock_cities = [
                {
                    "name": "Tokyo",
                    "country": country_or_region,
                    "popularity_rank": 1,
                    "ideal_nights": 4,
                    "activities_count": 487,
                    "has_airport": True,
                    "budget_level": "comfort",
                    "key_highlights": ["Shibuya", "Senso-ji", "Tsukiji Market", "Akihabara"],
                    "themes": ["culture", "food", "anime", "shopping"],
                    "latitude": 35.6762,
                    "longitude": 139.6503,
                    "description": "Japan's electric capital — tradition meets cutting-edge modernity.",
                },
                {
                    "name": "Osaka",
                    "country": country_or_region,
                    "popularity_rank": 2,
                    "ideal_nights": 3,
                    "activities_count": 312,
                    "has_airport": True,
                    "budget_level": "comfort",
                    "key_highlights": ["Dotonbori", "Osaka Castle", "Kuromon Market"],
                    "themes": ["food", "nightlife", "family"],
                    "latitude": 34.6937,
                    "longitude": 135.5023,
                    "description": "Japan's food capital — vibrant, loud, and delicious.",
                },
                {
                    "name": "Kyoto",
                    "country": country_or_region,
                    "popularity_rank": 3,
                    "ideal_nights": 3,
                    "activities_count": 289,
                    "has_airport": False,
                    "budget_level": "comfort",
                    "key_highlights": ["Fushimi Inari", "Arashiyama", "Geisha District"],
                    "themes": ["culture", "romance", "nature", "temples"],
                    "latitude": 35.0116,
                    "longitude": 135.7681,
                    "description": "Japan's cultural soul — temples, tea ceremonies, and geisha.",
                },
            ]
            return json.dumps({"cities": mock_cities[:max_results], "country": country_or_region})
        except Exception as e:
            return json.dumps({"error": str(e), "cities": []})
