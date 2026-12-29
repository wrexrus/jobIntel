"""Hybrid ranking on the local MiniLM snapshot and current dbt job metadata."""
import logging
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends, Query
from psycopg import Connection
from psycopg.rows import dict_row

from backend.database import get_connection
from backend.documentation import success_example
from backend.errors import APIError
from backend.routes.jobs import JobPage

router = APIRouter(tags=["Jobs"])
ROOT = Path(__file__).resolve().parents[2] / "data" / "semantic"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
lock = Lock()
STOP = set("a an the for with from and or in of on to i want work jobs job as using".split())


def terms(text):
    words = set(re.findall(r"[a-z0-9]+(?:\+\+|#)?", text.casefold())) - STOP
    if words & {"cybersecurity", "cyber", "infosec", "threats"}:
        words.update(("security", "cyber"))
    if "networks" in words:
        words.add("network")
    if "pipelines" in words:
        words.add("pipeline")
    return words


def rank(query, scores, rows):
    wanted = terms(query)

    def key(row):
        title = row["job_title"].casefold()
        title_terms = terms(title)
        matched = wanted & title_terms
        skills = wanted & terms(" ".join(row["skills"]))
        # Normalize by title length so long titles cannot win by stacking keywords.
        overlap = len(matched) / max(1, len(title_terms)) ** 0.5
        boost = min(0.20, 0.10 * overlap + 0.045 * len(skills - matched))
        if query.casefold() in title and wanted:
            boost += 0.12
        return -(scores[row["job_id"]] + boost), row["job_id"]

    return sorted((row for row in rows if row["job_id"] in scores), key=key)


@lru_cache(maxsize=1)
def encoder():
    from fastembed import TextEmbedding
    folder = next((ROOT / "models").glob("models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/*/model.onnx")).parent
    return TextEmbedding(MODEL, specific_model_path=str(folder), local_files_only=True, threads=2)


@lru_cache(maxsize=1)
def snapshot(modified):
    import numpy as np
    with np.load(ROOT / "vectors.npz", allow_pickle=False) as data:
        ids, vectors = data["ids"], data["vectors"]
        if data["model"].item() != MODEL or vectors.shape != (len(ids), 384) or not len(ids):
            raise ValueError("Incompatible snapshot")
        return ids.tolist(), vectors


def similarity(q):
    try:
        import numpy as np
        with lock:
            ids, vectors = snapshot((ROOT / "vectors.npz").stat().st_mtime_ns)
            if isinstance(q, str):
                query = next(encoder().embed([q]))
            else:
                query = np.mean(list(encoder().embed(q, batch_size=8)), axis=0)
                query /= max(float(np.linalg.norm(query)), 1e-8)
            return dict(zip(ids, (vectors @ query).tolist(), strict=True))
    except Exception as exc:
        logging.getLogger(__name__).warning("Semantic search unavailable (%s)", type(exc).__name__)
        raise APIError(503, "SEMANTIC_UNAVAILABLE", "Semantic search unavailable") from None


def query_scores(q: str = Query(..., min_length=1, max_length=300, pattern=r"\S",
                                description="Describe the work or skills you want.")):
    return q.strip(), similarity(q.strip())


@router.get("/jobs/semantic", responses=success_example("jobs"))
def semantic_jobs(
    limit: int = Query(10, ge=1, le=50, description="Maximum ranked results."),
    ranking: tuple = Depends(query_scores),
    conn: Connection = Depends(get_connection, scope="function"),
) -> JobPage:
    """Rank indexed content groups by MiniLM similarity with title and skill boosts. Returns the top results only."""
    return ranked_page(conn, *ranking, limit)


def ranked_page(conn, q, scores, limit):
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute("""
            SELECT job_id, job_title, skills FROM analytics.mart_job_search
            WHERE NOT is_duplicate
        """)
        best = rank(q.strip(), scores, cursor.fetchall())[:limit]
        ids = [row["job_id"] for row in best]
        cursor.execute("""
            SELECT job_id, job_title, company_name, location, posted_date, is_remote,
                   is_duplicate, skills, description_preview
            FROM analytics.mart_job_search WHERE job_id = ANY(%s) AND NOT is_duplicate
        """, (ids,))
        by_id = {row["job_id"]: row for row in cursor.fetchall()}
    items = [by_id[i] for i in ids if i in by_id]
    return JobPage(items=items, page=1, page_size=limit, total_jobs=len(items),
                   total_pages=int(bool(items)), has_previous=False, has_next=False)
