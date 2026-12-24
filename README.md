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
