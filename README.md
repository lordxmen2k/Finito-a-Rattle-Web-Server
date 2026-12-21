# Finito a Rattle Web Server

Finito is a bounded, verified static-origin HTTP/1.1 server written in
[Anthropic's Rattle](https://github.com/anthropics/rattle), built and tested on
Linux (x86-64, AVX2) inside Docker.

The prototype lives under [`prototype/`](prototype/README.md), which holds the
full documentation, build/verify instructions, run instructions and recorded
results:

- [`prototype/README.md`](prototype/README.md) — Finito overview, HTTP
  behaviour, what is and is not verified, build/verify/run commands, results.
- [`rattle-static-server-feasibility-report.md`](rattle-static-server-feasibility-report.md)
  — feasibility study for running a static-origin server on Rattle.
- [`prototype/finito_core/src/lib.rt`](prototype/finito_core/src/lib.rt) —
  proved core library: request-head parsing, path policy, ranges, ETags,
  conditional requests, MIME mapping, unit tests.
- [`prototype/finito/src/main.rt`](prototype/finito/src/main.rt) — proved
  server binary: thread-per-connection `GET`/`HEAD` file server.
- [`prototype/tests/test_finito.py`](prototype/tests/test_finito.py) — raw-socket
  end-to-end suite (83 checks).
- [`prototype/verify.sh`](prototype/verify.sh) — query, build, unit-test and
  integration driver.
- [`prototype/dist/finito`](prototype/dist/finito) — verified Linux x86-64
  binary, sha256 `63bff6c9305b59e16a8e2bc4460d5d87b2494213c5f7500f9b4194aae749183a`.
- [`prototype/results/`](prototype/results/) — logs from the recorded
  verification run (`verify.log`, `integration.log`).

## Status

Built and verified on 2026-12-21 (UTC) with the bootstrapped Stage 5 Rattle
compiler (`build/rattle` sha256 `f33002fb…`):

- `bazel build //prototype/finito_core:finito_core` — succeeded (proved).
- `bazel build //prototype/finito:finito` — succeeded (verdict check passed).
- `bazel test //prototype/finito_core:finito_core_test` — `9 passed, 0 failed`.
- `python3 prototype/tests/test_finito.py <binary>` — `ALL 83 CHECKS PASSED`.
- `bash prototype/verify.sh all` — exit 0.

The verification is a memory-safety verdict for the two prototype crates, not a
functional-correctness proof; see the limitations in `prototype/README.md`.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE). Copyright 2026 Tico Internet LLC.
