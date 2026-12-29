"""Run with python -m unittest semantic.checks in the AI environment."""
import unittest

import numpy as np
from qdrant_client import QdrantClient

from semantic.search import INDEX, prepare, search, sync


class Encoder:
    def __init__(self):
        self.calls = 0

    def embed(self, texts, **kwargs):
        for text in texts:
            self.calls += 1
            v = np.zeros(384)
            v[int("cloud" in text)] = 1
            yield v


class SearchChecks(unittest.TestCase):
    def setUp(self):
        self.client = QdrantClient(":memory:")
        self.addCleanup(self.client.close)
        self.model = Encoder()
        self.rows = [(1, "Developer", "A", "cloud"), (2, "Analyst", "B", "sql")]

    def test_repeat(self):
        sync(self.client, self.model, self.rows)
        sync(self.client, self.model, self.rows)
        self.assertEqual(self.model.calls, 2)

    def test_update_and_remove(self):
        sync(self.client, self.model, self.rows)
        sync(self.client, self.model, [(1, "New title", "A", "sql")])
        self.assertEqual(self.model.calls, 3)
        self.assertEqual(self.client.count(INDEX).count, 1)
        self.assertEqual(self.client.retrieve(INDEX, [1])[0].payload["title"], "New title")

    def test_empty_source(self):
        sync(self.client, self.model, self.rows)
        with self.assertRaises(ValueError):
            sync(self.client, self.model, [])
        self.assertEqual(self.client.count(INDEX).count, 2)

    def test_rank_and_limit(self):
        sync(self.client, self.model, self.rows)
        hits = search(self.client, self.model, "sql", 1)
        self.assertEqual([hit.id for hit in hits], [2])

    def test_blank_and_missing(self):
        for query in [" ", "cloud"]:
            with self.assertRaises(ValueError):
                search(self.client, self.model, query, 1)

    def test_excerpt(self):
        _, text, payload = prepare((1, "Engineer", "A", "test " * 90 + "excluded"))
        self.assertNotIn("excluded", text)
        self.assertNotIn("test", str(payload))

    def test_mixed_changes(self):
        sync(self.client, self.model, self.rows)
        rows = [(1, "Developer", "Renamed", "cloud"), self.rows[1],
                (3, "Architect", "C", "sql")]
        sync(self.client, self.model, rows)
        self.assertEqual(self.model.calls, 3)
        point = self.client.retrieve(INDEX, [1])[0]
        self.assertEqual(point.payload["company"], "Renamed")
        rows[1] = (2, "Analyst", "B", "cloud")
        sync(self.client, self.model, rows)
        self.assertEqual(self.model.calls, 4)
        sync(self.client, self.model, rows)
        self.assertEqual(self.model.calls, 4)

    def test_failed_export_keeps_last_snapshot(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from semantic.search import export_vectors

        sync(self.client, self.model, self.rows)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            export_vectors(self.client, root)
            snapshot = root / "vectors.npz"
            before = snapshot.read_bytes()
            with patch("semantic.search.np.savez", side_effect=OSError("full")):
                with self.assertRaises(OSError):
                    export_vectors(self.client, root)
            self.assertEqual(before, snapshot.read_bytes())
