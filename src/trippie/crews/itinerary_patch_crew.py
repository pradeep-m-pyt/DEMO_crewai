"""
itinerary_patch_crew.py — ItineraryPatchCrew

Surgical single-day modification. Touches ONLY the requested change.
All other activities on the target day are preserved exactly as-is.

Handles:
  - add_activity    → insert at correct time slot
  - remove_activity → remove only that entry, adjust count
  - replace_activity → swap exactly that activity
  - change_time     → move activity to different slot

Uses TripAdvisorTool to search for replacement activities when needed.
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from langchain_openai import ChatOpenAI

from ..state.models import PatchOutput
from ..tools.tripadvisor_tool import TripAdvisorTool


def get_smart_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class ItineraryPatchCrew:
    """
    Applies surgical modifications to a specific day of the itinerary.
    Receives full itinerary in state, returns ONLY the patched day.

    Usage:
        result = ItineraryPatchCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: PatchOutput = result.pydantic
        # Merge into state.itinerary[output.day_number - 1]
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def itinerary_patch_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["itinerary_patch_agent"],
            llm=get_smart_llm(),
            tools=[TripAdvisorTool()],
            verbose=True,
            max_iter=8,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def patch_itinerary_day_task(self) -> Task:
        return Task(
            config=self.tasks_config["patch_itinerary_day_task"],
            agent=self.itinerary_patch_agent(),
            output_pydantic=PatchOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
