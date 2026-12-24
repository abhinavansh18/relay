# Engineering notes

## ADR 1 — Manifest reconciliation

[Syncthing](https://docs.syncthing.net/users/syncing.html) synchronizes folders using block lists. [tus](https://tus.io/protocols/resumable-upload) standardizes offset-based uploads and optional extensions. Relay targets explicit single-file handoff. Its experiment measures recovery by counting missing unique blocks across jobs and process restarts. It implements neither protocol.

```mermaid
sequenceDiagram
  participant S as Sender
  participant R as Receiver
  participant D as SQLite WAL
  participant C as Destination
  S->>R: POST /jobs ordered hashes and file digest
  R->>D: Persist manifest and find absent keys
  R-->>S: Job ID and unique missing hashes
  loop Bounded parallel PUTs
    S->>R: PUT /blocks/{sha256}
    R->>D: Commit verified payload
  end
  S->>R: POST /jobs/{id}/verify
  R->>D: Stream in order and mark complete
  C->>R: GET /jobs/{id} then GET /blocks/{sha256}
  C->>C: Verify and publish without overwriting
```

All routes above require Authorization Bearer credentials. POST /jobs accepts JSON with name, blocks (ordered lowercase SHA-256 hex strings) and sha (whole-file digest). Use Content-Length for writes, raw bytes for PUT, an empty body for verify. GET /status returns the latest 100 jobs and block count. See /docs locally for schemas. Expect 401 for expired credentials, 409 for missing or damaged data, 413 for oversized bodies and 507 for estimated storage exhaustion.

Fixed 1 MiB boundaries allow direct seek and an offset hash map. Scanning costs O(file bytes), metadata O(block count), active sender buffers O(workers × block size) plus HTTP overhead. Insertions shift boundaries and reduce reuse. Maximum 16,384 blocks. A window starts at one, grows per completion batch and halves after a retried upload. It does not estimate bandwidth. Retries use bounded jittered backoff. The receiver serializes writes, so more workers can increase latency.

## ADR 2 — One embedded database

SQLite keeps payload and index commits together and simplifies crash recovery compared with coordinating a filesystem and separate catalog. A single writer, extra WAL traffic and a single failure domain limit scale. Python and FastAPI enabled end-to-end checks on the available Windows toolchain. No comparison against Rust performance was run.

Run one receiver process. A crash before acknowledgement is safe to retry by resending. A digest failure during read evicts that damaged block. Repeat send to repair it. A completed flag records past verification, so always verify downloads. No automatic garbage collection, tenant isolation, hostile peer protection or disk-failure tolerance. Keep source copies and trusted local directory permissions. Schedule SQLite online backups and test restores separately.

## Release and recovery

Weekly Monday 04:17 UTC CI runs regression checks, a restart benchmark, Docker build and browser tests. Dependabot proposes weekly dependency changes. Review failures and updates manually. No scheduled deployments or automatic merges. Check Actions is enabled and monitor missed scheduled runs.

Only web/ is published. Enable GitHub Pages with Actions. After approval for the reviewed main SHA, manually dispatch Check Relay on main and verify the deployed SHA and browser checks. If checks regress, revert the offending commit through review, then dispatch the approved recovery commit. For private receivers stop writers, snapshot the database with its WAL, restore a compatible backup if needed and restart the previously verified image by digest. Probe authenticated status and restore a fixture before resuming traffic.

## Evidence and interview prompts

Local Windows loopback, Python 3.13.7. A 32 MiB fixture has 24 unique blocks. The benchmark kills the receiver after four acknowledged blocks, restarts it, asserts 20 more uploads, repeats with zero payload and compares the download byte for byte. One run took 0.616 seconds for the resumed send including scanning and verification. This is a local observation, not a WAN forecast. The benchmark itself reads both files into memory for comparison.

- Why can acknowledgements be lost safely? A repeated digest identifies the same payload and the next plan queries durable state.
- Why hash the full file? A valid set of blocks can still be assembled in the wrong order.
- What breaks under high concurrency? SQLite admits one writer. Watch queueing latency, disk space and retry rates before changing the storage design.

## Resume bullets

- Built a Python and SQLite transfer service with authenticated REST endpoints, parallel uploads and persistent recovery.
- Implemented SHA-256 block deduplication and verified a repeat upload sent zero file payload in a 32 MiB loopback test.
- Developed a process-kill benchmark that verified byte-identical recovery after sending only the remaining 20 MiB.
