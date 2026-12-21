# Finito performance: comparison with nginx, Caddy and lighttpd

Measured 2026-12-21 (UTC) in the Docker build container. Raw logs:
`prototype/results/bench/raw/`; machine-readable summary: `summary.md`;
harness: `prototype/bench/` (`run_bench.sh`, `fixture.py`, `summarize.py`,
`sampler.py`, `load_client.c`, `cold_probe.py`, `head_load.py`).

All results below come from one full 3 × 5 s campaign on the current Phase A
operations-shell binary: 444,584 bytes, sha256
`a07ffee19a099ff5dc29df48492881ca2957e2712abcaf0d0fd1ef2c41c8ee67`
(commit `ddbd28e`). The capability probe in `results/bench/probe.md` was
regenerated on the same build and is unchanged.

## TL;DR

On the current build, Finito leads nginx on most rows: 1 KiB keep-alive at
c=100 (465,723 vs 406,740 req/s, 114%), c=1 (28,508 vs 25,690, 111%), c=16
(277,597 vs 261,226, 106%) and c=1000 (502,361 vs 407,870, 123%); 8 MiB
keep-alive (3,790 vs 3,536, 107%); HEAD 1m and Range on 1m (415,213 vs
389,742 and 474,164 vs 393,631, 107% and 120%); If-None-Match (503,208 vs
500,413, 101%); mixed paths (140,312 vs 137,472, 102%, p99 1.43 ms vs
37.08 ms); and multi-threaded HTTP/1.0 (368,732 vs 315,768, 117%). It reaches
95% of nginx on `Connection: close` (144,153 vs 151,790), 92% at 64 KiB
keep-alive (208,345 vs 227,075) and 90% at 1 MiB (26,498 vs 29,374), with
keep-alive RSS of 1.7–10.7 MB vs nginx's 20.8–21.9 MB (20.9 vs 21.7 MB at
c=1000). Single-threaded `ab` is client-limited and noisy this round: Finito
253,335 vs nginx 257,266 (~98%), lighttpd 283,959. Finito is ahead of lighttpd
and Caddy on the throughput rows except c=1 (lighttpd 31,121) and the noisy
`ab` median. Cold-cache GET latency via `posix_fadvise`: Finito has the lowest
TTFB (0.07/0.11 ms for 1m/8m) but slower total median than nginx and lighttpd
on 1 MiB (0.79 ms vs lighttpd 0.65, nginx 0.73; Caddy 1.23) and the slowest
8 MiB total (5.39 ms vs Caddy 4.85, lighttpd 4.90, nginx 4.97), and this is a
guest page-cache probe, not disk I/O. TLS/HTTP/2/HTTP/3 remain out of
scope by owner decision: Finito stays FFI-free plain HTTP because Rattle's std
has no crypto or TLS primitives.

## Method

**Host.** Docker Desktop on Windows 11, running the Ubuntu 24.04.5 build
container (`rattle-dev`) on WSL2 kernel `6.18.58.1-microsoft-standard-WSL2`.
The guest sees 28 logical CPUs (Intel Core i7-14700F) and 31 GiB RAM.

**Pin and load generation.** The server process is pinned with `taskset` to
CPUs 0–3; all load generators are pinned to CPUs 4–7, so client and server
never share a core. `wrk 4.1.0` runs 4 threads (reduced to the connection count
when lower) and 100 connections over `127.0.0.1` with default HTTP/1.1
keep-alive, `--latency`, 2 s warmup, then three 5 s runs per cell; tables report
the median of the three runs.

Measured workloads:

- Keep-alive `1k.bin`, `64k.bin`, `1m.bin`, `8m.bin` at c=100.
- `Connection: close` at `1k.bin`, c=100.
- Keep-alive concurrency sweep on `1k.bin` at c=1, 16 and 1000 (c=100 is the
  baseline row).
