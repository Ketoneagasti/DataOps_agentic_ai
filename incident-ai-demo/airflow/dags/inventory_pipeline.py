from datetime import datetime
import logging

from airflow.sdk import dag, task


@dag(
    dag_id="inventory_pipeline_demo",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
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

        logging.error(
            "DB_CONN_TIMEOUT: Database connection timeout"
        )

        raise ConnectionError(
            "DB_CONN_TIMEOUT: Unable to connect "
            "to inventory database"
        )

    @task(retries=0)
    def validate_inventory():
        logging.info("Validating loaded inventory data")

    extracted = extract_inventory()
    transformed = transform_inventory(extracted)
    loaded = load_inventory(transformed)

    loaded >> validate_inventory()


inventory_pipeline()
