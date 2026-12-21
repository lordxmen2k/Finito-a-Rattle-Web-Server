# Finito benchmark and capability-probe harness

Everything here runs inside the Linux build container (`rattle-dev`), under
`/work/bench`. It produces the numbers behind
[`../PERFORMANCE.md`](../PERFORMANCE.md) and the observations in
[`../CAPABILITIES.md`](../CAPABILITIES.md). Recorded outputs are in
[`../results/bench/`](../results/bench/).

## Files

- `run_bench.sh` — starts Finito, nginx, lighttpd and Caddy one at a time and
  runs the whole workload matrix against the fixture:
  keep-alive 1 KiB / 64 KiB / 1 MiB / 8 MiB at c=100, `Connection: close`
  1 KiB, keep-alive concurrency sweep 1k.bin at c=1/16/1000, `HEAD 1m.bin`
  (compiled multithreaded C client when `gcc` is available, Python fallback),
  `Range: bytes=0-1023` on 1m.bin, `If-None-Match` on 1k.bin (using each
  server's own ETag), a mixed-path wrk script, HTTP/1.0 keep-alive via `ab`,
  HTTP/1.0 keep-alive via the multithreaded C client, and cold-cache GET
  latency on 1m.bin and 8m.bin (`cold_probe.py`). Every timed run also records
  CPU time and peak RSS for the server's process tree.
- `fixture.py` — creates deterministic 1 KiB / 64 KiB / 1 MiB / 8 MiB files, a
  `sub/` and an `empty/` directory, `hello.txt`, and two symlinks
  (inside/outside the root) in the fixture directory.
- `summarize.py` — parses `raw/` (wrk, `ab`, `load_client`, `head_load.py`
  logs, sampler JSON and cold-probe JSON) and writes median tables for every
  workload.
- `sampler.py` — samples `/proc` every 100 ms for a server's process tree
  (descendants included, so nginx workers are summed) and writes average CPU
  cores and peak RSS JSON on SIGTERM.
- `load_client.c` — small C pthreads keep-alive client (one thread and one
  socket per connection, built with `gcc -O2 -pthread` into
  `bin/load_client`). `wrk` cannot parse bodyless HEAD responses, and
  single-threaded `ab` saturates near ~300k req/s across Finito/nginx/lighttpd,
  so this client is used for the HEAD row and a second HTTP/1.0 keep-alive row.
  It reconnects quietly when a server closes a connection after its request cap.
- `head_load.py` — Python fallback HEAD client (4 processes, 100 threaded
  connections). Used only if `gcc` is unavailable; it is client-limited.
- `cold_probe.py` — evicts one fixture file's clean page-cache pages with
  `os.posix_fadvise(POSIX_FADV_DONTNEED)` before each fresh-connection GET,
  verifies status 200 and exact body size, and records median/p95 time to
  first byte and time to last byte (JSON). `/proc/sys/vm/drop_caches` is not
  writable in the container, so this is the strongest available eviction; it
  only affects the target file's page-cache pages.
- `probe.py` — starts the same four servers and sends raw HTTP probes to each;
  writes a Markdown + JSON behaviour table.
- `nginx.conf`, `lighttpd.conf`, `Caddyfile` — the exact server configs used
  (paths are hard-coded to `/work/bench`).

## Prerequisites (inside the container)

```bash
apt-get update
apt-get install -y nginx lighttpd wrk apache2-utils gcc
# Caddy v2.11.9 used for the recorded run:
curl -sL https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_linux_amd64.tar.gz \
  | tar -xz -C /opt/caddy
```

## Reproduce

```bash
mkdir -p /work/bench/bin /work/bench/logs /work/bench/raw
cp -r /work/rattle-repo/rattle/prototype/bench/* /work/bench/
cp /work/rattle-repo/rattle/prototype/dist/finito /work/bench/bin/finito
cd /work/bench

WARMUP=2 DURATION=5 RUNS=3 bash run_bench.sh      # writes raw/ and logs/
python3 summarize.py /work/bench/raw /work/bench/summary.md
python3 probe.py /work/bench/probe.md
```

Environment overrides: `SERVER_CPUS` (default `0-3`), `CLIENT_CPUS` (default
`4-7`), `WARMUP`, `DURATION`, `RUNS`, `CONNS` (default `100`), `THREADS`
(default `4`), `AB_REQUESTS` (default `200000`), `BENCH` (default
`/work/bench`).

## Ports and cleanup

- Finito `127.0.0.1:9001`, nginx `127.0.0.1:9002`, lighttpd `127.0.0.1:9003`,
  Caddy `127.0.0.1:9004`.
- Both scripts kill leftover `finito`, `lighttpd`, nginx and caddy processes
  by name/pattern before each server (`pkill`). Do not run them on a host
  where other nginx/Caddy instances must keep running, and do not run the two
  scripts concurrently.
- The scripts only work on Linux with `taskset`, `pkill` and `/opt/caddy/caddy`
  available.
- `run_bench.sh` clears `raw/*.log` and `raw/*.json` at startup so a failed
  server cannot leave stale cells in the summary.

## Caveats

- Loopback, one container on WSL2; results are comparative for this host, not
  universal. See `PERFORMANCE.md` for the full list.
- The wrk rows (keep-alive, close, range, conditional, mixed, concurrency
  sweep) use a warm page cache; the 8 MiB rows are streaming from memory, not
  disk-bound. Cold disk behaviour is measured separately by `cold_probe.py`,
  which evicts only the probed file's page-cache pages with
  `POSIX_FADV_DONTNEED` (the container cannot write
  `/proc/sys/vm/drop_caches`). Directory/inode caches and other files are not
  flushed, and the backing store is WSL2's virtual disk.
- `wrk` uses its default 2 s socket timeout; sparse timeout errors appeared in
  individual runs and are preserved in `raw/` and counted by `summarize.py`.
- CPU and RSS are sampled at 100 ms; peak RSS is the maximum sample, and CPU
  cores is the average total CPU time of the process tree divided by the run
  duration (4 pinned server cores, so values near 4.00 mean all four are
  saturated). The sampler is not pinned and adds a small perturbation.
- `load_client.c` uses one pthread and one blocking socket per connection.
  It measures HEAD and HTTP/1.0 keep-alive well above the old Python/single-ab
  ceilings, but it is still a client process pinned to 4 cores; treat its
  absolute rates as the same kind of comparative measurement as wrk.
- `head_load.py` remains as a Python fallback only; its request rate is a
  client ceiling and is not comparable to the `load_client.c` rows.
- `ab` sends HTTP/1.0 requests with `Connection: Keep-Alive`; its single
  threaded client tops out near ~300k req/s (Finito, nginx and lighttpd all
  sit at 295–299k), so it is kept as the standard-tool reference beside the
  multithreaded HTTP/1.0 `load_client` row.
- The competitor configs are minimal/stock (logging off, no TLS) so the
  comparison is about request handling, not tuned configurations.
