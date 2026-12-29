from datetime import datetime
import logging

from airflow.sdk import dag, task, get_current_context
from incident_alerts import notify_failure


@dag(
    dag_id="inventory_pipeline_demo",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    default_args={"on_failure_callback": notify_failure},
    tags=["incident-ai", "demo"],
)
def inventory_pipeline():

    @task(retries=0)
    def extract_inventory():
        logging.info("Extracting inventory data")
        logging.info("100 inventory records extracted")
        return 100

    @task(retries=0)
    def transform_inventory(record_count):
        logging.info("Transforming inventory data")
        logging.info("Data transformation completed")
        return record_count

    @task(retries=0)
    def load_inventory(record_count):
        logging.info("Connecting to inventory database")

        run = get_current_context()["dag_run"]
        if run.run_id.startswith("heal__") and run.conf.get("recovery_of"):
            logging.info("Simulated connectivity restored. Loaded %s demo records", record_count)
            return record_count

        logging.error(
            "DB_CONN_TIMEOUT: Database connection timeout"
        )

        raise ConnectionError(
            "DB_CONN_TIMEOUT: Unable to connect "
            "to inventory database"
        )

    @task(retries=0)
    def validate_inventory(loaded_count):
        if loaded_count != 100:
            raise ValueError("Expected 100 simulated inventory records")
        logging.info("Validating loaded inventory data")

    extracted = extract_inventory()
    transformed = transform_inventory(extracted)
    loaded = load_inventory(transformed)

    validate_inventory(loaded)


inventory_pipeline()

