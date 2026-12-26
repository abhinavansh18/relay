## Receiver-paced uploads

Run `python -m tests.compare --limited` with the same setup as the [curl comparison](../README.md).
Without the flag the original unpaced benchmark runs. The optional mode paces
incoming HTTP body bytes at 4 MiB/s per receiver. Parallel Relay uploads share
one budget, including manifest bodies. The curl sink receives one PUT per case.
Only the test servers change.

[Windows loopback results](limited.jsonl) with six 16 MiB seeds per case.
Sender wall time in seconds, including server verification for Relay. Each output
was independently compared byte for byte outside the timer. Order alternated by seed.

| Case | curl median | Relay median | Relay faster |
| --- | ---: | ---: | ---: |
| First send | 4.333 | 5.375 | 0/6 |
| Identical repeat | 4.332 | 0.465 | 6/6 |
| Overwrite first byte | 4.295 | 0.998 | 6/6 |
| Insert byte before original | 4.249 | 4.929 | 0/6 |

At this cap, skipping file data cut median repeat time by 89%. Sending only
one changed block cut median overwrite time by 77%. A prefix insertion shifted
all block boundaries. Relay then sent the full file and took 16% longer.
First sends took 24% longer. Both full uploads pay local processing costs
including scanning and persistence in Relay. The curl sink simply writes a file.

This models receiver backpressure. It excludes WAN latency, loss and TLS.
HTTP chunk sizes, scheduling, disk and local load affect the observed times.
The benchmark uses a warm Relay client and includes curl process startup.
No conclusion about rsync, a specific network, or a precise break-even rate follows.
