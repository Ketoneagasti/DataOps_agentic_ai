import os
import requests

from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# ServiceNow credentials

instance_url = os.environ["SERVICENOW_URL"]
username = os.environ["SERVICENOW_USER"]
password = os.environ["SERVICENOW_PASSWORD"]

# API endpoint

url = (
    instance_url.rstrip("/")
    + "/api/now/v1/table/incident"
)

# Request headers

headers = {
    "Content-Type": "application/json",
    "Accept": "application/json"
}

# Sample Airflow failure

payload = {
    "short_description": "Automated Airflow Pipeline Failure",
    "description": (
        "Source: Apache Airflow\n"
        "DAG: inventory_pipeline_demo\n"
        "Failed Task: load_inventory\n"
        "Error: DB_CONN_TIMEOUT\n"
        "Database connection failed."
    ),
    "impact": "2",
    "urgency": "2",
    "category": "software",
    "work_notes": "Incident generated automatically using Python."
}

# Send POST request

response = requests.post(
    url,
    auth=(username, password),
    headers=headers,
    json=payload,
    timeout=30
)

print("Status Code:", response.status_code)

if response.status_code == 201:

    result = response.json()["result"]

    print("\nIncident created successfully!")
    print("Incident Number:", result["number"])
    print("System ID:", result["sys_id"])
    print("Description:", result["short_description"])

    print(
        "Incident URL:",
        instance_url.rstrip("/")
        + "/incident.do?sys_id="
        + result["sys_id"]
    )

else:

    print("Failed to create incident")
    print(response.text)
