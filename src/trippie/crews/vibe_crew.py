"""
vibe_crew.py — VibeCrew

Lightweight single-agent crew that runs after every clarify step.
Analyzes conversation signals and builds a traveler psychology profile.
Profile influences: destination ranking, hotel selection, activity choice, tone.

Always fast (GPT-4o-mini), always runs, output feeds into all downstream crews.
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task


from ..state.models import VibeOutput


def get_fast_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class VibeCrew:
    """
    Builds and updates the traveler's psychological vibe profile.
    Single agent, single task — runs after every clarify step.

    Usage:
        result = VibeCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: VibeOutput = result.pydantic
        state.vibe_profile = output.profile.model_dump()
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def vibe_profiler_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["vibe_profiler_agent"],
            llm=get_fast_llm(),
            verbose=True,
            max_iter=3,               # simple classification task
            max_rpm=20,
            allow_delegation=False,
        )

    @task
    def build_vibe_profile_task(self) -> Task:
        return Task(
            config=self.tasks_config["build_vibe_profile_task"],
            agent=self.vibe_profiler_agent(),
            output_pydantic=VibeOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
