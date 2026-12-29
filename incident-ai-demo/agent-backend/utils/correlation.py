"""Read-only GitHub evidence for inventory failures."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests

from .github_tools import PIPELINES
from .tools import get_airflow_logs

LOGS = Path(__file__).resolve().parents[2] / "airflow" / "logs"
FAILURES = {"Task instance in failure state", "Task failed with exception"}


def event_time(log, events):
    for line in reversed(log.splitlines()):
        try:
            row = json.loads(line)
            if row["event"] in events:
                stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if stamp.tzinfo:
                    return stamp.astimezone(timezone.utc)
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return None


def baseline(dag, before):
    best = (before - timedelta(hours=24), None)
    for folder in (LOGS / f"dag_id={dag}").glob("run_id=*"):
        run = folder.name[7:].replace("\uf03a", ":")
        if run.startswith("heal__") or not (folder / "task_id=validate_inventory").is_dir():
            continue
        log = get_airflow_logs(dag, "validate_inventory", run).get("logs", "")
        stamp = event_time(log, {"Task instance in success state"})
        if stamp and stamp < before and (not best[1] or stamp > best[0]):
            best = stamp, run
    return best


def github(path, params):
    owner, repo, token = (os.getenv("GITHUB_" + key) for key in ("OWNER", "REPO", "TOKEN"))
    if not all((owner, repo, token)):
        raise ValueError("Missing GitHub configuration")
    response = requests.get(
        f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/commits{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        params=params, timeout=8, allow_redirects=False)
    if response.status_code != 200:
        raise ValueError(f"GitHub HTTP {response.status_code}")
    return response.json()


def correlate_changes(dag_id: str, task_id: str, run_id: str) -> dict:
    """Inspect up to five recent commits to the mapped DAG before a logged task failure."""
    path = PIPELINES.get(dag_id)
    if not path:
        return {"error": "No GitHub mapping for this DAG"}
    result = {"file": path, "branch": os.getenv("GITHUB_BRANCH", "main"),
              "deployed_revision_verified": False, "commits": []}
    try:
        log = get_airflow_logs(dag_id, task_id, run_id)
        if "error" in log:
            return {"error": log["error"]}
        end = event_time(log["logs"], FAILURES)
        if not end:
            return {"error": "No timestamped failure in the latest task log"}
        start, previous = baseline(dag_id, end)
        result.update(since=start.isoformat(), until=end.isoformat(), baseline_run=previous,
                      baseline="prior validation success" if previous else "24-hour fallback",
                      failure_evidence=[line[:450] for line in log["logs"].splitlines()
                                        if "Failure caused by" in line or "Task failed with exception" in line][-2:])
        commits = github("", {"sha": result["branch"], "path": path, "per_page": 6,
                              "since": result["since"], "until": result["until"]})
        if not isinstance(commits, list):
            raise ValueError("Unexpected GitHub history response")
        result["more_commits"] = len(commits) > 5
        for item in commits[:5]:
            sha, info = item["sha"], item["commit"]
            if not re.fullmatch("[a-f0-9]{40}", sha):
                raise ValueError("Invalid commit identifier")
            entry = {"sha": sha, "url": item["html_url"], "date": info["committer"]["date"],
                     "subject": info["message"].partition("\n")[0][:180]}
            result["commits"].append(entry)
            try:
                files = github("/" + sha, {"per_page": 100})["files"]
                change = next((f for f in files if f["filename"] == path), {})
                patch = change.get("patch") or ""
                if not patch:
                    entry["warning"] = "No patch available in first 100 files"
                    continue
                entry.update(patch=patch[:2400], truncated=len(patch) > 2400,
                             task_mentioned=task_id in patch)
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
                entry["warning"] = "Commit diff lookup failed"
    except (requests.RequestException, OSError):
        result["error"] = "Could not read Airflow logs or GitHub history"
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        result["error"] = str(exc) if type(exc) is ValueError else "Unexpected GitHub response"
    return result
