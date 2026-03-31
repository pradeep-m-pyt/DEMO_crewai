"""
suggestion_crew.py — SuggestionCrew

Terminal crew — ALWAYS the last step in every flow path.
Generates 3-5 contextual UI suggestion chips.

Chips are what the USER would click/say — 2-5 words max.
No questions, no colons, no repetition of what's already known.
Uses GPT-4o-mini (cheap + fast — it's just short strings).

Examples by context:
  After "who are you traveling with?" →  ["Solo", "Couple", "Family", "Friends"]
  After flight selected              →  ["Looks great!", "Earlier flight", "Business class"]
  After itinerary shown              →  ["Change day 3", "Swap hotel", "Looks perfect!"]
  After "shall I build?"             →  ["Yes, build it!", "Change dates", "Add a city"]
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from langchain_openai import ChatOpenAI

from ..state.models import SuggestionOutput


def get_fast_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class SuggestionCrew:
    """
    Generates 3-5 contextual UI suggestion chips.
    Always the last step — every flow path ends here before output.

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
            llm=get_fast_llm(),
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
