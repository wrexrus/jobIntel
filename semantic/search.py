"""Local semantic search over one representative per content group."""
import argparse
import hashlib
import numpy as np
from contextlib import closing

from fastembed import TextEmbedding
from qdrant_client import QdrantClient, models

from database.connection import BASE_DIR, get_connection

ROOT = BASE_DIR / "data" / "semantic"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
INDEX = "jobs_minilm_v1"


def read_jobs():
    with get_connection() as conn:
        conn.read_only = True
        return conn.execute("""
            SELECT job_id, standardized_title, company_name, clean_description
            FROM processed.jobs WHERE job_id = content_group_id ORDER BY job_id
        """).fetchall()


def prepare(row):
    job_id, title, company, description = row
    # Keep the title and an introductory excerpt within a short CPU workload.
    text = title + " | " + " ".join((description or "").split()[:90])
    payload = dict(title=title, company=company,
                   digest=hashlib.sha256(text.encode()).hexdigest())
    return job_id, text, payload


def sync(client, encoder, rows, *, publish=False):
    if not rows:
        raise ValueError("Empty source. Keeping the current index.")
    if not client.collection_exists(INDEX):
        client.create_collection(INDEX, vectors_config=models.VectorParams(
            size=384, distance=models.Distance.COSINE))
    existing = {}
    offset = None
    while True:
        points, offset = client.scroll(INDEX, limit=512, offset=offset, with_vectors=False)
        existing.update((point.id, point.payload) for point in points)
        if offset is None:
            break
    pending = []
    added = metadata = 0
    for row in rows:
        job_id, text, payload = prepare(row)
        previous = existing.pop(job_id, None)
        if previous is None or previous.get("digest") != payload["digest"]:
            added += int(previous is None)
            pending.append((job_id, text, payload))
        elif previous != payload:
            client.overwrite_payload(INDEX, payload=payload, points=[job_id])
            metadata += 1
    for start in range(0, len(pending), 64):
        batch = pending[start:start + 64]
        vectors = encoder.embed([text for _, text, _ in batch], batch_size=16)
        client.upsert(INDEX, points=[
            models.PointStruct(id=job_id, vector=vector.tolist(), payload=payload)
            for (job_id, _, payload), vector in zip(batch, vectors, strict=True)
        ])
        if start % 512 == 0:
            print(f"Indexed {start + len(batch)}/{len(pending)} changes", flush=True)
    if existing:
        client.delete(INDEX, points_selector=models.PointIdsList(points=list(existing)))
    count = client.count(INDEX).count
    if count != len(rows):
        raise RuntimeError("Index count does not match source")
    # Serve one consistent, read-only snapshot without sharing the local Qdrant lock.
    if publish:
        export_vectors(client, ROOT)
    print(f"{count} jobs, {added} new, {len(pending)-added} changed, "
          f"{metadata} metadata only, {len(existing)} removed, {len(pending)} embedded")


def export_vectors(client, root):
    ids, vectors = [], []
    offset = None
    while True:
        points, offset = client.scroll(INDEX, limit=512, offset=offset,
                                       with_payload=False, with_vectors=True)
        for point in points:
            ids.append(point.id)
            vectors.append(point.vector)
        if offset is None:
            break
    matrix = np.asarray(vectors, dtype=np.float32)
    if (matrix.shape != (len(ids), 384) or len(set(ids)) != len(ids)
            or not np.isfinite(matrix).all() or np.any(np.linalg.norm(matrix, axis=1) == 0)):
        raise ValueError("Invalid vector snapshot")
    tmp = root / "vectors.tmp.npz"
    np.savez(tmp, ids=np.asarray(ids, dtype=np.int64),
             vectors=matrix, model=MODEL)
    tmp.replace(root / "vectors.npz")


def search(client, encoder, query, limit):
    if not query.strip():
        raise ValueError("Enter a non-empty search query")
    if not client.collection_exists(INDEX):
        raise ValueError("Run with --sync first")
    vector = next(encoder.embed([query.strip()]))
    return client.query_points(INDEX, query=vector.tolist(), limit=limit).points


def load_model():
    cache = ROOT / "models"
    cache.mkdir(parents=True, exist_ok=True)
    local = next(cache.glob("models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/*/model.onnx"), None)
    if local:
        return TextEmbedding(MODEL, specific_model_path=str(local.parent),
                             local_files_only=True, threads=4)
    return TextEmbedding(MODEL, cache_dir=str(cache), threads=4)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--query")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    if not (args.sync or args.query) or not 1 <= args.limit <= 50:
        parser.error("Use --sync or --query and a limit from 1 to 50")
    encoder = load_model()
    with closing(QdrantClient(path=str(ROOT / "index"))) as client:
        if args.sync:
            sync(client, encoder, read_jobs(), publish=True)
        if args.query:
            for hit in search(client, encoder, args.query, args.limit):
                print(hit.id, round(hit.score, 3), hit.payload["title"], hit.payload["company"])


if __name__ == "__main__":
    main()

