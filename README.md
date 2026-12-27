# JobIntel

JobIntel turns [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) listings into searchable PostgreSQL tables. One command saves the source pages, tracks changes to each posting, cleans the latest descriptions and links jobs to the skills they mention.

**Phase 5 · Daily analytics at 9 AM IST** — Airflow schedules collection, processing, verification and a dbt build. A fresh installation starts paused.

The December 27, 2026 snapshot covers **4,836 postings** from 1,563 companies across ten collections. JobIntel stored 14,626 observations. Counting one representative per matching content group gives 4,735 postings. Both figures cover all collected listings, including older ones.

## Quick start

Tested on Windows with Python 3.12. Use PowerShell from the directory where you want to clone the repository. The commands use the virtual environment directly, so activation is optional.

```powershell
git clone https://github.com/wrexrus/jobIntel.git
Set-Location jobIntel
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

[Development requirements](requirements-dev.txt) include pytest and the [runtime dependencies](requirements.txt). To run the extractor alone, install from `requirements.txt`.

## How automation works

The [JobIntel DAG](airflow/dags/jobintel.py) defines five tasks. Airflow runs each task only after its predecessor succeeds.

```mermaid
flowchart LR
    A[09:00 Asia/Kolkata] --> B[extract_jobs]
    B --> C[load_jobs]
    C --> D[process_jobs]
    D --> E[verify_data]
    E --> F[dbt_build]
```

| Task | Result |
| --- | --- |
| `extract_jobs` | Save up to five API pages. Publish the snapshot only when the download finishes. |
| `load_jobs` | Load pending snapshots, preserve prior observations and skip completed runs. |
| `process_jobs` | Clean current postings, extract skills and commit verified results. |
| [`verify_data`](database/verify_processed.py) | Read the committed data in a fresh transaction and compare it with expected job fields and skill links. |
| `dbt_build` | Build 12 PostgreSQL views and run 70 data tests using one dbt thread. |

Only one DAG run can be active. Catchup is disabled, although enabling the DAG can start the most recent eligible time slot immediately. Tasks have a 15-minute timeout and up to three retries five minutes apart. The dbt command has a 14-minute limit. Recognized connection outages and timeouts can retry. Failed quality checks, SQL errors and unknown dbt failures stop immediately. Earlier commits and rebuilt views can remain visible after a failure.

**Verified on December 27, 2026.** All five tasks passed on their first attempt in a manual Airflow run. A separate simulated connection failure exercised the scheduler's retry path and released the downstream task on attempt two. The earlier scheduled run used four tasks.

## How to read the analytics

| Layer | What it answers |
| --- | --- |
| [3 staging views](dbt/models/staging/staging.yml) | Which jobs, skills and links are available from the processed tables? |
| [3 intermediate views](dbt/models/intermediate/intermediate.yml) | Which skills occur in each job, how many are recognized and which pairs appear together? |
| [6 reporting marts](dbt/models/marts/marts.yml) | What are the overall counts, skill demand, skill combinations, postings by employer and location, and daily posting trends? |

After a successful build, run this query in pgAdmin on `jobintel` with the `jobintel_dbt` role to compare both ways of counting.

```sql
SELECT skill_name, total_jobs, demand_pct,
       deduplicated_jobs, deduplicated_demand_pct
FROM analytics.mart_skill_demand
ORDER BY total_jobs DESC, skill_name
LIMIT 10;
```

A job mentioning Python and SQL adds one to each skill and one to the pair. Its contribution to the posting count is still one. Jobs with no recognized skills stay in the denominator. The deduplicated percentage uses only group representatives in both numerator and denominator. Identical content can describe separate openings, so both measures are available.

## Run manually

After [PostgreSQL setup](#first-time-postgresql-setup), run this from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe pipeline.py
```

```mermaid
flowchart TD
    A[Arbeitnow API] --> B[Save each page as JSON]
    B --> C[Validate jobs and group by slug]
    C --> D[Load pending runs into PostgreSQL]
    D --> E[Latest job details]
    D --> F[History by run]
    E --> G[Clean text and standardize fields]
    G --> H[Group matching content and extract skills]
    H --> I[Verify and commit processed tables]
    E --> J[Run SQL reports separately]
    F --> J
```

