# Trippie AI — CrewAI Multi-Agent Travel Planner

Trippie is a conversational AI travel planner. The user has a natural conversation to plan a complete trip — destination selection, flights, hotels, day-by-day itinerary, modifications, and local concierge. Built on **CrewAI Flows** — migrated from LangGraph.

---

## Architecture

```
User Message
    ↓
TrippieFlow (@start intake)
    ↓
@router(intent_router) → route string
    ↓
@listen("clarify"|"flights"|"itinerary"|...) → Crew.kickoff()
    ↓
Pydantic output → TravelState update
    ↓
SuggestionCrew (always terminal)
    ↓
{chat_response, suggestions} → User
```

**13 Crews, 18 Agents, 1 Flow.**

| Crew | Trigger | Purpose |
|---|---|---|
| `ClarifyInitCrew` | First message | Introduce Trippie, ask travel group |
| `ClarifyCrew` | Ongoing | Collect trip preferences one field at a time |
| `VibeCrew` | After every clarify | Build traveler psychology profile |
| `DestinationCrew` | `"destinations"` | Rank cities by popularity + traveler fit |
| `FlightCrew` | `"flights"` | Search + select best flight |
| `HotelCrew` | After flights | Search + select best hotel |
| `ItineraryCrew` | `"itinerary"` | Generate parallel async day-by-day plan |
| `ItineraryPatchCrew` | `"itinerary_patch"` | Surgical single-day modification |
| `FlightModifyCrew` | `"flight_modify"` | Find alternative flights |
| `HotelModifyCrew` | `"hotel_modify"` | Find alternative hotels |
| `FlightTimeSearchCrew` | `"flight_time_search"` | Time-preference flight search |
| `NearbyRestaurantsCrew` | `"nearby_restaurants"` | Dining near hotel |
| `NearbyAmenitiesCrew` | Amenity requests | Hospital / pharmacy / ATM concierge |
| `SmartModificationCrew` | `"modification"` | Intelligent catch-all modifier |
| `SuggestionCrew` | All terminal paths | Generate 3-5 UI suggestion chips |

---

## Quick Start

### 1. Install

```bash
git clone <repo>
cd trippie_crew
cp .env.example .env          # fill in your API keys
make install-dev
```

### 2. Set required environment variables

```bash
# Required
OPENAI_API_KEY=sk-...
AGENTOPS_API_KEY=...

# Plug your APIs (stubs work for testing)
AMADEUS_API_KEY=...
BOOKING_API_KEY=...
TRIPADVISOR_API_KEY=...
```

### 3. Run tests

```bash
make test-unit          # fast, no LLM (< 10s)
make test-integration   # real LLM, mocked APIs (< 5min)
make test-e2e           # 5 full journeys (< 15min)
```

### 4. Run the CLI

```bash
make run-cli
```

---

## Development Flow

**Always follow this build order:**

1. `TravelState` + all output models ✓
2. All 5 `BaseTool` classes ✓  
3. `ClarifyCrew` + `VibeCrew` + `SuggestionCrew` ✓
4. `DestinationCrew` + `FlightCrew` + `HotelCrew` ✓
5. `ItineraryCrew` (parallel async) ✓
6. All modification crews ✓
7. `TrippieFlow` wiring ✓
8. All 5 E2E journeys pass → deploy

---

## File Structure

```
src/trippie/
├── config/
│   ├── agents.yaml         # All 18 agent definitions
│   └── tasks.yaml          # All 20 task definitions
├── state/
│   └── models.py           # TravelState + all Pydantic output schemas
├── agents/
│   └── router_agent.py     # LLM-based intent classifier (from LangGraph)
├── crews/
│   ├── clarify_crew.py
│   ├── vibe_crew.py
│   ├── destination_crew.py
│   ├── flight_crew.py      # + FlightModifyCrew + FlightTimeSearchCrew
│   ├── hotel_crew.py       # + HotelModifyCrew
│   ├── itinerary_crew.py   # parallel async day generation
│   ├── itinerary_patch_crew.py
│   ├── nearby_restaurants_crew.py
│   ├── nearby_amenities_crew.py
│   ├── smart_modification_crew.py
│   └── suggestion_crew.py
├── tools/
│   ├── flight_search_tool.py   # → plug your flight API
│   ├── hotel_search_tool.py    # → plug your hotel API
│   ├── tripadvisor_tool.py     # → plug TripAdvisor API
│   ├── osm_amenity_tool.py     # ✓ real OSM Overpass API implemented
│   └── destination_search_tool.py
├── prompts/
│   └── prompts.py          # All 20+ system prompts — never edit directly
├── flow.py                 # TrippieFlow — main orchestrator
└── main.py                 # Entry point + CLI
```

---

## Plugging in Real APIs

Replace the stubs in each tool's `_run()` method:

**Flight** (`tools/flight_search_tool.py`):
```python
# Amadeus example:
from amadeus import Client
amadeus = Client(client_id=..., client_secret=...)
response = amadeus.shopping.flight_offers_search.get(...)
return json.dumps(response.data)
```

**Hotel** (`tools/hotel_search_tool.py`):
```python
# Booking.com or Amadeus Hotels
```

**TripAdvisor** (`tools/tripadvisor_tool.py`):
```python
# TripAdvisor Content API
headers = {"X-TripAdvisor-API-Key": os.getenv("TRIPADVISOR_API_KEY")}
response = requests.get("https://api.content.tripadvisor.com/...", headers=headers)
```

**OSM Amenity** — already fully implemented. Uses live Overpass API.

---

## The Non-Negotiables

| Rule | Why |
|---|---|
| `output_pydantic` on every `Task` | Raw string output fails downstream parsing |
| `max_iter=10, max_rpm=20` on every `Agent` | Prevents runaway loops + API burnout |
| `try/except` on every `crew.kickoff()` | A crew failure must not crash the Flow |
| `prompts.py` never split or modified | All prompts stay in one place |
| `RouterAgent` unchanged | Preserved from LangGraph — tested, working |
| Unit tests before Flow wiring | Never debug a broken Crew inside a running Flow |

---

## The 5 Mandatory E2E Journeys

All 5 must pass before production deployment:

| # | Journey | Key assertion |
|---|---|---|
| 1 | Fresh planning → full itinerary | `len(itinerary) == num_days`, correct slot times |
| 2 | Post-itinerary day patch | Only target day changes, others untouched |
| 3 | Flight exploration | `modification_node='flights'` → suggestions, no hotel re-run |
| 4 | Concierge amenity search | Results never added to itinerary |
| 5 | Context change re-plan | `num_days` updated, new itinerary reflects change |

```bash
make test-e2e
```

---

## Cost Estimates

| Step | Model | Est. cost |
|---|---|---|
| Extractor (per turn) | gpt-4o-mini | ~$0.001 |
| Clarify response | gpt-4o | ~$0.01 |
| Destination ranking | gpt-4o | ~$0.03 |
| Flight selection | gpt-4o | ~$0.02 |
| Hotel selection | gpt-4o | ~$0.02 |
| Day builder (per day) | gpt-4o | ~$0.05 |
| Suggestion chips | gpt-4o-mini | ~$0.001 |
| **Full 7-day session** | | **~$0.50–0.65** |

Monitor costs via [AgentOps dashboard](https://app.agentops.ai).
