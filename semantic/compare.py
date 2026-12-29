"""Compare example searches against the same deduplicated PostgreSQL snapshot."""
from contextlib import closing

from qdrant_client import QdrantClient

from semantic.search import ROOT, load_model, read_jobs, search, sync


def main():
    rows = read_jobs()
    model = load_model()
    with closing(QdrantClient(path=str(ROOT / "index"))) as client:
        sync(client, model, rows)
        for phrase, keyword in [
            ("building data pipelines and cloud infrastructure", "data engineer"),
            ("protecting networks from cyber threats", "security"),
            ("creating websites with React and TypeScript", "frontend"),
        ]:
            print(phrase)
            for text in (phrase, keyword):
                matches = sum(text.casefold() in title.casefold() or text.casefold() in company.casefold()
                              for _, title, company, _ in rows)
                print(f"Title or employer contains '{text}': {matches}")
            hits = search(client, model, phrase, 5)
            assert len({hit.id for hit in hits}) == 5
            assert all(a.score >= b.score for a, b in zip(hits, hits[1:]))
            for hit in hits:
                print(hit.id, round(hit.score, 3), hit.payload["title"])


if __name__ == "__main__":
    main()
