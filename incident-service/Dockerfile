# Build from the repo root:  docker build -f incident-service/Dockerfile -t aiops-incident-service:dev .
FROM python:3.12-slim
RUN useradd --uid 10001 --no-create-home app && mkdir /data && chown 10001 /data
WORKDIR /srv
COPY incident-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY incident-service/app ./app
COPY graph/impact.cypher ./app/impact.cypher
USER 10001
ENV PYTHONUNBUFFERED=1 DB_PATH=/data/incidents.db
EXPOSE 8081
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8081"]
