# Relay

Move a file between trusted machines through one persistent receiver. Repeat a send after a disconnect to transfer only missing blocks. The separate [recovery lab](web/) uses generated data in browser memory. It has no access to the receiver.

**Release status — experimental.** For a single trust group on a private network. Every paired device can read all files. There is no replication or end-to-end encryption.

## Run locally

Python 3.13, from the repository root. Activate a virtual environment first.

```sh
python -m pip install -r requirements.txt
python -m uvicorn relay.api:app --limit-concurrency 32 --no-access-log
```

In another terminal with the same environment and working directory, run these Bash commands.

```sh
export RELAY_TOKEN="$(python -m relay pair laptop)"
python -m relay send README.md
python -m relay status
python -m relay receive JOB_ID restored.md
python -m relay devices
python -m relay revoke DEVICE_ID
```

In PowerShell use `$env:RELAY_TOKEN = python -m relay pair laptop`. Pair on the receiver host. Transfer the 30-day bearer token over a secure channel, never in a URL. Set RELAY_URL to the receiver's HTTPS origin with a trusted certificate for remote clients. Only literal loopback addresses support plain HTTP. Keep download directories private. Use a fresh output name.

## Docker

```sh
docker build -t relay:local .
docker run -d --name relay -p 127.0.0.1:8000:8000 -v relay-data:/data relay:local
docker exec relay python -m relay pair laptop
```

Keep port 8000 private. Use a TLS reverse proxy with request size, timeout and rate limits. Mount persistent local storage. RELAY_DB defaults to relay.db outside Docker. RELAY_QUOTA defaults to 20 GiB in bytes and estimates database growth. Allow separate WAL and backup headroom. Set OTEL_EXPORTER_OTLP_ENDPOINT to a trusted collector base URL and OTEL_SERVICE_NAME to relay for HTTP trace export.

## Navigation

- [Transfer client](relay/__main__.py), [HTTP routes](relay/api.py), [SQLite and device credentials](relay/store.py)
- [Design, API and operations](docs/engineering.md)
- [Tests](tests/) and [CI, maintenance and deployment](.github/workflows/check.yml)
- [Interactive demo](web/index.html) — open locally or serve only web/ over HTTPS.

Run `python -m unittest` then `python -m tests.benchmark`. For browser checks install playwright==1.66.1 and run `BROWSER_CHANNEL=chrome python tests/browser.py` with Chrome installed. Pass a deployed URL as the last argument for a live check.

## When does block reuse help?

Run `python -m tests.compare` with curl on PATH and the normal Python dependencies.
The benchmark uses temporary loopback servers and verifies both saved files byte for byte.
[Raw trials](docs/compare.jsonl) on Windows, Python 3.13.7, curl 8.23.0.
Six seeded 16 MiB files, alternating client order. Median upload times in milliseconds.

| Input | curl file payload | Relay file payload | curl ms | Relay ms |
|---|---:|---:|---:|---:|
| First send | 16 MiB | 16 MiB | 43.42 | 515.54 |
| Same file again | 16 MiB | 0 | 53.82 | 80.69 |
| Overwrite first byte | 16 MiB | 1 MiB | 64.31 | 119.09 |
| Insert byte before original | 16 MiB + 1 B | 16 MiB + 1 B | 63.70 | 524.04 |

An in-place edit saved 93.75% of file payload. A prefix insertion shifted all fixed
block boundaries and saved nothing. Relay was slower in every local case.
Payload excludes manifests, headers and retries. Zero payload still requires requests.
Each seed runs all four cases in order against retained storage.
Timing includes curl process startup and a plain HTTP PUT to a Python file sink.
Relay uses a warm Python client, scanning, authenticated requests, SQLite persistence
and server verification. Independent readback checks are outside both timers.
This compares complete upload paths with different guarantees. It does not
establish a speed advantage on constrained links or compare delta-sync algorithms.
