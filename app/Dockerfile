FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JAVA_HOME=/opt/java

# Java 21 for PySpark. Debian trixie (the current slim base) has no openjdk-17.
# /opt/java is an arch-independent link to the real JVM directory.
RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-21-jre-headless curl procps \
    && ln -s "$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")" /opt/java \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/raej

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download en_core_web_sm

COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
