import os
import re
import requests

from pathlib import Path
from dotenv import load_dotenv
from bs4 import BeautifulSoup

load_dotenv(
    Path(__file__).resolve().parent.parent / ".env"
)


# Tool 1: Retrieve ServiceNow incident

def get_incident_details(incident_number: str) -> dict:
    """Retrieve ServiceNow incident details using an incident number."""

    if not re.fullmatch(r"INC\d+", incident_number):
        return {"error": "Invalid incident number"}

    try:
        base_url = os.environ["SERVICENOW_URL"].rstrip("/")
        auth = (os.environ["SERVICENOW_USER"], os.environ["SERVICENOW_PASSWORD"])
    except KeyError as exc:
        return {"error": f"Missing ServiceNow configuration: {exc.args[0]}"}

    try:
        response = requests.get(
            f"{base_url}/api/now/v2/table/incident",
            auth=auth,
            headers={"Accept": "application/json"},
            params={
                "sysparm_query": f"number={incident_number}",
                "sysparm_limit": 1,
                "sysparm_display_value": "true",
                "sysparm_fields": (
                    "number,sys_id,opened_at,opened_by,"
                    "short_description,description,caller_id,"
                    "priority,state,category,assignment_group,"
                    "assigned_to,sys_updated_on,sys_updated_by,"
                    "close_code,close_notes"
                )
            },
            timeout=30
        )
        response.raise_for_status()
        payload = response.json()
    except requests.HTTPError as exc:
        return {"error": f"ServiceNow lookup failed (HTTP {exc.response.status_code})"}
    except requests.exceptions.JSONDecodeError:
        return {"error": "ServiceNow returned invalid JSON"}
    except requests.RequestException:
        return {"error": "Could not complete the ServiceNow request"}

    records = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(records, list) or (records and not isinstance(records[0], dict)):
        return {"error": "ServiceNow returned an unexpected incident response"}

    if records:
        return records[0]

    return {"error": "Incident not found"}


# Tool 2: Retrieve Airflow logs

def get_airflow_logs(
    dag_id: str,
    task_id: str,
    run_id: str
) -> dict:
    """Retrieve execution logs for a specific Airflow task run."""

    logs_dir = (
        Path(__file__).resolve().parents[2]
        / "airflow"
        / "logs"
    ).resolve()

    if dag_id != "inventory_pipeline_demo":
        return {"error": "Unknown demo DAG"}

    allowed_tasks = {
        "extract_inventory",
        "transform_inventory",
        "load_inventory",
        "validate_inventory"
    }

    if task_id not in allowed_tasks:
        return {"error": "Unknown task"}

    if not run_id or "/" in run_id or "\\" in run_id:
        return {"error": "Invalid run ID"}

    folder = (
        logs_dir
        / f"dag_id={dag_id}"
        / f"run_id={run_id}"
        / f"task_id={task_id}"
    ).resolve()

    if not folder.is_relative_to(logs_dir):
        return {"error": "Invalid log path"}

    log_files = sorted(
        folder.glob("attempt=*.log"),
        key=lambda p: p.stat().st_mtime
    )

    if not log_files:
        return {"error": "No matching log files found"}

    latest_log = log_files[-1].resolve()

    if not latest_log.is_relative_to(logs_dir):
        return {"error": "Invalid log file"}

    content = latest_log.read_text(
        encoding="utf-8",
        errors="replace"
    )

    return {
        "dag_id": dag_id,
        "task_id": task_id,
        "run_id": run_id,
        "logs": content[-15000:]
    }


# Tool 3: Retrieve Confluence runbook

def get_confluence_runbook() -> dict:
    """Retrieve the database connection timeout runbook from Confluence."""

    page_id = os.environ["CONFLUENCE_PAGE_ID"]

    base_url = os.environ["CONFLUENCE_URL"].rstrip("/")

    url = (
        f"{base_url}/wiki/api/v2/pages/{page_id}"
    )

    response = requests.get(
        url,
        auth=(
            os.environ["CONFLUENCE_EMAIL"],
            os.environ["CONFLUENCE_API_TOKEN"]
        ),
        headers={"Accept": "application/json"},
        params={"body-format": "storage"},
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    html = data["body"]["storage"]["value"]

    content = BeautifulSoup(
        html,
        "html.parser"
    ).get_text(separator="\n", strip=True)

    return {
        "title": data["title"],
        "page_id": page_id,
        "content": content,
        "source_url": (
            f"{base_url}/wiki/pages/"
            f"viewpage.action?pageId={page_id}"
        )
    }
