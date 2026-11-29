FROM python:3.12-slim
RUN useradd --uid 10001 --no-create-home app
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY diag ./diag
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8082
CMD ["uvicorn", "diag.api:app", "--host", "0.0.0.0", "--port", "8082"]
