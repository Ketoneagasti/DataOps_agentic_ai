"""Manually exercise the same failure callback as the inventory pipeline."""
from datetime import datetime, timezone
import logging

from airflow.sdk import dag, task
from incident_alerts import notify_failure


@dag(
    dag_id="test_slack_teams_alerts",
    description="Intentional failure to test Slack and Teams. No database access.",
    schedule=None,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    tags=["test", "notifications"],
)
def test_alerts():
    @task(retries=0, on_failure_callback=notify_failure)
    def simulate_database_timeout():
        logging.info("[TEST] Simulating inventory database connection.")
        logging.error("[TEST] DB_CONN_TIMEOUT after 30 simulated seconds.")
        raise TimeoutError("DB_CONN_TIMEOUT: [TEST] Simulated timeout. No action needed.")

    simulate_database_timeout()


test_alerts()
