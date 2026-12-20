# JobIntel

JobIntel collects job postings from [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) and saves each response page as a local JSON file. The goal is to study hiring trends over time. Phase 1 delivers a Python command-line extractor and an offline test suite.

**What does a count of 1,500 mean?** In one five-page run, JobIntel downloaded 1,500 records with 1,480 distinct job slugs. Pages one and two shared 20 slugs. Keeping the source pages lets us investigate that overlap before counting vacancies.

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

### Collect live postings

The [public endpoint](https://www.arbeitnow.com/api/job-board-api) requires internet access and no API key. Review Arbeitnow's usage terms before redistributing listings or using them commercially.

```powershell
.\.venv\Scripts\python.exe ingestion\extract.py
Get-Content .\logs\extraction.log -Tail 20
```

The command prints the run ID, page counts, output path and duration. Each run creates a separate UTC folder. Git ignores raw downloads and logs.

```text
data/raw/arbeitnow/
└── 20261218T122717010005Z/
    ├── page-001.json
    ├── page-002.json
    ├── page-003.json
    ├── page-004.json
    └── page-005.json
logs/
└── extraction.log
```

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

The [35 pytest cases](tests/test_extract.py) run offline. Mocked HTTP responses and delays reproduce failures. Temporary folders isolate writes, and separate Python processes exercise the command-line entry point.

| Area | Cases | What they check |
| --- | ---: | --- |
| Retry timing | 6 | Backoff and numeric or malformed delay headers |
| HTTP requests and date handling | 9 | Recovery, permanent errors, retry limits and HTTP dates |
| Storage | 6 | Folder creation, filenames, JSON fidelity, Unicode and overwrite protection |
| Pagination | 7 | Ordering, stop conditions, cycles, empty pages and partial failures |
| Logging | 7 | Progress, warnings, summaries, tracebacks and log persistence |

## Scope and next steps

- One Europe-focused source and a five-page sample limit the conclusions we can draw about the wider market.
- The extractor checks the list structure. Individual fields, job identity and duplicate records still need validation.
- Interrupted runs have no automatic resume. A write interrupted mid-file can leave incomplete JSON. Logs have no rotation policy yet.
- The next planned phase is PostgreSQL storage. The design question is how to link repeated observations of a posting while preserving its history.
