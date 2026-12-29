import os
import requests

from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

routing_key = os.environ["PAGERDUTY_ROUTING_KEY"]

url = "https://events.pagerduty.com/v2/enqueue"

payload = {
    "routing_key": routing_key,
    "event_action": "trigger",
    "dedup_key": "inventory-demo-db-timeout",
    "payload": {
        "summary": "Airflow Inventory Pipeline Failure",
        "source": "Apache Airflow",
        "severity": "error",
        "component": "load_inventory",
        "group": "DataOps",
        "class": "Database Connection Failure",
        "custom_details": {
            "dag_id": "inventory_pipeline_demo",
            "task_id": "load_inventory",
            "error_code": "DB_CONN_TIMEOUT",
            "error_message": "Database connection failed"
        }
    }
}

response = requests.post(
    url,
    json=payload,
    timeout=30
)

print("Status Code:", response.status_code)
print("Response:", response.text)

if response.status_code == 202:
    print("PagerDuty event accepted successfully!")
else:
    print("Failed to trigger PagerDuty event.")
