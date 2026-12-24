# Download block reuse

Run `python -m tests.download` with the test dependencies. For the baseline,
run this same script against 9583134. Six fresh downloads per case, Windows
FastAPI TestClient, 16 MiB synthetic file, byte comparison after every run.
The four-block case cycles four distinct 1 MiB blocks four times.

| Distinct blocks | GETs before / after | Median ms before / after |
| --- | --- | --- |
| 4 | 16 / 4 | 1413.2 / 521.0 |
| 16 | 16 / 16 | 1416.0 / 1326.9 |

Repeated data saved 75% of download file payload and about 63% of median time
in this in-process test. Unique data saved zero bytes. Timing includes test
client overhead and local disk writes. Separate runs can vary with machine
load. These are neither network measurements nor a comparison with rsync.

The client tracks one offset per distinct verified block and rereads the
partial file for duplicates. This trades local reads and index memory for
fewer requests. It checks the copied block and the complete file before
publishing. The wire protocol and existing partial files remain compatible.
