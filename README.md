# Finito a Rattle Web Server

Finito is a bounded, verified static-origin HTTP/1.1 server written in
[Anthropic's Rattle](https://github.com/anthropics/rattle), built and tested on
Linux (x86-64, AVX2) inside Docker.

The prototype lives under [`prototype/`](prototype/README.md), which holds the
full documentation, build/verify instructions, run instructions and recorded
results:

- [`prototype/README.md`](prototype/README.md) — Finito overview, HTTP
  behaviour, what is and is not verified, build/verify/run commands, results.
- [`prototype/PERFORMANCE.md`](prototype/PERFORMANCE.md) — benchmark method and
  results against nginx, Caddy and lighttpd (keep-alive 1 KiB–8 MiB, concurrency
  sweep, `Connection: close`, HEAD/Range/conditional/mixed, HTTP/1.0, CPU/RSS).
- [`prototype/CAPABILITIES.md`](prototype/CAPABILITIES.md) — capability matrix
  versus nginx, Caddy and lighttpd, observed probe results and gap backlog.
- [`rattle-static-server-feasibility-report.md`](rattle-static-server-feasibility-report.md)
  — feasibility study for running a static-origin server on Rattle.
- [`prototype/finito_core/src/lib.rt`](prototype/finito_core/src/lib.rt) —
  proved core library: request-head parsing, path policy, ranges, ETags,
  conditional requests, MIME mapping, log timestamp helpers, unit tests.
- [`prototype/finito_core/src/config.rt`](prototype/finito_core/src/config.rt) —
  proved pure configuration-file and CLI parsing/validation.
- [`prototype/finito/src/main.rt`](prototype/finito/src/main.rt) — proved
  server binary: epoll event loops with nonblocking sockets, multiple
  `EPOLLEXCLUSIVE` listeners, `GET`/`HEAD` file server with per-connection state
  machines, `sendfile` for large bodies, `.br`/`.gz` sidecar negotiation,
  validated CLI/config, safe `SIGHUP` reload and graceful shutdown.
- [`prototype/finito/src/logging.rt`](prototype/finito/src/logging.rt) and
  [`prototype/finito/src/metrics.rt`](prototype/finito/src/metrics.rt) — access/
  error logging and Prometheus counters/exposition.
- [`prototype/finito/proofs/Lib.antt`](prototype/finito/proofs/Lib.antt) —
  default proof tactic file that discharges `sendfile`'s offset proof goal.
- [`prototype/tests/test_finito.py`](prototype/tests/test_finito.py) — raw-socket
  end-to-end suite (173 checks).
- [`prototype/verify.sh`](prototype/verify.sh) — query, build, unit-test and
  integration driver.
- [`prototype/config/finito.conf.example`](prototype/config/finito.conf.example),
  [`prototype/Dockerfile`](prototype/Dockerfile),
  [`prototype/contrib/finito.service`](prototype/contrib/finito.service),
  [`prototype/release.sh`](prototype/release.sh) — sample config and packaging.
- [`prototype/dist/finito`](prototype/dist/finito) — verified Linux x86-64
  binary, 444,584 bytes, sha256
  `a07ffee19a099ff5dc29df48492881ca2957e2712abcaf0d0fd1ef2c41c8ee67`.
- [`prototype/results/`](prototype/results/) — logs from the recorded
  verification run (`verify.log`, `integration.log`), plus benchmark summary,
  capability probes, raw load-generator logs and CPU/RSS samples under
  `bench/`.
- [`prototype/bench/`](prototype/bench/README.md) — reproducible benchmark and
  probe harness (configs, scripts, fixture generator).

## Status

Built and verified on 2026-12-21 (UTC) with the bootstrapped Stage 5 Rattle
compiler (`build/rattle` sha256 `f33002fb…`):

- `bazel build //prototype/finito_core:finito_core` — succeeded (proved).
- `bazel build //prototype/finito:finito` — succeeded (verdict check passed).
- `bazel test //prototype/finito_core:finito_core_test` — `17 passed, 0 failed`.
- `python3 prototype/tests/test_finito.py <binary>` — `ALL 173 CHECKS PASSED`.
- `bash prototype/verify.sh all` — exit 0.

Phase A operations shell complete: validated config file and CLI (`--config`,
`--check`, `--version`, `--help`), multiple bind listeners, access/error logs,
Prometheus metrics endpoint, safe `SIGHUP` reload and packaging (sample config,
Dockerfile, systemd unit, release script). Remaining priorities: static HTTP
parity (conditional headers, multi-range, directory/error customisation,
configurable MIME/cache/security headers, method policy, UTF-8 paths, opt-in
symlinks, basic auth/IP/rate limits), IPv6/Unix sockets/virtual hosts,
performance evidence, reliability/fuzzing, and pure-Rattle dynamic gzip.

Performance (loopback, container, 2026-12-21; epoll event-loop build):
keep-alive median throughput at c=100 is 516,539 req/s at 1 KiB (124% of
nginx's 414,953), 220,762 at 64 KiB (94%), 24,725 at 1 MiB (78%) and 3,611 at
8 MiB (100%), ahead of lighttpd and Caddy on those rows. Finito also leads
nginx at c=16 (308,789 vs 245,453), c=1000 (528,063 vs 417,045; p99 4.10 ms
vs 5.13 ms), HEAD 1m (419,749 vs 378,549), Range (490,654 vs 399,147),
If-None-Match (528,199 vs 501,533) and multi-threaded HTTP/1.0 (380,461 vs
315,221), reaches 90% of nginx on `Connection: close` (140,841 vs 156,603)
and parity under `ab` (297,741 vs 294,734), with lower RSS on keep-alive rows
(1.6–19.3 MB vs nginx 20.6–21.7 MB). Remaining throughput gap: 1 MiB
keep-alive (78%); cold-cache GET via `posix_fadvise` is a best-effort guest
page-cache probe (Finito lowest TTFB and lowest 8 MiB total median).
TLS/HTTP2/3 are out of scope by owner decision: Finito stays FFI-free plain
HTTP (Rattle's std has no crypto/TLS primitives). See
[`prototype/PERFORMANCE.md`](prototype/PERFORMANCE.md) for method, limitations
and remaining levers, and the gap list in
[`prototype/CAPABILITIES.md`](prototype/CAPABILITIES.md).

The verification is a memory-safety verdict for the two prototype crates, not a
functional-correctness proof; see the limitations in `prototype/README.md`.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE). Copyright 2026 Tico Internet LLC.
