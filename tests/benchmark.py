"""Run from the repository root with python -m tests.benchmark."""

import os, socket, subprocess, sys, tempfile, time, json
from contextlib import contextmanager
from pathlib import Path
import httpx
from relay import BLOCK
from relay.store import initialize, pair
from relay.__main__ import send, receive


@contextmanager
def server(port, client, *, limited=False):
    p = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "tests.limited:app" if limited else "relay.api:app",
            "--port",
            str(port),
            "--log-level",
            "warning",
            "--limit-concurrency",
            "32",
        ]
    )
    try:
        for _ in range(100):
            if p.poll() != None:
                raise RuntimeError("Server exited")
            try:
                client.get("/status").raise_for_status()
                break
            except httpx.TransportError:
                time.sleep(0.1)
        else:
            raise TimeoutError()
        yield
    finally:
        p.kill()
        p.wait()


def main():
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp) / "fixture"
        os.environ["RELAY_DB"] = str(src) + ".db"
        initialize()
        with src.open("wb") as f:
            for i in range(32):
                f.write(bytes([i % 24]) * BLOCK)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}",
            headers={"Authorization": "Bearer " + pair("fixture", 1)},
            trust_env=False,
        ) as client:
            with server(port, client):
                try:
                    send(client, src, workers=1, interrupt=4)
                except InterruptedError:
                    pass
            with server(port, client):
                start = time.perf_counter()
                result = send(client, src)
                elapsed = time.perf_counter() - start
                assert result["blocks"] == 20
                assert send(client, src)["sent"] == 0
                dest = src.with_suffix(".out")
                receive(client, result["id"], dest)
                assert src.read_bytes() == dest.read_bytes()
                print(
                    json.dumps(
                        dict(
                            resumed_bytes=result["sent"],
                            seconds=elapsed,
                            payload_MiB_s=20 / elapsed,
                        )
                    )
                )


if __name__ == "__main__":
    main()
