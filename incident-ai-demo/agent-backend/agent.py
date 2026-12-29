import os

from google.adk.agents import Agent

from prompt import correlation, healing, impact, pipeline, root, runbook, servicenow
from utils.changes import handle_confirmation, preview_incident_change

from utils.recovery import preview_recovery, check_recovery
from utils.correlation import correlate_changes
from utils.impact import analyze_impact
from utils.history import find_similar_incidents
from utils.github_tools import get_pipeline_source
from utils.tools import (
    count_incidents,
    get_airflow_logs,
    get_confluence_runbook,
    get_incident_details,
    search_incidents,
)

MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

servicenow_agent = Agent(
    name="servicenow_specialist",
    mode="single_turn",
    model=MODEL,
    description=servicenow.DESCRIPTION,
    instruction=servicenow.INSTRUCTION,
    tools=[find_similar_incidents, get_incident_details, count_incidents, search_incidents],
)

pipeline_agent = Agent(
    name="airflow_pipeline_specialist",
    mode="single_turn",
    model=MODEL,
    description=pipeline.DESCRIPTION,
    instruction=pipeline.INSTRUCTION,
    tools=[get_airflow_logs, get_pipeline_source],
)

runbook_agent = Agent(
    name="runbook_specialist",
    mode="single_turn",
    model=MODEL,
    description=runbook.DESCRIPTION,
    instruction=runbook.INSTRUCTION,
    tools=[get_confluence_runbook],
)

healing_agent = Agent(
    name="self_healing_specialist",
    mode="single_turn",
    model=MODEL,
    description=healing.DESCRIPTION,
    instruction=healing.INSTRUCTION,
    tools=[preview_recovery, check_recovery],
)

correlation_agent = Agent(
    name="github_change_specialist",
    mode="single_turn",
    model=MODEL,
    description=correlation.DESCRIPTION,
    instruction=correlation.INSTRUCTION,
    tools=[correlate_changes],
)

impact_agent = Agent(
    name="impact_specialist",
    mode="single_turn",
    model=MODEL,
    description=impact.DESCRIPTION,
    instruction=impact.INSTRUCTION,
    tools=[analyze_impact],
)

root_agent = Agent(
    name="dataops_incident_orchestrator",
    before_agent_callback=handle_confirmation,
    tools=[preview_incident_change],
    model=MODEL,
    description=root.DESCRIPTION,
    instruction=root.INSTRUCTION,
    sub_agents=[servicenow_agent, pipeline_agent, runbook_agent, healing_agent, correlation_agent, impact_agent],
)
