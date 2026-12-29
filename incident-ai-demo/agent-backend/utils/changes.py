"""One pending change per local ADK chat. Only a fresh user turn can apply it."""
import asyncio
import os
import re
import secrets
import threading
import time

import requests
from google.adk.tools import ToolContext
from google.genai import types

from .postmortem import closure_draft
from .tools import _servicenow_get

_pending = {}
_lock = threading.Lock()
_fields = "sys_id,sys_mod_count,number,short_description,description,state,assigned_to,assignment_group,caller_id,impact,urgency,hold_reason,close_code,close_notes,category"
_states = {"new":"1", "in progress":"2", "on hold":"3", "resolved":"6", "closed":"7", "canceled":"8", "cancelled":"8"}


def lookup(table, query, fields, limit=2):
    result, error = _servicenow_get("v2/table/" + table, {
        "sysparm_query": query, "sysparm_limit": limit,
        "sysparm_fields": fields, "sysparm_exclude_reference_link": "true",
    })
    if error:
        raise ValueError(error)
    if not isinstance(result, dict) or not isinstance(result.get("result"), list):
        raise ValueError("Unexpected ServiceNow response.")
    return result["result"]


def incident(number):
    if not re.fullmatch(r"INC[0-9]{1,20}", number):
        raise ValueError("Specify a single INC number.")
    rows = lookup("incident", "number="+number, _fields)
    if len(rows) != 1 or rows[0].get("number") != number:
        raise ValueError("No unique visible incident matches that number.")
    row = rows[0]
    if not re.fullmatch("[a-f0-9]{32}", row.get("sys_id", "")) or not row.get("sys_mod_count"):
        raise ValueError("Cannot verify ticket identity and version.")
    return row


def reference(value, group=False):
    if not re.fullmatch(r"[\w .@'+()-]{1,120}", value) or value.lower().startswith("javascript:"):
        raise ValueError("Use an exact name or login.")
    table = "sys_user_group" if group else "sys_user"
    query = "active=true^name="+value
    if not group:
        query += "^ORuser_name="+value
    rows = lookup(table, query, "sys_id,name" if group else "sys_id,name,user_name")
    if len(rows) != 1 or not re.fullmatch("[a-f0-9]{32}", rows[0].get("sys_id", "")):
        raise ValueError("No unique active match for "+value+". Use an exact group name or user login.")
    row = rows[0]
    return row["sys_id"], row["name"] + ("" if group else " ("+row["user_name"]+")")


def choice(field, text):
    rows = lookup("sys_choice", f"name=incident^element={field}^language=en^inactive=false", "label,value", 100)
    for row in rows:
        if text.casefold() in (row["label"].casefold(), row["value"].casefold()):
            return row["value"], row["label"]
    raise ValueError("Choose "+field+" from "+", ".join(r["label"] for r in rows))


def key(context):
    return context.user_id, context.session.id


def preview_incident_change(
    action: str, tool_context: ToolContext, number: str = "", assignee: str = "",
    assignment_group: str = "", status: str = "", short_description: str = "",
    description: str = "", caller: str = "", impact: str = "", urgency: str = "",
    work_notes: str = "", comments: str = "", hold_reason: str = "",
    resolution_code: str = "", resolution_notes: str = "", category: str = "",
) -> dict:
    """Preview one create, update or delete. Use assignee='unassign' to clear it.
    Omit unchanged fields. Impact and urgency are 1, 2 or 3. Comments are public.
    """
    try:
        action, number = action.lower().strip(), number.upper().strip()
        if action not in ("create", "update", "delete") or (action == "create" and number):
            raise ValueError("Choose create without a number, or update/delete one ticket.")
        row = {} if action == "create" else incident(number)
        patch, display = {}, {}
        for field, value in {
            "short_description":short_description, "description":description,
            "work_notes":work_notes, "comments":comments, "close_notes":resolution_notes,
            "impact":impact, "urgency":urgency, "category":category,
        }.items():
            if value.strip():
                if len(value) > (160 if field=="short_description" else 4000):
                    raise ValueError(field+" is too long.")
                if field in ("impact","urgency") and value not in ("1","2","3"):
                    raise ValueError("Use 1 (high), 2 (medium) or 3 (low).")
                patch[field] = display[field] = value.strip()
        if action == "create" and not patch.get("short_description"):
            raise ValueError("Provide a short description for the new incident.")
        for field, value in (("assigned_to",assignee), ("assignment_group",assignment_group), ("caller_id",caller)):
            if not value.strip():
                continue
            if field == "assigned_to" and value.strip().lower() == "unassign":
                patch[field], display[field] = "", "Unassigned"
            else:
                patch[field], display[field] = reference(value.strip(), field=="assignment_group")
        if status:
            state = _states.get(status.strip().lower())
            if not state:
                raise ValueError("Use New, In Progress, On Hold, Resolved, Closed or Canceled.")
            patch["state"], display["state"] = state, status.strip()
            if state=="3" and not hold_reason:
                raise ValueError("Specify a hold reason: Awaiting Caller, Change, Problem or Vendor.")
            if state in ("6","7") and not (resolution_notes.strip() and resolution_code.strip()):
                raise ValueError("Supply resolution notes and a resolution code. "+", ".join(
                    x["label"] for x in lookup("sys_choice","name=incident^element=close_code^language=en^inactive=false","label",100)))
        for field, value in (("hold_reason",hold_reason), ("close_code",resolution_code)):
            if value:
                patch[field], display[field] = choice(field,value)
        if (action=="delete") == bool(patch):
            raise ValueError("Delete takes only a number. Updates require at least one change.")
        return stage_preview(tool_context, action, number, row.get("short_description",""), display, row, patch)
    except ValueError as exc:
        return {"error":str(exc)}


