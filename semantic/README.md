# Local semantic search

Run from the repository root in PowerShell with Python 3.12 and the existing JobIntel database configuration. The first run downloads MiniLM. Job text and queries are embedded locally.

```powershell
py -3.12 -m venv .venv-ai
.\.venv-ai\Scripts\python.exe -m pip install -r requirements-ai.txt
.\.venv-ai\Scripts\python.exe -m unittest semantic.checks
.\.venv-ai\Scripts\python.exe -m semantic.search --sync
.\.venv-ai\Scripts\python.exe -X utf8 -m semantic.search --query "building data pipelines and cloud infrastructure" --limit 5
.\.venv-ai\Scripts\python.exe -X utf8 -m semantic.compare
```

Sync uses the project's existing .env connection in a read-only transaction. It reads processed.jobs and indexes one representative per content group. Airflow runs sync_embeddings after dbt_build. Use manual sync after standalone processing or for recovery. Comparison also syncs first. Search alone reads the local cache and needs no database connection.

The local Qdrant directory permits one process at a time. An interrupted sync may leave partial results. Run sync again to finish. The model cache and index stay under ignored data/semantic. For model changes use a new collection and rebuild.

Results show job ID, cosine similarity, title and employer. Scores indicate similarity, not hiring probability. MiniLM uses English text and a limited input window. This prototype takes the title and the first 90 words of each cleaned description. Skills mentioned later may be missed. Manually inspect the examples before judging relevance.

Sync also publishes data/semantic/vectors.npz for API readers. The CLI comparison uses plain vector similarity. The dashboard adds title and skill boosts. The scheduler uses a dedicated ai-venv and mounts data/semantic read-write. The API mount stays read-only. Avoid running the CLI during sync. After a failure clear only sync_embeddings once the cause is fixed.

Each sync scans current content groups. Only new IDs and changes to the title or first 90 cleaned words require model inference. Company-only edits update metadata. Later text changes outside the excerpt do not affect the vector. The full snapshot is republished even on an unchanged run so a retry can recover an interrupted export.
