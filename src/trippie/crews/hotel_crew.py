"""
hotel_crew.py — HotelCrew, HotelModifyCrew

HotelCrew: 2 agents — searches hotels then selects the best match.
HotelModifyCrew: 1 agent — handles post-itinerary hotel changes.

Default behavior: city-center, 3-4 star (comfort), no airport hotels.
Adapts fully to: honeymoon (boutique), family (kid amenities),
elders (accessible), budget (best value), luxury (5-star).
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from langchain_openai import ChatOpenAI

from ..state.models import HotelOutput
from ..tools.hotel_search_tool import HotelSearchTool


def get_fast_llm() -> str:
    return "gpt-4o-mini"


def get_smart_llm() -> str:
    return "gpt-4o-mini"


# ─── HOTEL CREW (main) ────────────────────────────────────────────────────────

@CrewBase
class HotelCrew:
    """
    Searches for hotels and selects the best match for the traveler.

    Agent 1 — HotelSearchAgent: calls hotel API, returns all options
    Agent 2 — HotelSelectorAgent: picks best, adds personalized descriptions

    Usage:
        result = HotelCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: HotelOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def hotel_search_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["hotel_search_agent"],
            llm=get_fast_llm(),
            tools=[HotelSearchTool()],
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @agent
    def hotel_selector_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["hotel_selector_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def search_hotels_task(self) -> Task:
        return Task(
            config=self.tasks_config["search_hotels_task"],
            agent=self.hotel_search_agent(),
        )

    @task
    def select_best_hotel_task(self) -> Task:
        return Task(
            config=self.tasks_config["select_best_hotel_task"],
            agent=self.hotel_selector_agent(),
            context=[self.search_hotels_task()],
            output_pydantic=HotelOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


# ─── HOTEL MODIFY CREW ────────────────────────────────────────────────────────

@CrewBase
class HotelModifyCrew:
    """
    Handles post-itinerary hotel changes.
    Understands modification requests: different area, with pool, cheaper, etc.

    Usage:
        result = HotelModifyCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: HotelOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def hotel_modify_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["hotel_modify_agent"],
            llm=get_smart_llm(),
            tools=[HotelSearchTool()],
            verbose=True,
            max_iter=8,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def search_alternative_hotels_task(self) -> Task:
        return Task(
            config=self.tasks_config["search_alternative_hotels_task"],
            agent=self.hotel_modify_agent(),
            output_pydantic=HotelOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
