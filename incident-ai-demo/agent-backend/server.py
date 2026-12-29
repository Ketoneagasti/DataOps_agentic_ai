"""Serve the flat backend under its existing ADK application name."""
from pathlib import Path

import uvicorn
from google.adk.cli.fast_api import get_fast_api_app
from google.adk.cli.utils.base_agent_loader import BaseAgentLoader

from agent import root_agent

APP_NAME = "incident_agent"
STORAGE = Path(__file__).resolve().parent / ".adk"


class IncidentLoader(BaseAgentLoader):
    def list_agents(self):
        return [APP_NAME]

    def load_agent(self, agent_name):
        if agent_name != APP_NAME:
            raise ValueError(f"Unknown app: {agent_name}")
        return root_agent


def create_app():
    STORAGE.mkdir(exist_ok=True)
    return get_fast_api_app(
        agents_dir=str(STORAGE),
        agent_loader=IncidentLoader(),
        session_service_uri=f"sqlite:///{STORAGE.as_posix()}/session.db",
        web=False,
    )


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)

