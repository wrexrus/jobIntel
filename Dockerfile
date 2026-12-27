FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 jobintel \
    && mkdir -p data/raw logs \
    && chown jobintel:jobintel data/raw logs

COPY ingestion/*.py ./ingestion/
COPY database/*.py ./database/
COPY processing/*.py ./processing/
COPY pipeline.py ./

USER jobintel
CMD ["python", "pipeline.py"]