[The pipeline](pipeline.py) stops if extraction fails. The [ingestion loader](database/load.py) checks all local folders and commits each pending run separately. Only a clean ingestion result starts [processing](database/process.py). Processing verifies job values and skill links, then repeats the writes to check that zero rows change before committing. Check `logs/extraction.log` on failure.

With Docker Desktop running, the [standalone Compose service](compose.yaml) runs the same manual pipeline. It uses the [Dockerfile](Dockerfile), reads `.env` at runtime and mounts `data/raw` and `logs` for persistence.

```powershell
docker compose build pipeline
docker compose run --rm pipeline python -m pip check
docker compose run --rm pipeline
```

The last command fetches live data and commits changes. Avoid starting it during an Airflow run. The standalone pipeline stops after processing. Run dbt separately to rebuild and test analytics.

### How history works

Imagine the same job appears on Monday, Tuesday and Wednesday. On Wednesday the company changes the description. JobIntel keeps **one job and three observations**. You can read the latest description or compare it with Monday's version.

| Table in `ingestion` | What one row means |
| --- | --- |
| `extraction_runs` | One registered run, with its status, file checksum and counts |
| `jobs` | One source and job slug, with the latest details and first and last sightings |
| `job_observations` | One job seen in one run, with its original JSON and page position |

The first valid copy within a run wins. Differing copies set a conflict flag. A newer run can update the job. Loading an older run later preserves the newer description. Replaying an unchanged completed run skips it after checking its counts.

### How processing works

The processor reads the latest version of every job. The original JSON and historical observations remain available for replay.

| Input | Processing rule | Result |
| --- | --- | --- |
| `<p>Py<strong>thon</strong></p>` | [Remove HTML](processing/descriptions.py) while keeping inline text together | `Python` |
| `Sr. Data Engineer (m/f/d)` | [Normalize titles](processing/titles.py) and retain seniority | `Senior Data Engineer` |
| `London, UK` | [Group known aliases](processing/locations.py) and keep unknown locations missing | `London` |
| `2026-01-01 02:00 +05:30` | [Convert to UTC](processing/dates.py) before taking the date | `2025-12-31` |
| `Postgres and PostgreSQL` | [Resolve skill aliases](processing/skills.py) and count each once per job | `PostgreSQL` |

[Quality checks](processing/quality.py) flag missing fields and group matching content without deleting postings. Two listings with identical descriptions may represent separate openings. The ten-run snapshot had 4,735 content groups.

| Table | Purpose | Snapshot rows |
| --- | --- | ---: |
| `processed.jobs` | One cleaned record per source job, including missing fields and content group | 4,836 |
| `processed.skills` | One name per recognized skill | 76 |
| `processed.job_skills` | One link per job and skill pair | 8,345 |

### Explore the results

Run this query in pgAdmin on `jobintel` to count postings that mention each skill. A mention may be optional. The count includes all postings seen, including those that may have closed.

```sql
SELECT s.skill_name, COUNT(*) AS postings
FROM processed.job_skills AS js
JOIN processed.skills AS s USING (skill_id)
GROUP BY s.skill_name
ORDER BY postings DESC, s.skill_name
LIMIT 10;
```

Open [analytics.sql](database/analytics.sql) in pgAdmin against `jobintel` to explore companies, locations, titles, remote work, first sightings and description changes. Rankings use the latest stored details for every posting ever seen. First seen means when JobIntel found it. HTML edits can count as description changes.

## First-time PostgreSQL setup

Tested with PostgreSQL 18. Use a fresh local installation with `psql` on PATH. For an existing Phase 2 database with migration 001 applied, run only the processed setup command if the processed schema is missing. It runs migration 002 in a rollback trial before applying it permanently. Run each command once and stop if it fails.