def stage_preview(tool_context, action, number, summary, display, row, patch):
    code = secrets.token_hex(8)
    command = " ".join(filter(None, ["confirm",action,number,code]))
    with _lock:
        now = time.monotonic()
        for k in list(_pending):
            if _pending[k][0] <= now:
                del _pending[k]
        _pending[key(tool_context)] = (now+300, command, action, row, patch)
    return {"preview": {"action":action, "number":number, "summary":summary,
                        "changes":display, "command":command}}


def apply_change(action, row, patch):
    number = row.get("number","")
    if row:
        current = incident(number)
        if any(row[k]!=current[k] for k in ("sys_id","sys_mod_count")):
            return "Ticket changed since preview. Request a fresh preview."
    url = os.environ["SERVICENOW_URL"].rstrip("/")+"/api/now/v2/table/incident"
    if not url.startswith("https://"):
        return "An HTTPS ServiceNow URL is required."
    if row:
        url += "/"+row["sys_id"]
    response = requests.request(
        {"create":"POST","update":"PATCH","delete":"DELETE"}[action], url,
        json=patch or None, headers={"Accept":"application/json"}, timeout=30,
        auth=(os.environ["SERVICENOW_USER"],os.environ["SERVICENOW_PASSWORD"]),
        allow_redirects=False, params={"sysparm_exclude_reference_link":"true","sysparm_fields":_fields+",opened_at,resolved_at,closed_at"},
    )
    if action=="delete" and response.status_code==204:
        return f"ServiceNow confirmed deletion of {number}."
    if action!="delete" and response.status_code in (200,201):
        result = response.json()["result"]
        if not result.get("number") or (row and result.get("sys_id")!=row["sys_id"]):
            raise ValueError("Unexpected record returned.")
        mismatch = [k for k,v in patch.items() if k not in ("comments","work_notes") and result.get(k)!=v]
        message = f"ServiceNow accepted the {action} for {result['number']}."
        if mismatch:
            message += " Check fields that differed or could not be verified: "+", ".join(mismatch)
        if (not mismatch and patch.get("state") in ("6", "7")
                and row.get("state") != patch["state"]):
            message += "\n\n" + closure_draft(result)
        return message
    return f"ServiceNow returned HTTP {response.status_code}. Check the ticket before retrying."


async def handle_confirmation(callback_context):
    """Consume approvals before model execution. No write function is exposed to the model."""
    content = callback_context.user_content
    if not content or not content.parts:
        return None
    text = (content.parts[0].text or "").strip() if len(content.parts)==1 else ""
    with _lock:
        pending = _pending.pop(key(callback_context),None)
    if text.lower()=="cancel" and pending:
        message = "Recovery canceled." if pending[2] == "recovery" else "Canceled. No ticket was changed."
    elif text.lower().startswith("confirm "):
        if not pending or time.monotonic() >= pending[0] or text!=pending[1]:
            message = "No matching active preview. Request a fresh preview."
        else:
            try:
                if pending[2] == "recovery":
                    from .recovery import apply_recovery
                    message = await asyncio.to_thread(apply_recovery, *pending[3:])
                else:
                    message = await asyncio.to_thread(apply_change,*pending[2:])
            except (requests.RequestException, ValueError, KeyError, TypeError):
                message = "Could not verify the operation. Check ServiceNow before retrying."
    else:
        return None
    return types.Content(role="model",parts=[types.Part(text=message)])
