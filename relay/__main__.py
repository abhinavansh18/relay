import argparse, hashlib, json, os, time, random
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
import httpx
from . import BLOCK, digest
from .store import initialize, database, pair, revoke


def request(client, method, path, **kwargs):
    for attempt in range(5):
        try:
            r = client.request(method, path, **kwargs)
            if r.status_code not in (429, 502, 503, 504) or attempt == 4:
                r.extensions["retried"] = attempt > 0
                return r.raise_for_status()
        except httpx.TransportError:
            if attempt == 4:
                raise
        time.sleep(random.uniform(0.1, 0.3) * 2**attempt)


def send(client, path, workers=4, interrupt=None):
    sha = hashlib.sha256()
    blocks = []
    offsets = {}
    with path.open("rb") as f:
        while data := f.read(BLOCK):
            if len(blocks) >= 16384:
                raise ValueError("16 GiB maximum")
            sha.update(data)
            key = digest(data)
            offsets[key] = len(blocks) * BLOCK
            blocks.append(key)
    plan = request(
        client,
        "POST",
        "/jobs",
        json=dict(name=path.name, blocks=blocks, sha=sha.hexdigest()),
    ).json()

    def upload(key):
        with path.open("rb") as f:
            f.seek(offsets[key])
            data = f.read(BLOCK)
        response = request(client, "PUT", "/blocks/" + key, content=data)
        return len(data), response.extensions["retried"]

    pending = set()
    queue = list(plan["missing"])
    window = 1
    sent = count = 0
    with ThreadPoolExecutor(workers) as pool:
        while pending or queue:
            while queue and len(pending) < window:
                pending.add(pool.submit(upload, queue.pop()))
            ready, pending = wait(pending, return_when=FIRST_COMPLETED)
            congested = False
            for future in ready:
                size, retried = future.result()
                congested |= retried
                sent += size
                count += 1
                if count == interrupt:
                    raise InterruptedError("Injected disconnect")
            window = max(1, window // 2) if congested else min(workers, window + 1)
    request(client, "POST", "/jobs/" + plan["id"] + "/verify")
    return dict(id=plan["id"], sent=sent, blocks=count)


def receive(client, job, path):
    if len(job) != 64 or any(c not in "0123456789abcdef" for c in job):
        raise ValueError("Invalid ID")
    manifest = request(client, "GET", "/jobs/" + job).json()
    part = path.with_name(path.name + "." + job + ".part")
    sha = hashlib.sha256()
    verified_offsets = {}
    with part.open("r+b" if part.exists() else "x+b") as f:
        for key in manifest["blocks"]:
            pos = f.tell()
            data = f.read(BLOCK)
            if digest(data) != key:
                # Reuse a verified prefix without caching entire blocks in RAM.
                reuse = False
                if key in verified_offsets:
                    f.seek(verified_offsets[key])
                    data = f.read(BLOCK)
                    reuse = digest(data) == key
                if not reuse:
                    data = request(client, "GET", "/blocks/" + key).content
                    if digest(data) != key:
                        raise ValueError("Damaged download")
                f.seek(pos)
                f.write(data)
            verified_offsets[key] = pos
            sha.update(data)
        f.truncate()
        f.flush()
        os.fsync(f.fileno())
    if sha.hexdigest() != manifest["sha"]:
        raise ValueError("File mismatch")
    if os.name == "nt":
        part.rename(path)
    else:
        os.link(part, path)
        part.unlink()
    return dict(sha=sha.hexdigest())


def main():
    parser = argparse.ArgumentParser(prog="relay")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("pair").add_argument("name")
    sub.add_parser("devices")
    sub.add_parser("revoke").add_argument("id")
    sub.add_parser("status")
    s = sub.add_parser("send")
    s.add_argument("path", type=Path)
    s.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    s.add_argument("--interrupt", type=int)
    r = sub.add_parser("receive")
    r.add_argument("id")
    r.add_argument("path", type=Path)
    a = parser.parse_args()
    if a.action in ("pair", "devices", "revoke"):
        initialize()
        if a.action == "pair":
            print(pair(a.name, 30))
        elif a.action == "devices":
            with database() as db:
                print(json.dumps(db.execute("SELECT * FROM devices").fetchall()))
        else:
            print(revoke(a.id))
        return
    url = httpx.URL(os.getenv("RELAY_URL", "http://127.0.0.1:8000"))
    if url.scheme != "https" and not (
        url.scheme == "http" and url.host in ("127.0.0.1", "::1")
    ):
        parser.error("HTTPS required")
    with httpx.Client(
        base_url=url,
        headers={"Authorization": "Bearer " + os.environ["RELAY_TOKEN"]},
        timeout=120,
        trust_env=False,
    ) as client:
        if a.action == "send":
            result = send(client, a.path, a.workers, a.interrupt)
        elif a.action == "receive":
            result = receive(client, a.id, a.path)
        else:
            result = request(client, "GET", "/status").json()
        print(json.dumps(result))


if __name__ == "__main__":
    main()
