"""Create a reviewable record-based draft without another API call after a write."""
import re
from datetime import datetime, timezone


def field(row, key):
    value = " ".join(str(row.get(key) or "").split()) or "Unknown"
    return re.sub(r"([\\`*_{}\[\]()<>#!|])", r"\\\1", value)


def closure_draft(row):
    number = field(row, "number")
    state = {"6": "Resolved", "7": "Closed"}[row["state"]]
    events = [
        f"- {label} — {field(row, key)}"
        for key, label in (("opened_at", "Opened"), ("resolved_at", "Resolved"), ("closed_at", "Closed"))
        if row.get(key)
    ]
    timeline = "\n".join(events) or "No event timestamps returned."
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return f"""# RCA and postmortem draft — {number}

Generated {generated} from the ServiceNow response. Review before sharing.

## Summary
{field(row, "short_description")} · {state} · Priority {field(row, "priority")}

## Timeline
{timeline}

## Business impact
Recorded impact code — {field(row, "impact")}. Affected users and downtime are unverified.

## Root cause and evidence
Unverified. Compare the reported symptom with the failed task log and deployed revision.

## Resolution and validation
Recorded resolution — {field(row, "close_notes")}

Recovery has not been independently verified.

## Follow-up actions
- Verify recovery and downstream data freshness. Owner and due date unassigned.
- Confirm the cause and document a prevention measure. Owner and due date unassigned.

## Sources
ServiceNow {number}, returned state and closure fields. Generate a full RCA for technical investigation."""
