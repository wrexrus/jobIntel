"""Bounded PDF worker. Read bytes from stdin and return extracted text over a pipe."""
import io
import sys


def extract(data):
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(data))
    if pdf.is_encrypted:
        return "locked"
    if len(pdf.pages) > 10:
        return "long"
    text = " ".join(" ".join(page.extract_text().split()) for page in pdf.pages).strip()
    if not any(c.isalpha() for c in text):
        return "empty"
    if len(text.split()) > 4000:
        return "long"
    return "ok " + text


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    try:
        result = extract(sys.stdin.buffer.read())
    except Exception:
        result = "invalid"
    sys.stdout.buffer.write(result.encode("utf-8"))
