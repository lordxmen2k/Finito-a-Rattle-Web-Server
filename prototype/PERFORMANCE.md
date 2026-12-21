# Finito performance: comparison with nginx, Caddy and lighttpd

Measured 2026-12-21 (UTC) in the Docker build container. Raw logs:
`prototype/results/bench/raw/`; machine-readable summary: `summary.md`;
harness: `prototype/bench/` (`run_bench.sh`, `fixture.py`, `summarize.py`,
`sampler.py`, `load_client.c`, `cold_probe.py`, `head_load.py`).

Finito binary measured in this campaign (event-loop build before the Phase A
operations shell): 345,616 bytes, sha256
`958c61d794c45bfd658fa7cf74522e600350f6b7eae03a37fc59488f23be5e2b`.
The current `prototype/dist/finito` (Phase A, 444,584 bytes, sha256
`a07ffee19a099ff5dc29df48492881ca2957e2712abcaf0d0fd1ef2c41c8ee67`) is covered
by a short smoke run rather than a repeat of the full campaign; see the Phase A
smoke note below.

## TL;DR

With the epoll event-loop rewrite, Finito leads nginx on most rows: 1 KiB
keep-alive at c=100 (516,539 vs 414,953 req/s, 124%), c=16 (308,789 vs
245,453, 126%) and c=1000 (528,063 vs 417,045, 127%, p99 4.10 ms vs 5.13 ms);
HEAD 1m and Range on 1m (419,749 vs 378,549 and 490,654 vs 399,147, 111% and
123%); If-None-Match (528,199 vs 501,533, 105%); single-threaded `ab` HTTP/1.0
(297,741 vs 294,734, ~101%, up from 88,737) and multi-threaded HTTP/1.0
(380,461 vs 315,221, 121%). It reaches 90% of nginx on `Connection: close`
again (140,841 vs 156,603), 94% at 64 KiB keep-alive (220,762 vs 234,899) and
100% at 8 MiB (3,611 vs 3,621), with RSS of 1.6–19.3 MB vs nginx's 20.6–21.7
MB. The remaining throughput gap is 1 MiB keep-alive (24,725 vs 31,653, 78%),
and mixed paths are 96% (135,925 vs 142,011) with a far better p99 (1.46 ms vs
37.32 ms). Finito is ahead of lighttpd and Caddy on nearly every row
(lighttpd leads at c=1 and on the 1m cold-cache total). Cold-cache GET
latency via `posix_fadvise`: Finito has the lowest TTFB (0.05/0.08 ms for
1m/8m) and the lowest 8m total median (4.51 vs nginx 4.95, lighttpd 4.98,
Caddy 5.62 ms), though this is a guest page-cache probe, not disk I/O.
TLS/HTTP/2/HTTP/3 remain out of scope by owner decision: Finito stays FFI-free
plain HTTP because Rattle's std has no crypto or TLS primitives.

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
| Finito | build `958c61d7…` | defaults: epoll event loops (`min(available_parallelism, 8)`, 4 in this container) with nonblocking sockets and a shared nonblocking listener registered with `EPOLLEXCLUSIVE`; ≤4096 connections/loop; per-connection input/output buffers reused across keep-alive/pipelining; bodies ≤64 KiB written with the head in one buffered write, larger bodies sent with `sendfile` (`EPOLLOUT` on `EAGAIN`); precompressed `.br`/`.gz` sidecars supported (not exercised by these clients, which send no `Accept-Encoding`); 1000 requests/connection (final response announces `Connection: close`); 10 s read / 30 s write deadlines swept every 100 ms; graceful `SIGINT`/`SIGTERM`/`SIGHUP` shutdown (benchmark build; Phase A changes `SIGHUP` to config reload) |
| nginx | 1.24.0 (Ubuntu) | 4 worker processes, `sendfile on`, `tcp_nopush on`, `tcp_nodelay on`, `keepalive_timeout 65`, `keepalive_requests 1000`, `access_log off`, HTTP/1.1 |
| lighttpd | 1.4.74 (Ubuntu) | single process/event loop, `server.max-keep-alive-requests 1000`, `mod_indexfile` only, no access logging |
| Caddy | 2.11.9 | `file_server`, `admin off`, `auto_https off`, plain HTTP (HTTP/2 and HTTP/3 skipped by Caddy without TLS), `GOMAXPROCS=4` |

