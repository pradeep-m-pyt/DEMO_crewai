"""
osm_amenity_tool.py — OSMAmenityTool
Finds nearby services (hospital, pharmacy, ATM, gym, etc.) using OpenStreetMap Overpass API.
This is your existing find_amenities_near_hotel logic wrapped as a BaseTool.
"""
from __future__ import annotations
import os, json, requests
try:
    from crewai.tools import BaseTool
except ImportError:
    BaseTool = object
from pydantic import BaseModel, Field
from typing import ClassVar, Dict, Optional


class OSMAmenityInput(BaseModel):
    hotel_name: str = Field(description="Name of the hotel to search near")
    destination: str = Field(description="City where the hotel is located")
    amenity_type: str = Field(
        description="Type of amenity: hospital | pharmacy | atm | gym | supermarket | laundry | clinic | bank"
    )
    radius_meters: int = Field(default=1000, description="Search radius in meters (default 1km)")
    latitude: Optional[float] = Field(default=None, description="Hotel latitude if known")
    longitude: Optional[float] = Field(default=None, description="Hotel longitude if known")


class OSMAmenityTool(BaseTool):
    name: str = "find_amenities_near_hotel"
    description: str = (
        "Find essential services near a traveler's hotel using OpenStreetMap. "
        "Use for: hospital, clinic, pharmacy, ATM, bank, gym, supermarket, grocery, laundry. "
        "Trigger phrases: 'hospital near my hotel', 'nearest pharmacy', 'ATM close by', "
        "'gym nearby', 'supermarket near me', 'laundry near my hotel'. "
        "Returns name, distance, address, and OSM map link for each result. "
        "NEVER add results to the itinerary — this is concierge information only."
    )
    args_schema: type[BaseModel] = OSMAmenityInput

    # Mapping from user-friendly names to OSM amenity tags
    AMENITY_TAGS: ClassVar[Dict[str, str]] = {
        "hospital": "amenity=hospital",
        "clinic": "amenity=clinic",
        "pharmacy": "amenity=pharmacy",
        "atm": "amenity=atm",
        "bank": "amenity=bank",
        "gym": "leisure=fitness_centre",
        "supermarket": "shop=supermarket",
        "grocery": "shop=convenience",
        "laundry": "shop=laundry",
    }

    def _run(
        self,
        hotel_name: str,
        destination: str,
        amenity_type: str,
        radius_meters: int = 1000,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> str:
        try:
            # ── Get hotel coordinates if not provided ──────────────────────
            if not latitude or not longitude:
                lat, lon = self._geocode_hotel(hotel_name, destination)
            else:
                lat, lon = latitude, longitude

            if not lat or not lon:
                return json.dumps({
                    "error": f"Could not locate {hotel_name} in {destination}",
                    "amenities": [],
                    "suggestion": "Please ask the hotel reception for nearby services."
                })

            # ── Build Overpass API query ────────────────────────────────────
            tag = self.AMENITY_TAGS.get(amenity_type.lower(), f"amenity={amenity_type.lower()}")
            overpass_query = f"""
            [out:json][timeout:10];
            node[{tag}](around:{radius_meters},{lat},{lon});
            out body 5;
            """
            response = requests.post(
                "https://overpass-api.de/api/interpreter",
                data={"data": overpass_query},
                timeout=15
            )

            if response.status_code != 200:
                return json.dumps({"error": "OSM API unavailable", "amenities": []})

            data = response.json()
            elements = data.get("elements", [])

            amenities = []
            for el in elements[:5]:
                tags = el.get("tags", {})
                el_lat = el.get("lat", lat)
                el_lon = el.get("lon", lon)
                distance = self._haversine(lat, lon, el_lat, el_lon)
                amenities.append({
                    "name": tags.get("name", f"Unnamed {amenity_type}"),
                    "category": amenity_type,
                    "distance_meters": int(distance),
                    "address": self._build_address(tags),
                    "opening_hours": tags.get("opening_hours", ""),
                    "map_url": f"https://www.openstreetmap.org/?mlat={el_lat}&mlon={el_lon}&zoom=17",
                })

            amenities.sort(key=lambda x: x["distance_meters"])
            return json.dumps({
                "amenities": amenities,
                "hotel_name": hotel_name,
                "search_radius_meters": radius_meters,
                "hotel_coords": {"lat": lat, "lon": lon},
            })

        except requests.Timeout:
            return json.dumps({"error": "OSM search timed out", "amenities": []})
        except Exception as e:
            return json.dumps({"error": str(e), "amenities": []})

    def _geocode_hotel(self, hotel_name: str, city: str):
        """Use Nominatim to get hotel coordinates."""
        try:
            query = f"{hotel_name}, {city}"
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "json", "limit": 1},
                headers={"User-Agent": "TrippieAI/1.0"},
                timeout=10
            )
            results = resp.json()
            if results:
                return float(results[0]["lat"]), float(results[0]["lon"])
        except Exception:
            pass
        return None, None

    def _haversine(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate distance in meters between two coordinates."""
        import math
        R = 6371000
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
        return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def _build_address(self, tags: dict) -> str:
        parts = [
            tags.get("addr:housenumber", ""),
            tags.get("addr:street", ""),
            tags.get("addr:city", ""),
        ]
        return ", ".join(p for p in parts if p) or tags.get("addr:full", "")
