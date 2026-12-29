"""Daily JobIntel workflow. Parsing this file performs no pipeline work."""

import json
import logging
import os
import subprocess
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import DAG
from airflow.sdk.exceptions import AirflowFailException
from airflow.timetables.trigger import CronTriggerTimetable


TIMEZONE = "Asia/Kolkata"
TRANSIENT_ERRORS = (
    "connection refused", "connection timed out", "timeout expired",
    "server closed the connection unexpectedly", "connection reset by peer",
    "could not connect to server", "database system is in recovery mode",
    "database system is starting up", "temporary failure in name resolution",
    "terminating connection due to administrator command", "too many clients already",
)


def is_transient(message: str) -> bool:
    """Retry recognized availability failures only."""
    return any(marker in message.lower() for marker in TRANSIENT_ERRORS)


def run_dbt_build() -> None:
    """Use a fresh artifact directory so retries never read an older result."""
    binary = os.getenv("DBT_BIN")
    if not binary:
        raise AirflowFailException("DBT_BIN is missing from the scheduler environment")

    with TemporaryDirectory(prefix="jobintel-dbt-") as work:
        env = {**os.environ, "DBT_TARGET_PATH": work, "DBT_LOG_PATH": work}
        try:
            result = subprocess.run(
                [binary, "build", "--threads", "1"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, timeout=14 * 60, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("dbt build exceeded 14 minutes") from None
        except OSError as exc:
            raise AirflowFailException(f"Cannot start dbt: {exc}") from exc

        logging.info("dbt build output\n%s", result.stdout)
        if result.returncode == 0:
            return

        # Connection failures during startup can precede artifact creation.
        artifact = Path(work) / "run_results.json"
        failures = []
        if artifact.exists():
            try:
                nodes = json.loads(artifact.read_text(encoding="utf-8"))["results"]
                failures = [n for n in nodes if n["status"] in ("fail", "error", "runtime error")]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise AirflowFailException("Invalid dbt results. Check the task log.") from exc

        for node in failures:
            logging.error("dbt %s: %s", node["status"], node.get("unique_id"))
        if failures:
            retry = all(n["status"] != "fail" and is_transient(n.get("message") or "")
                        for n in failures)
        else:
            retry = is_transient(result.stdout)
        if retry:
            raise RuntimeError("Temporary dbt connection failure")
        raise AirflowFailException(f"dbt build exited with {result.returncode}. Check the task log.")


with DAG(
    dag_id="jobintel_pipeline",
    description="Fetch, load and verify Arbeitnow jobs, then build analytics and refresh semantic search.",
    start_date=pendulum.datetime(2026, 1, 1, tz=TIMEZONE),
    schedule=CronTriggerTimetable("0 9 * * *", timezone=TIMEZONE),
    doc_md="""
    Daily at 09:00 India time (03:30 UTC) when enabled. Check the first failed
    task's logs in Grid view. Up to three retries run five minutes apart.
    dbt retries temporary connection failures and timeouts. Quality, SQL and
    configuration failures stop immediately. A failure does not roll back prior
    commits. After fixing the cause, clear the failed task and its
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

    dbt_build = PythonOperator(task_id="dbt_build", python_callable=run_dbt_build)

    sync_embeddings = BashOperator(
        task_id="sync_embeddings",
        bash_command="/home/airflow/ai-venv/bin/python -m semantic.search --sync",
        execution_timeout=timedelta(minutes=45),
    )

    extract >> load >> process >> verify >> dbt_build >> sync_embeddings
