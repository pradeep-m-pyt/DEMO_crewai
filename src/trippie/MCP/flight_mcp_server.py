"""
flight_mcp_server.py — Trippie MCP Flight Server
==================================================

What this file does (plain English):
--------------------------------------
1.  We create a **FastMCP server** — think of it as a tiny web service that
    exposes tools that ANY MCP-compatible client (CrewAI agents, Claude Desktop,
    etc.) can call remotely, just like calling a function.

2.  We define ONE tool: `search_flights`.
    When an agent calls it the server:
      a. Fetches an **OAuth2 access token** from the Amadeus auth endpoint
         (Amadeus uses client-credentials OAuth — token expires in 30 min,
         we cache it so we don't re-fetch on every call).
      b. Calls the **Amadeus Flight Offers Search v2 API** with the requested
         parameters.
      c. Normalises the raw response into a clean JSON list of flight offers
         and returns it to the agent.

    This server is launched automatically by `MCPServerAdapter` in
    flight_crew.py — it is NOT meant to be run from the command line.

Environment variables required (put in your .env):
    AMADEUS_CLIENT_ID      — your Amadeus API client ID
    AMADEUS_CLIENT_SECRET  — your Amadeus API client secret

Amadeus test base URL  : https://test.api.amadeus.com
Amadeus prod base URL  : https://api.amadeus.com
(switch via AMADEUS_BASE_URL env var)
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Optional

import httpx                     
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP  

load_dotenv()

logger = logging.getLogger(__name__)

mcp = FastMCP(
    name="trippie-flights",
)


AMADEUS_CLIENT_ID     = os.getenv("AMADEUS_CLIENT_ID", "")
AMADEUS_CLIENT_SECRET = os.getenv("AMADEUS_CLIENT_SECRET", "")

AMADEUS_BASE_URL = os.getenv("AMADEUS_BASE_URL", "https://test.api.amadeus.com")


_TOKEN_CACHE: dict = {"access_token": None, "expires_at": 0.0}


def _get_access_token() -> str:
    """
    Fetch (or return cached) an Amadeus OAuth2 access token.

    Amadeus uses the *client_credentials* grant type:
      POST /v1/security/oauth2/token
      body:  grant_type=client_credentials
             client_id=<id>
             client_secret=<secret>

    The token is valid for 1799 seconds (~30 min).
    We subtract a 60-second safety buffer before treating it as expired.
    """
    now = time.time()

   
    if _TOKEN_CACHE["access_token"] and now < _TOKEN_CACHE["expires_at"]:
        return _TOKEN_CACHE["access_token"]          

    response = httpx.post(
        f"{AMADEUS_BASE_URL}/v1/security/oauth2/token",
        data={
            "grant_type":    "client_credentials",
            "client_id":     AMADEUS_CLIENT_ID,
            "client_secret": AMADEUS_CLIENT_SECRET,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    response.raise_for_status()      

    token_data = response.json()
    access_token = token_data["access_token"]
    expires_in   = int(token_data.get("expires_in", 1799))

   
    _TOKEN_CACHE["access_token"] = access_token
    _TOKEN_CACHE["expires_at"]   = now + expires_in - 60

    logger.info("Amadeus token refreshed, expires in %ds", expires_in)
    return access_token


def _cabin_class_to_amadeus(cabin_class: str) -> str:
    """
    Convert human-friendly cabin names to Amadeus travelClass codes.

    Amadeus accepts: ECONOMY, PREMIUM_ECONOMY, BUSINESS, FIRST
    """
    mapping = {
        "economy":         "ECONOMY",
        "premium_economy": "PREMIUM_ECONOMY",
        "premium economy": "PREMIUM_ECONOMY",
        "business":        "BUSINESS",
        "first":           "FIRST",
        "first_class":     "FIRST",
    }
    return mapping.get(cabin_class.lower(), "ECONOMY")


def _normalise_offer(offer: dict) -> dict:
    """
    Flatten one Amadeus FlightOffer object into a simple dict.

    Amadeus returns deeply-nested JSON.  We pull out only what agents need:
      - airline (IATA carrier code of the first segment)
      - flight_number
      - origin / destination / departure_time / arrival_time
      - duration_mins
      - stops
      - cabin_class
      - price / currency
      - seats_available
    """
    first_itinerary: dict = offer.get("itineraries", [{}])[0]  
    segments: list        = first_itinerary.get("segments", [])
    first_seg: dict       = segments[0] if segments else {}
    last_seg: dict        = segments[-1] if segments else {}

    raw_duration = first_itinerary.get("duration", "PT0M")
    duration_mins = _parse_iso_duration_to_minutes(raw_duration)

    price_info = offer.get("price", {})
    price      = float(price_info.get("grandTotal", price_info.get("total", 0)))
    currency   = price_info.get("currency", "USD")

    cabin = "ECONOMY"
    pricings = offer.get("travelerPricings", [{}])
    if pricings:
        fare_details = pricings[0].get("fareDetailsBySegment", [{}])
        if fare_details:
            cabin = fare_details[0].get("cabin", "ECONOMY")

    return {
        "offer_id":       offer.get("id", ""),
        "airline":        first_seg.get("carrierCode", "??"),
        "flight_number":  first_seg.get("carrierCode", "") + first_seg.get("number", ""),
        "origin":         first_seg.get("departure", {}).get("iataCode", ""),
        "destination":    last_seg.get("arrival", {}).get("iataCode", ""),
        "departure_time": first_seg.get("departure", {}).get("at", ""),
        "arrival_time":   last_seg.get("arrival", {}).get("at", ""),
        "duration_mins":  duration_mins,
        "stops":          len(segments) - 1,          # 0 = non-stop
        "cabin_class":    cabin,
        "price":          price,
        "currency":       currency,
        "seats_available": offer.get("numberOfBookableSeats", None),
    }


def _parse_iso_duration_to_minutes(duration: str) -> int:
    """
    Convert ISO 8601 duration string like 'PT2H35M' → 155 (minutes).

    Amadeus always returns hours + minutes, never days for flight durations.
    Returns 0 if a component (H or M) is absent from the string.
    """
    h_match = re.search(r"(\d+)H", duration)
    m_match = re.search(r"(\d+)M", duration)
    hours   = int(h_match.group(1)) if h_match else 0
    minutes = int(m_match.group(1)) if m_match else 0
    return hours * 60 + minutes


@mcp.tool()
def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    passengers: int = 1,
    cabin_class: str = "economy",
    max_results: int = 10,
) -> str:
    """
    Search for available flights using the Amadeus Flight Offers Search API.

    Parameters
    ----------
    origin          : IATA city/airport code  (e.g. "DEL", "BOM", "JFK")
    destination     : IATA city/airport code  (e.g. "LHR", "CDG", "SIN")
    departure_date  : Date in YYYY-MM-DD format
    return_date     : Return date YYYY-MM-DD (omit for one-way)
    passengers      : Number of adult passengers (default 1)
    cabin_class     : economy | premium_economy | business | first
    max_results     : Maximum number of flight offers to return (1-250)

    Returns
    -------
    JSON string with keys:
        outbound_flights  : list of normalised flight offer dicts
        return_flights    : list (empty for one-way)
        search_params     : echo of input parameters
        error             : present only on failure
    """
    try:
        token = _get_access_token()

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept":        "application/json",
        }

        params: dict = {
            "originLocationCode":      origin.upper(),
            "destinationLocationCode": destination.upper(),
            "departureDate":           departure_date,
            "adults":                  passengers,
            "travelClass":             _cabin_class_to_amadeus(cabin_class),
            "max":                     min(max_results, 250),   # Amadeus cap
            "currencyCode":            "USD",
        }
        if return_date:
            params["returnDate"] = return_date

        response = httpx.get(
            f"{AMADEUS_BASE_URL}/v2/shopping/flight-offers",
            headers=headers,
            params=params,
            timeout=20,
        )
        response.raise_for_status()

        raw_data = response.json()
        all_offers = raw_data.get("data", [])

        outbound_flights: list[dict] = []
        return_flights:   list[dict] = []

        for offer in all_offers:
            itineraries = offer.get("itineraries", [])

            if itineraries:
                outbound_offer = dict(offer)
                outbound_offer["itineraries"] = [itineraries[0]]
                outbound_flights.append(_normalise_offer(outbound_offer))

            if return_date and len(itineraries) > 1:
                return_offer = dict(offer)
                return_offer["itineraries"] = [itineraries[1]]
                return_flights.append(_normalise_offer(return_offer))

        return json.dumps({
            "outbound_flights": outbound_flights,
            "return_flights":   return_flights,
            "search_params": {
                "origin":         origin,
                "destination":    destination,
                "departure_date": departure_date,
                "return_date":    return_date,
                "passengers":     passengers,
                "cabin_class":    cabin_class,
            },
        }, indent=2)

    except httpx.HTTPStatusError as exc:
        error_body: dict = {}
        try:
            error_body = exc.response.json()
        except Exception:
            error_body = {"raw": exc.response.text}

        logger.error("Amadeus API error %d: %s", exc.response.status_code, error_body)
        return json.dumps({
            "error":           f"Amadeus API error {exc.response.status_code}",
            "details":         error_body,
            "outbound_flights": [],
            "return_flights":  [],
        })

    except Exception as exc:
        logger.exception("search_flights unexpected error")
        return json.dumps({
            "error":           str(exc),
            "outbound_flights": [],
            "return_flights":  [],
        })



