"""
city_mcp_server.py — Trippie MCP City Server
============================================

Exposes tools to interact with PickYourTrail's region and city APIs.
Tools:
1. get_region: Translates a destination string into a region code.
2. get_top_cities: Fetches recommended cities for a region.
"""

from __future__ import annotations
import json
import logging
import os
from typing import Optional, List, Any

import httpx
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)

mcp = FastMCP(
    name="trippie-cities",
)

@mcp.tool()
async def get_region(search_query: str) -> str:
    """
    Find the PickYourTrail region code for a given destination search query.
    
    Parameters
    ----------
    search_query : The destination to search for (e.g., "London", "Japan", "Europe")
    
    Returns
    -------
    JSON string with region_code and metadata, or error.
    """
    url = "https://pickyourtrail.com/api/region/search"
    params = {"search": search_query}
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=15)
            response.raise_for_status()
            
            data = response.json()
            if data.get("status") != "SUCCESS":
                return json.dumps({"error": "API returned failure status", "raw": data})
                
            payload_data = data.get("data", {})
            # Merge all potential region lists
            regions = payload_data.get("allRegions", []) + payload_data.get("topRegions", [])
            
            if not regions:
                return json.dumps({"error": f"No regions found for '{search_query}'"})
                
            # Best match logic: look for exact match in 'search' or 'region'
            query_lower = search_query.lower()
            
            # 1. Try exact match in 'region' (e.g. "Japan")
            match = next((r for r in regions if r.get("region", "").lower() == query_lower), None)
            
            # 2. Try substring match in 'search' (e.g. "London")
            if not match:
                match = next((r for r in regions if query_lower in r.get("search", "").lower()), None)
            
            # 3. Fallback to first region if no match found but list exists
            if not match:
                match = regions[0]
            
            return json.dumps({
                "region_code": match.get("regionCode"),
                "region_name": match.get("region"),
                "full_match": match.get("search"),
                "country": match.get("country"),
            }, indent=2)
            
    except Exception as e:
        logger.exception("get_region error")
        return json.dumps({"error": str(e)})

@mcp.tool()
async def get_top_cities(
    region_code: str,
    min_days: int = 5,
    max_days: int = 7,
    interests: List[int] = [4,9,12],
    theme_ids: List[str] = ["21"]
) -> str:
    """
    Fetch top recommended cities for a specific region code.
    
    Parameters
    ----------
    region_code : The PYT region code (e.g., 'jpn', 'eur', 'uk')
    min_days    : Minimum trip duration (default 5)
    max_days    : Maximum trip duration (default 7)
    interests   : List of interest IDs (default [4])
    theme_ids   : List of theme IDs (default ["21"])
    
    Returns
    -------
    JSON string with a list of city objects containing:
    city (name), cityId, idealNights, activitiesCount, hasAirport, budgetLevel, description.
    """
    url = "https://pickyourtrail.com/api/misc/getTopCities"
    payload = {
        "region": region_code,
        "minDays": min_days,
        "maxDays": max_days,
        "preferredMonth": "Anytime",
        "cities": [],
        "themeIds": theme_ids,
        "interests": interests,
        "buildPytItinerary": False
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, timeout=20)
            response.raise_for_status()
            
            data = response.json()
            if data.get("status") != "SUCCESS":
                 return json.dumps({"error": "API returned failure status", "raw": data})
                 
            cities_data = data.get("data", [])
            
            # Normalise to a consistent format for the agents
            normalised_cities = []
            for c in cities_data:
                normalised_cities.append({
                    "name": c.get("city"),
                    "cityId": c.get("cityId"),
                    "popularity_rank": c.get("rank", 100), 
                    "ideal_nights": c.get("idealNights", 2),
                    "activities_count": c.get("activitiesCount", 0),
                    "has_airport": c.get("hasAirport", False),
                    "budget_level": c.get("budgetLevel", "comfort"),
                    "description": c.get("description", ""),
                    "highlights": c.get("highlights", [])
                })
                
            return json.dumps({
                "region_code": region_code,
                "cities": normalised_cities
            }, indent=2)
            
    except Exception as e:
        logger.exception("get_top_cities error")
        return json.dumps({"error": str(e)})

if __name__ == "__main__":
    mcp.run()
