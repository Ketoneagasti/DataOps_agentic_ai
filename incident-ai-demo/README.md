# Incident AI | Project overview

Incident AI helps a DataOps operator investigate a failed inventory pipeline, compare it with previous incidents, and decide what to do next. A React dashboard combines a ServiceNow queue, local Airflow alerts, a chat assistant, and a practice environment.

**Start with the [technical guide](TECHNICAL_GUIDE.md) for setup and architecture or the [development guide](DEVELOPMENT.md) for test commands.**

## A typical investigation

1. Open an inventory failure alert. Note the DAG, task and run ID.
2. Ask the assistant to investigate that run. It can read the latest local task log, fetch the mapped GitHub source and consult a Confluence runbook.
3. Compare earlier incident resolutions and recent code changes. These are leads. A matching symptom or nearby commit alone cannot establish the cause.
4. Ask which downstream tasks and consumers might be affected. The catalog contains fictional business examples.
5. Review a proposed ticket change or eligible demo replay. Send the exact confirmation command within five minutes, or send `cancel`. Check the resulting ticket or run before retrying.

## What is connected

| Capability | What happens |
| --- | --- |
| Incident management | Reads ServiceNow records and can create, update or delete a real ticket after chat confirmation. A verified resolution or closure can produce a draft postmortem. |
| Investigation | A Gemini orchestrator delegates to six specialists. Optional local semantic search helps match symptoms to past resolutions. |
| Monitoring | The development server scans local Airflow logs for failures, repeated retries, unusual volume and timing. Warnings use rules based on prior runs. |
| Recovery | A confirmed action can start a real Airflow run for one supported demo timeout. The data and recovery outcome are simulated. |
| Practice | Nine browser scenarios let operators test diagnoses and repairs without changing external systems. |
| Notifications | Slack and PagerDuty are standalone live scripts. The dashboard does not automatically send those alerts. |

## Running locally

After completing [setup](TECHNICAL_GUIDE.md#local-setup), run `python server.py` in `agent-backend` with the virtual environment active. In a second terminal run `npm.cmd run dev` in `frontend`. Open [localhost:5173](http://localhost:5173). Airflow runs separately through Docker Compose.

**Operating boundary** — The browser uses a shared user ID. Pending approvals live in one Python process. Use isolated test accounts and local access. Before a shared deployment, address identity, permissions, durable approvals, audit records and production routing.