```powershell
psql -X -h localhost -U postgres -d postgres -f database/setup.sql
psql -X -h localhost -U postgres -d jobintel -f database/schema.sql
psql -X -h localhost -U postgres -d jobintel -v ON_ERROR_STOP=1 -1 -f database/migrations/001_load_tracking.sql
psql -X -h localhost -U postgres -d jobintel -f database/setup_processed.sql
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

The setup script prompts for a new `jobintel_user` password. Set `DB_HOST`, `DB_PORT`, `DB_NAME` (`jobintel`), `DB_USER` (`jobintel_user`) and `DB_PASSWORD` in your local `.env`. Keep passwords out of Git. Verify with `.\.venv\Scripts\python.exe -m database.connection`.

## Set up dbt

After PostgreSQL setup, start Docker Desktop in Linux container mode. Run the first command once on a database without the dbt role or analytics schema. It tests permissions in a rollback trial, then creates both. Stop on any error. The [login helper](database/configure_dbt.py) verifies the new password and writes a private `.dbt.env` file. Keep it out of Git.

```powershell
psql -X -h localhost -U postgres -d jobintel -f database/setup_dbt.sql
.\.venv\Scripts\python.exe database/configure_dbt.py
docker compose -p jobintel-dbt build dbt
docker compose -p jobintel-dbt run --rm --no-deps dbt debug
```

After loading data, use these commands outside an active Airflow run. The build creates or replaces analytics views. For checks alone on existing views, replace `build` with `test`.

```powershell
docker compose -p jobintel-dbt run --rm --no-deps dbt build --threads 1
docker compose -p jobintel-dbt run --rm --no-deps dbt docs generate --threads 1
```

## Start Airflow locally

The [Airflow overlay](compose.airflow.yaml) uses Airflow 3.4.1 with LocalExecutor. The [scheduler image](Dockerfile.airflow) runs project modules and keeps dbt in a separate Python environment. It requires the local `.dbt.env` file. JobIntel uses PostgreSQL on Windows via `host.docker.internal`. Airflow stores schedules and task history in a separate PostgreSQL 16 container named `airflow-db`.

Run these commands from the repository root in PowerShell. The [configuration helper](airflow/init_env.py) keeps existing keys. Keep `.airflow.env` private and retain it with the metadata volume.

```powershell
.\.venv\Scripts\python.exe airflow/init_env.py
$af = @('--env-file', '.airflow.env', '-f', 'compose.yaml', '-f', 'compose.airflow.yaml')
docker compose @af config --quiet
docker compose @af pull airflow-db airflow-api
docker compose @af build airflow-scheduler
docker compose @af up -d airflow-db airflow-init airflow-api airflow-dag-processor airflow-scheduler
docker compose @af ps -a
```

The initializer should exit with code 0. If the API reports permission denied writing `passwords.json` on a new volume, give the Airflow user ownership of the config directory and restart the affected services.

```powershell
docker compose @af run --rm --no-deps --user 0 --entrypoint chown airflow-api 50000:0 /opt/airflow/config
docker compose @af up -d airflow-api airflow-scheduler
```

Open the [local dashboard](http://localhost:8080/dags). Sign in as `admin`. To see the generated password in a private terminal, run `docker compose @af exec -T airflow-api cat /opt/airflow/config/passwords.json`. Keep that output private.

Select `jobintel_pipeline` and enable it when ready for live writes. The schedule is 09:00 IST (03:30 UTC). Check Grid and task logs before retrying. After a failure, fix the cause and clear only the failed task and blocked downstream tasks in the same run. The manual pipeline remains available independently.

### Inspect or retry saved pages

| Command after `.\.venv\Scripts\python.exe` | Effect |
| --- | --- |
| `ingestion\extract.py` | Fetch and save pages only |
| `-m database.load` | Validate local snapshots offline |
| `-m database.load --trial` | Exercise pending loads and roll back row changes |
| `-m database.load --commit` | Persist pending loads without fetching again |
| `-m database.process` | Preview processing and roll back changes |
| `-m database.process --commit` | Refresh processed tables from stored jobs without fetching |

If processing fails, ingestion stays committed. Fix the cause and retry processing alone. Until it succeeds, the processed data may lag behind ingestion.

Invalid rows are logged. A run with accepted and rejected rows is marked partial. Inspect partial runs and changed files manually. A failed load can retry an unchanged snapshot. Preserve the original files for comparison.

## How extraction works

```mermaid
flowchart TD
    A[Create UTC run folder] --> B[Request current page]
    B -->|Transient failure and retries left| C[Wait before retrying]
    C --> B
    B -->|Success| D[Parse JSON and check data is a list]
    D --> E[Save complete page and count records]
    E --> F{Next link and below page cap?}
    F -->|Yes| G[Check for repeated URL]
    G -->|New URL| B
    F -->|No| H[Log totals and stop reason]
