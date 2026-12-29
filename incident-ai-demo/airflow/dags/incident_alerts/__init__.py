"""Airflow task failure notifications for the project's local log layout."""
import http.client
import json
import logging
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

log = logging.getLogger(__name__)


def log_tail(ti):
    root = Path(os.getenv("AIRFLOW__LOGGING__BASE_LOG_FOLDER", "/opt/airflow/logs")).resolve()
    folder = root / f"dag_id={ti.dag_id}" / f"run_id={ti.run_id}" / f"task_id={ti.task_id}"
    if ti.map_index >= 0:
        folder /= f"map_index={ti.map_index}"
    path = (folder / f"attempt={ti.try_number}.log").resolve()
    lines = []
    if path.is_relative_to(root):
        try:
            with path.open("rb") as stream:
                stream.seek(max(0, stream.seek(0, 2) - 16384))
                for line in stream.read(16384).decode(errors="replace").splitlines():
                    try:
                        record = json.loads(line)
                    except ValueError:
                        record = None
                    if isinstance(record, dict):
                        line = f"{record.get('level', '')} {record.get('event', '')}"
                    lines.append(line)
        except OSError:
            pass
    return "\n".join(lines[-8:])[-1400:] or "Log unavailable. Check the task in Airflow."


def failure_text(context):
    ti = context["ti"]
    error = context.get("exception")
    kind = type(error).__name__ if isinstance(error, BaseException) else "Task failure"
    message = str(error or "No exception provided")
    code = re.match(r"([A-Z][A-Z0-9_]+):", message)
    if code:
        kind += f" ({code[1]})"
    text = (
        f"Airflow task failed\nDAG: {ti.dag_id}\nTask: {ti.task_id}\n"
        f"Run: {ti.run_id}\nAttempt: {ti.try_number}\n"
        f"Error type: {kind}\nError: {message[:600]}\n"
        f"Recent task logs:\n{log_tail(ti)}"
    )
    text = re.sub(r"https?://\S+", "[URL removed]", text, flags=re.I)
    return re.sub(
        r"""(?i)\b(password|token|secret|api[_-]?key|authorization)\b["']?\s*[:=].*""",
        r"\1=[redacted]", text,
    )


def post(channel, url, payload):
    target = urlsplit(url)
    if target.scheme != "https" or not target.hostname:
        raise ValueError("HTTPS webhook required")
    conn = http.client.HTTPSConnection(target.hostname, target.port, timeout=5)
    try:
        path = target.path + ("?" + target.query if target.query else "")
        conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            hint = "Check webhook configuration"
            if channel == "SLACK" and response.read(128).strip() == b"no_service":
                hint = "no_service - replace the disabled, removed or invalid Slack webhook"
            elif channel == "TEAMS" and response.status == 401:
                hint = "Check Teams trigger authentication and copy the full workflow URL"
            log.warning("%s webhook returned HTTP %s. %s", channel, response.status, hint)
            return False
        return True
    finally:
        conn.close()


def notify_failure(context):
    text = failure_text(context)
    payloads = {
        "SLACK": {"text": text, "mrkdwn": False, "parse": "none"},
        "TEAMS": {"type": "message", "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "content": {
                "type": "AdaptiveCard", "version": "1.2",
                "body": [{"type": "TextBlock", "text": text, "wrap": True,
                          "fontType": "Monospace"}],
            },
        }]},
    }
    for channel, payload in payloads.items():
        url = os.getenv(f"{channel}_ALERT_WEBHOOK")
        if not url:
            log.warning("%s alert webhook is unset", channel)
            continue
        try:
            if post(channel, url, payload):
                log.info("%s webhook accepted the failure alert", channel)
        except Exception as exc:
            # Exception messages can contain the webhook secret.
            log.warning("%s alert failed (%s)", channel, type(exc).__name__)
