# Finito benchmark and capability-probe harness

Everything here runs inside the Linux build container (`rattle-dev`), under
`/work/bench`. It produces the numbers behind
[`../PERFORMANCE.md`](../PERFORMANCE.md) and the observations in
[`../CAPABILITIES.md`](../CAPABILITIES.md). Recorded outputs are in
[`../results/bench/`](../results/bench/).

## Files

- `run_bench.sh` — starts Finito, nginx, lighttpd and Caddy one at a time and
  runs `wrk` keep-alive and `Connection: close` benchmarks against the fixture.
- `fixture.py` — creates deterministic 1 KiB / 64 KiB / 1 MiB files, a `sub/`
  and an `empty/` directory, `hello.txt`, and two symlinks (inside/outside the
  root) in the fixture directory.
- `summarize.py` — parses `raw/` and writes a median-of-3 summary table.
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
(default `4`), `BENCH` (default `/work/bench`).

## Ports and cleanup

- Finito `127.0.0.1:9001`, nginx `127.0.0.1:9002`, lighttpd `127.0.0.1:9003`,
  Caddy `127.0.0.1:9004`.
- Both scripts kill leftover `finito`, `lighttpd`, nginx and caddy processes
  by name/pattern before each server (`pkill`). Do not run them on a host
  where other nginx/Caddy instances must keep running, and do not run the two
  scripts concurrently.
- The scripts only work on Linux with `taskset`, `pkill` and `/opt/caddy/caddy`
  available.

## Caveats

- Loopback, warm page cache, one container on WSL2; results are comparative
  for this host, not universal. See `PERFORMANCE.md` for the full list.
- `wrk` uses its default 2 s socket timeout; sparse timeout errors appeared in
  individual runs and are preserved in `raw/` and counted by `summarize.py`.
- The competitor configs are minimal/stock (logging off, no TLS) so the
  comparison is about request handling, not tuned configurations.
