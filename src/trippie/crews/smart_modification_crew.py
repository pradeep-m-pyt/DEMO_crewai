"""
smart_modification_crew.py — SmartModificationCrew

Intelligent coordinator for ALL post-itinerary modifications.
Uses LLM reasoning to understand intent, then executes with the right tool.

Modification types handled:
  hotel_swap        — find and switch to a different hotel
  add_activity      — add a new activity to a specific day
  remove_activity   — remove an activity from a specific day
  replace_activity  — swap one activity for another
  city_change       — change one of the cities in the itinerary
  date_change       — shift travel dates
  regenerate_day    — full regeneration of one day

This is the catch-all for modification_node="modification" in the flow.
For more targeted modifications (itinerary_patch, hotel_modify, flight_modify),
the flow routes directly to those dedicated crews.
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from langchain_openai import ChatOpenAI

from ..state.models import ModificationOutput
from ..tools.hotel_search_tool import HotelSearchTool
from ..tools.tripadvisor_tool import TripAdvisorTool


def get_smart_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class SmartModificationCrew:
    """
    Catch-all intelligent modification coordinator for post-itinerary changes.

    Has access to hotel search and TripAdvisor tools.
    Uses LLM to classify + execute the right modification.

    Usage:
        result = SmartModificationCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: ModificationOutput = result.pydantic
        # Apply output.updated_data to state based on output.modification_type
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
