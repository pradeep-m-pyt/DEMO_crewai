# 🗺️ Trippie AI — Full Architecture & Workflow Guide

## 📌 What is Trippie?

**Trippie** is an AI-powered **multi-agent travel planning assistant** built with [CrewAI](https://github.com/joaomdmoura/crewAI). It replaces a traditional single-LLM chatbot with **13 specialized AI crews** (teams of agents), each handling one part of travel planning — from conversation to flights to itinerary generation.

Think of it as an **AI travel agency** where different specialists (agents) work together:
- One **talks to you** (Trippie — the conversational agent)
- One **parses your words** into structured data (Extractor)
- One **reads your vibe** (Vibe Profiler)
- One **finds the best cities** (Destination Ranker)
- One **books flights** (Flight Searcher + Selector)
- One **picks hotels** (Hotel Searcher + Selector)
- One **builds your day-by-day plan** (Itinerary Builder)
- Several handle **modifications after the plan is built**

---

## 🏗️ High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          USER (Chat Interface)                              │
│                     "I want to plan a honeymoon to Japan"                   │
└────────────────────────────────┬────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        main.py — Entry Point                                │
│  • Loads env vars (.env), initializes AgentOps observability                │
│  • Creates or restores TravelState from previous conversation               │
│  • Calls TrippieFlow.kickoff() — the main orchestrator                      │
│  • Returns: chat_response + suggestions + full updated state                │
└────────────────────────────────┬────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│                     flow.py — TrippieFlow (Orchestrator)                    │
│                                                                             │
│  The BRAIN of the system. Uses CrewAI Flow decorators:                      │
│    @start  → entry point for every user message                             │
│    @router → decides which crew to run next                                 │
│    @listen → each crew step subscribes to a route string                    │
│                                                                             │
│  Shared State: TravelState (Pydantic model passed through all crews)        │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🔄 Complete Flow Diagram

```
                          ┌──────────────┐
                          │  USER INPUT  │
                          └──────┬───────┘
                                 │
                                 ▼
                    ┌────────────────────────┐
                    │   @start: intake()     │
                    │                        │
                    │  Runs ClarifyCrew to   │
                    │  extract fields from   │
                    │  user's message        │
                    │                        │
                    │  Returns: current_step │
                    └────────────┬───────────┘
                                 │
                                 ▼
                    ┌────────────────────────┐
                    │ @router: intent_router │
                    │                        │
                    │ Maps current_step to   │
                    │ a route string         │
                    └────────────┬───────────┘
                                 │
          ┌──────────┬───────────┼───────────┬──────────────┬──────────┐
          │          │           │           │              │          │
          ▼          ▼           ▼           ▼              ▼          ▼
    ┌──────────┐┌──────────┐┌────────┐┌──────────┐┌────────────┐┌──────────┐
    │ clarify  ││ clarify  ││destina-││ flights  ││   hotels   ││itinerary │
    │  _init   ││          ││ tions  ││          ││            ││          │
    └────┬─────┘└────┬─────┘└───┬────┘└────┬─────┘└─────┬──────┘└────┬─────┘
         │           │          │          │            │            │
         │           ▼          │          │            │            │
         │    ┌──────────┐      │          ▼            ▼            │
         │    │  vibe    │      │   ┌────────────┐┌──────────┐       │
         │    │  step    │      │   │post_flight ││post_hotel│       │
         │    └────┬─────┘      │   │  _router   ││ _router  │       │
         │         │            │   └──┬───┬─────┘└────┬─────┘       │
         │         ▼            │      │   │           │             │
         │  ┌────────────────┐  │      │   │     ┌─────▼──────┐     │
         │  │ post_vibe      │  │      │   │     │ → itinerary│     │
         │  │  _router       │  │      │   │     └────────────┘     │
         │  │                │  │      │   │                        │
         │  │ 1. Mod shortcut│  │      │   └──────┐                 │
         │  │ 2. Itin confirm│  │      │          │                 │
         │  │ 3. LLM Router  │  │      ▼          ▼                 │
         │  │ 4. Fallback    │  │  ┌────────┐┌──────────┐           │
         │  └───┬──┬──┬──┬───┘  │  │ hotels ││suggestion│           │
         │      │  │  │  │      │  └────────┘└──────────┘           │
         │      │  │  │  │      │                                   │
         ▼      ▼  ▼  ▼  ▼     ▼                                   ▼
    ┌─────────────────────────────────────────────────────────────────────┐
    │                                                                     │
    │     Also routable: flight_modify, flight_time_search,               │
    │     hotel_modify, itinerary_patch, modification,                    │
    │     nearby_restaurants                                              │
    │                                                                     │
    └──────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
                    ┌────────────────────────────┐
                    │  suggestions_step()        │
                    │  TERMINAL — always last     │
                    │                             │
                    │  Generates 3-5 UI chips    │
                    │  Returns final TravelState │
                    └────────────────────────────┘
                                   │
                                   ▼
                          ┌──────────────┐
                          │   RESPONSE   │
                          │              │
                          │ chat_response│
                          │ suggestions  │
                          │ full state   │
                          └──────────────┘
```

---

## 🧠 The 13 Crews — What Each One Does

### Phase 1: Conversation & Understanding

| # | Crew | Agents | LLMs | Purpose |
|---|------|--------|------|---------|
| 1 | **ClarifyInitCrew** | ExtractorAgent + TrippieAgent | GPT-4o-mini + GPT-4o | First message only. Trippie greets the user and asks "who are you traveling with?" |
| 2 | **ClarifyCrew** | ExtractorAgent + TrippieAgent | GPT-4o-mini + GPT-4o | Every subsequent message. Extracts data → asks for next missing field → builds trip context |
| 3 | **VibeCrew** | VibeProfilerAgent | GPT-4o-mini | Runs after every clarify step. Reads psychology signals from conversation ("I hate rushing" → pace=slow) |

### Phase 2: Planning

| # | Crew | Agents | LLMs | Tools | Purpose |
|---|------|--------|------|-------|---------|
| 4 | **DestinationCrew** | FetcherAgent + RankerAgent | GPT-4o + GPT-4o | DestinationSearchTool | Fetches candidate cities → ranks by popularity, interests, season, group type |
| 5 | **FlightCrew** | SearchAgent + SelectorAgent | GPT-4o-mini + GPT-4o | FlightSearchTool | Searches flights → picks best based on traveler type (honeymoon=comfort, budget=cheapest) |
| 6 | **HotelCrew** | SearchAgent + SelectorAgent | GPT-4o-mini + GPT-4o | HotelSearchTool | Searches hotels → picks best match (boutique for couples, kid-friendly for families) |
| 7 | **ItineraryCrew** | QueryGenAgent + DayBuilderAgent × N + AssemblerAgent | GPT-4o | TripAdvisorTool, OSMAmenityTool | Most complex crew. Builds N day-tasks **in parallel**. Each day = 3-4 activities with real places |

### Phase 3: Post-Itinerary Modifications

| # | Crew | Agents | Tools | Purpose |
|---|------|--------|-------|---------|
| 8 | **ItineraryPatchCrew** | PatchAgent | TripAdvisorTool | Surgical single-day edits: add/remove/replace one activity |
| 9 | **FlightModifyCrew** | FlightModifyAgent | FlightSearchTool | User wants a different flight after plan is built |
| 10 | **FlightTimeSearchCrew** | FlightTimeAgent | FlightSearchTool | "Show me morning flights" — time-specific search |
| 11 | **HotelModifyCrew** | HotelModifyAgent | HotelSearchTool | User wants to change hotel: "something with a pool" |
| 12 | **SmartModificationCrew** | SmartModAgent | ALL 4 tools | Catch-all coordinator for unclear modifications |

### Phase 4: Always-On Services

| # | Crew | Agents | Tools | Purpose |
|---|------|--------|-------|---------|
| 13 | **NearbyRestaurantsCrew** | RestaurantAgent | TripAdvisorTool, OSMAmenityTool | "Best restaurants near my hotel" — concierge-style |
| 14 | **NearbyAmenitiesCrew** | AmenityAgent | OSMAmenityTool | "Nearest pharmacy / ATM / hospital" — real OpenStreetMap data |
| 15 | **SuggestionCrew** | SuggestionAgent | — | TERMINAL crew. Always last. Generates clickable UI chips |

---

## 📦 Shared State: `TravelState`

Every crew reads from and writes to a **single shared Pydantic model**:

```
TravelState
├── messages[]              ← Full conversation history
├── user_input              ← Latest user message
├── trip_context (TripContext)
│   ├── source              ← "Chennai"
│   ├── destination         ← "Japan"
│   ├── start_date          ← "2026-04-15"
│   ├── end_date            ← "2026-04-22"
│   ├── num_days            ← 7
│   ├── trip_type           ← "couple"
│   ├── occasion            ← "honeymoon"
│   ├── people_count        ← 2
│   ├── kids/elders         ← false
│   ├── flight_class        ← "business"
│   ├── food_preference     ← "both"
│   ├── interests[]         ← ["culture", "food"]
│   ├── pace                ← "moderate"
│   ├── budget_level        ← "luxury"
│   └── itinerary_confirmed ← true/false
├── vibe_profile{}          ← Psychology: luxury_pref, pace, tone, style
├── destinations[]          ← Ranked city options
├── flights[] / return_flights[]
├── selected_flight / selected_return_flight
├── hotels[] / selected_hotel
├── itinerary[]             ← Day-by-day plan with activities
├── suggestions[]           ← UI chips: ["Change day 3", "Looks great!"]
├── current_step            ← Routing signal
├── modification_node       ← Which part to modify
├── modification_request    ← User's change request text
└── chat_response           ← What Trippie says back to the user
```

---

## 🔀 Routing: How the System Decides What to Do

There are **3 levels of routing**:

### Level 1: `intake()` → Initial Extraction
Every message first goes through ClarifyCrew's ExtractorAgent to parse structured data. This sets `current_step`.

### Level 2: `intent_router()` → Simple Map
```python
route_map = {
    "clarify_init":    "clarify_init",     # First message
    "clarify":         "clarify",          # Still collecting info
    "destinations":    "destinations",     # Show city options
    "flights":         "flights",          # Search flights
    "hotels":          "hotels",           # Search hotels
    "itinerary":       "itinerary",        # Build the plan
    "modification":    "modification",     # Post-plan changes
    ...
}
```

### Level 3: `post_vibe_router()` → Smart Routing (after VibeCrew)
This is the most complex router. Priority order:
1. **Modification short-circuit** — If user said "change my flight", route directly to `flight_modify`
2. **Itinerary confirmed** — If user said "yes, build it!", route to `itinerary`
3. **LLM RouterAgent** — GPT-4o-mini classifies intent from state summary
4. **Fallback** → suggestions

The `RouterAgent` (in `agents/router_agent.py`) is a standalone LLM classifier — NOT a CrewAI agent. It builds a compact state summary and asks GPT-4o-mini to return one route string.

---

## 🔧 External Tools (APIs)

```
┌─────────────────────────────────────────────────────────────┐
│                     EXTERNAL TOOLS                          │
│                                                             │
│  ┌─────────────────┐  ┌─────────────────┐                  │
│  │ FlightSearchTool│  │ HotelSearchTool │                  │
│  │ (Amadeus/Duffel)│  │ (Booking.com)   │                  │
│  │                 │  │                 │                  │
│  │ Stub: IndiGo,   │  │ Stub: Grand City│                  │
│  │ Air India mock  │  │ Hotel mock      │                  │
│  └─────────────────┘  └─────────────────┘                  │
│                                                             │
│  ┌─────────────────┐  ┌─────────────────┐                  │
│  │ DestinationTool │  │ TripAdvisorTool │                  │
│  │ (Custom DB)     │  │ (TripAdvisor    │                  │
│  │                 │  │  Content API)   │                  │
│  │ Stub: Tokyo,    │  │                 │                  │
│  │ Osaka, Kyoto    │  │ Stub: generic   │                  │
│  └─────────────────┘  └─────────────────┘                  │
│                                                             │
│  ┌─────────────────┐                                        │
│  │ OSMAmenityTool  │  ← REAL API (OpenStreetMap Overpass)   │
│  │                 │                                        │
│  │ hospital, ATM,  │                                        │
│  │ pharmacy, gym   │                                        │
│  └─────────────────┘                                        │
└─────────────────────────────────────────────────────────────┘
```

> **Note:** Flight, Hotel, Destination, and TripAdvisor tools currently have **stub/mock implementations** with placeholder data. The OSMAmenityTool is the only one with a **live API** (OpenStreetMap Overpass).

---

## 🧬 LLM Strategy

The project uses a **two-tier LLM strategy**:

| Model | Temperature | Used For | Why |
|-------|------------|----------|-----|
| **GPT-4o-mini** | 0.0–0.1 | Extraction, routing, vibe profiling, flight search, suggestions | Fast, cheap, deterministic. Perfect for structured output. |
| **GPT-4o** | 0.2–0.7 | Conversation (Trippie), destination ranking, itinerary building, hotel selection | Smart, creative. Needed for natural language and complex reasoning. |

---

## 📋 Prompt Architecture

All prompts live in **one file**: `prompts/prompts.py` (single source of truth).

```
prompts.py
├── TRIPPIE_SYSTEM_PROMPT         ← Trippie's personality + conversation rules
├── EXTRACT_SYSTEM_PROMPT         ← JSON extraction schema + inference rules
├── RECOMMEND_DESTINATIONS_PROMPT ← City ranking logic
├── GENERATE_DAY_ITINERARY_PROMPT ← Day-by-day activity generation rules
├── SELECT_FLIGHT_PROMPT          ← Flight selection criteria
├── VIBE_PROFILER_PROMPT          ← Psychology signal detection
├── NEARBY_AMENITIES_RESPONSE_PROMPT
├── MODIFY_ITINERARY_DAY_PROMPT
├── FLIGHT_CHAT_RESPONSE_PROMPT
├── HOTEL_CHAT_RESPONSE_PROMPT
├── ITINERARY_QUERY_GENERATOR_PROMPT
├── HOTEL_QUERY_GENERATOR_PROMPT
├── EXPLAIN_ACTIVITY_PROMPT
├── EXPLAIN_RESTAURANT_PROMPT
└── EXPLAIN_HOTEL_PROMPT
```

Agent backstories in `agents.yaml` **paraphrase** these prompts. Task descriptions in `tasks.yaml` use `{variable}` placeholders filled at runtime from `TravelState.to_crew_inputs()`.

---

## 🎯 Example: Full User Journey

Here's what happens when a user plans a trip from scratch:

```
Turn 1: "Hey, I want to plan a honeymoon!"
  └→ intake() → ClarifyCrew extracts {occasion: honeymoon, trip_type: couple}
  └→ intent_router → "clarify_init" (first message)
  └→ ClarifyInitCrew → Trippie: "Welcome! Who are you traveling with — just the two of you?"
  └→ SuggestionCrew → ["Just us two", "With family", "With friends"]

Turn 2: "Just me and my wife, going to Japan"
  └→ intake() → extracts {people_count: 2, destination: Japan}
  └→ intent_router → "clarify"
  └→ ClarifyCrew → Trippie: "Japan — beautiful choice for a honeymoon. Where are you flying from?"
  └→ VibeCrew → {luxury_preference: med, occasion: honeymoon, tone: excited}
  └→ post_vibe_router → LLM Router → "clarify" (still missing: source, dates, etc.)
  └→ SuggestionCrew → ["From Chennai", "From Mumbai", "From Delhi"]

Turn 3–7: Collect remaining fields one by one...
  (source, dates, flight_class, food_pref, budget, interests, pace)

Turn 8: User confirms → "Yes, build my itinerary!"
  └→ intake() → extracts {itinerary_confirmed: true}
  └→ post_vibe_router → "itinerary" (confirmed!)
  
  BUT FIRST, the pipeline runs:
  └→ DestinationCrew → Ranks Tokyo, Kyoto, Osaka → picks top 2 for 7 days
  └→ FlightCrew → Searches flights Chennai→Tokyo → selects best
  └→ post_flight_router → "hotels"
  └→ HotelCrew → Searches hotels → selects boutique for honeymoon
  └→ post_hotel_router → "itinerary"
  └→ ItineraryCrew → Generates 7 parallel day tasks → assembles full plan
  └→ SuggestionCrew → ["Looks perfect!", "Change day 3", "Swap hotel"]

Turn 9: "Can you add a sunset dinner on day 4?"
  └→ intake() → extracts {modification_node: itinerary, modification_target_day: 4}
  └→ post_vibe_router → modification short-circuit → "itinerary_patch"
  └→ ItineraryPatchCrew → Surgically adds sunset dinner to day 4
  └→ SuggestionCrew → ["See full itinerary", "Change day 5", "Find restaurants"]

Turn 10: "Any good restaurants near my hotel?"
  └→ intake() → extracts {modification_node: nearby_restaurants}
  └→ → NearbyRestaurantsCrew → TripAdvisor + OSM search
  └→ Trippie: "Here are 3 great spots within walking distance..."
```

---

## 📁 Project Structure Summary

```
trippie_crew/
├── pyproject.toml              ← Dependencies: crewai, langchain-openai, pydantic, agentops
├── Makefile                    ← Build/run commands
│
├── src/trippie/
│   ├── main.py                 ← Entry point: run_flow(user_input, messages, state)
│   ├── flow.py                 ← TrippieFlow: orchestrator with @start/@router/@listen
│   │
│   ├── state/
│   │   └── models.py           ← TravelState, TripContext, all Pydantic output schemas
│   │
│   ├── agents/
│   │   └── router_agent.py     ← LLM intent classifier (standalone, not a CrewAI agent)
│   │
│   ├── crews/                  ← 13+ crew files, each self-contained
│   │   ├── clarify_crew.py     ← ClarifyCrew + ClarifyInitCrew (conversation)
│   │   ├── vibe_crew.py        ← VibeCrew (psychology profiling)
│   │   ├── destination_crew.py ← DestinationCrew (city ranking)
│   │   ├── flight_crew.py      ← FlightCrew + FlightModifyCrew + FlightTimeSearchCrew
│   │   ├── hotel_crew.py       ← HotelCrew + HotelModifyCrew
│   │   ├── itinerary_crew.py   ← ItineraryCrew (parallel day generation)
│   │   ├── itinerary_patch_crew.py    ← Surgical day edits
│   │   ├── nearby_restaurants_crew.py ← Restaurant discovery
│   │   ├── nearby_amenities_crew.py   ← Hospital/ATM/pharmacy finder
│   │   ├── smart_modification_crew.py ← Catch-all modifier
│   │   └── suggestion_crew.py  ← UI chip generator (always last)
│   │
│   ├── prompts/
│   │   └── prompts.py          ← ALL system prompts (single source of truth)
│   │
│   ├── config/
│   │   ├── agents.yaml         ← Agent role/goal/backstory configs
│   │   └── tasks.yaml          ← Task description/expected_output configs
│   │
│   └── tools/                  ← External API wrappers (CrewAI BaseTool)
│       ├── flight_search_tool.py      ← Stub (Amadeus/Duffel ready)
│       ├── hotel_search_tool.py       ← Stub (Booking.com ready)
│       ├── destination_search_tool.py ← Stub (custom DB ready)
│       ├── tripadvisor_tool.py        ← Stub (TripAdvisor API ready)
│       └── osm_amenity_tool.py        ← LIVE (OpenStreetMap Overpass API)
│
└── tests/
    ├── unit/                   ← Model validation, router logic tests
    ├── integration/            ← Crew kickoff tests
    ├── e2e/                    ← Full journey tests
    └── fixtures/               ← Mock states for testing
```

---

## 🔑 Key Design Patterns

1. **Separation of Extraction and Conversation** — The ExtractorAgent (cheap GPT-4o-mini) parses data; the TrippieAgent (smart GPT-4o) generates replies. This prevents the chatty agent from hallucinating structured data.

2. **Sequential Process within Crews** — Every crew uses `Process.sequential`. Agent 1 outputs feed as `context` to Agent 2's task. No parallel agent communication within a crew (except ItineraryCrew's day tasks).

3. **Parallel Day Generation** — ItineraryCrew creates N async tasks (one per day). A 7-day trip generates all 7 days simultaneously, then an assembler agent validates and stitches them together.

4. **Single Shared State** — `TravelState` is the sole source of truth. Every crew reads from it (via `to_crew_inputs()`) and writes back to it (via `_merge_*` helpers in flow.py).

5. **Multi-Level Routing** — Simple map routing for obvious cases, LLM-based routing for ambiguous cases, modification short-circuits for post-plan changes.

6. **Tools as API Wrappers** — Each external API is wrapped as a CrewAI `BaseTool` with Pydantic input validation. Currently stubbed for development; plug in real APIs by replacing the `_run()` method.

7. **Prompt Centralization** — All prompts in one file. Agent YAML configs paraphrase them. Never scattered across crew files.
