import asyncio
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task

from pipeline import DEFAULT_DATABASE, clean_products, load_products, scrape_products


@dag(
    dag_id="scraping_sandbox",
    schedule="0 3 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=2)},
)
def scraping_sandbox():
    @task(show_return_value_in_logs=False, execution_timeout=timedelta(minutes=20))
    def scrape():
        return asyncio.run(scrape_products())

    @task(show_return_value_in_logs=False)
    def clean(products):
        return clean_products(products)

    @task
    def load(products):
        return load_products(DEFAULT_DATABASE, products)

    load(clean(scrape()))


scraping_sandbox()