```

The [extractor](ingestion/extract.py) preserves the parsed response, including `data`, `links` and `meta`. JSON formatting can differ from the HTTP response. Saving one page at a time keeps earlier downloads available if a later request fails.

| Behaviour | Current setting |
| --- | --- |
| Pagination | Follow `links.next` until null or five saved pages. Reject repeated URLs. |
| Request timeout | 30 seconds for connection and read inactivity. Total runtime can be longer. |
| Retry policy | Up to three retries per page for timeouts, non-SSL connection errors and HTTP 429, 500, 502, 503 or 504. |
| Delay | Wait 2, 4 and 8 seconds. Honour a longer `Retry-After` value in seconds or HTTP date format. |
| Diagnostics | UTC logs in the terminal and an append-mode file. Warnings identify retries. Extraction failures include a traceback. |

**Read the stop reason.** Exit code 0 includes runs that reached the five-page cap while more pages were available. Exit code 1 indicates failure. Inspect the log and saved pages before restarting. A new run starts at page one.

## Tests

The quick start runs **174 offline cases** and skips eight optional PostgreSQL cases. The live DAG and recovery checks are separate from pytest.

| Suite | Cases | Coverage |
| --- | ---: | --- |
| [Extraction](tests/test_extract.py) | 37 | Retries, pagination, JSON storage and logs |
| [Preparation](tests/test_load.py) | 35 | Validation, duplicates, page gaps and checksums |
| [PostgreSQL](tests/test_database.py) | 8 | Updates, history, rollback, replay and recovery |
| [Descriptions](tests/test_descriptions.py) and [titles](tests/test_titles.py) | 32 | Encoded HTML, casing and seniority |
| [Locations and dates](tests/test_locations_dates.py) | 23 | Aliases, missing places and UTC boundaries |
| [Skills](tests/test_skills.py) and [quality](tests/test_quality.py) | 34 | Skill aliases, missing fields and duplicate groups |
| [Processing loader](tests/test_process.py) | 8 | Mapping, transaction safeguards and skill IDs |
| [Pipeline](tests/test_pipeline.py) | 5 | Stage order, exit codes and failures |

The optional integration suite requires a separately provisioned, empty `jobintel_test` database on localhost port 5432 with the same migrated ingestion schema and equivalent table grants for `jobintel_test_user`. That role must lack CONNECT on `jobintel`. The project setup scripts target the main database only. Tests prompt privately for the test password and roll back each case.

```powershell
$env:JOBINTEL_INTEGRATION = '1'
try { .\.venv\Scripts\python.exe -m pytest -s -q } finally { Remove-Item Env:JOBINTEL_INTEGRATION }
```

## Limits and roadmap

- One source and a five-page cap give a sample of the market. A changed slug can make a repost look new.
- Local scheduling requires an awake host, Docker Desktop, Airflow and Windows PostgreSQL. Monitoring uses the Airflow dashboard. External alerts are not configured.
- Title, place and skill rules use a limited vocabulary. A job without recognized skills may still require specialist knowledge.
- Processing reads the full dataset into memory each time. Ingestion skips unchanged completed runs.
- Interrupted downloads remain in `.partial-` folders for inspection. Retries restart at page one. Raw data and logs accumulate locally.
- Views read current data at query time. Daily trends group observed posting dates. The pipeline does not verify whether vacancies remain open.
- Windows PostgreSQL recovered from crashes during development. A single-thread dbt retry succeeded, but the cause remains unresolved.
- **Next planned phase** — expose analytics through FastAPI and build a React dashboard.
