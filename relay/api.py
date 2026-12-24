import hashlib, json, os, threading
from fastapi import FastAPI, Depends, Request, HTTPException, Response
from pydantic import BaseModel, Field
from typing import Annotated
from . import BLOCK, digest
from .store import database, initialize, valid
from opentelemetry import trace

if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
tracer = trace.get_tracer("relay")


def require(request: Request):
    header = request.headers.get("authorization", "")
    with database() as db:
        if not header.startswith("Bearer ") or not valid(db, header[7:]):
            raise HTTPException(401, "Pair a device")


initialize()
app = FastAPI(title="Relay", dependencies=[Depends(require)])
writes = threading.Lock()
Hash = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


class Manifest(BaseModel):
    name: str = Field(pattern=r"^[\w .()-]{1,160}$")
    blocks: list[Hash] = Field(max_length=16384)
    sha: Hash


@app.middleware("http")
async def limits(request: Request, call_next):
    if request.method in ("POST", "PUT"):
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 8
            or int(size) > 2 * BLOCK
            or "transfer-encoding" in request.headers
        ):
            return Response(status_code=413)
    with tracer.start_as_current_span("relay." + request.method) as span:
        response = await call_next(request)
        span.set_attribute("http.response.status_code", response.status_code)
        return response


@app.get("/status")
def status():
    with database() as db:
        return dict(
            jobs=db.execute(
                "SELECT id,name,done FROM jobs ORDER BY rowid DESC LIMIT 100"
            ).fetchall(),
            blocks=db.execute("SELECT count(*) FROM blocks").fetchone()[0],
        )


@app.post("/jobs")
def plan(m: Manifest):
    manifest = json.dumps(m.blocks)
    job = digest(m.model_dump_json().encode())
    with writes, database() as db:
        check_space(db, len(manifest))
        db.execute(
            "INSERT OR IGNORE INTO jobs(id,name,manifest,sha) VALUES(?,?,?,?)",
            (job, m.name, manifest, m.sha),
        )
        missing = [
            h
            for h in dict.fromkeys(m.blocks)
            if not db.execute("SELECT 1 FROM blocks WHERE hash=?", (h,)).fetchone()
        ]
    return dict(id=job, missing=missing)


@app.put("/blocks/{key}")
async def put(key: str, request: Request):
    if int(request.headers["content-length"]) > BLOCK:
        raise HTTPException(413)
    data = await request.body()
    if not data or digest(data) != key:
        raise HTTPException(422, "Block mismatch")
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(save, key, data)


def check_space(db, size):
    if db.execute(
        "SELECT page_count * page_size FROM pragma_page_count(),pragma_page_size()"
    ).fetchone()[0] + size + 16384 > int(os.getenv("RELAY_QUOTA", 20 * 1024**3)):
        raise HTTPException(507)


def save(key, data):
    with writes, database() as db:
        check_space(db, len(data))
        db.execute("INSERT OR IGNORE INTO blocks VALUES(?,?)", (key, data))
    return {"bytes": len(data)}


def read_block(db, key):
    row = db.execute("SELECT data FROM blocks WHERE hash=?", (key,)).fetchone()
    if not row:
        raise HTTPException(409, "Missing block")
    if digest(row[0]) != key:
        db.execute("DELETE FROM blocks WHERE hash=? AND data=?", (key, row[0]))
        db.commit()
        raise HTTPException(409, "Corrupt block, retry upload")
    return row[0]


@app.post("/jobs/{job}/verify")
def verify(job: str):
    with database() as db:
        row = db.execute("SELECT manifest,sha FROM jobs WHERE id=?", (job,)).fetchone()
        if not row:
            raise HTTPException(404)
        sha = hashlib.sha256()
        for key in json.loads(row[0]):
            sha.update(read_block(db, key))
        if sha.hexdigest() != row[1]:
            raise HTTPException(409, "File mismatch")
        db.execute("UPDATE jobs SET done=1 WHERE id=?", (job,))
    return {"sha": row[1]}


@app.get("/jobs/{job}")
def get_job(job: str):
    with database() as db:
        row = db.execute(
            "SELECT manifest,sha FROM jobs WHERE id=? AND done=1", (job,)
        ).fetchone()
        if not row:
            raise HTTPException(404)
        return dict(blocks=json.loads(row[0]), sha=row[1])


@app.get("/blocks/{key}")
def get_block(key: str):
    with database() as db:
        return Response(read_block(db, key), media_type="application/octet-stream")
