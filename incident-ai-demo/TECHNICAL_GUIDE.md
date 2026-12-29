# Incident AI technical guide

[Project overview](README.md) · [Development and test commands](DEVELOPMENT.md)

This guide describes the implementation in `incident-ai-demo`. Paths are relative to that directory unless specified. The system has three independently useful parts. The browser can run practice scenarios, the Vite server can read operational data, and the Python API handles agent conversations and approvals.

## Architecture and request flow

```mermaid
flowchart TD
    UI[React dashboard] --> V[Vite on 5173]
    V -->|/incident-queue| SN[ServiceNow]
    V -->|/inventory-alerts| L[Local Airflow logs]
    V -->|/adk proxy| API[ADK API on 8000]
    API --> S[(SQLite sessions)]
    API --> C{Confirmation callback}
    C -->|Ordinary message| R[Gemini orchestrator]
    R --> A[Six specialists]
    A --> SN
    A --> L
    A --> G[GitHub and Confluence]
    A --> M[(Local incident embeddings)]
    A -->|Check run| AF[Airflow API on 8080]
    R -->|Ticket preview| P[Pending approval in memory]
    A -->|Recovery preview| P
    C -->|Check next message| P
    C -->|Approved ticket change| SN
    C -->|Approved replay| AF
    AF -->|DAG execution produces logs| L
```

[App.jsx](frontend/src/App.jsx) creates an ADK session through `POST /adk/apps/incident_agent/users/web-user/sessions` and posts chat messages to `/adk/run_sse`. The browser consumes streamed events. [vite.config.js](frontend/vite.config.js) strips the `/adk` prefix and rewrites the request origin for the backend. The queue and alert endpoints are separate Vite middleware. A working chat connection does not establish that either data source is available.

[server.py](agent-backend/server.py) supplies a custom ADK loader so the directory can remain named `agent-backend` while the API uses the valid Python identifier `incident_agent`. The root agent's internal name is `dataops_incident_orchestrator`. Use the API name when creating sessions. The launcher binds to 127.0.0.1 on port 8000.

## Local setup

