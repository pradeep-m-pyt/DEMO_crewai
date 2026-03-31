"""
itinerary_crew.py — ItineraryCrew

The most complex crew in the system. 3 agents, N async tasks (one per day).

Architecture:
  Agent 1 — QueryGeneratorAgent: generates TripAdvisor search queries
  Agent 2 — DayBuilderAgent: generates ONE day (N instances run in PARALLEL)
  Agent 3 — ItineraryAssemblerAgent: waits for all days, assembles + validates

Key optimization: async_execution=True on all day tasks = all days generate
simultaneously instead of one-by-one. 7-day trip takes ~same time as 1 day.

Implements GENERATE_DAY_ITINERARY_PROMPT rules exactly:
- Fixed slot times: 09:00 / 13:00 / 16:00 / 20:00 ONLY
- Exact activity counts per pace (slow/moderate: 3, packed: 3-4)
- Arrival day: ONLY airport arrival + hotel check-in (2 activities)
- Departure day: ONLY breakfast + airport transfer (2 activities)
"""
from __future__ import annotations

import os
from typing import List
from datetime import datetime, timedelta
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task


from ..state.models import ItineraryOutput, TravelState
from ..tools.tripadvisor_tool import TripAdvisorTool
from ..tools.osm_amenity_tool import OSMAmenityTool


def get_smart_llm() -> str:
    return "gpt-4o-mini"


def get_assembler_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class ItineraryCrew:
    """
    Generates the complete day-by-day itinerary for the trip.

    Usage:
        result = ItineraryCrew().crew(state).kickoff(inputs=state.to_crew_inputs())
        output: ItineraryOutput = result.pydantic

    Note: crew() takes state as argument to build N day tasks dynamically.
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    # ── Agents ───────────────────────────────────────────────────────────────

    @agent
    def query_generator_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["query_generator_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=3,
            max_rpm=15,
            allow_delegation=False,
        )

    @agent
    def day_builder_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["day_builder_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=8,
            max_rpm=10,              # conservative: many parallel calls
            allow_delegation=False,
        )

    @agent
    def itinerary_assembler_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["itinerary_assembler_agent"],
            llm=get_assembler_llm(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    # ── Dynamic crew builder ──────────────────────────────────────────────────

    def crew(self, state: TravelState | None = None) -> Crew:
        """
        Build the crew dynamically based on number of trip days.
        Each day gets its own async task — all run in parallel.

        Args:
            state: TravelState with trip_context.num_days set
        """
        if state is None:
            num_days = 7
            start_date = datetime.now()
        else:
            num_days = state.trip_context.num_days or 7
            try:
                start_date = datetime.strptime(
                    state.trip_context.start_date or str(datetime.now().date()),
                    "%Y-%m-%d"
                )
            except ValueError:
                start_date = datetime.now()
        city_day_plan = list(getattr(state, "city_day_plan", []) or [])
        if not city_day_plan:
            fallback_city = None
            if state is not None:
                fallback_city = (
                    state.trip_context.selected_destinations[0]
                    if state.trip_context.selected_destinations
                    else state.trip_context.destination
                )
            city_day_plan = [fallback_city or "Destination"] * num_days

        agent_q = self.query_generator_agent()
        agent_d = self.day_builder_agent()
        agent_a = self.itinerary_assembler_agent()

        # ── Step 1: Generate search queries ──────────────────────────────────
        query_task = Task(
            config=self.tasks_config["generate_search_queries_task"],
            agent=agent_q,
        )

        # ── Step 2: Build each day in parallel ───────────────────────────────
        day_tasks: List[Task] = []
        for day_num in range(1, num_days + 1):
            day_date = start_date + timedelta(days=day_num - 1)
            is_arrival = (day_num == 1)
            is_departure = (day_num == num_days)
            city_name = city_day_plan[min(day_num - 1, len(city_day_plan) - 1)]

            day_task = Task(
                description=(
                    self.tasks_config["generate_day_itinerary_task"]["description"]
                    .replace("{day_number}", str(day_num))
                    .replace("{date}", day_date.strftime("%Y-%m-%d"))
                    .replace("{city}", city_name)
                    .replace("{is_arrival}", str(is_arrival))
                    .replace("{is_departure}", str(is_departure))
                ),
                expected_output=self.tasks_config["generate_day_itinerary_task"]["expected_output"],
                agent=agent_d,
                context=[query_task],          # receives search query results
                async_execution=True,          # KEY: all days run in parallel!
            )
            day_tasks.append(day_task)

        # ── Step 3: Assemble all days (waits for all parallel tasks) ─────────
        assemble_task = Task(
            config=self.tasks_config["assemble_itinerary_task"],
            agent=agent_a,
            context=day_tasks,                 # waits for ALL day tasks
            output_pydantic=ItineraryOutput,
        )

        all_tasks = [query_task] + day_tasks + [assemble_task]

        return Crew(
            agents=[agent_q, agent_d, agent_a],
            tasks=all_tasks,
            process=Process.sequential,
            verbose=True,
        )
