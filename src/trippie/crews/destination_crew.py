"""
destination_crew.py — DestinationCrew

Two-agent crew: fetches candidate cities then ranks them using the full
traveler profile. Implements the RECOMMEND_DESTINATIONS_PROMPT logic.

Agent 1 — DestinationFetcherAgent: retrieves city metadata from destination DB
Agent 2 — DestinationRankerAgent: scores and ranks using traveler profile

The ranker applies: popularity-first, interest matching, seasonal awareness,
group-type suitability, and pace-based city count calculation.
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai_tools import MCPServerAdapter

from ..state.models import DestinationOutput


# MCP City Server config
_CITY_MCP_SERVER_SCRIPT = os.getenv(
    "CITY_MCP_SERVER_SCRIPT",
    "src/trippie/MCP/city_mcp_server.py",
)


def _get_mcp_city_tools() -> list:
    """
    Spin up the City MCP server and return its tools.
    """
    server_params = {
        "command": "python",
        "args": [_CITY_MCP_SERVER_SCRIPT],
        "env": None,   # inherit os.environ
    }
    adapter = MCPServerAdapter(server_params)
    return adapter.tools


def get_smart_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class DestinationCrew:
    """
    Fetches and ranks destination cities using PYT MCP tools.
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def destination_fetcher_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["destination_fetcher_agent"],
            llm=get_smart_llm(),
            tools=_get_mcp_city_tools(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @agent
    def destination_ranker_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["destination_ranker_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=8,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def fetch_destination_cities_task(self) -> Task:
        return Task(
            config=self.tasks_config["fetch_destination_cities_task"],
            agent=self.destination_fetcher_agent(),
        )

    @task
    def rank_destinations_task(self) -> Task:
        return Task(
            config=self.tasks_config["rank_destinations_task"],
            agent=self.destination_ranker_agent(),
            context=[self.fetch_destination_cities_task()],
            output_pydantic=DestinationOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
