"""Local, request-only PDF matching."""
import re
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from backend.gaps import Matches, analyze_gaps

from backend.database import get_connection
from backend.documentation import EXAMPLES
from backend.errors import APIError, ErrorResponse
from backend.routes.jobs import JobPreview
from backend.routes.semantic import ranked_page, similarity
from processing.skills import extract_skills

router = APIRouter(tags=["Jobs"])
MAX_BYTES = 5 * 1024 * 1024


def analyze(data):
    if not data.startswith(b"%PDF-"):
        raise APIError(415, "INVALID_PDF", "Choose a valid PDF.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).parents[1] / "pdf_worker.py")],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
        )
    except subprocess.TimeoutExpired:
        raise APIError(422, "PDF_TIMEOUT", "Try a simpler, text-based PDF.") from None
    status, _, text = result.stdout.decode("utf8").partition(" ")
    if result.returncode or status != "ok" or not text:
        message = {
            "locked": "Remove PDF password protection and try again.",
            "long": "Use a resume with at most 10 pages and 4,000 words.",
            "empty": "No selectable text found. Export a text-based PDF.",
        }.get(status, "Unable to read this PDF. Try exporting it again.")
        raise APIError(422, "UNREADABLE_PDF", message)
    text = re.sub(r"\S+@\S+|https?://\S+|\+?\d[\d ().-]{7,}\d", " ", text)
    words = text.split()
    if not words:
        raise APIError(422, "EMPTY_RESUME", "Include your experience or skills.")
    skills = extract_skills(text)
    chunks = [" ".join(words[i:i+90]) for i in range(0, len(words), 90)]
    return skills, similarity(chunks)


async def read_resume(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/pdf":
        raise APIError(415, "PDF_REQUIRED", "Upload a PDF file.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise APIError(413, "PDF_TOO_LARGE", "PDF exceeds 5 MB.")
        data.extend(chunk)
    return await run_in_threadpool(analyze, bytes(data))


@router.post("/jobs/resume", openapi_extra={"requestBody": {
    "required": True, "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}
}}, responses={
    200: {"content": {"application/json": {"example": analyze_gaps(
        ["Python"], [JobPreview(**EXAMPLES["jobs"]["items"][0])]
    ).model_dump(mode="json")}}},
    413: {"model": ErrorResponse}, 415: {"model": ErrorResponse},
})
def match_resume(response: Response, profile=Depends(read_resume),
                 conn=Depends(get_connection, scope="function")) -> Matches:
    """Upload a text PDF (5 MB, 10 pages, 4,000 words maximum) for ranked jobs, shared skills and up to five practice suggestions based on skill mentions absent from the resume."""
    response.headers["Cache-Control"] = "no-store"
    skills, scores = profile
    page = ranked_page(conn, " ".join(skills), scores, 10)
    return analyze_gaps(skills, page.items)
