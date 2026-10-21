FROM python:3.14-slim

WORKDIR /srv

# System deps for psycopg2/spacy builds (harmless to keep even with
# psycopg2-binary, in case native deps are added later).
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app /srv/app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
