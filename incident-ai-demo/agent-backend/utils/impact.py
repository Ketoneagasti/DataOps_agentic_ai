"""Read-only impact analysis for linear inventory TaskFlow dependencies."""
import json
from pathlib import Path

from .tools import get_airflow_logs


def validate_catalog(catalog: dict) -> dict:
    """Reject ambiguous task chains and incomplete consumer mappings at startup."""
    def populated(value):
        return isinstance(value, str) and bool(value.strip())

    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("Expected a nonempty impact catalog keyed by DAG ID")
    for dag, config in catalog.items():
        if not populated(dag) or not isinstance(config, dict):
            raise ValueError(f"Invalid impact configuration for DAG {dag!r}")
        tasks = config.get("tasks")
        if (not isinstance(tasks, list) or not tasks or not all(map(populated, tasks))
                or len(set(tasks)) != len(tasks)):
            raise ValueError(f"{dag}.tasks must contain unique nonempty task IDs")
        consumers = config.get("consumers")
        if not isinstance(consumers, list):
            raise ValueError(f"{dag}.consumers must be a list")
        for index, item in enumerate(consumers):
            location = f"{dag}.consumers[{index}]"
            if not isinstance(item, dict) or item.get("requires") not in tasks:
                raise ValueError(f"{location}.requires must reference a mapped task")
            for field in ("name", "owner", "risk", "check"):
                if not populated(item.get(field)):
                    raise ValueError(f"{location}.{field} must be a nonempty string")
            if not isinstance(item.get("example"), bool):
                raise ValueError(f"{location}.example must be a boolean")
    return catalog


CATALOG = validate_catalog(json.loads(
    (Path(__file__).resolve().parents[1] / "impact_catalog.json").read_text(encoding="utf-8-sig")
))
EVENTS = {
    "Task instance in failure state": "failed",
    "Task failed with exception": "failed",
    "Task instance in success state": "succeeded",
}


def observation(dag, task, run):
    try:
        lines = get_airflow_logs(dag, task, run).get("logs", "").splitlines()
    except OSError:
        lines = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
            return EVENTS[row["event"]], row.get("timestamp")
        except (ValueError, KeyError, TypeError):
            continue
    return "unknown", None


def analyze_impact(dag_id: str, task_id: str, run_id: str = "") -> dict:
    """Trace a task failure through the mapped chain. Omit run_id for what-if analysis."""
    config = CATALOG.get(dag_id)
    if not config or task_id not in config["tasks"]:
        return {"error": "No dependency mapping for this DAG and task."}
    chain = config["tasks"]
    start = chain.index(task_id)
    nodes = []
    for task in chain[start:]:
        state, timestamp = observation(dag_id, task, run_id) if run_id else ("unknown", None)
        nodes.append({"task": task, "state": state, "timestamp": timestamp})

    affected = []
    for node in nodes:
        if node["state"] == "succeeded":
            break
        affected.append(node["task"])
    risks = [item for item in config["consumers"] if item["requires"] in affected]
    mode = {"failed": "Failure logged", "succeeded": "Success logged",
            "unknown": "What-if scenario"}[nodes[0]["state"]]
    return {
        "dag": dag_id, "run": run_id, "mode": mode, "nodes": nodes,
        "downstream_at_risk": affected[1:], "consumers": risks,
        "scope": "Local inventory DAG mapping and latest local task logs only. "
                 "Unknown state does not confirm blockage. Business effects are unverified. "
                 "Example consumers and owners are fictional. No live business data is measured.",
    }