- `HEAD 1m.bin`: compiled `bench/load_client.c` (one pthread and one blocking
  socket per connection, 100 connections, reconnecting quietly when a server
  closes a keep-alive connection at its request cap). `wrk` cannot parse
  HEAD responses because it waits for a body that the server correctly omits.
  `bench/head_load.py` (4-process Python, 100 threaded connections) remains a
  fallback if `gcc` is unavailable.
- `Range: bytes=0-1023` on `1m.bin` via a `wrk` Lua script.
- `If-None-Match` on `1k.bin`: the script uses each server's own ETag, fetched
  with `curl -sI` after startup.
- Mixed paths: a `wrk` Lua script cycling `/hello.txt`, `/1k.bin`, `/64k.bin`,
  `/1m.bin`, `/sub/index.html`.
- HTTP/1.0 keep-alive on `1k.bin` with `ab 2.3 -n 200000 -c 100 -k`; a packet
  capture of `ab` confirmed it sends `GET ... HTTP/1.0` with
  `Connection: Keep-Alive`. A second HTTP/1.0 keep-alive row uses the
  multi-threaded `bench/load_client.c` with `GET ... HTTP/1.0` and
  `Connection: Keep-Alive`.
- Cold-cache GET latency on `1m.bin` and `8m.bin`: `bench/cold_probe.py`
  evicts the target file's clean page-cache pages with
  `os.posix_fadvise(POSIX_FADV_DONTNEED)` before each fresh-connection request
  (11 iterations), verifies status 200 and exact body size, and records median
  and p95 time to first byte and time to last byte. This is the strongest
  eviction available in the container (`/proc/sys/vm/drop_caches` is not
  writable); directory/inode caches and other files stay cached.

**CPU and RSS.** `bench/sampler.py` samples the server's process tree every
100 ms through `/proc` (`utime+stime` and `VmRSS`, summing descendants so
nginx worker processes are included). `CPU` in the tables is average CPU cores
used over the run (`cpu_seconds / elapsed_seconds`); with 4 pinned server
cores, values near 4.00 mean all four are saturated. `Peak RSS` is the largest
sample during a timed run. The sampler is not pinned and adds a small
perturbation.

**Fixture.** Deterministic pseudo-random files of 1024, 65,536, 1,048,576 and
8,388,608 bytes, generated by `bench/fixture.py` under `/work/bench/site`, plus
`hello.txt`, `sub/index.html` and in/out symlinks. They are pre-read into the
page cache before measurements. Plain HTTP, no TLS, no compression. This
measures CPU/protocol behaviour on warm files in memory, not disk or network
throughput.

**Servers and configuration** (full configs in `prototype/bench/`):

| Server | Version | Configuration notes |
|---|---|---|
| Finito | build `a07ffee1…` | defaults via legacy positional args (`finito /work/bench/site 127.0.0.1:9001`): epoll event loops (`min(available_parallelism, 8)`, 4 in this container) with nonblocking sockets and a shared nonblocking listener registered with `EPOLLEXCLUSIVE`; ≤4096 connections/loop; per-connection input/output buffers reused across keep-alive/pipelining; bodies ≤64 KiB written with the head in one buffered write, larger bodies sent with `sendfile` (`EPOLLOUT` on `EAGAIN`); precompressed `.br`/`.gz` sidecars supported (not exercised by these clients, which send no `Accept-Encoding`); 1000 requests/connection (final response announces `Connection: close`); 10 s read / 30 s write deadlines swept every 100 ms; access log off by default, error log to stderr (captured by the harness), metrics endpoint disabled; `SIGHUP` reloads config, `SIGINT`/`SIGTERM` shut down gracefully |
| nginx | 1.24.0 (Ubuntu) | 4 worker processes, `sendfile on`, `tcp_nopush on`, `tcp_nodelay on`, `keepalive_timeout 65`, `keepalive_requests 1000`, `access_log off`, HTTP/1.1 |
| lighttpd | 1.4.74 (Ubuntu) | single process/event loop, `server.max-keep-alive-requests 1000`, `mod_indexfile` only, no access logging |
| Caddy | 2.11.9 | `file_server`, `admin off`, `auto_https off`, plain HTTP (HTTP/2 and HTTP/3 skipped by Caddy without TLS), `GOMAXPROCS=4` |

