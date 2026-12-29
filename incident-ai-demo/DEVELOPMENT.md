# Incident AI development checks

Run these commands from the repository root with Python 3.14 and Node.js 22. The GitHub Actions workflow runs both suites on pushes and pull requests.

## Backend (PowerShell)

From agent-backend with the virtual environment activated, run python server.py to serve the incident_agent API on port 8000. The standard ADK directory loader rejects the hyphen in agent-backend.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r incident-ai-demo/requirements.txt
.\.venv\Scripts\python.exe -m pip check
Push-Location incident-ai-demo/agent-backend
..\..\.venv\Scripts\python.exe -m unittest discover -v
Pop-Location
```

Under agent-backend, keep reusable modules and setup_memory.py in utils/. Use test/test_*.py for unit tests. Mock external clients and keep service credentials out of CI. The local embedding test skips when the model is absent.

The six live/live_*.py scripts were renamed from test_*.py. They execute on import and can create incidents, trigger alerts, send messages or use paid APIs. Only run them deliberately against dedicated test accounts. Update any local shortcuts using the old names.

## Frontend (PowerShell)

```powershell
Push-Location incident-ai-demo/frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
Pop-Location
```

## Impact catalog

Each DAG in agent-backend/impact_catalog.json maps to a linear list of unique task IDs in execution order. Check the order against the Airflow DAG when changing it. Branches require changes to the analysis algorithm.

Each consumer needs a requires value matching a task, nonempty name, owner, risk and check strings, and an example boolean. Invalid mappings prevent agent startup. Run the backend suite before deploying catalog edits.
