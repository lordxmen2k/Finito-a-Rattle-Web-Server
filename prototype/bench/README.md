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
  1 KiB, keep-alive concurrency sweep 1k.bin at c=1/16/1000, `HEAD 1m.bin`,
  `Range: bytes=0-1023` on 1m.bin, `If-None-Match` on 1k.bin (using each
  server's own ETag), a mixed-path wrk script, and HTTP/1.0 keep-alive via
  `ab`. Every timed run also records CPU time and peak RSS for the server's
  process tree.
- `fixture.py` — creates deterministic 1 KiB / 64 KiB / 1 MiB / 8 MiB files, a
  `sub/` and an `empty/` directory, `hello.txt`, and two symlinks
  (inside/outside the root) in the fixture directory.
- `summarize.py` — parses `raw/` (wrk, `ab`, `head_load.py` logs and sampler
  JSON) and writes median tables for every workload.
- `sampler.py` — samples `/proc` every 100 ms for a server's process tree
  (descendants included, so nginx workers are summed) and writes average CPU
  cores and peak RSS JSON on SIGTERM.
- `head_load.py` — small multi-process Python keep-alive HEAD client. `wrk`
  cannot parse HEAD responses (it waits for a body that never comes), so this
  client measures HEAD relative to the same server set; it is client-limited
  and much slower than `wrk`.
- `probe.py` — starts the same four servers and sends raw HTTP probes to each;
  writes a Markdown + JSON behaviour table.
- `nginx.conf`, `lighttpd.conf`, `Caddyfile` — the exact server configs used
  (paths are hard-coded to `/work/bench`).

## Prerequisites (inside the container)

```bash
apt-get update
apt-get install -y nginx lighttpd wrk apache2-utils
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

- Loopback, warm page cache, one container on WSL2; results are comparative
  for this host, not universal. See `PERFORMANCE.md` for the full list.
- `wrk` uses its default 2 s socket timeout; sparse timeout errors appeared in
  individual runs and are preserved in `raw/` and counted by `summarize.py`.
- The 8 MiB rows are still warm-page-cache streaming, not disk-bound: the
  container has 31 GiB of RAM and `/proc/sys/vm/drop_caches` is not writable.
- CPU and RSS are sampled at 100 ms; peak RSS is the maximum sample, and CPU
  cores is the average total CPU time of the process tree divided by the run
  duration (4 pinned server cores, so values near 4.00 mean all four are
  saturated). The sampler is not pinned and adds a small perturbation.
- `head_load.py` is a Python client with 4 processes and 100 threaded
  connections; its request rate is a client ceiling, so compare servers only
  against each other, not against the `wrk` rows.
- `ab` sends HTTP/1.0 requests with `Connection: Keep-Alive`; its single-
  threaded client is the bottleneck in that row. Against Finito the same ~89k
  ceiling appears with `wrk -t1 -c100` (88.8k) while `wrk -t4 -c100` reaches
  490.7k, and the Finito server uses only ~1 core during the `ab` run; Caddy
  also sits near 93k under `ab`.
- The competitor configs are minimal/stock (logging off, no TLS) so the
  comparison is about request handling, not tuned configurations.
