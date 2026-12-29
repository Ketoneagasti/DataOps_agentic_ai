import os
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

url = os.environ["SLACK_ALERT_WEBHOOK"]

response = requests.post(
    url,
    json={
        "text": (
            "🚨 Airflow Failure Alert\n"
            "DAG: inventory_pipeline_demo\n"
            "Task: load_inventory\n"
            "Error: DB_CONN_TIMEOUT"
        )
    },
    timeout=30
)

print("Status:", response.status_code)
print("Response:", response.text)