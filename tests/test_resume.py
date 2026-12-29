from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.main import app
from backend.routes.resume import MAX_BYTES


def pdf(pages=1, locked=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=300, height=200)
    if locked:
        writer.encrypt("example")
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


@pytest.mark.parametrize("data,status,code", [
    (b"plain text", 415, "INVALID_PDF"),
    (b"%PDF-broken", 422, "UNREADABLE_PDF"),
    (pdf(), 422, "UNREADABLE_PDF"),
    (pdf(11), 422, "UNREADABLE_PDF"),
    (pdf(locked=True), 422, "UNREADABLE_PDF"),
    (b"x" * (MAX_BYTES + 1), 413, "PDF_TOO_LARGE"),
])
def test_rejected_upload(data, status, code):
    with patch("backend.main.create_pool") as pool, TestClient(app) as client:
        response = client.post("/api/v1/jobs/resume", content=data, headers={"Content-Type": "application/pdf"})
        assert response.status_code == status
        assert response.json()["error"]["code"] == code
        assert response.headers["cache-control"] == "no-store"
        pool.return_value.connection.assert_not_called()


def test_wrong_media():
    with patch("backend.main.create_pool"), TestClient(app) as client:
        assert client.post("/api/v1/jobs/resume", json={"text":"example"}).status_code == 415
