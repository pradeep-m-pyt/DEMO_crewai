"""
remaining_crews.py — Core specialized crews:

- SmartModificationCrew: intelligent post-itinerary modification coordinator
- SuggestionCrew: generates UI suggestion chips
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
# from langchain_openai import ChatOpenAI

from ..state.models import (
    ModificationOutput, SuggestionOutput
)
from ..tools.hotel_search_tool import HotelSearchTool
from ..tools.tripadvisor_tool import TripAdvisorTool


def get_fast_llm() -> str:
    return "gpt-4o-mini"


def get_smart_llm() -> str:
    return "gpt-4o-mini"


# ─── SMART MODIFICATION CREW ─────────────────────────────────────────────────

@CrewBase
class SmartModificationCrew:
    """
    Intelligent coordinator for post-itinerary modifications.
    Uses LLM reasoning to understand the modification type, then executes it
    using the appropriate tools (hotel search, activity patch).

    Handles: hotel swap, add/remove/replace activity,
    city change, date change, full day regeneration.

    Usage:
        result = SmartModificationCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: ModificationOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def smart_modification_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["smart_modification_agent"],
            llm=get_smart_llm(),
            tools=[
                HotelSearchTool(),
                TripAdvisorTool(),
            ],
            verbose=True,
            max_iter=10,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def smart_modification_task(self) -> Task:
        return Task(
            config=self.tasks_config["smart_modification_task"],
            agent=self.smart_modification_agent(),
            output_pydantic=ModificationOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


# ─── SUGGESTION CREW ─────────────────────────────────────────────────────────

@CrewBase
class SuggestionCrew:
    """
    Terminal crew — always the last step in every flow path.
    Generates 3-5 contextual UI suggestion chips for what the user can do next.

    Rules: 2-5 words per chip, no questions, no colons, no repeats.
    Chips are what the USER would say/click.

    Usage:
        result = SuggestionCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: SuggestionOutput = result.pydantic
        state.suggestions = output.suggestions
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def suggestion_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["suggestion_agent"],
            llm=get_fast_llm(),          # cheap and fast — just chips
            verbose=True,
            max_iter=3,
            max_rpm=20,
            allow_delegation=False,
        )

    @task
    def generate_suggestions_task(self) -> Task:
        return Task(
            config=self.tasks_config["generate_suggestions_task"],
            agent=self.suggestion_agent(),
            output_pydantic=SuggestionOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
