"""Compare file payload and sender wall time against curl PUT on loopback."""
import argparse
import json
import os
import random
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

from relay import BLOCK
from relay.__main__ import receive, send
from relay.store import initialize, pair
from tests.benchmark import server
from tests.limited import Pacer, RATE


class Sink(BaseHTTPRequestHandler):
    def do_PUT(self):
        remaining = int(self.headers["Content-Length"])
        with self.server.output.open("wb") as out:
            while remaining:
                chunk = self.rfile.read(min(BLOCK, remaining))
                if not chunk:
                    raise EOFError("short PUT")
                if self.server.pacer:
                    time.sleep(self.server.pacer.reserve(len(chunk), time.monotonic()))
                out.write(chunk)
                remaining -= len(chunk)
        self.send_response(201)
        self.end_headers()

    def log_message(self, *args):
        pass


def measure(action):
    start = time.perf_counter()
    result = action()
    return result, round((time.perf_counter() - start) * 1000, 2)


def trial(root, index, sink, client):
    src = root / "source"
    base = random.Random(index).randbytes(16 * BLOCK)
    cases = [
        ("first", base, len(base)),
        ("repeat", base, 0),
        ("overwrite", b"x" + base[1:], BLOCK),
        ("prepend", b"x" + base, len(base) + 1),
    ]
    url = f"http://127.0.0.1:{sink.server_port}/file"
    cmd = ["curl.exe" if os.name == "nt" else "curl", "-q", "--noproxy", "*",
           "-g", "-fsS", "--max-time", "30", "-H", "Expect:", "-T", str(src),
           "-w", "%{size_upload}", url]
    for name, data, expected in cases:
        src.write_bytes(data)
        actions = {"curl": lambda: int(subprocess.check_output(cmd)),
                   "relay": lambda: send(client, src)}
        order = list(actions) if index % 2 else list(reversed(actions))
        results = {key: measure(actions[key]) for key in order}
        job, relay_ms = results["relay"]
        size, curl_ms = results["curl"]
        dest = root / "received"
        receive(client, job["id"], dest)
        if dest.read_bytes() != data or sink.output.read_bytes() != data:
            raise AssertionError("file mismatch")
        dest.unlink()
        if size != len(data) or job["sent"] != expected:
            raise AssertionError((name, size, job["sent"], expected))
        row = dict(trial=index, case=name, curl_bytes=size,
                   relay_bytes=job["sent"], curl_ms=curl_ms, relay_ms=relay_ms)
        if sink.pacer:
            row["body_bytes_per_second"] = RATE
            if curl_ms + 1 < size * 1000 / RATE or relay_ms + 1 < expected * 1000 / RATE:
                raise AssertionError("receiver pacing bypassed")
        print(json.dumps(row), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limited", action="store_true", help="pace request bodies at 4 MiB/s")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), Sink) as sink:
        root = Path(tmp)
        sink.pacer = Pacer() if args.limited else None
        sink.output = root / "uploaded"
        os.environ["RELAY_DB"] = str(root / "relay.db")
        initialize()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        thread = threading.Thread(target=sink.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False,
                              headers={"Authorization": "Bearer " + pair("bench", 1)}) as client:
                with server(port, client, limited=args.limited):
                    for index in range(6):
                        trial(root, index, sink, client)
        finally:
            sink.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