All four servers serve the same directory with stock, minimal configs chosen
for clarity; no server was tuned for the test.

**Changes in this round (event loop and harness).** Finito was rewritten from
the bounded worker-thread pool to epoll event loops with nonblocking sockets
(see `CAPABILITIES.md` #1): 4 loops in this container share the listener via
`EPOLLEXCLUSIVE`, each connection is a Reading/Writing state machine with
10 s/30 s deadlines, and per-loop scratch buffers plus per-connection
input/output buffers are reused. Precompressed `.br`/`.gz` sidecar negotiation
was added in `finito_core` and the server (unit test
`parses_accept_encodings`; 30 new integration checks, 139 at that round and
173 after the Phase A operations shell). The harness
gained `bench/load_client.c` for HEAD and HTTP/1.0 keep-alive (the previous
Python HEAD client and single-threaded `ab` were client-limited) and
`bench/cold_probe.py` for cold-cache latency using `posix_fadvise`.

**Earlier rounds.** The first benchmark round fixed the 1000-request cap
close signalling (`Connection: close` on the final response; integration test
`1000-request connection cap`). The worker-pool round added `sendfile`/`writev`,
multiple acceptors, reused buffers, graceful shutdown, and fixed RSS
over-retention and worker over-spawning (body buffer grown lazily, spawning
counted, ≤32 idle workers, 2 s idle timeout). Those changes are superseded by
the event-loop implementation above but remain in the git history and tests.

## Results

### Keep-alive throughput (c=100, median of 3 runs)

| Server | 1 KiB | 64 KiB | 1 MiB | 8 MiB |
|---|---:|---:|---:|---:|
| **Finito** | **516,539** (124%) | 220,762 (94%) | 24,725 (78%) | 3,611 (100%) |
| nginx | 414,953 (100%) | 234,899 (100%) | 31,653 (100%) | 3,621 (100%) |
| lighttpd | 155,094 (37%) | 104,154 (44%) | 15,256 (48%) | 2,146 (59%) |
| Caddy | 88,726 (21%) | 50,107 (21%) | 6,244 (20%) | 770 (21%) |

Percentages are relative to nginx on the same file. Transfer rates: Finito
656.65 MB/s (1 KiB), 13.54 GB/s (64 KiB), 24.15 GB/s (1 MiB) and 28.23 GB/s
(8 MiB); at 8 MiB nginx reaches 28.29 GB/s with lower CPU (0.75 vs 0.90
cores), while Finito uses less RSS (9.0 vs 21.7 MB).

Detail per cell (p50 / p99 latency, CPU cores, peak RSS, socket errors):

| File | Server | req/s | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---:|---:|---:|---:|---|
| 1k.bin | Finito | 516,539 | 166 µs | 591 µs | 3.96 | 1.6 MB | none |
| 1k.bin | nginx | 414,953 | 228 µs | 627 µs | 3.96 | 20.6 MB | none |
| 1k.bin | lighttpd | 155,094 | 616 µs | 1.28 ms | 0.99 | 3.2 MB | timeout 97 |
| 1k.bin | Caddy | 88,726 | 1.04 ms | 6.48 ms | 3.73 | 60.4 MB | timeout 56 |
| 64k.bin | Finito | 220,762 | 367 µs | 1.32 ms | 3.96 | 10.7 MB | none |
| 64k.bin | nginx | 234,899 | 139 µs | 43.74 ms | 3.36 | 20.6 MB | timeout 15 |
| 64k.bin | lighttpd | 104,154 | 930 µs | 1.77 ms | 0.99 | 3.2 MB | timeout 96 |
| 64k.bin | Caddy | 50,107 | 1.84 ms | 11.73 ms | 3.62 | 69.9 MB | none |
| 1m.bin | Finito | 24,725 | 2.11 ms | 5.17 ms | 2.10 | 8.9 MB | none |
| 1m.bin | nginx | 31,653 | 1.62 ms | 3.45 ms | 1.44 | 20.6 MB | none |
| 1m.bin | lighttpd | 15,256 | 6.51 ms | 9.29 ms | 0.99 | 3.2 MB | none |
| 1m.bin | Caddy | 6,244 | 17.32 ms | 100.75 ms | 3.60 | 72.6 MB | timeout 1 |
| 8m.bin | Finito | 3,611 | 19.06 ms | 52.13 ms | 0.90 | 9.0 MB | none |
| 8m.bin | nginx | 3,621 | 13.63 ms | 59.17 ms | 0.75 | 21.7 MB | none |
| 8m.bin | lighttpd | 2,146 | 47.71 ms | 60.03 ms | 0.99 | 3.2 MB | none |
| 8m.bin | Caddy | 770 | 118.64 ms | 456.36 ms | 3.58 | 78.4 MB | none |

### `Connection: close` (1k.bin, c=100, median of 3 runs)

| Server | req/s | % nginx | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---:|---:|---:|---:|---:|---:|---|
| **Finito** | **140,841** | **90%** | 281 µs | 1.03 ms | 2.87 | 9.1 MB | timeout 63 |
| nginx | 156,603 | 100% | 269 µs | 1.04 ms | 3.02 | 21.6 MB | timeout 55 |
| lighttpd | 83,161 | 53% | 1.13 ms | 1.84 ms | 0.99 | 3.9 MB | none |
| Caddy | 54,338 | 35% | 1.49 ms | 6.09 ms | 3.64 | 61.1 MB | none |

### Concurrency sweep (keep-alive, 1k.bin, median req/s)

| Server | c=1 | c=16 | c=100 | c=1000 |
|---|---:|---:|---:|---:|
| **Finito** | 28,049 | **308,789** | **516,539** | **528,063** |
| nginx | 27,163 | 245,453 | 414,953 | 417,045 |
| lighttpd | **30,624** | 121,168 | 155,094 | 97,406 |
| Caddy | 14,602 | 81,543 | 88,726 | 79,448 |

At c=1000 Finito holds p99 at 4.10 ms with 19.3 MB RSS and no wrk timeouts,
against nginx's 5.13 ms, 21.6 MB and no timeouts: epoll loops removed the
previous thread-per-connection cost (294k req/s, 622 ms p99, 51.3 MB). At c=1
lighttpd is slightly ahead (30,624 vs 28,049 req/s, both ~0.47 CPU cores) with
lower RSS (3.6 vs 9.9 MB).

### Additional workloads (wrk 4 threads c=100 except HEAD, median req/s)

| Server | HEAD 1m (`load_client`) | Range 0-1023 on 1m | If-None-Match on 1k | Mixed paths |
|---|---:|---:|---:|---:|
| **Finito** | **419,749** | **490,654** | **528,199** | 135,925 |
| nginx | 378,549 | 399,147 | 501,533 | 142,011 |
| lighttpd | 86,984 | 149,688 | 168,496 | 55,326 |
| Caddy | 89,376 | 78,088 | 98,660 | 23,528 |

Percentage of nginx: HEAD 111%, Range 123%, If-None-Match 105%, mixed 96%.
`HEAD` uses the compiled multi-threaded `bench/load_client.c` on 100
connections (blocking socket per thread; no latency percentiles); the other
three columns are `wrk` with Lua scripts. Sparse wrk timeouts again appear and
are preserved in raw logs (Finito: Range 99, If-None-Match 89, mixed none;
nginx: Range 94, mixed 61). On mixed paths nginx's p99 is 37.32 ms with 61
timeouts against Finito's 1.46 ms and none.

### HTTP/1.0 keep-alive via `ab` (1k.bin, c=100, 200,000 requests, median of 3 runs)

| Server | Median req/s | Runs (req/s) | CPU | Peak RSS | Failed requests |
|---|---:|---|---:|---:|---:|
| **Finito** | 297,741 | 307,830 / 297,741 / 288,485 | 1.48 | 9.8 MB | 0 |
| nginx | 294,734 | 260,138 / 298,559 / 294,734 | 1.62 | 21.6 MB | 0 |
| lighttpd | 298,735 | 298,735 / 303,825 / 296,459 | 0.82 | 3.6 MB | 0 |
| Caddy | 95,341 | 96,109 / 95,341 / 94,058 | 3.54 | 63.3 MB | 0 |

`ab` is single-threaded and now tops out near 295–299k req/s for Finito,
nginx and lighttpd (all three run 1.4–1.6 cores or less), so this row is still
client-limited rather than a server ceiling, but Finito's old ~89k single-thread
wakeup ceiling is gone: the event loop reaches parity with nginx here. Caddy
sits at 95k.

### HTTP/1.0 keep-alive via multi-threaded `load_client` (1k.bin, c=100, median req/s)

| Server | Median req/s | Runs (req/s) | CPU | Peak RSS | Socket errors |
|---|---:|---|---:|---:|---|
| **Finito** | **380,461** | 379,056 / 385,506 / 380,461 | 3.83 | 9.9 MB | none |
| nginx | 315,221 | 315,221 / 313,445 / 317,709 | 3.82 | 21.6 MB | none |
| lighttpd | 85,378 | 85,378 / 86,222 / 83,447 | 0.96 | 3.6 MB | none |
| Caddy | 76,681 | 76,681 / 75,035 / 77,087 | 3.59 | 64.4 MB | none |

### Cold-cache GET latency (`posix_fadvise` eviction before each request)

| Server | File | Size | Median TTFB | Median total | p95 total | OK/iterations |
|---|---|---:|---:|---:|---:|---:|
| Finito | 1m.bin | 1.0 MiB | 0.05 ms | 0.66 ms | 1.47 ms | 11/11 |
| Finito | 8m.bin | 8.0 MiB | 0.08 ms | 4.51 ms | 5.91 ms | 11/11 |
| nginx | 1m.bin | 1.0 MiB | 0.26 ms | 0.68 ms | 1.62 ms | 11/11 |
| nginx | 8m.bin | 8.0 MiB | 0.52 ms | 4.95 ms | 7.85 ms | 11/11 |
| lighttpd | 1m.bin | 1.0 MiB | 0.09 ms | 0.45 ms | 1.62 ms | 11/11 |
| lighttpd | 8m.bin | 8.0 MiB | 0.52 ms | 4.98 ms | 5.25 ms | 11/11 |
| Caddy | 1m.bin | 1.0 MiB | 0.51 ms | 1.59 ms | 2.57 ms | 11/11 |
| Caddy | 8m.bin | 8.0 MiB | 0.65 ms | 5.62 ms | 7.98 ms | 11/11 |

Each iteration opens a fresh connection (`Connection: close`), verifies status
200 and the exact body size, and needs a new accept and response. Finito has
the lowest TTFB on both files and the lowest 8 MiB total; lighttpd is fastest
on the 1 MiB total. Total times near memory-copy speed (8 MiB in ~4.5–5.6 ms,
roughly 1.5–1.9 GB/s) mean the eviction is not producing disk-bound reads; see
Limitations.

## What the numbers say

- **1 KiB keep-alive now leads nginx clearly.** Finito reaches 516,539 req/s
  vs nginx's 414,953 (124%) at c=100 with p99 591 µs vs 627 µs and 1.6 MB vs
  20.6 MB RSS; both saturate their 4 pinned cores (~3.96). The event loop
  (`EPOLLEXCLUSIVE` shared listener, per-connection state machines, reused
  buffers) raised the previous 416,990 row by ~24% while leaving lighttpd and
  Caddy far behind (37% and 21% of nginx).
- **Concurrency is no longer a gap.** At c=1000 Finito reaches 528,063 vs
  nginx's 417,045 (127%) with lower p99 (4.10 vs 5.13 ms), lower RSS (19.3 vs
  21.6 MB) and no timeouts; at c=16 it is 308,789 vs 245,453 (126%). The old
  thread-per-connection row (294k req/s, p99 622 ms, 51.3 MB) is gone.
  lighttpd still leads c=1 narrowly (30,624 vs 28,049).
