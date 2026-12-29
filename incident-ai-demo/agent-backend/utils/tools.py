import os
import re
import requests

from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from bs4 import BeautifulSoup

load_dotenv(
    Path(__file__).resolve().parents[1] / ".env"
)


# Tool 1: Retrieve ServiceNow incident

def _servicenow_get(resource: str, params: dict) -> tuple:
    try:
        base_url = os.environ["SERVICENOW_URL"].rstrip("/")
        auth = (os.environ["SERVICENOW_USER"], os.environ["SERVICENOW_PASSWORD"])
    except KeyError as exc:
        return None, f"Missing ServiceNow configuration: {exc.args[0]}"

    try:
        response = requests.get(
            f"{base_url}/api/now/{resource}",
            auth=auth,
            headers={"Accept": "application/json"},
            params=params,
            timeout=30,
            allow_redirects=False,
        )
        if 300 <= response.status_code < 400:
            return None, (
                f"ServiceNow redirected the API request (HTTP {response.status_code}). "
                "Check the configured instance URL and API authentication."
            )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
        if content_type == "text/html" or response.text.lstrip().startswith("<"):
            if re.search(r"<title\b[^>]*>\s*Instance Hibernating page\s*</title\s*>", response.text, re.I):
                return None, (
                    "The ServiceNow instance is hibernating. Wake it from the "
                    "ServiceNow Developer portal, then retry the lookup."
                )
            return None, (
                "ServiceNow returned an HTML page. Check the configured instance "
                "URL and API authentication."
            )
        return response.json(), None
    except requests.HTTPError as exc:
        return None, f"ServiceNow lookup failed (HTTP {exc.response.status_code})"
    except requests.exceptions.JSONDecodeError:
        return None, "ServiceNow returned invalid JSON"
    except requests.RequestException:
        return None, "Could not complete the ServiceNow request"


def get_incident_details(incident_number: str) -> dict:
    """Retrieve ServiceNow incident details using an incident number."""
    incident_number = incident_number.strip().upper()
    if not re.fullmatch(r"INC\d+", incident_number):
        return {"error": "Invalid incident number"}

    payload, error = _servicenow_get("v2/table/incident", {
        "sysparm_query": f"number={incident_number}",
        "sysparm_limit": 1,
        "sysparm_display_value": "true",
        "sysparm_fields": (
            "number,sys_id,opened_at,opened_by,"
            "short_description,description,caller_id,"
            "priority,state,category,assignment_group,"
            "assigned_to,sys_updated_on,sys_updated_by,"
            "close_code,close_notes,resolved_at,closed_at"
        ),
    })
    if error:
        return {"error": error}

    records = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(records, list) or (records and not isinstance(records[0], dict)):
        return {"error": "ServiceNow returned an unexpected incident response"}

    if records:
        return records[0]

    return {"error": "Incident not found"}


def count_incidents_on_hold() -> dict:
    """Count all On Hold incidents visible to the configured ServiceNow account."""
    result = count_incidents(state="On Hold")
    if "count" in result:
        return {"state": "On Hold", **result}
    return result


def _incident_query(
    state: str = "", priority: int = 0, keyword: str = "",
    assignee: str = "", assignment_group: str = "",
    opened_from: str = "", opened_before: str = "",
) -> str:
    """Build a ServiceNow query from supported filters."""
    states = {
        "new": "1", "in progress": "2",
        "on hold": os.getenv("SERVICENOW_ON_HOLD_STATE", "3"),
        "resolved": "6", "closed": "7", "canceled": "8",
    }
    clauses = []
    if state.strip():
        value = states.get(state.strip().casefold())
        if value is None or not re.fullmatch(r"-?[0-9]+", value):
            raise ValueError("Unsupported or misconfigured incident state")
        clauses.append(f"state={value}")
    if priority:
        if not 1 <= priority <= 5:
            raise ValueError("Priority must be from 1 to 5")
        clauses.append(f"priority={priority}")
    for field, operator, value in (
        ("assigned_to.name", "=", assignee),
        ("assignment_group.name", "=", assignment_group),
        ("short_description", "LIKE", keyword),
    ):
        value = value.strip()
        if value:
            if re.search(r"[\x00-\x1f\x7f^]", value) or value.casefold().startswith("javascript:"):
                raise ValueError("Invalid incident filter value")
            clauses.append(f"{field}{operator}{value}")
    for operator, value in ((">=", opened_from), ("<", opened_before)):
        if value:
            day = date.fromisoformat(value)
            clauses.append(f"opened_at{operator}{day.isoformat()} 00:00:00")
    return "^".join(clauses)


