"""Approval-gated replay of one simulated inventory timeout per source run."""
import hashlib
import os
import re
import time
from urllib.parse import quote

import requests
from google.adk.tools import ToolContext

from .tools import get_airflow_logs

DAG = "inventory_pipeline_demo"
BASE = "http://127.0.0.1:8080"
RUNS = f"/api/v2/dags/{DAG}/dagRuns"


def recovery_id(run):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:+~-]{0,249}", run) or run.startswith("heal__"):
        raise ValueError("Provide the original inventory run ID. Recovery runs cannot be replayed.")
    return "heal__" + hashlib.sha256(run.encode()).hexdigest()[:24]


def api(method, path, *, missing=False, **kwargs):
    try:
        response = requests.request(method, BASE + path, timeout=6, allow_redirects=False, **kwargs)
        if missing and response.status_code == 404:
            return None
        if response.status_code not in (200, 201, 202):
            raise ValueError(f"Airflow returned HTTP {response.status_code}. Check the run and API access.")
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Unexpected Airflow response.")
        return data
    except requests.RequestException as exc:
        raise ValueError("Cannot verify local Airflow on port 8080. Check Docker and API access.") from exc


def credentials():
    user, password = os.getenv("AIRFLOW_USERNAME"), os.getenv("AIRFLOW_PASSWORD")
    if not user or not password:
        raise ValueError("Set AIRFLOW_USERNAME and AIRFLOW_PASSWORD in agent-backend/.env and restart ADK.")
    token = api("POST", "/auth/token", json={"username": user, "password": password}).get("access_token")
    if not token:
        raise ValueError("Airflow authentication failed.")
    return {"Authorization": f"Bearer {token}"}


def eligible(run, headers):
    path = RUNS + "/" + quote(run, safe="")
    source = api("GET", path, headers=headers)
    task = api("GET", path + "/taskInstances/load_inventory", headers=headers)
    if source.get("state") != "failed" or task.get("state") != "failed":
        raise ValueError("Both the source run and load_inventory must still be failed.")
    logs = get_airflow_logs(DAG, "load_inventory", run)
    if "DB_CONN_TIMEOUT:" not in logs.get("logs", ""):
        raise ValueError("No supported DB_CONN_TIMEOUT in the latest local load log.")
    if not isinstance(task.get("try_number"), int):
        raise ValueError("Cannot verify the failed attempt.")
    return task["try_number"]


def status(run, headers):
    target = recovery_id(run)
    path = RUNS + "/" + target
    result = api("GET", path, headers=headers, missing=True)
    if result is None:
        return None
    if result.get("conf", {}).get("recovery_of") != run:
        raise ValueError("Recovery ID conflict. Inspect Airflow.")
    state = result.get("state")
    if state == "success":
        validation = api("GET", path + "/taskInstances/validate_inventory", headers=headers)
        if validation.get("state") == "success":
            return f"Demo recovery {target} succeeded for {run}. Inventory validation passed (100 simulated records)."
        return f"Recovery {target} finished but validation is unverified."
    return f"Recovery {target} for {run}: {state}. No verified recovery yet."


def check_recovery(run_id: str) -> dict:
    """Check demo recovery using the original failed run ID."""
    try:
        recovery_id(run_id)
        return {"status": status(run_id, credentials()) or "No recovery run found."}
    except (ValueError, OSError) as exc:
        return {"error": str(exc) if isinstance(exc, ValueError) else "Log access failed."}


def preview_recovery(run_id: str, tool_context: ToolContext) -> dict:
    """Preview a simulated inventory timeout recovery for an original failed run."""
    from .changes import stage_preview
    try:
        target = recovery_id(run_id)
        headers = credentials()
        existing = status(run_id, headers)
        if existing:
            return {"status": existing}
        attempt = eligible(run_id, headers)
        return stage_preview(tool_context, "recovery", run_id,
                             "Replay the entire demo pipeline with simulated connectivity restored. "
                             "The original failed run and ServiceNow remain unchanged.",
                             {"DAG": DAG, "Failed task": "load_inventory", "Attempt": attempt,
                              "Error": "DB_CONN_TIMEOUT", "New run": target,
                              "Validation": "100 simulated records"}, run_id, attempt)
    except ValueError as exc:
        return {"error": str(exc)}
    except OSError:
        return {"error": "Cannot read the local Airflow log."}


def apply_recovery(run, attempt):
    target = recovery_id(run)
    try:
        headers = credentials()
        existing = status(run, headers)
        if existing:
            return existing
        if eligible(run, headers) != attempt:
            return "Failed attempt changed. Request a fresh preview."
        # Airflow enforces unique DAG run IDs even across simultaneous approvals.
        api("POST", RUNS, headers=headers, json={
            "dag_run_id": target, "logical_date": None, "conf": {"recovery_of": run}
        })
        for _ in range(6):
            time.sleep(2)
            message = status(run, headers)
            if message and not any(f": {s}." in message for s in ("queued", "running")):
                return message
        return (message or f"Run {target} submitted.") + f" Check recovery status for {run} later."
    except (ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Local log unavailable."
        return f"{reason} Recovery unverified. Check Airflow for {target} before retrying."
