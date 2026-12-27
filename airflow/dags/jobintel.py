"""Daily JobIntel workflow. Parsing this file performs no pipeline work."""

from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG
from airflow.timetables.trigger import CronTriggerTimetable


TIMEZONE = "Asia/Kolkata"

with DAG(
    dag_id="jobintel_pipeline",
    description="Fetch Arbeitnow jobs, load snapshots, process postings and verify stored results.",
    start_date=pendulum.datetime(2026, 1, 1, tz=TIMEZONE),
    schedule=CronTriggerTimetable("0 9 * * *", timezone=TIMEZONE),
    doc_md="""
    Daily at 09:00 India time (03:30 UTC) when enabled. Check the first failed
    task's logs in Grid view. Each task has one initial attempt and three retries
    five minutes apart. After fixing the cause, clear the failed task and its
    blocked downstream tasks in the same run to avoid repeating successful work.
    """,
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    tags=["jobintel", "arbeitnow"],
    default_args={
        "retries": 3,
        "retry_delay": timedelta(minutes=5),
        "retry_exponential_backoff": False,
        "execution_timeout": timedelta(minutes=15),
        "trigger_rule": "all_success",
        "cwd": "/opt/jobintel",
        "env": {"DB_HOST": "host.docker.internal", "PYTHONDONTWRITEBYTECODE": "1"},
        "append_env": True,
        "do_xcom_push": False,
        "skip_on_exit_code": None,
    },
) as dag:
    extract = BashOperator(task_id="extract_jobs", bash_command="python -m ingestion.extract")
    load = BashOperator(task_id="load_jobs", bash_command="python -m database.load --commit")
    process = BashOperator(task_id="process_jobs", bash_command="python -m database.process --commit")
    verify = BashOperator(task_id="verify_data", bash_command="python -m database.verify_processed")

    extract >> load >> process >> verify