All four servers serve the same directory with stock, minimal configs chosen
for clarity; no server was tuned for the test.

**Changes in this build (Phase A operations shell).** This campaign reruns the
full harness on the Phase A operations-shell binary (444,584 bytes, sha256
`a07ffee1…`), which added strict config/CLI parsing, access/error logs,
Prometheus metrics/`/metrics`, safe `SIGHUP` reload, multiple bind listeners
and runtime limit/timeout/index/header settings. The HTTP serving hot path is
unchanged from the epoll event-loop build (see `CAPABILITIES.md` #1); the
harness starts the binary with its legacy positional arguments and defaults
(access log off, metrics disabled, error log to stderr). The capability probe
was regenerated on this build and is unchanged; the integration suite has 173
checks and the unit tests 17. All results below replace the previous
pre-Phase-A reference tables and come from this single 3 × 5 s campaign;
run-to-run variation on WSL2 is visible in sparse `wrk` timeouts and the `ab`
spreads, so cross-campaign differences are not a controlled A/B measurement.

**Earlier rounds.** The first benchmark round fixed the 1000-request cap
close signalling (`Connection: close` on the final response; integration test
`1000-request connection cap`). The worker-pool round added `sendfile`/`writev`,
multiple acceptors, reused buffers, graceful shutdown, and fixed RSS
over-retention and worker over-spawning (body buffer grown lazily, spawning
counted, ≤32 idle workers, 2 s idle timeout). Those changes are superseded by
the event-loop implementation above but remain in the git history and tests.
The epoll event-loop rewrite added nonblocking sockets, 4 loops sharing the
listener via `EPOLLEXCLUSIVE`, per-connection Reading/Writing state machines
with 10 s/30 s deadlines, and per-loop/per-connection buffer reuse; the harness
gained `bench/load_client.c` for HEAD and HTTP/1.0 keep-alive and
`bench/cold_probe.py` for cold-cache latency using `posix_fadvise`.

## Results

### Keep-alive throughput (c=100, median of 3 runs)

| Server | 1 KiB | 64 KiB | 1 MiB | 8 MiB |
|---|---:|---:|---:|---:|
| **Finito** | **465,723** (114%) | 208,345 (92%) | 26,498 (90%) | **3,790** (107%) |
| nginx | 406,740 (100%) | 227,075 (100%) | 29,374 (100%) | 3,536 (100%) |
| lighttpd | 151,217 (37%) | 107,434 (47%) | 14,671 (50%) | 2,219 (63%) |
| Caddy | 89,497 (22%) | 49,360 (22%) | 6,486 (22%) | 870 (25%) |

Percentages are relative to nginx on the same file. Transfer rates: Finito
592.05 MB/s (1 KiB), 12.78 GB/s (64 KiB), 25.89 GB/s (1 MiB) and 29.63 GB/s
(8 MiB); at 8 MiB nginx reaches 27.63 GB/s with lower CPU (0.78 vs 0.86
cores), while Finito uses less RSS (8.9 vs 21.9 MB).

Detail per cell (p50 / p99 latency, CPU cores, peak RSS, socket errors):

| File | Server | req/s | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---:|---:|---:|---:|---|
| 1k.bin | Finito | 465,723 | 179 µs | 747 µs | 3.97 | 1.7 MB | timeout 88 |
| 1k.bin | nginx | 406,740 | 225 µs | 739 µs | 3.96 | 20.8 MB | none |
| 1k.bin | lighttpd | 151,217 | 626 µs | 1.44 ms | 0.99 | 3.2 MB | none |
| 1k.bin | Caddy | 89,497 | 1.02 ms | 6.86 ms | 3.73 | 60.6 MB | timeout 5 |
| 64k.bin | Finito | 208,345 | 390 µs | 1.41 ms | 3.95 | 10.7 MB | none |
| 64k.bin | nginx | 227,075 | 152 µs | 43.60 ms | 3.41 | 20.8 MB | timeout 24 |
| 64k.bin | lighttpd | 107,434 | 900 µs | 1.62 ms | 0.99 | 3.2 MB | timeout 51 |
| 64k.bin | Caddy | 49,360 | 1.86 ms | 12.28 ms | 3.63 | 68.7 MB | none |
| 1m.bin | Finito | 26,498 | 1.92 ms | 4.68 ms | 1.76 | 8.9 MB | timeout 1 |
| 1m.bin | nginx | 29,374 | 1.73 ms | 4.14 ms | 1.59 | 20.8 MB | none |
| 1m.bin | lighttpd | 14,671 | 6.82 ms | 10.05 ms | 0.99 | 3.2 MB | none |
| 1m.bin | Caddy | 6,486 | 17.05 ms | 101.86 ms | 3.62 | 72.0 MB | none |
| 8m.bin | Finito | 3,790 | 17.36 ms | 48.10 ms | 0.86 | 8.9 MB | none |
| 8m.bin | nginx | 3,536 | 14.00 ms | 61.45 ms | 0.78 | 21.9 MB | none |
| 8m.bin | lighttpd | 2,219 | 47.29 ms | 55.23 ms | 0.98 | 3.2 MB | none |
| 8m.bin | Caddy | 870 | 105.17 ms | 409.99 ms | 3.57 | 78.1 MB | none |

### `Connection: close` (1k.bin, c=100, median of 3 runs)

| Server | req/s | % nginx | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---:|---:|---:|---:|---:|---:|---|
| **Finito** | **144,153** | **95%** | 261 µs | 860 µs | 2.79 | 9.2 MB | timeout 58 |
| nginx | 151,790 | 100% | 291 µs | 1.18 ms | 3.12 | 21.7 MB | timeout 59 |
| lighttpd | 80,593 | 53% | 1.16 ms | 2.25 ms | 0.99 | 3.9 MB | none |
| Caddy | 60,312 | 40% | 1.31 ms | 5.94 ms | 3.64 | 59.6 MB | none |

### Concurrency sweep (keep-alive, 1k.bin, median req/s)

| Server | c=1 | c=16 | c=100 | c=1000 |
|---|---:|---:|---:|---:|
| **Finito** | 28,508 | **277,597** | **465,723** | **502,361** |
| nginx | 25,690 | 261,226 | 406,740 | 407,870 |
| lighttpd | **31,121** | 123,538 | 151,217 | 82,137 |
| Caddy | 14,665 | 79,408 | 89,497 | 79,142 |

At c=1000 Finito reaches 502,361 vs nginx's 407,870 (123%) with lower p50
(1.79 vs 2.35 ms), similar p99 (4.86 vs 4.85 ms) and lower RSS (20.9 vs
21.7 MB), but records 302 wrk timeouts across the three runs against none for
nginx (preserved in the raw logs; about 0.004% of the ~7.5M requests). At c=16
Finito is 277,597 vs 261,226 (106%), though nginx has the lower p99 (223 µs vs
257 µs). At c=1 lighttpd leads (31,121 vs 28,508; both ~0.47 CPU cores) with
lower RSS (3.6 vs 10.8 MB); Finito still beats nginx there (25,690, 21.7 MB).

### Additional workloads (wrk 4 threads c=100 except HEAD, median req/s)

| Server | HEAD 1m (`load_client`) | Range 0-1023 on 1m | If-None-Match on 1k | Mixed paths |
|---|---:|---:|---:|---:|
| **Finito** | **415,213** | **474,164** | **503,208** | **140,312** |
| nginx | 389,742 | 393,631 | 500,413 | 137,472 |
| lighttpd | 85,949 | 143,466 | 162,649 | 52,304 |
| Caddy | 95,377 | 84,461 | 101,456 | 24,269 |

Percentage of nginx: HEAD 107%, Range 120%, If-None-Match 101%, mixed 102%.
`HEAD` uses the compiled multi-threaded `bench/load_client.c` on 100
connections (blocking socket per thread; no latency percentiles); the other
three columns are `wrk` with Lua scripts. Sparse wrk timeouts again appear and
are preserved in raw logs (Finito: Range none, If-None-Match 99, mixed none;
nginx: Range 98, mixed 52, If-None-Match none). On mixed paths nginx's p99 is
37.08 ms with 52 timeouts against Finito's 1.43 ms and none. Range is 474,164
vs 393,631 with p50 182 vs 232 µs and none vs 98 timeouts for Finito/nginx;
If-None-Match is essentially parity (p50 173 vs 179 µs, p99 544 vs 632 µs).

### HTTP/1.0 keep-alive via `ab` (1k.bin, c=100, 200,000 requests, median of 3 runs)

| Server | Median req/s | Runs (req/s) | CPU | Peak RSS | Failed requests |
|---|---:|---|---:|---:|---:|
| **Finito** | 253,335 | 180,431 / 253,335 / 300,029 | 1.32 | 10.8 MB | 0 |
| nginx | 257,266 | 257,266 / 230,491 / 297,423 | 1.57 | 21.7 MB | 0 |
| lighttpd | 283,959 | 268,510 / 283,959 / 295,076 | 0.86 | 3.6 MB | 0 |
| Caddy | 95,221 | 92,986 / 97,479 / 95,221 | 3.63 | 60.2 MB | 0 |

`ab` is single-threaded and client-limited in the ~250–300k req/s range this
round, with wide run-to-run spread on WSL2 (Finito 180–300k, nginx 230–297k,
lighttpd 269–295k). The medians put Finito at 98% of nginx and lighttpd
highest (283,959); all runs had 0 failed requests, so the row is comparative
only rather than a server ceiling. Caddy sits at 95k.

### HTTP/1.0 keep-alive via multi-threaded `load_client` (1k.bin, c=100, median req/s)

| Server | Median req/s | Runs (req/s) | CPU | Peak RSS | Socket errors |
|---|---:|---|---:|---:|---|
| **Finito** | **368,732** | 378,436 / 355,679 / 368,732 | 3.83 | 10.8 MB | none |
| nginx | 315,768 | 320,695 / 314,702 / 315,768 | 3.82 | 21.7 MB | none |
| lighttpd | 83,930 | 83,616 / 83,930 / 85,239 | 0.96 | 3.6 MB | none |
| Caddy | 76,146 | 77,675 / 76,146 / 74,586 | 3.60 | 61.2 MB | none |

### Cold-cache GET latency (`posix_fadvise` eviction before each request)

| Server | File | Size | Median TTFB | Median total | p95 total | OK/iterations |
|---|---|---:|---:|---:|---:|---:|
| Finito | 1m.bin | 1.0 MiB | 0.07 ms | 0.79 ms | 1.21 ms | 11/11 |
| Finito | 8m.bin | 8.0 MiB | 0.11 ms | 5.39 ms | 6.34 ms | 11/11 |
| nginx | 1m.bin | 1.0 MiB | 0.36 ms | 0.73 ms | 1.50 ms | 11/11 |
| nginx | 8m.bin | 8.0 MiB | 0.52 ms | 4.97 ms | 5.50 ms | 11/11 |
| lighttpd | 1m.bin | 1.0 MiB | 0.30 ms | 0.65 ms | 1.48 ms | 11/11 |
| lighttpd | 8m.bin | 8.0 MiB | 0.51 ms | 4.90 ms | 5.88 ms | 11/11 |
| Caddy | 1m.bin | 1.0 MiB | 0.35 ms | 1.23 ms | 1.84 ms | 11/11 |
| Caddy | 8m.bin | 8.0 MiB | 0.59 ms | 4.85 ms | 5.78 ms | 11/11 |

Each iteration opens a fresh connection (`Connection: close`), verifies status
200 and the exact body size, and needs a new accept and response. Finito has
the lowest TTFB on both files (0.07/0.11 ms vs nginx 0.36/0.52, lighttpd
0.30/0.51, Caddy 0.35/0.59), but a slower median total than nginx and lighttpd
on 1 MiB (0.79 ms vs lighttpd 0.65, nginx 0.73; Caddy 1.23) and the slowest
8 MiB median total (5.39 ms vs Caddy 4.85, lighttpd 4.90, nginx 4.97). Total
times near memory-copy
speed (8 MiB in ~4.9–5.4 ms, ~1.6–1.7 GB/s) mean the eviction is not producing
disk-bound reads; see Limitations.

## What the numbers say

- **1 KiB keep-alive leads nginx.** Finito reaches 465,723 req/s vs nginx's
  406,740 (114%) at c=100 with p50 179 µs vs 225 µs, p99 747 µs vs 739 µs
  (essentially equal) and 1.7 MB vs 20.8 MB RSS; both saturate their 4 pinned
  cores (~3.97/3.96). lighttpd (151,217) and Caddy (89,497) are far behind (37%
  and 22% of nginx). Finito records 88 wrk timeouts across the three runs
  against none for nginx (raw logs); the rate is tiny but is not zero.
- **Concurrency leads nginx at c=1/16/1000.** At c=1000 Finito reaches 502,361
  vs nginx's 407,870 (123%) with lower p50 (1.79 vs 2.35 ms), similar p99
  (4.86 vs 4.85 ms) and lower RSS (20.9 vs 21.7 MB), but 302 wrk timeouts
  across the three runs vs none for nginx. At c=16 it is 277,597 vs 261,226
  (106%), and at c=1 28,508 vs 25,690 (111%); lighttpd still leads c=1
  (31,121).
- **Large bodies: 8 MiB leads, 64 KiB and 1 MiB trail.** 64 KiB is 92% of
  nginx (208,345 vs 227,075) with much better p99 (1.41 ms vs 43.60 ms) and
  lower RSS (10.7 vs 20.8 MB). At 1 MiB Finito is 90% (26,498 vs 29,374,
  25.89 vs 28.69 GB/s) using 1.76 vs 1.59 CPU cores, with higher p50 (1.92 vs
  1.73 ms) and p99 (4.68 vs 4.14 ms). At 8 MiB Finito leads (3,790 vs 3,536
  req/s, 29.63 vs 27.63 GB/s) with lower p99 (48.10 vs 61.45 ms) and far lower
  RSS (8.9 vs 21.9 MB) because `sendfile` keeps file data out of user buffers;
  nginx uses slightly less CPU (0.78 vs 0.86 cores).
- **`Connection: close` reaches 95% of nginx** (144,153 vs 151,790) with lower
  p50 (261 vs 291 µs), lower p99 (860 µs vs 1.18 ms), lower CPU (2.79 vs 3.12)
  and lower RSS (9.2 vs 21.7 MB), though throughput is 5% lower; both record
  sparse timeouts (58 vs 59). lighttpd and Caddy sit at 53% and 40% of nginx.
- **HTTP/1.0 keep-alive.** Under `ab` the medians are Finito 253,335 vs nginx
  257,266 (98%) and lighttpd 283,959, with wide per-run spread; `ab` is
  single-threaded and client-limited here. Under multi-threaded HTTP/1.0
  `load_client` Finito reaches 368,732 vs nginx's 315,768 (117%).
- **Additional workloads lead nginx**: Range 120% (474,164 vs 393,631),
  HEAD 107% (415,213 vs 389,742 via the compiled `load_client.c`),
  If-None-Match 101% (503,208 vs 500,413, essentially parity), mixed paths 102%
  (140,312 vs 137,472) with p99 1.43 ms vs 37.08 ms (nginx had 52 wrk timeouts,
  Finito none).
- **Cold-cache probe**: Finito has the lowest TTFB on both files (0.07/0.11 ms
  vs nginx 0.36/0.52, lighttpd 0.30/0.51, Caddy 0.35/0.59), but slower median
  total than nginx and lighttpd on 1 MiB (0.79 vs lighttpd 0.65, nginx 0.73;
  Caddy 1.23) and the slowest 8 MiB total (5.39 vs Caddy 4.85, lighttpd 4.90,
  nginx 4.97), with a p95 of 6.34 vs nginx 5.50 ms on 8 MiB. All
  11/11 iterations returned 200 with exact sizes.
- **Across all rows**, lighttpd stays single-core (~1 core) and wins c=1, the
  highest `ab` median and the 1 MiB cold total; Caddy is last on most rows with
  the highest RSS (54–102 MB) and CPU, but has the lowest 8 MiB cold total.
  Finito keeps RSS lower than nginx on every keep-alive row (1.7–10.7 vs
  20.8–21.9 MB at c=100; 20.9 vs 21.7 MB at c=1000), while lighttpd is
  smallest on most non-1-KiB rows (3.2–6.6 MB).
- **Not measured / not implemented**: TLS, HTTP/2 and HTTP/3 (out of scope by
  the 2026-12-21 decision: Finito stays FFI-free plain HTTP/1.1; Rattle's std
  has no crypto/TLS primitives — see `CAPABILITIES.md` #10), dynamic
  compression, compression sidecar throughput, true disk-bound serving and
  multi-host network tests. All numbers here are loopback, single-container
  measurements on WSL2; treat them as relative CPU/protocol comparisons, not
  production capacity numbers.

## Limitations (read before quoting these numbers)

- Loopback inside one container on WSL2; not a physical NIC, not a multi-host
  test, no NUMA or network-stack effects, and WSL2 adds scheduling noise
  (visible in sparse `wrk` 2 s timeout counts preserved in the tables and raw
  logs, e.g. Finito c=1000 302, If-None-Match 99, 1k keep-alive 88, close 58;
  nginx Range 98, mixed 52, close 59, 64 KiB 24). Every server was measured
  under the same conditions and pinning.
- Warm page cache for the `wrk` rows (four files up to 8 MiB pre-read into
  memory). The cold probe evicts only the probed file's clean page-cache pages
  with `os.posix_fadvise(POSIX_FADV_DONTNEED)`; `/proc/sys/vm/drop_caches` is
  not writable in the container, directory/inode caches and other files stay
  cached, and the WSL2 host may retain pages. The measured totals (8 MiB in
  ~4.9–5.4 ms, ~1.6–1.7 GB/s) are memory-speed, not disk-speed, so these rows
  are a best-effort guest page-cache probe, **not** a disk or storage
  benchmark. Each cold probe uses 11 fresh-connection iterations, so TTFB
  includes TCP connect and only median/p95 are reported.
- Workloads include a concurrency sweep (c=1/16/1000 on 1 KiB), HEAD, Range,
  conditional (304), mixed paths, `ab` HTTP/1.0 and a second multi-threaded
  HTTP/1.0 row. HEAD and the second HTTP/1.0 row use `bench/load_client.c`
  (one blocking socket and pthread per connection; no latency percentiles;
  simpler than wrk, so absolute rates are lower than the `wrk` keep-alive
  rows on 1 KiB: 369k vs 466k). `ab` is single-threaded, client-limited and
  noisy across runs this round (Finito 180–300k, nginx 230–297k, lighttpd
  269–295k), so its row is comparative only. `bench/head_load.py` remains a
  fallback and was not used in the recorded run.
- No TLS, HTTP/2, or HTTP/3 rows: Finito does not implement them by owner
  decision (2026-12-21, FFI-free plain HTTP). Rattle's standard library exposes
  no crypto/TLS primitives (`CAPABILITIES.md` #10); HTTP/2 over cleartext would
  need HPACK and multiplexing state not present in std.
- Precompressed `.br`/`.gz` sidecars are implemented and covered by unit and
  integration tests, but there is no compression benchmark row: the benchmark
  clients send no `Accept-Encoding` and no sidecar fixtures are in the
  benchmark site. Dynamic compression remains unimplemented (std has no
  deflate/brotli/zstd primitives), so real-world bytes-on-wire comparisons are
  absent.
- Pinned versions (nginx 1.24.0 Ubuntu, Caddy 2.11.9, lighttpd 1.4.74) with
  minimal configs. Different builds, tuning, kernels, or hardware can change
  the ranking; nginx upstream releases after 1.24 may perform differently.
- CPU and RSS are sampled at 100 ms intervals over the process tree; peaks
  between samples can be missed, the sampler itself perturbs the run slightly,
  and 4 pinned cores means CPU cores above 4.00 cannot be observed. RSS is not
  a whole-system memory measurement.
- The test exercises a prototype. There are no production performance claims.

## What would move Finito's numbers

Implemented and re-measured in earlier revisions: epoll event loops with
nonblocking sockets and an `EPOLLEXCLUSIVE` shared listener (#1 and #2 below in
the old list), `sendfile` body streaming, per-loop/per-connection buffer reuse,
graceful shutdown, precompressed `.br`/`.gz` sidecars (part of #3), and the
harness additions (`load_client.c` for HEAD/HTTP1.0 and `cold_probe.py`). The
Phase A operations shell (config/CLI, logging, metrics, reload) is delivered
and now the measured baseline. TLS/HTTP2/3 remain out of scope by the
2026-12-21 decision (`CAPABILITIES.md` #10). Remaining levers, ordered by
expected impact:

1. **Close the 64 KiB and 1 MiB keep-alive gaps (92% and 90% of nginx).**
   These are the two keep-alive file-size rows below nginx (208,345 vs 227,075;
   26,498 vs 29,374 req/s, using 1.76 vs 1.59 CPU cores at 1 MiB), while 8 MiB
   leads (107%). Profiling the `sendfile` path across the 64 KiB buffered
   threshold and per-connection `EPOLLOUT` wakeups at 1 MiB is the next step;
   a larger buffered path or fewer wakeups may help.
2. **Configuration file, validated CLI, logging and metrics.** Delivered in
   the Phase A operations shell (config/CLI, limits, timeouts, index file,
   access/error logs, Prometheus counters/`/metrics`, SIGHUP reload). Still open
   from that area: MIME/cache/security header customisation and error pages
   (`CAPABILITIES.md` P1 #7/#8).
3. **Dynamic compression and a compression benchmark row.** Precompressed
   sidecars exist and are tested, but the std library has no
   deflate/brotli/zstd primitives, and no benchmark client exercises
   `Accept-Encoding` or reports wire bytes. Add sidecar fixtures and an
   `Accept-Encoding` row to quantify the bytes saved.
4. **True cold-cache and bare-metal multi-host benchmarks.** Replace the
   best-effort `posix_fadvise` probe with a root `drop_caches` or cold-volume
   test on bare-metal Linux, and run a second host across a real NIC to
   measure network-bound behaviour. The cold-total result (fastest TTFB but
   slower total median than nginx/lighttpd on 1 MiB and slowest on 8 MiB) is
   also worth re-checking on a quieter host.
5. **`SO_REUSEPORT` per-loop listeners (optional).** Rattle std exposes
   `setsockopt_reuseport`, but the shared listener with `EPOLLEXCLUSIVE`
   already leads nginx at c=100 and c=1000; only worth testing if higher core
   counts or loop counts show accept contention.

Each change should be re-measured with the same harness (`bash prototype/bench/run_bench.sh`
inside the container after syncing the new binary to `/work/bench/bin/finito`).
