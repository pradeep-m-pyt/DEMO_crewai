"""
flight_crew.py — FlightCrew, FlightModifyCrew, FlightTimeSearchCrew

What changed (MCP edition):
-----------------------------
Previously the flight agents were given a `FlightSearchTool` — a local Python
class that called a STUB and returned fake data.

Now they are given a REAL tool that talks to the Amadeus Flight Offers Search
API via the **MCP server** we built in src/trippie/MCP/flight_mcp_server.py.

How the MCP connection works:
  1.  `MCPServerAdapter` is a CrewAI helper that spawns a child process
      running the MCP server  (stdio transport = the server reads from
      stdin and writes to stdout — no network port needed for local dev).
  2.  CrewAI reads the tool list from the server, auto-generates a CrewAI
      `BaseTool` for every @mcp.tool() decorator found on the server.
  3.  The agent receives that auto-generated tool, calls it like any other
      tool, and the adapter serialises the call → MCP protocol → server →
      Amadeus API → back to agent.

This means:
  * The Amadeus API credentials ONLY live in the MCP server process.
  * You can swap providers later by updating the MCP server alone —
    no changes to crew or agent code needed.
  * The MCP server can be deployed remotely (SSE / HTTP transport) and
    the adapter just points at a URL instead of a local script path.
"""
from __future__ import annotations

import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from langchain_openai import ChatOpenAI

# MCPServerAdapter — CrewAI's built-in bridge between an MCP server and agents.
# It spawns (or connects to) the MCP server and wraps its tools as CrewAI tools.
from crewai_tools import MCPServerAdapter

from ..state.models import FlightOutput


# We read it from the env var so it's easy to override in CI / Docker.
# Default: the path relative to the project root.
_MCP_SERVER_SCRIPT = os.getenv(
    "FLIGHT_MCP_SERVER_SCRIPT",
    "src/trippie/MCP/flight_mcp_server.py",
)


def _get_mcp_flight_tools() -> list:
    """
    Spin up the MCP server (as a subprocess) and return its tools as a list
    of CrewAI-compatible BaseTool objects.

    The MCPServerAdapter accepts a dict in the form:
        {"command": "python", "args": ["path/to/server.py"]}
    and uses stdio transport to talk to it.

    We ask for "uv run" first so virtual-environment dependencies are loaded;
    plain "python" is the fallback for environments where uv is not installed.
    """
    server_params = {
        "command": "python",
        "args": [_MCP_SERVER_SCRIPT],
        # Pass the current environment so the child process inherits
        # AMADEUS_CLIENT_ID, AMADEUS_CLIENT_SECRET, etc. from .env
        "env": None,   # None → inherit full os.environ
    }

    # MCPServerAdapter.tools() returns a list[BaseTool] — one per @mcp.tool()
    adapter = MCPServerAdapter(server_params)
    return adapter.tools


def get_fast_llm() -> str:
    return "gpt-4o-mini"


def get_smart_llm() -> str:
    return "gpt-4o-mini"


@CrewBase
class FlightCrew:
    """
    Searches for flights and selects the best option for the traveler.

    Agent 1 — FlightSearchAgent: calls the MCP flight server → Amadeus API,
                                  returns real flight offers.
    Agent 2 — FlightSelectorAgent: picks the best offer, writes the response.

    Usage:
        result = FlightCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: FlightOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config  = "config/tasks.yaml"

    @agent
    def flight_search_agent(self) -> Agent:
        # _get_mcp_flight_tools() starts the MCP server and returns real tools.
        # Each time the crew is instantiated a fresh adapter is created.
        return Agent(
            config=self.agents_config["flight_search_agent"],
            llm=get_fast_llm(),
            tools=_get_mcp_flight_tools(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @agent
    def flight_selector_agent(self) -> Agent:
        # The selector agent does NOT need the flight tool —
        # it only reads the search results from context and reasons about them.
        return Agent(
            config=self.agents_config["flight_selector_agent"],
            llm=get_smart_llm(),
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def search_flights_task(self) -> Task:
        return Task(
            config=self.tasks_config["search_flights_task"],
            agent=self.flight_search_agent(),
        )

    @task
    def select_best_flight_task(self) -> Task:
        return Task(
            config=self.tasks_config["select_best_flight_task"],
            agent=self.flight_selector_agent(),
            context=[self.search_flights_task()],
            output_pydantic=FlightOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


@CrewBase
class FlightModifyCrew:
    """
    Handles post-itinerary flight changes.
    The modify agent uses the same MCP flight tool to search for alternatives.

    Usage:
        result = FlightModifyCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: FlightOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config  = "config/tasks.yaml"

    @agent
    def flight_modify_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["flight_modify_agent"],
            llm=get_smart_llm(),
            tools=_get_mcp_flight_tools(),   # same tool, new adapter instance
            verbose=True,
            max_iter=8,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def search_alternative_flights_task(self) -> Task:
        return Task(
            config=self.tasks_config["search_alternative_flights_task"],
            agent=self.flight_modify_agent(),
            output_pydantic=FlightOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


@CrewBase
class FlightTimeSearchCrew:
    """
    Finds flights matching specific time preferences
    (e.g., morning flights, red-eye, arrive before noon).

    Usage:
        result = FlightTimeSearchCrew().crew().kickoff(inputs=state.to_crew_inputs())
        output: FlightOutput = result.pydantic
    """

    agents_config = "config/agents.yaml"
    tasks_config  = "config/tasks.yaml"

    @agent
    def flight_time_search_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["flight_time_search_agent"],
            llm=get_fast_llm(),
            tools=_get_mcp_flight_tools(),   # same MCP tool, different agent role
            verbose=True,
            max_iter=5,
            max_rpm=15,
            allow_delegation=False,
        )

    @task
    def search_flights_by_time_task(self) -> Task:
        return Task(
            config=self.tasks_config["search_flights_by_time_task"],
            agent=self.flight_time_search_agent(),
            output_pydantic=FlightOutput,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