Use Python 3.14 and Node.js 22 to match the repository workflow. Docker Compose is needed for the included Airflow environment. Start in the repository root in PowerShell. Reuse an existing virtual environment if available.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r incident-ai-demo/requirements.txt
.\.venv\Scripts\python.exe -m pip check
Set-Location incident-ai-demo/agent-backend
```

Create or update the local `agent-backend/.env` with the settings for the features you intend to exercise. Keep credentials out of version control. The application also reads process environment variables. Restart the relevant server after changing settings.

| Feature | Settings and behavior |
| --- | --- |
| Model | `GOOGLE_API_KEY` for API-key access. `GEMINI_MODEL` defaults to `gemini-flash-latest`. All seven agents use the same configured model. |
| Incident records and queue | `SERVICENOW_URL`, `SERVICENOW_USER`, `SERVICENOW_PASSWORD`. Use the HTTPS instance base URL. Account permissions determine what can be read or changed. |
| Pipeline source and history | `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_TOKEN`, and optional `GITHUB_BRANCH`. The source mapping expects `dags/inventory_pipeline.py` inside that repository. |
| Runbook | `CONFLUENCE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN`, `CONFLUENCE_PAGE_ID` identify one page. |
| Recovery | `AIRFLOW_USERNAME` and `AIRFLOW_PASSWORD` for the local Airflow API. Airflow Compose has separate configuration under `airflow/`. |
| Standalone notifications | `SLACK_ALERT_WEBHOOK` and `PAGERDUTY_ROUTING_KEY` are used by the corresponding live scripts. |
| Frontend overrides | Set `ADK_TARGET` in the Vite process to change the proxy destination. Keep `VITE_APP_NAME` aligned with the server. Browser-visible variables must contain no secrets. |

From the backend directory, start the API with the repository environment.

```powershell
..\..\.venv\Scripts\python.exe server.py
```

In a second terminal from the repository root, start the dashboard.

```powershell
Set-Location incident-ai-demo/frontend
npm.cmd ci
npm.cmd run dev
```

For the inventory example, start the [Compose stack](airflow/docker-compose.yaml) in a third terminal from the repository root. Check the configured ports and local Airflow account before starting.

```powershell
Set-Location incident-ai-demo/airflow
docker compose up -d
docker compose ps
```

Open [the dashboard](http://localhost:5173) and [Airflow](http://localhost:8080). The inventory DAG has no schedule. Enable it if paused and trigger it manually when a sample failure is needed. A normal demo run deliberately fails at the load step.

## Agent responsibilities

[agent.py](agent-backend/agent.py) wires model, tools, callback and sub-agents. Each module in [prompt/](agent-backend/prompt/) exports a description for routing and instructions for behavior. `shared.py` contains common evidence rules and specialist guidance. External documents, source and logs are treated as evidence in the instructions. The Python tools implement input checks and write controls.

| Prompt file | Responsibility | Registered tools |
| --- | --- | --- |
| root.py | Coordinate findings, identify missing evidence and prepare ticket changes | `preview_incident_change` |
| servicenow.py | Look up, count and search incidents, compare previous resolutions | `get_incident_details`, `count_incidents`, `search_incidents`, `find_similar_incidents` |
| pipeline.py | Compare task output with mapped source | `get_airflow_logs`, `get_pipeline_source` |
| runbook.py | Retrieve guidance from the configured page | `get_confluence_runbook` |
| healing.py | Check or stage a supported replay | `check_recovery`, `preview_recovery` |
| correlation.py | Investigate changes preceding a recorded failure | `correlate_changes` |
| impact.py | Trace downstream dependencies and potential consumer effects | `analyze_impact` |

The six specialists use single-turn mode. A request for one ticket field can be answered through the incident specialist alone. A full investigation may involve several specialists. The orchestrator selects the route, so the table describes available capabilities rather than a fixed execution sequence.

## Incident investigation

### Queue, search and historical matches

[queue.js](frontend/queue.js) reads the backend environment on the server and queries active incidents excluding states 6, 7 and 8. It orders by most recently updated, requests 101 rows and displays up to 100 with a truncation indicator. Use a filtered count for totals beyond the snapshot.

[tools.py](agent-backend/utils/tools.py) supports state, priority, keyword, assignee, assignment group and opening date filters. Search defaults to 20 records and permits up to 50 per page. Use the returned next offset for further results.

[history.py](agent-backend/utils/history.py) examines up to 200 recently updated resolved or closed incidents with closure notes. It can exclude the current ticket. Ranking favors diagnostic identifiers and shared terms and can incorporate local semantic similarity. Results include up to three matches, the matching basis and recorded resolution. If only weak semantic evidence exists, one tentative lead may be returned.

For optional semantic search run `..\..\.venv\Scripts\python.exe utils/setup_memory.py` from the backend. The script downloads a pinned MiniLM tokenizer and quantized ONNX model and checks file digests. [memory.py](agent-backend/utils/memory.py) caches embeddings in `.memory/minilm-v1.db`. If semantic retrieval is unavailable, history lookup can fall back to keyword scoring with a warning. An old resolution needs verification against the current failure.

### Source, logs and possible causes

The local reader selects the latest numbered attempt for a supported DAG, task and run under `airflow/logs`. It needs access to the same files written by Airflow. The [GitHub source tool](agent-backend/utils/github_tools.py) reads the configured branch. The branch may differ from the version deployed at failure time.

[correlation.py](agent-backend/utils/correlation.py) anchors its investigation to a timestamped failure. It looks for an earlier validation success within the previous 24 hours and uses a 24-hour fallback when no qualifying success is found. It inspects changes to the mapped file and flags task mentions. Diff inspection considers the first 100 files of a commit and clips returned patches at 2,400 characters. Missing patches and request failures can leave incomplete evidence. Verify the deployed revision before assigning cause.

### Impact example

[impact_catalog.json](agent-backend/impact_catalog.json) defines an ordered task chain and example consumers. [impact.py](agent-backend/utils/impact.py) validates unique task IDs, consumer references, required text and boolean example markers at import. Invalid mappings can prevent startup.

For a hypothetical `load_inventory` failure, `validate_inventory` is downstream. The stock dashboard depends on loading and replenishment planning depends on validation. With a run ID, observations come from local logs and propagation stops at a successful task. Missing evidence yields an unknown state. The result estimates exposure without measuring actual downtime, stale stock or affected users. Branching DAGs require a different traversal algorithm.

## Changes and recovery

### How confirmation works

1. [changes.py](agent-backend/utils/changes.py) validates one proposed operation. Ticket creation requires a short description. Updates and deletions require a uniquely identified ticket. Assignment references must resolve unambiguously. Holds require a reason and resolution requires the relevant closure fields.
2. The preview contains a summary, proposed values and an exact confirmation command with a random code. One pending preview is kept per user and session for 300 seconds.
3. The next user message consumes the pending entry before model execution. Send the exact command as a single message to proceed, or send `cancel`. An unrelated reply, wrong code, timeout or server restart requires a fresh preview.
4. For an existing ticket, the backend rereads the record and compares its identity and modification count. A changed version blocks the write. The check and write are separate requests, so concurrent edits remain possible.
5. The backend reports the result and any field discrepancies. If the outcome is uncertain, inspect ServiceNow before trying again. A verified transition to Resolved or Closed can append a [postmortem draft](agent-backend/utils/postmortem.py) generated from the returned fields. Review its timeline, impact and resolution before sharing.

The model has preview tools. Only the callback invokes the write functions. Confirmation demonstrates intent within a session. It does not authenticate the person using the browser.

### Inventory demo replay

The [Airflow DAG](airflow/dags/inventory_pipeline.py) runs extract, transform, load and validate in order. The ordinary load raises a simulated connection timeout. [recovery.py](agent-backend/utils/recovery.py) checks that both the original run and load task are still failed and that the latest local log contains the supported `DB_CONN_TIMEOUT` signature.

After confirmation the backend rechecks the attempt, then requests a separate run with a deterministic `heal__` ID and a `recovery_of` reference. It checks for an existing replay and rejects replaying a recovery run. The demo success path validates 100 simulated records. Check recovery status using the original run ID. A submitted run can still fail. The original run remains available for investigation.

## Dashboard and practice environment

[monitor.js](frontend/monitor.js) refreshes the inventory scan every 15 seconds. The UI stores dismissed alert identifiers in browser local storage under `inventory.cleared.v1`. Dismissing an alert does not alter Airflow.

[predict.js](frontend/src/predict.js) excludes recovery runs from its baseline. It flags repeated failures when at least three of the last five completed samples failed and the latest completed sample failed. An attempt number of three or more signals retries. Volume below 70% of the historical median can trigger a warning. Duration checks compare elapsed time with twice the median and a one-second floor. Volume and timing checks require at least three usable prior samples from up to 15 successes. Warnings older than 24 hours are marked historical.

[Playground.jsx](frontend/src/Playground.jsx) and [simulation.js](frontend/src/simulation.js) provide nine scenarios covering database timeout, missing CSV, schema mismatch, Python exception, API timeout, duplicate records, partial delivery, upstream outage and a healthy control. Use them to compare symptoms, select repairs and retry locally. These outcomes provide no evidence that an external system was repaired.

## Verification and troubleshooting

| Check or symptom | What to inspect |
| --- | --- |
| API is running | Open [list-apps](http://127.0.0.1:8000/list-apps) and look for `incident_agent`. This checks discovery only. |
| Chat fails while the dashboard loads | Check the Vite proxy, API name, model credentials and backend terminal. Start with `server.py`. |
| Queue is empty or unavailable | Inspect `/incident-queue` on the Vite server. Distinguish an empty active set from a permission or connection error. |
| Logs or alerts are missing | Check the DAG ID, original run ID, task name, log mount and latest attempt file. Wait for the next monitor scan. |
| Confirmation is rejected | Request a new preview in the same session. Check elapsed time and whether another message consumed the previous preview. |
| Similarity results use keywords | Check the optional model assets and local cache access. |
| A replay cannot be staged | Verify API access on port 8080, the original failure state, load attempt and local timeout marker. |

The [CI workflow](../.github/workflows/checks.yml) runs backend dependency checks and unittest discovery, plus frontend dependency installation, Node tests and a Vite build. See [DEVELOPMENT.md](DEVELOPMENT.md) for local commands. The optional model test can skip without its assets. Automated tests do not certify live credentials or external writes.

**Live scripts** in [live/](agent-backend/live/) execute on import. ServiceNow can create an incident, Slack can post a message and PagerDuty can trigger an alert. The other scripts inspect GitHub, Confluence and available Gemini models. Keep these separate from automated test discovery.

## Deployment considerations

- The UI uses the fixed identity `web-user`. Add authenticated identities, user-specific session access and action permissions before sharing the service.
- Sessions live in `agent-backend/.adk/session.db`. Pending approvals are process-local and disappear on restart. Multiple workers would need coordinated approval storage and consumption.
- Treat local logs, conversation history and derived incident embeddings as sensitive operational data. Define retention, access and deletion procedures.
- A static frontend build alone lacks the Vite middleware and development API proxy. Provide equivalent server routes for the queue, alerts and ADK traffic in deployment.
- The current workflow checks code and builds artifacts locally on the runner. It has no deployment stage. Verify live integrations separately in an isolated environment.
