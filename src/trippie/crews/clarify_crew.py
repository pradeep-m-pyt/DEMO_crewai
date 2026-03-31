"""
clarify_crew.py — ClarifyCrew and ClarifyInitCrew

Handles all conversational data collection. Two agents work sequentially:
1. ExtractorAgent: parses user message into structured JSON
2. TrippieAgent: generates the next natural reply asking for missing info

Both init and ongoing clarify use the same crew structure but different
task descriptions (handled via config).
"""
from __future__ import annotations

import os
from datetime import date
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task


from ..state.models import ClarifyOutput, ExtractedFields
from ..prompts.prompts import TRIPPIE_SYSTEM_PROMPT, EXTRACT_SYSTEM_PROMPT


# ─── LLM instances ──────────────────────────────────────────────────────────

def get_fast_llm() -> str:
    """GPT-4o-mini for fast, cheap tasks (extraction, suggestions)."""
    return "gpt-4o-mini"


def get_smart_llm() -> str:
    """GPT-4o-mini for Trippie's conversational responses (testing mode)."""
    return "gpt-4o-mini"


# ─── CLARIFY CREW ────────────────────────────────────────────────────────────

@CrewBase
class ClarifyCrew:
    """
    Handles ongoing conversational data collection.
    Triggered every time the user sends a message during planning phase.

    Flow:
        user_input → ExtractorAgent (parse JSON) → TrippieAgent (respond)

    Usage:
        result = ClarifyCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: ClarifyOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    # ── Agents ──────────────────────────────────────────────────────────────

    @agent
    def extractor_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["extractor_agent"],
            llm=get_fast_llm(),
            verbose=True,
            max_iter=3,              # extraction is deterministic, needs few iterations
            max_rpm=20,
            allow_delegation=False,
        )

    @agent
    def trippie_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["trippie_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    # ── Tasks ────────────────────────────────────────────────────────────────

    @task
    def extract_trip_fields_task(self) -> Task:
        return Task(
            config=self.tasks_config["extract_trip_fields_task"],
            agent=self.extractor_agent(),
            output_pydantic=ExtractedFields,
        )

    @task
    def clarify_and_respond_task(self) -> Task:
        return Task(
            config=self.tasks_config["clarify_and_respond_task"],
            agent=self.trippie_agent(),
            context=[self.extract_trip_fields_task()],  # receives extracted fields
            output_pydantic=ClarifyOutput,
        )

    # ── Crew ─────────────────────────────────────────────────────────────────

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,   # extract THEN respond
            verbose=True,
        )


# ─── CLARIFY INIT CREW ───────────────────────────────────────────────────────

@CrewBase
class ClarifyInitCrew:
    """
    Handles the FIRST message from a brand new user.
    Same structure as ClarifyCrew but Trippie introduces herself and
    starts with the very first question (travel group).

    Usage:
        result = ClarifyInitCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: ClarifyOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def extractor_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["extractor_agent"],
            llm=get_fast_llm(),
            verbose=True,
            max_iter=3,
            max_rpm=20,
            allow_delegation=False,
        )

    @agent
    def trippie_agent(self) -> Agent:
        # Same agent but system prompt addition for first-message greeting
        base_config = self.agents_config["trippie_agent"]
        return Agent(
            role=base_config["role"],
            goal=base_config["goal"],
            backstory=base_config["backstory"] + (
                "\n\nFIRST MESSAGE RULE: This is the user's very first message. "
                "Greet them warmly (but briefly — 1 sentence max for greeting). "
                "Then immediately ask WHO they are traveling with: "
                "solo, couple, family, or friends. "
                "Do NOT ask about destination or dates yet. "
                "Do NOT introduce yourself more than once."
            ),
            llm=get_smart_llm(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def extract_trip_fields_task(self) -> Task:
        return Task(
            config=self.tasks_config["extract_trip_fields_task"],
            agent=self.extractor_agent(),
            output_pydantic=ExtractedFields,
        )

    @task
    def clarify_and_respond_task(self) -> Task:
        return Task(
            config=self.tasks_config["clarify_and_respond_task"],
            agent=self.trippie_agent(),
            context=[self.extract_trip_fields_task()],
            output_pydantic=ClarifyOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
