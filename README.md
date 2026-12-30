# JobIntel

JobIntel tracks hiring trends across [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) listings. Explore which skills employers mention together, search by the work you want to do, or compare a resume with similar roles.

[Run locally](#local-deployment) | [Architecture](#system-architecture) | [Resume example](#from-a-resume-to-a-learning-plan) | [API reference](#api-reference) | [Tests](#tests)

[![Market overview with daily postings, leading skills, employers and locations](docs/market-overview.png)](docs/market-overview.png)

**What the dashboard shows.** In the December 29, 2026 snapshot, Python appeared in **962 of 5,611 postings (17.14%)** from a dataset spanning 1,750 companies. Click Python to browse those jobs. Switch to **Deduplicated** to count one posting per matching content group. Across all skills, the snapshot contained 5,476 groups. Older listings remain in the sample and may have closed.

## Engineering highlights

| Challenge | Implementation | Result |
| --- | --- | --- |
| Track changing listings | [Python loader](database/load.py) updates the current record and saves each observation separately. | 19,045 observations across 5,611 postings in the snapshot. |
| Speed up filtering | [PostgreSQL search](backend/routes/jobs.py) selects the page of IDs before loading job previews. | Local median default search fell from 121 ms to 16 ms. All 11 benchmark response fingerprints matched. |
| Refresh search without blocking readers | [Airflow](airflow/dags/jobintel.py) runs six tasks. [MiniLM and Qdrant](semantic/search.py) update changed inputs and publish a snapshot for FastAPI. | All 5,476 vector IDs matched the distinct job groups in PostgreSQL. |

## From a resume to a learning plan

This example uses a synthetic PDF listing Python, SQL, Airflow, Spark and AWS. Six of the ten matching jobs mentioned Databricks. The dashboard links to the six postings and suggests a practice task. A missing term can also mean the resume uses different wording.

[![Resume analysis showing detected skills, practice suggestions and links to supporting jobs](docs/skill-gaps.png)](docs/skill-gaps.png)

**Privacy.** Resume matching runs locally. The optional career assistant sends your question and selected public job fields to Groq. You can use the dashboard, semantic search and resume tools without a Groq key.

## System architecture

[![JobIntel architecture showing Airflow, PostgreSQL, dbt, MiniLM, Qdrant, FastAPI, React and optional Groq generation](docs/architecture.svg)](docs/architecture.svg)

The top row runs on a schedule. The dashboard reads the latest published data on demand. Choosing 7D or 30D narrows the daily postings chart relative to the latest observed date. Select a top skill to open matching jobs in the current counting mode.

## How a posting reaches the dashboard

1. Once enabled, Airflow runs at 9 AM IST. Python saves raw pages, updates each job and records each observation in PostgreSQL. Fresh installations start paused.
2. Python cleans and groups postings, extracts skills and checks data integrity. dbt builds and tests six reporting views and one job search view.
3. After dbt succeeds, Airflow syncs one representative per job group to local Qdrant. It publishes a validated vector snapshot for the API.
4. React sends filters through Nginx to FastAPI. FastAPI validates them, queries the views with a read-only account and returns JSON. React displays charts or one page of jobs.

## Local deployment

Run JobIntel on one Windows machine with Python 3.12, PostgreSQL 18 and psql, Git and Docker Desktop in Linux container mode. Use PowerShell from the repository root after cloning. The dashboard and Airflow bind to loopback. This deployment needs no cloud account, public endpoint or paid model. Internet access is needed for downloads, job collection and optional Groq requests.

### First installation

Follow these steps in order. Stop on the first failure. Skip database creation on an existing installation.

1. Complete [Quick start](#quick-start) and [PostgreSQL setup](#first-time-postgresql-setup). Keep the five local credential files private. Never commit them or the Airflow passwords file.
2. [Run the manual pipeline](#run-manually) once to populate the database. Then [set up dbt](#set-up-dbt) and run the build to create the reporting views. Generating dbt docs is optional.
3. Run the two [API role setup commands](#run-the-api-locally) to create the read-only login and save its settings. Docker runs FastAPI, so skip the standalone Uvicorn command.
4. Follow [semantic setup](semantic/README.md) through the first `--sync`. This creates the model cache and vector snapshot. Skip the optional comparison. For assistant answers, [configure Groq Free](#career-assistant) only after checking the unbilled account settings. Otherwise leave the key unset.
5. [Start the dashboard](#run-the-dashboard-with-docker-compose). Check [readiness](http://127.0.0.1:8090/api/v1/ready) for `ready` and open [JobIntel](http://127.0.0.1:8090/).
6. [Initialize Airflow](#start-airflow-locally) and enable `jobintel_pipeline` for daily refreshes. Leave it paused for a static demo. Enabling or resuming the scheduler can start an overdue run and update the database.

### Restart an existing installation

Start Windows PostgreSQL and Docker Desktop. Keep the same project directory and Compose project name so the original volumes are reused.

```powershell
$af = @('--env-file', '.airflow.env', '-f', 'compose.yaml', '-f', 'compose.airflow.yaml')
docker compose @af config --quiet
docker compose @af up -d --wait web
# Include the next line for automatic refreshes
docker compose @af up -d airflow-db airflow-api airflow-dag-processor airflow-scheduler
docker compose @af ps -a
```

Expect healthy web, API, metadata database and Airflow API containers. The initializer exits successfully. Check the scheduler and DAG processor at [Airflow health](http://127.0.0.1:8080/api/v2/monitor/health). The triggerer is absent by design because these six tasks use no deferred operators. Check the latest run in [Airflow](http://127.0.0.1:8080/) before testing data. Wait for all six tasks to succeed.

### Verify and stop

Install Node.js with npm and Edge for the browser checks. Run after the refresh finishes. The commands below use the existing local data and make no Groq requests.

```powershell
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe scripts/check_quality.py --live
docker compose -p jobintel-dbt run --rm --no-deps dbt test --threads 1
npm.cmd --prefix frontend run test:docker
```

If readiness fails, check PostgreSQL, `.api.env` and the seven views. If keyword search works but semantic search fails, check `sync_embeddings` and `data/semantic/vectors.npz`. Avoid manual sync during an Airflow run. If only the assistant fails, check its private key and quota.

To stop after active tasks finish, use the same PowerShell session and run `docker compose @af stop web api airflow-scheduler airflow-dag-processor airflow-api airflow-db`. Keep the volumes, host database, raw snapshots and private configuration for restart. Back up PostgreSQL and the Airflow metadata volume before migrating machines. Keep `.env`, `.api.env`, `.dbt.env`, `.airflow.env` and `.jobintel-secrets/groq.key` out of shared archives.

## Career assistant

After [setting up semantic search](#semantic-search), configure Groq Free for the career assistant. Use a separate unbilled Free organization with no payment method and Zero Data Retention enabled. The setup prompt saves the key in plaintext in the Git-ignored `.jobintel-secrets/groq.key`. Keep this folder private. Compose mounts it read-only into the API. The browser never receives the key.

```powershell
.\.venv\Scripts\python.exe -I backend/setup_groq.py
docker compose up --build -d --wait web
```

Open **Career assistant** in [JobIntel](http://127.0.0.1:8090/). The question and public fields from up to four postings go to GPT-OSS 20B. Do not include personal data. Resume files, vectors and raw job descriptions stay local. Skill mentions do not establish mandatory requirements. Check generated answers against the supporting postings.

`POST /api/v1/assistant` accepts `{"question":"Which jobs mention Python and SQL?","provider":"groq"}`. The provider field is optional. Only Groq is supported. Other provider names return 422 before retrieval. Answers include sources, provider and model. Unsupported answers have no sources or model attribution. Missing credentials and provider failures return 503. Quota exhaustion returns 429. No automatic retries or provider switches occur. After an outage or quota reset, submit the question again. Search, resume matching and analytics remain independent of the generator.

The local guard allows four Groq attempts per rolling minute and 80 per rolling day per API process. Counters reset on restart. Provider quotas still apply. The guard cannot enforce an account's billing tier. Keep the API on loopback.

Run `node frontend/tests/assistant-smoke.mjs` for one live Groq question using Edge, frontend dependencies and a populated dashboard.

## Resume matching

Open **Resume match** in the [local dashboard](http://127.0.0.1:8090/). Choose a PDF with selectable text and click **Match jobs**. The results include recognized skills, shared skills and up to ten ranked posting previews. Clear resets the selection and results. These are suggestions from collected postings, including older listings.

**What to learn next** ranks up to five skills by the number of matched postings mentioning each skill absent from the extracted resume list. Follow the numbered links to see those jobs and try the suggested exercise. Each posting counts once per skill. Ties follow first appearance in the ranked results. A gap can reflect different wording, an optional qualification or a parsing limitation.

Each result includes `shared_skills` and `missing_skills`. The response also includes `recommendations` with the skill, supporting job IDs and practice exercise. MiniLM selects the shortlist. Local rules compare skill labels and choose exercises.

The endpoint `POST /api/v1/jobs/resume` accepts raw `application/pdf` bytes, up to 5 MiB, 10 pages and 4,000 words. It requires the semantic snapshot described below. Image-only documents and encrypted PDFs are unsupported. The application processes the file locally without saving it to the database or index. Keep this unauthenticated service on loopback.

## Semantic search

Follow the [local index setup](semantic/README.md) before starting the Docker dashboard. Choose **Job search → Semantic search** and describe the work. The browser requests up to ten ranked previews. Try [a network security search](http://127.0.0.1:8090/api/v1/jobs/semantic?q=protecting%20networks%20from%20cyber%20threats).

`GET /api/v1/jobs/semantic` accepts `q` (1–300 characters, nonblank) and `limit` (1–50, default 10). It returns one ranked page. The count describes the returned results. FastAPI scores the exported MiniLM vectors and boosts overlapping title and skill terms from the read-only job view. Only indexed representatives still present in the view qualify. Keyword filters and pagination stay in the original search mode.

Airflow refreshes the index after a successful dbt build. For manual processing outside Airflow, rerun `--sync`. The live Docker browser test requires this snapshot. Use generic search phrases because URLs can appear in server logs.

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

## Run the API locally

Use Python 3.12 and the virtual environment from Quick start. First set up [PostgreSQL](#first-time-postgresql-setup), [load postings](#run-manually) and [build the dbt views](#set-up-dbt). If upgrading from six marts, build the new search view before verifying permissions. The dbt post-hook grants the existing API role access.

**First installation only.** Run each command separately and stop on error. The [setup script](database/setup_api.sql) runs a rollback trial before creating the read-only role. Enter passwords privately. The [configuration helper](database/configure_api.py) saves a local plaintext password in Git-ignored `.api.env`. Keep it out of the browser and source control.

```powershell
psql -X -h localhost -U postgres -d jobintel -f database/setup_api.sql
.\.venv\Scripts\python.exe database/configure_api.py
```

Start the API from the repository root. For an API-only environment, install [requirements-api.txt](requirements-api.txt) first.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --no-access-log --host 127.0.0.1 --port 8000
```

Open [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) or the [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). Swagger examples are illustrative. Use **Try it out** for live results.

### API reference

All routes use GET under `http://127.0.0.1:8000/api/v1`. Each link is a runnable example.

| Route | Result and options |
| --- | --- |
| [metrics](http://127.0.0.1:8000/api/v1/metrics) | Per-worker request counts, latency and database pool health. |
| [health](http://127.0.0.1:8000/api/v1/health) | Returns `ok` when the web process responds. |
| [ready](http://127.0.0.1:8000/api/v1/ready) | Checks database connectivity and access to all seven marts. Data freshness is separate. |
| [overview](http://127.0.0.1:8000/api/v1/overview) | Counts of postings, companies and recognized skills in both counting modes. |
| [skills](http://127.0.0.1:8000/api/v1/skills?limit=5) | Sort by jobs, demand_pct or skill_name. |
| [skill-combinations](http://127.0.0.1:8000/api/v1/skill-combinations?skill=Python&min_jobs=5) | Exact skill on either side, optional min_jobs. Sort by jobs, demand_pct, skill_a_name or skill_b_name. |
| [companies](http://127.0.0.1:8000/api/v1/companies?search=recruit&min_jobs=2) | Partial name search and inclusive min_jobs or max_jobs. Sort by jobs or company_name. |
| [locations](http://127.0.0.1:8000/api/v1/locations?include_unknown=true) | Same search and bounds as companies. Sort by jobs or location. Missing locations are excluded unless requested and never match a name search. |
| [trends](http://127.0.0.1:8000/api/v1/trends?sort_by=jobs&order=desc) | Observed dates only. Defaults to posted_date ascending. Supports start_date and end_date. |
| [jobs](http://127.0.0.1:8000/api/v1/jobs?skill=Python&page=2&page_size=20) | Individual postings with skills and up to 240 characters of cleaned description. |

**Rankings.** Skills, pairs, companies and locations default to `sort_by=jobs&order=desc&limit=10`. Choose `asc` or `desc` and a limit from 1 to 100. Set `deduplicated=true` on rankings, trends or jobs to retain one representative per content group. Demand percentages use all postings in the selected mode, even when filtering for a specific skill.

**Job search.** `search` matches the title or company. Combine it with `title`, `company`, `location`, `skill`, `remote`, `start_date` and `end_date` to narrow matches. Names use literal case-insensitive substrings, skills use exact case-insensitive names. Omit remote for both values. Date boundaries include the entire UTC posting day in YYYY-MM-DD format. Encode plus signs as `%2B` in URLs.

**Pagination.** Jobs default to newest first. Use `sort_by=posted_date`, `job_title` or `company_name`. Job ID breaks ties. Pages start at 1 with 20 items. Set `page_size` from 1 to 100. The legacy `limit` must agree if supplied together. Beyond the last page, items is empty and totals remain available. New data can move page boundaries between requests.

```powershell
$page = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/jobs?skill=Python&page=2&page_size=20'
$page | Select-Object page,page_size,total_jobs,total_pages,has_previous,has_next
$page.items | Select-Object job_title,company_name,posted_date
```

**Errors.** Successful empty searches return HTTP 200. For failures, read the status and stable error code. For example, `/jobs?page=0` returns HTTP 422.

```json
{"error":{"code":"VALIDATION_ERROR","message":"Invalid query parameters: page"}}
```

| HTTP | Codes | Action |
| --- | --- | --- |
| 404 / 405 | NOT_FOUND, METHOD_NOT_ALLOWED | Check the path and use GET. |
| 422 | VALIDATION_ERROR, INVALID_DATE_RANGE, INVALID_JOB_RANGE, CONFLICTING_PAGE_SIZE | Correct the parameters. |
| 500 | INTERNAL_ERROR | Check server logs. |
| 503 | SEMANTIC_UNAVAILABLE | Check the local model cache and rerun semantic sync. |
| 503 | NOT_READY, ANALYTICS_UNAVAILABLE | Check PostgreSQL, grants and pool capacity. |

**Browser access.** CORS permits GET and POST from `http://localhost:5173` and `http://127.0.0.1:5173` without credentials. Other origins cannot read responses through browser JavaScript. The API has no authentication. Keep it on loopback. CORS does not restrict non-browser clients.

## Run the dashboard with Docker Compose

Start Docker Desktop and the existing host PostgreSQL service. Set up the reporting views and the read-only API role and `.api.env` as described above. From the repository root run

```powershell
docker compose up --build -d --wait web
```

Open [JobIntel](http://127.0.0.1:8090/) or [API docs](http://127.0.0.1:8090/docs). Nginx serves the compiled React app and forwards API requests to FastAPI. The API connects to host PostgreSQL through `host.docker.internal`. Only Nginx publishes a port. No local Node or Python server is required.

Target `web` explicitly. Starting the entire Compose project also runs ingestion. Airflow uses a separate Compose file. Leave its containers in place if Compose reports orphans.

```powershell
docker compose --profile dashboard ps
docker compose logs --tail 30 api web
# Optional live check with Node, installed frontend dependencies, Edge and populated reports
npm.cmd --prefix frontend run test:docker
docker compose stop web api
```

## Run the React dashboard locally

Keep FastAPI running at `http://127.0.0.1:8000`. With Node.js and npm installed, open a second PowerShell window at the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open the [market overview](http://127.0.0.1:5173/). React requests five reports from FastAPI for totals, daily postings, skills, companies and locations. Switch to **Deduplicated** to count each matching content group once. **Refresh** reads the latest reports without triggering Airflow. Use **Job search** to filter postings, sort and page through matches. **Skill combinations** finds pairs containing an exact skill and meeting a minimum posting count.

Run `npm.cmd run build` from `frontend` to check TypeScript and build the static files.

## How automation works

The [JobIntel DAG](airflow/dags/jobintel.py) defines six tasks. Airflow runs each task only after its predecessor succeeds.

```mermaid
flowchart LR
    A[09:00 Asia/Kolkata] --> B[extract_jobs]
    B --> C[load_jobs]
    C --> D[process_jobs]
    D --> E[verify_data]
    E --> F[dbt_build]
    F --> G[sync_embeddings]
```

| Task | Result |
| --- | --- |
| `extract_jobs` | Save up to five API pages. Publish the snapshot only when the download finishes. |
| `load_jobs` | Load pending snapshots, preserve prior observations and skip completed runs. |
| `process_jobs` | Clean current postings, extract skills and commit verified results. |
| [`verify_data`](database/verify_processed.py) | Read the committed data in a fresh transaction and compare it with expected job fields and skill links. |
| `dbt_build` | Build 13 PostgreSQL views and run 80 data tests using one dbt thread. |
| `sync_embeddings` | Compare processed job groups with Qdrant, embed new or changed inputs, remove stale IDs and publish the validated search snapshot. |

Only one DAG run can be active. Catchup is disabled, although enabling the DAG can start the most recent eligible time slot immediately. Tasks allow up to three retries five minutes apart. Embedding sync has a 45-minute timeout and the other tasks have 15 minutes. The dbt command has a 14-minute limit. Recognized connection outages and timeouts can retry. Failed quality checks, SQL errors and unknown dbt failures stop immediately. Earlier commits and rebuilt views can remain visible after a failure.

**Verified on December 28, 2026.** The scheduled and manual runs each passed all six tasks on attempt one. The first generated 353 embeddings and the next generated zero. All 5,068 snapshot IDs matched processed job groups.

**Earlier verification on December 27, 2026.** All five tasks passed on their first attempt in a manual Airflow run. A separate simulated connection failure exercised the scheduler's retry path and released the downstream task on attempt two. The earlier scheduled run used four tasks.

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

The seventh mart, [job search](dbt/models/marts/job_search.yml), supplies one preview per posting, including jobs with missing locations or no recognized skills.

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

The quick start runs **360 offline cases** and skips 17 optional integration cases. The live DAG and recovery checks are separate from pytest.

| Suite | Cases | Coverage |
| --- | ---: | --- |
| [Extraction](tests/test_extract.py) | 37 | Retries, pagination, JSON storage and logs |
| [Preparation](tests/test_load.py) | 35 | Validation, duplicates, page gaps and checksums |
| [PostgreSQL](tests/test_database.py) | 8 | Updates, history, rollback, replay and recovery |
| [Descriptions](tests/test_descriptions.py) and [titles](tests/test_titles.py) | 32 | Encoded HTML, casing and seniority |
| [Locations and dates](tests/test_locations_dates.py) | 23 | Aliases, missing places and UTC boundaries |
| [Skills](tests/test_skills.py) and [quality](tests/test_quality.py) | 34 | Skill aliases, missing fields and duplicate groups |
| [Processing loader](tests/test_process.py) | 8 | Mapping, transaction safeguards and skill IDs |
| [FastAPI](backend/main.py) | 186 | Route contracts, filters, pagination, errors, CORS and docs |
| [Live API integration](tests/test_api_integration.py) | 9 | Read-only views, concurrency, pool recovery and shutdown |
| [Pipeline](tests/test_pipeline.py) | 5 | Stage order, exit codes and failures |

The nine API integration cases use the main reporting views through the read-only API role. Run them outside a data refresh. The eight ingestion integration cases require a separately provisioned, empty `jobintel_test` database on localhost port 5432 with the same migrated ingestion schema and equivalent table grants for `jobintel_test_user`. That role must lack CONNECT on `jobintel`. The project setup scripts target the main database only. Tests prompt privately for the test password and roll back each case.

```powershell
$env:JOBINTEL_API_INTEGRATION = '1'
$env:JOBINTEL_INTEGRATION = '1'
try { .\.venv\Scripts\python.exe -m pytest -s -q } finally { Remove-Item Env:JOBINTEL_INTEGRATION, Env:JOBINTEL_API_INTEGRATION }
```

### Dashboard checks

With Node.js and Edge installed, run these from the repository root. The first suite uses sample responses and checks all five views at five widths from 320 to 1440 pixels. A separate Vite preview on port 5174 avoids conflicts with the development server.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
# With the Docker dashboard running and populated reporting views
npm.cmd --prefix frontend run test:docker
```

The live check compares the displayed counts with API responses and exercises search, skill pairs and a synthetic resume upload at desktop and mobile widths. The thirteen automated browser tests and live check are separate from pytest.

## Limits and roadmap

- One source and a five-page cap give a sample of the market. A changed slug can make a repost look new.
- Local scheduling requires an awake host, Docker Desktop, Airflow and Windows PostgreSQL. Monitoring uses the Airflow dashboard. External alerts are not configured.
- Title, place and skill rules use a limited vocabulary. A job without recognized skills may still require specialist knowledge.
- Processing reads the full dataset into memory each time. Ingestion skips unchanged completed runs.
- Interrupted downloads remain in `.partial-` folders for inspection. Retries restart at page one. Raw data and logs accumulate locally.
- Views read current data at query time. Daily trends group observed posting dates. The pipeline does not verify whether vacancies remain open.
- Windows PostgreSQL recovered from crashes during development. A single-thread dbt retry succeeded, but the cause remains unresolved.
- The local API uses up to five PostgreSQL connections per worker. Production traffic capacity and deployment remain unverified.
- The dashboard runs locally without user authentication. CORS only controls browser access across origins. Layout checks used Edge at simulated widths.
- Semantic ranking uses English title and description excerpts. The scheduled index refresh scans all groups. Ranking quality varies across queries.

## Local performance and monitoring

Start the dashboard on port 8090. With the project's two Python environments, Docker Compose, frontend dependencies and Edge installed, run from the repository root.

```powershell
.\.venv\Scripts\python.exe scripts/check_quality.py --live
.\.venv\Scripts\python.exe scripts/benchmark_api.py
docker compose logs --tail 20 -f api
```

The quality command validates Compose, runs offline pytest and semantic checks, builds React and runs Playwright. The optional `--live` flag also checks readiness, a sample job and [local metrics](http://127.0.0.1:8090/api/v1/metrics). It exits on failure. The benchmark prints median milliseconds and a JSON fingerprint for each request after two warmups and seven measurements. Compare runs on the same data outside refreshes. Neither command calls Groq.

Metrics reset on worker restart. Status counts cover the worker lifetime. P95 covers the latest 100 requests per route. Keep metrics local. Request events contain UTC time, route template, status and elapsed milliseconds. Compose rotates API and web logs at 5 MB with up to three files each.

## Phase 8 retrospective

Airflow refreshes the local reports and search index at 09:00 IST when the host is running. React asks FastAPI for analytics and job matches. MiniLM handles matching locally. For career questions, FastAPI retrieves job evidence and sends the question and selected public fields to Groq Free. Resume PDFs stay local.

| Interview question | What we learned |
| --- | --- |
| Why choose Groq over local Qwen? | GPT-OSS 20B answered five sample questions with the expected evidence. Qwen sometimes cited unrelated jobs or named the wrong employer. Five examples give limited evidence about general accuracy. |
| What happens when Groq is unavailable? | The assistant reports the problem and keeps the question for a manual retry. The dashboard, search and resume tools remain usable. There is no paid fallback. |
| How did you speed up search safely? | An initial join slowed a filtered query. Selecting IDs first and fetching previews only for that page cut local median default search time from 121 to 16 ms. All 11 benchmark response fingerprints matched. |
| How did you detect stale data after downtime? | We checked the scheduled run, compared dashboard totals with PostgreSQL and matched every vector ID to a distinct job group. A healthy API alone cannot establish freshness. |

### Phase 8 follow-up

The planned eight phases are complete for local use. Fresh installation and the eight isolated ingestion database tests were outside the final deployment check. A live assistant smoke test is optional with a confirmed unbilled Groq account. Check the next scheduled run with the host awake. Public hosting is outside this local setup. Keep both dashboards on loopback.

## Phase 8 verification

The December 29 scheduled run started late after Airflow restarted. All six tasks succeeded on their first attempt. The published snapshot contained one finite 384-dimensional vector for each of the 5,476 PostgreSQL group representatives. Dashboard counts matched PostgreSQL.

Local checks passed for 80 dbt tests, 360 offline Python tests, nine read-only API integration tests, eight semantic checks and 13 browser tests. The live dashboard test covered search, a synthetic PDF and skill suggestions. Assistant checks used simulated provider responses and the live local salary guard. This verification used the existing installation and skipped external generation and the eight isolated ingestion database tests.

## Phase 7 retrospective

JobIntel now supports semantic search, resume matching, skill gap analysis and a career assistant. Each feature uses the same job data in a different way.

| Interview question | Design decision and lesson |
| --- | --- |
| Why combine keywords with embeddings? | Similarity retrieved unrelated roles for a network security query. Title and skill matches improved the ranking. Limiting the title boost kept longer titles from dominating. |
| How do incremental updates work? | Compare a hash of the standardized title and first 90 cleaned words for each indexed job ID. Embed only new or changed inputs. Update employer metadata separately and remove stale IDs. |
| Why export vectors from Qdrant? | Local Qdrant permits one process at a time. A validated NumPy snapshot lets FastAPI keep reading while Airflow updates the index. Each search still scans the snapshot. |
| What does a skill gap mean? | A matched posting mentions a skill the parser did not find in the PDF. The applicant may already know it. Scanned PDFs need OCR. |
| How does retrieval-augmented generation (RAG) reduce errors? | FastAPI retrieves job previews before the language model writes the answer. Source checks reject unknown references. A valid citation can still accompany a mistaken claim. |

During Phase 7 verification, the scheduled run embedded 351 new and two changed groups, removed 18 stale IDs and published 5,068 vectors. The next run generated zero new vectors. All six Airflow tasks succeeded in both runs. The live browser test checked four cited records against the job search API. These checks establish correct data flow. Broader relevance evaluation remains open.

## Phase 6 retrospective

| Design question | What we learned |
| --- | --- |
| Why use FastAPI when dbt already computes the reports? | dbt defines the metrics. FastAPI validates browser requests, applies filters and keeps database credentials on the server. |
| Can the service respond while reports are unavailable? | Yes. The health check tests the process. Readiness also checks database access to all seven views. Compose waits for readiness. |
| What keeps search results predictable? | Job ID breaks sort ties. A new filter resets the page. Concurrent refreshes can still move results between pages. |
| Why did a browser hide a server error? | The fallback error handler needed the correct CORS headers. Tests now cover allowed and denied origins, including failures. Docker serves the UI and API through one origin. |
