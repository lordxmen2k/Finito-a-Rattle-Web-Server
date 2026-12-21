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
  conditional requests, MIME mapping, unit tests.
- [`prototype/finito/src/main.rt`](prototype/finito/src/main.rt) — proved
  server binary: bounded worker pool, multiple acceptors, `GET`/`HEAD` file
  server with `writev`/`sendfile` body paths and graceful shutdown.
- [`prototype/finito/proofs/Lib.antt`](prototype/finito/proofs/Lib.antt) —
  default proof tactic file that discharges `sendfile`'s offset proof goal.
- [`prototype/tests/test_finito.py`](prototype/tests/test_finito.py) — raw-socket
  end-to-end suite (109 checks).
- [`prototype/verify.sh`](prototype/verify.sh) — query, build, unit-test and
  integration driver.
- [`prototype/dist/finito`](prototype/dist/finito) — verified Linux x86-64
  binary, 341,216 bytes, sha256
  `26c0fc8f2b691fab3ad5eebb16b22ce9cb96c29743fa18fbef7febd1621fb49b`.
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
- `bazel test //prototype/finito_core:finito_core_test` — `10 passed, 0 failed`.
- `python3 prototype/tests/test_finito.py <binary>` — `ALL 109 CHECKS PASSED`.
- `bash prototype/verify.sh all` — exit 0.

Performance (loopback, container, 2026-12-21): keep-alive median throughput is
at or slightly above nginx at 1 KiB (416,990 vs 399,432 req/s, 104%) and within
4–18% across 64 KiB–8 MiB (82% / 88% / 96%), ahead of lighttpd and Caddy;
`Connection: close` at 1 KiB is 127,217 req/s (83% of nginx, up from 18%), with
~2–4× less RSS than nginx on keep-alive rows. Remaining gaps: c=1000
concurrency (294k vs 398k req/s, p99 622 ms vs 5.2 ms; thread-per-connection vs
epoll) and a ~89k single-threaded-client ceiling visible under `ab`/`wrk -t1`
(`wrk -t4` reaches 491k). TLS/HTTP2/3 are out of scope by owner decision:
Finito stays FFI-free plain HTTP (Rattle's std has no crypto/TLS primitives).
See [`prototype/PERFORMANCE.md`](prototype/PERFORMANCE.md)
for method and caveats, and the gap list in
[`prototype/CAPABILITIES.md`](prototype/CAPABILITIES.md).

The verification is a memory-safety verdict for the two prototype crates, not a
functional-correctness proof; see the limitations in `prototype/README.md`.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE). Copyright 2026 Tico Internet LLC.