- **Large bodies: 64 KiB and 8 MiB are close, 1 MiB is the one real deficit.**
  64 KiB is 94% of nginx (220,762 vs 234,899) with much better p99 (1.32 ms vs
  43.74 ms). At 1 MiB Finito is 78% (24,725 vs 31,653, 24.15 vs 30.92 GB/s)
  using 2.10 vs 1.44 CPU cores; this is the only keep-alive file-size row with
  a clear throughput gap. At 8 MiB Finito matches nginx (3,611 vs 3,621 req/s,
  28.23 vs 28.29 GB/s) with lower p99 (52.13 vs 59.17 ms) and far lower RSS
  (9.0 vs 21.7 MB) because `sendfile` keeps file data out of user buffers.
- **`Connection: close` recovered to 90% of nginx** (140,841 vs 156,603), up
  from 127,217 (83%) in the worker-pool revision: accept from the event loop
  avoids per-connection thread hand-off, and p99 matches nginx (1.03 vs
  1.04 ms) though throughput is 10% lower.
- **Single-threaded client ceiling is gone.** Under `ab` Finito reaches 297,741
  vs nginx's 294,734 (was 88,737); under multi-threaded HTTP/1.0 `load_client`
  it reaches 380,461 vs nginx's 315,221 (121%). `ab` itself saturates near
  295–299k for Finito/nginx/lighttpd, so the row is client-limited, but the
  server no longer drags it down (Finito uses 1.48 cores vs nginx 1.62).