def count_incidents(
    state: str = "", priority: int = 0, keyword: str = "",
    assignee: str = "", assignment_group: str = "",
    opened_from: str = "", opened_before: str = "",
) -> dict:
    """Count all visible incidents matching optional filters.

    State accepts New, In Progress, On Hold, Resolved, Closed, or Canceled.
    Priority is 1 to 5, or 0 for any. Keyword matches the short description.
    Assignee and assignment group match exact display names.
    Opened dates use YYYY-MM-DD and ServiceNow's query time zone.
    opened_from is inclusive and opened_before is exclusive.
    """
    try:
        query = _incident_query(
            state, priority, keyword, assignee, assignment_group, opened_from, opened_before
        )
    except ValueError as exc:
        return {"error": str(exc)}
    payload, error = _servicenow_get("stats/incident", {
        "sysparm_query": query,
        "sysparm_count": "true",
    })
    if error:
        return {"error": error}

    result = payload.get("result") if isinstance(payload, dict) else None
    stats = result.get("stats") if isinstance(result, dict) else None
    count = stats.get("count") if isinstance(stats, dict) else None
    if not re.fullmatch(r"[0-9]+", str(count)):
        return {"error": "ServiceNow returned an unexpected incident count"}
    return {"count": int(count)}


def search_incidents(
    state: str = "", priority: int = 0, keyword: str = "",
    assignee: str = "", assignment_group: str = "",
    limit: int = 20, offset: int = 0,
    opened_from: str = "", opened_before: str = "",
) -> dict:
    """List visible incidents by newest opened date first.

    State accepts New, In Progress, On Hold, Resolved, Closed, or Canceled.
    Priority is 1 to 5, or 0 for any. Keyword matches the short description.
    Assignee and assignment group match exact display names. Limit is 1 to 50.
    Use next_offset if supplied to retrieve the next page with the same filters.
    Opened dates use YYYY-MM-DD and ServiceNow's query time zone.
    opened_from is inclusive and opened_before is exclusive.
    """
    if not 1 <= limit <= 50 or offset < 0:
        return {"error": "Limit must be 1 to 50 and offset must be nonnegative"}
    try:
        query = _incident_query(
            state, priority, keyword, assignee, assignment_group, opened_from, opened_before
        )
    except ValueError as exc:
        return {"error": str(exc)}
    order = "ORDERBYDESCopened_at^ORDERBYsys_id"
    payload, error = _servicenow_get("v2/table/incident", {
        "sysparm_query": f"{query}^{order}" if query else order,
        "sysparm_limit": limit,
        "sysparm_offset": offset,
        "sysparm_display_value": "true",
        "sysparm_fields": (
            "number,short_description,priority,state,assigned_to,"
            "assignment_group,opened_at,sys_updated_on"
        ),
    })
    if error:
        return {"error": error}
    records = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        return {"error": "ServiceNow returned an unexpected incident response"}
    result = {"incidents": records}
    if len(records) == limit:
        result["next_offset"] = offset + limit
    return result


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

    run_folder = logs_dir / f"dag_id={dag_id}" / f"run_id={run_id}"
    # Docker Desktop encodes colons on Windows bind mounts.
    if not run_folder.is_dir():
        run_folder = run_folder.with_name(run_folder.name.replace(":", "\uf03a"))
    folder = (
        run_folder
        / f"task_id={task_id}"
    ).resolve()

    if not folder.is_relative_to(logs_dir):
        return {"error": "Invalid log path"}

    log_files = sorted(
        (p for p in folder.glob("attempt=*.log") if p.stem[8:].isdigit()),
        key=lambda p: int(p.stem[8:])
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
