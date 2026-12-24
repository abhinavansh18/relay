FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 -M relay && mkdir /data && chown relay /data
COPY relay relay
ENV RELAY_DB=/data/relay.db PYTHONDONTWRITEBYTECODE=1
USER relay
EXPOSE 8000
CMD ["python","-m","uvicorn","relay.api:app","--host","0.0.0.0","--limit-concurrency","32","--no-access-log"]