- **Additional workloads mostly lead nginx**: Range 123% (490,654 vs 399,147),
  If-None-Match 105% (528,199 vs 501,533), HEAD 111% (419,749 vs 378,549 via
  the compiled `load_client.c`). Mixed paths are 96% (135,925 vs 142,011) with
  p99 1.46 ms vs 37.32 ms (nginx had 61 wrk timeouts, Finito none).
- **Cold-cache probe**: Finito has the lowest TTFB on both files (0.05/0.08 ms
  vs nginx 0.26/0.52, lighttpd 0.09/0.52, Caddy 0.51/0.65) and the lowest
  8 MiB total median (4.51 ms vs nginx 4.95, lighttpd 4.98, Caddy 5.62);
  lighttpd leads the 1 MiB total (0.45 vs Finito 0.66 ms). All 11/11
  iterations returned 200 with exact sizes.
- **Across all rows**, lighttpd stays single-core (~1 core) and wins only c=1,
  the 1m cold total and (with nginx) the client-limited `ab` row; Caddy is
  last on most rows with the highest RSS (55–105 MB) and CPU. Finito keeps
  the lowest RSS of the four on every keep-alive throughput row except
  lighttpd's 3.2–3.6 MB.
- **Not measured / not implemented**: TLS, HTTP/2 and HTTP/3 (out of scope by
  the 2026-12-21 decision: Finito stays FFI-free plain HTTP/1.1; Rattle's std
  has no crypto/TLS primitives — see `CAPABILITIES.md` #10), dynamic
  compression, compression sidecar throughput, true disk-bound serving and
  multi-host network tests. All numbers here are loopback, single-container
  measurements on WSL2; treat them as relative CPU/protocol comparisons, not
  production capacity numbers.

### Phase A operations-shell smoke (2026-12-21 15:27 UTC)

After adding config/CLI parsing, logging, metrics, metrics endpoint, SIGHUP
reload and packaging, the current binary (`prototype/dist/finito`, 444,584
bytes, sha256 `a07ffee1…`) was smoke-tested with the full harness at
`WARMUP=1 DURATION=1 RUNS=1` (not the 3 × 5 s campaign; summary in
`prototype/results/bench_smoke.log`, container raw logs overwritten by the
smoke). Finito rows from that 1 s run:

| Row | 1 s smoke result |
|---|---:|
| keep-alive 1 KiB c=100 | 620,941 req/s (warmup 616,712) |
| keep-alive 64 KiB c=100 | 214,202 req/s |
| keep-alive 1 MiB c=100 | 24,712 req/s |
| keep-alive 8 MiB c=100 | 3,474 req/s |
| `Connection: close` 1 KiB c=100 | 143,878 req/s |
| HEAD 1 MiB | 414,668 req/s |
| Range 1 MiB | 464,691 req/s |
| If-None-Match 1 KiB | 507,095 req/s |
| mixed paths | 125,411 req/s |
| HTTP/1.0 `ab` | 278,030 req/s |
| HTTP/1.0 `load_client.c` | 377,159 req/s |
| c=1 / c=16 / c=1000 on 1 KiB | 29,592 / 294,434 / 465,974 req/s |

Command: `cd /work/bench && WARMUP=1 DURATION=1 RUNS=1 bash run_bench.sh` with
`/work/bench/bin/finito` sha256 `a07ffee1…`. The 1 KiB c=100 row shows no
regression against the 516,539 req/s 5 s median; short 1 s runs vary by up to
~12% on some other rows (e.g. c=1000 466k vs 528k), so this is a smoke check,
not a formal regression threshold. The recorded 3 × 5 s results above remain the
reference campaign for the earlier binary.

## Limitations (read before quoting these numbers)

- Loopback inside one container on WSL2; not a physical NIC, not a multi-host
  test, no NUMA or network-stack effects, and WSL2 adds scheduling noise
  (visible in sparse `wrk` 2 s timeout counts preserved in the tables and raw
  logs, e.g. Finito Range 99, If-None-Match 89, close 63). Every server was
  measured under the same conditions and pinning.
- Warm page cache for the `wrk` rows (four files up to 8 MiB pre-read into
  memory). The new cold probe evicts only the probed file's clean page-cache
  pages with `os.posix_fadvise(POSIX_FADV_DONTNEED)`; `/proc/sys/vm/drop_caches`
  is not writable in the container, directory/inode caches and other files
  stay cached, and the WSL2 host may retain pages. The measured totals
  (8 MiB in ~4.5–5.6 ms, ~1.5–1.9 GB/s) are memory-speed, not disk-speed, so
  these rows are a best-effort guest page-cache probe, **not** a disk or
  storage benchmark. Each cold probe uses 11 fresh-connection iterations, so
  TTFB includes TCP connect and only median/p95 are reported.
- Workloads include a concurrency sweep (c=1/16/1000 on 1 KiB), HEAD, Range,
  conditional (304), mixed paths, `ab` HTTP/1.0 and a second multi-threaded
  HTTP/1.0 row. HEAD and the second HTTP/1.0 row use `bench/load_client.c`
  (one blocking socket and pthread per connection; no latency percentiles;
  simpler than wrk, so absolute rates are lower than the `wrk` keep-alive
  rows on 1 KiB: 380k vs 517k). `ab` is single-threaded and saturates near
  ~298k req/s for Finito, nginx and lighttpd, so its row is comparative only.
  `bench/head_load.py` remains a fallback and was not used in the recorded run.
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

Implemented and re-measured since the previous revision: epoll event loops
with nonblocking sockets and an `EPOLLEXCLUSIVE` shared listener (#1 and #2
below in the old list), `sendfile` body streaming, per-loop/per-connection
buffer reuse, graceful shutdown, precompressed `.br`/`.gz` sidecars (part of
#3), and the harness additions (`load_client.c` for HEAD/HTTP1.0 and
`cold_probe.py`). TLS/HTTP2/3 remain out of scope by the 2026-12-21 decision
(`CAPABILITIES.md` #10). Remaining levers, ordered by expected impact:

1. **Close the 1 MiB keep-alive gap (78% of nginx).** It is the only
   throughput row with a clear deficit (24,725 vs 31,653 req/s, 2.10 vs 1.44
   CPU cores), while 8 MiB is at parity. Profiling the `sendfile` path across
   the 64 KiB buffered threshold and per-connection `EPOLLOUT` wakeups at
   ~1 MiB is the next step; a larger buffered path or fewer wakeups may help.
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
   measure network-bound behaviour.
5. **`SO_REUSEPORT` per-loop listeners (optional).** Rattle std exposes
   `setsockopt_reuseport`, but the shared listener with `EPOLLEXCLUSIVE`
   already leads or matches nginx at 4 loops; only worth testing if higher
   core counts or loop counts show accept contention.

Each change should be re-measured with the same harness (`bash prototype/bench/run_bench.sh`
inside the container after syncing the new binary to `/work/bench/bin/finito`).
