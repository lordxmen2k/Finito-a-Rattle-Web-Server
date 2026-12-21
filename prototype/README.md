# Finito

Finito is a bounded, verified static-origin HTTP/1.1 server written in
Anthropic's Rattle, built and tested on Linux (x86-64, AVX2) inside Docker.

- **Core library** (`finito_core`): pure request-head parsing, URL path
  normalization, byte ranges, conditional-request ETag/date handling and MIME
  mapping. No I/O, no foreign function calls.
- **Server binary** (`finito`): an HTTP/1.1 `GET`/`HEAD` file server over
  `std::net`, `std::fs`, `std::io`, `std::sync`, `std::thread` and
  `std::os::linux::sendfile`: bounded worker pool, multiple acceptor threads,
  reused per-worker buffers, `writev` for head + small body, `sendfile` for
  large bodies, and graceful signal-driven shutdown.

Both crates are `#![dialect(Rust)]`, the Rattle dialect whose memory safety is
proved automatically, and neither crate declares any `extern` block. The only
low-level calls (`sendfile`) go through Rattle's own safe standard-library
wrapper, so the intended claim is the one Rattle can make on its own: no
undefined behaviour in this code, for the inputs the code admits, with no FFI
in the data path.

## Layout

```
prototype/
  finito_core/
    BUILD.bazel
    src/lib.rt          HTTP/1.1 parsing, path policy, ranges, ETags, dates, MIME, unit tests
  finito/
    BUILD.bazel
    proofs/Lib.antt     default proof tactic (solves sendfile's offset proof goal)
    src/main.rt         server: acceptors, worker pool, path containment, sendfile/writev, responses, shutdown
  tests/
    test_finito.py      raw-socket end-to-end suite (Python 3 stdlib only)
  demo/
    index.html, style.css   sample site for the Run section
  dist/
    finito              verified Linux x86-64 binary
  results/
    verify.log, integration.log   logs from the recorded run
    bench/                        benchmark summary, probe table, raw logs and CPU/RSS samples
  bench/
    README.md, run_bench.sh, fixture.py, summarize.py, sampler.py, head_load.py,
    probe.py, configs
  verify.sh             driver: query, build, test, integration, all
  PERFORMANCE.md        method, results and comparison with nginx/Caddy/lighttpd
  CAPABILITIES.md       capability matrix, probe highlights and gap backlog
  README.md
```

## HTTP behaviour

Request line and headers

- Only `GET` and `HEAD`. Any other syntactically token-shaped method gets
  `405` with `Allow: GET, HEAD`; non-token method bytes get `400`.
- Only `HTTP/1.1` and `HTTP/1.0`; other versions get `505`.
- Strict CRLF framing. The request line must use single spaces. Any obs-fold
  (leading space/tab on a header line) is `400`.
- `Host` is required on HTTP/1.1 and rejected when empty or duplicated.
- `Transfer-Encoding`, `Expect`, `Content-Length` greater than zero, duplicate
  `Content-Length`, and non-numeric `Content-Length` are all `400`.
  `Content-Length: 0` is accepted for compatibility.
- Header names must be HTTP tokens. Header values are trimmed of OWS and may not
  contain control bytes other than horizontal tab.
- Request head limit: 16384 bytes (`431` past that). Request target limit: 8192
  bytes (`414`).
- Keep-alive: default on HTTP/1.1; HTTP/1.0 needs `Connection: keep-alive`;
  `Connection: close` wins over `keep-alive`. At most 1000 requests per
  connection; the 1000th response carries `Connection: close` and the server
  then closes the connection. Leftover bytes after a head are kept, so pipelined
  requests work.

Path policy (deliberately narrower than RFC 3986)

- Origin-form target starting with `/`; absolute-form and relative targets are `400`.
- The query string is cut at the first `?` before percent-decoding.
- The path is percent-decoded once. Decoded and undecoded bytes must be
  printable ASCII (`0x21..=0x7E`) and not `\`, `?` or `#`. A bad escape or a
  byte outside that set is `400`.
- `.` segments and empty segments are dropped. Any `..` segment, raw or
  percent-encoded, is refused with `400` rather than resolved.
- Every path component is checked with `symlink_metadata` before it is used.
  A symlink anywhere under the served root is `403`, whether it points inside or
  outside the root. Non-regular files are `404`.
- A directory (with or without a trailing slash) serves its `index.html` if that
  is a regular file; otherwise `404`. There are no redirects and no listings.

Responses

- Every response carries `Server: Finito`; successful ones also carry `Date`,
  `Content-Length`, `Accept-Ranges: bytes`, `ETag`, `Last-Modified`,
  `Cache-Control: public, max-age=60` and `Connection`.
- `ETag` is the strong-form `"<length>-<mtime-seconds>"`.
- `If-None-Match` (weak comparison, `*`, comma lists) takes precedence over
  `If-Modified-Since`. A match yields `304` with no body, ETag and Last-Modified.
- `If-Modified-Since` is parsed only as IMF-fixdate; anything unparsable or out
  of range is ignored. `Not Modified` when mtime <= the header time.
- `Range:` supports one `bytes=a-b`, `bytes=a-` or `bytes=-n` range. The end is
  clamped to the file length. A multi-range or malformed `Range` is ignored and
  the full file is returned (`200`). An unsatisfiable range (start >= length, or
  any range on an empty file, or `-0`) gets `416` with `Content-Range: bytes */<length>`.
  `If-Range` is not implemented and is ignored.
- `HEAD` returns the headers of the equivalent `GET` with no body.
- MIME types by extension: html/htm, css, js/mjs, json, svg, png, jpg/jpeg, gif,
  webp, ico, txt, wasm, woff2, pdf; everything else `application/octet-stream`.
- Errors (`400`, `403`, `404`, `405`, `414`, `416`, `431`, `505`) carry
  `Content-Length: 0` and `Connection: close`, and the connection is closed.
- Responses are never chunked. Bodies of at most 64 KiB are read into the
  worker's reusable buffer and written together with the head using
  `TcpStream::write_vectored` (one write syscall); larger bodies write the head
  and stream the file with `std::os::linux::sendfile` (1 GiB chunks, `EINTR`
  retried, fallback to buffered read/write if `sendfile` fails).

Connection handling

- Bounded worker pool shared by all acceptors: up to 1024 workers, a 512-job
  queue with back-pressure, lazy growth when queued jobs exceed idle/spawning
  workers, and excess idle workers exit after 2 s (32 idle workers are kept).
  Workers reuse `WorkerBuffers` (request buffer, response head, ETag, path
  strings, lazily grown body buffer) across connections.
- Up to 4 acceptor threads (bounded by `available_parallelism`) accept on
  cloned descriptors of the same listener.
- `TCP_NODELAY` enabled; 10 s read timeout, 30 s write timeout. A failed accept
  sleeps 10 ms before retrying (unless shutting down).
- Signals `SIGINT`, `SIGTERM` and `SIGHUP` are subscribed before any thread
  starts. On a signal the server stops accepting, forces subsequent keep-alive
  responses to announce `Connection: close`, waits up to 2 s for outstanding
  connections (`outstanding` counts queued plus active), then exits with
  status 0.
- On startup the binary prints `Finito listening on <addr> serving <root>`.

## What is verified, and what is not

Rattle's verdict for a pure Rust-dialect crate covers memory safety (the
absence of undefined behaviour) of that crate and everything it calls, given the
compiler's trusted base. Finito adds explicit bounds (`MAX_HEAD_BYTES`,
`MAX_TARGET_BYTES`, 1000 requests, single range, printable-ASCII path policy)
to keep its own parsing total and simple.

Not covered by the verdict, and out of scope for this prototype:

- The Rattle compiler, its runtime, the standard library's unverified parts, the
  Linux kernel, the CPU, the Bazel/Cargo bootstrap and Docker host.
- Protocol correctness, HTTP conformance beyond the tests below, resource
  exhaustion in general (per-IP limits, slow-client/head-of-line attacks,
  header/body hashing), timing side channels, TLS/HTTPS, HTTP/2 or HTTP/3,
  compression, caching proxy behaviour, logging, configuration, privilege
  dropping, daemonisation, IPv6 dual-stack, and production hardening in
  general. TLS/HTTP2/3 are out of scope by owner decision (Finito stays
  FFI-free plain HTTP); Rattle's standard library exposes no crypto/TLS
  primitives. See gap #10 in `CAPABILITIES.md`.
- The benchmark numbers are loopback prototype measurements on one WSL2 host,
  not production claims; see the limitations in `PERFORMANCE.md`.

## Build and verify (Docker)

Prerequisites: Docker with an x86-64 Linux image. The Rattle compiler must be
bootstrapped first (documented at 4-6 h on 12 cores / 32 GiB).

```powershell
# From the workspace root, on Windows with Docker Desktop:
docker build -t rattle-bootstrap:local -f docker/Dockerfile .
docker volume create rattle-work
docker run -d --name rattle-dev -v rattle-work:/work rattle-bootstrap:local sleep infinity
docker exec rattle-dev bash -lc 'cd /work && git clone https://github.com/anthropics/rattle.git rattle-repo'
docker exec -d rattle-dev bash -lc 'cd /work/rattle-repo/rattle && ./bootstrap.sh > /work/bootstrap.log 2>&1'
# wait until /work/rattle-repo/rattle/build/rattle exists

docker cp prototype rattle-dev:/work/rattle-repo/rattle/
docker exec rattle-dev bash /work/rattle-repo/rattle/prototype/verify.sh all
```

`verify.sh` runs, in order:

1. `bazel query //prototype/...`
2. `bazel build //prototype/finito_core:finito_core` (proved library)
3. `bazel build //prototype/finito:finito` (proved binary)
4. `bazel test --test_output=all //prototype/finito_core:finito_core_test`
5. `python3 prototype/tests/test_finito.py <binary>`

Individual steps: `bash verify.sh build|test|integration|query`.

## Run the server

The server binary is a Linux x86-64 executable, so on Windows run it through
Docker. `prototype/dist/finito` is the verified build; `prototype/demo` is a
small sample site.

```powershell
docker run --rm -d --name finito -p 127.0.0.1:8080:8080 `
  -v "G:\Projects\Finito a Rattle Web Server\prototype\demo:/site:ro" `
  -v "G:\Projects\Finito a Rattle Web Server\prototype\dist:/app:ro" `
  --entrypoint /app/finito rattle-bootstrap:local /site 0.0.0.0:8080
```

Then open http://127.0.0.1:8080/ or use `curl.exe -i http://127.0.0.1:8080/`.
To serve a different folder, replace the first `-v` with
`-v "<your-site-folder>:/site:ro"`; to change the host port change the left
side only (`-p 127.0.0.1:9000:8080`) and keep the server argument at
`0.0.0.0:8080`. Stop the server with `docker stop finito`.

The arguments are `<root> [bind_addr]`; the defaults are `.` and
`127.0.0.1:8080`. Inside the container the server binds `0.0.0.0:8080` only
because Docker's port publishing reaches the container's loopback-independent
interface; `-p 127.0.0.1:8080:8080` keeps it reachable from the host only.
The mounted content root is read-only and must contain `index.html` to serve a
directory. Symlinks anywhere under the root are refused with `403`, as
described above. `docker stop finito` sends `SIGTERM`, which now triggers the
graceful shutdown path (stop accepting, drain outstanding connections up to
2 s, exit 0).

When running from inside the build container instead, the same binary is at
`bazel-bin/prototype/finito/finito` relative to `/work/rattle-repo/rattle`.

## Performance

Benchmarked on 2026-12-21 (UTC) against nginx 1.24.0, Caddy 2.11.9 and
lighttpd 1.4.74 on loopback in the build container (server pinned to 4 CPUs
and all load generators to 4 other CPUs, 100 keep-alive connections, warm page
cache, 2 s warmup then 3 x 5 s runs, median reported). Full method, tables,
CPU/RSS samples and caveats: [`PERFORMANCE.md`](PERFORMANCE.md); raw logs in
`results/bench/raw/`.

- Keep-alive, median requests/sec: **Finito 416,990 (1 KiB, 104% of nginx),
  193,946 (64 KiB, 82%), 23,205 (1 MiB, 88%) and 3,390 (8 MiB, 96%)**; nginx
  399,432 / 235,391 / 26,464 / 3,534; lighttpd 142,362 / 102,322 / 14,199 /
  2,075; Caddy 83,762 / 46,338 / 6,085 / 799. Finito leads nginx at c=1
  (29,584 vs 27,046) and c=16 (288,761 vs 270,945), is at parity at c=100, and
  trails at c=1000 (294,210 vs 397,531; p99 622 ms vs 5.2 ms, 51.3 vs 22.3 MB).
- `Connection: close`, 1 KiB: Finito 127,217 req/s — 83% of nginx (153,934),
  up from 18% before the worker-pool change; ahead of lighttpd (80,935) and
  Caddy (56,785).
- Additional workloads: Range 393,343 (101% of nginx), mixed paths 127,589
  (95%), If-None-Match 416,083 (85%), Python-client HEAD 78,510 (94%,
  client-limited). HTTP/1.0 via single-threaded `ab`: Finito 88,737 req/s vs
  nginx 281,765; the same ~89k ceiling appears with `wrk -t1` while
  `wrk -t4` reaches 490,690 on the same binary, so that row reflects
  single-client-thread wakeup behaviour (Finito's server runs at ~1 core), not
  server capacity. TLS/HTTP/2/HTTP/3 rows do not exist by design: Finito stays
  FFI-free plain HTTP/1.1 (owner decision; Rattle's std has no crypto/TLS
  primitives). Results are loopback prototype measurements, not production
  claims.

## Capabilities and gaps

[`CAPABILITIES.md`](CAPABILITIES.md) tracks Finito against nginx, Caddy and
lighttpd across protocols, HTTP semantics, performance model, operations,
security and integrations, with observed probe results
(`results/bench/probe.md`) and a prioritised backlog. Headline gaps:

- **Closed (P0 items 1, 2, 5):** bounded worker pool + graceful shutdown,
  multi-acceptor serving, `sendfile`/`writev` body path, reused per-worker
  buffers. Still open in P0: configuration file, access/error logging and
  metrics.
- **P1:** `If-Match` / `If-Unmodified-Since` / `If-Range` / multi-range
  correctness, directory redirect/listing/error pages, configurable MIME and
  cache headers, compression, IPv6/Unix sockets/virtual hosts. TLS/HTTP2/3 are
  out of scope by decision: Finito stays FFI-free plain HTTP (see
  `CAPABILITIES.md` #10).
- **Out of scope (recommended):** reverse proxy, FastCGI/CGI, WebDAV, SSI and
  automatic ACME; keeping these out protects the small proved codebase.

## Tests

- `src/lib.rt` `#[cfg(test)] mod tests` (10 tests): head-end search, path
  normalization, traversal and bad-byte refusal, request parsing (keep-alive,
  Host, conditionals), bad requests (missing Host, method, version, transfer
  encoding, content length, obs-fold, duplicate Host, Expect, double space),
  ranges, ETags (both `&str` and byte-slice matchers), MIME mapping, HTTP date
  format/parse round-trip, and allocation-free `push_http_date` byte-equality
  with `format_http_date`.
- `tests/test_finito.py`: raw-socket end-to-end suite (109 checks) against the
  built binary. Covers 200 headers (including `Server: Finito`), query strings,
  directory indexes, MIME, HEAD, ETag 304, If-Modified-Since and precedence,
  ranges (206/416/clamped/suffix/open-ended/multi-range/empty), large bodies
  through the 64 KiB `writev`/`sendfile` boundary (`boundary.bin` 65536 bytes,
  `boundary_plus.bin` 65537 bytes and 200 KB `big.bin` full/range/HEAD/304,
  including a keep-alive sequence of range → full body → small file), 404,
  symlink refusal, 405 with Allow, a list of malformed and hostile raw requests
  (Host and version rules, TE/CL/Expect, obs-fold, double space,
  raw/encoded/double-encoded/`%2f` traversal, NUL, non-ASCII, relative and
  absolute-form targets, bad escapes), oversized head 431, keep-alive reuse,
  the 1000-request connection cap (`Connection: close` on the 1000th response
  followed by EOF), HTTP/1.0 keep-alive, `Connection: close` EOF, 200
  sequential new connections (worker reuse and cleanup), a pipelined batch of
  8 requests over one connection, 40 concurrent connections, and graceful
  shutdown (`SIGTERM`: exit 0 within 5 s, idle keep-alive connection closed,
  empty stderr). The client keeps a per-connection receive buffer, so pipelined
  responses are parsed deterministically regardless of TCP segmentation.

## Results

Recorded from the actual runs on 2026-12-21 (UTC) in the Docker container
(Ubuntu 24.04, 28 CPUs, 31 GiB RAM), against `anthropics/rattle` commit
`3237c1496`.

### Compiler bootstrap

- `./bootstrap.sh` completed with `Stages 4 and 5 are equal. The compiler is build/rattle`.
- Wall time: about 2 h 21 m (Stage 1 started ~01:54 UTC; final compiler installed 04:15 UTC).
- Final compiler: `build/rattle`, 111,869,920 bytes,
  sha256 `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`.
  `build/stage4/rattle` and `build/stage5/rattle` are byte-identical.
- The bootstrap output includes the documented harmless `stays a call ... (the MIR
  optimizer: it recurses, or is too large for this call)` notes.

### Build and verification of Finito (`bash verify.sh all`, exit status 0)

| Step | Result | Elapsed |
|---|---|---|
| `bazel query "//prototype/..."` | 21 targets listed | - |
| `bazel build //prototype/finito_core:finito_core` | up to date; `.theorem` artifacts present (proved) | 0.18 s |
| `bazel build //prototype/finito:finito` | up to date (verdict checked when built from the current sources) | 0.14 s |
| `bazel test --test_output=all //prototype/finito_core:finito_core_test` | `PASSED`; `10 passed, 0 failed` | cached (0.16 s) |
| `python3 prototype/tests/test_finito.py <binary>` | `ALL 109 CHECKS PASSED` (exit 0) | 2.2 s |

The recorded run rebuilt nothing because the binary was already up to date
from the `sendfile`/worker-pool changes (that rebuild ran the theorem and
verdict checks successfully). Logs: `results/verify.log` and
`results/integration.log`.

Built server binary: `bazel-bin/prototype/finito/finito`, 341,216 bytes, sha256
`26c0fc8f2b691fab3ad5eebb16b22ce9cb96c29743fa18fbef7febd1621fb49b`.
Copies of the binary and run logs are in `prototype/dist/finito`,
`prototype/results/verify.log` and `prototype/results/integration.log`;
benchmark outputs are in `prototype/results/bench/`.

Unit test names reported by the harness:

```
ok finito_core::tests::finds_the_head_end
ok finito_core::tests::normalizes_paths
ok finito_core::tests::refuses_traversal_and_bad_bytes
ok finito_core::tests::parses_request_heads
ok finito_core::tests::refuses_bad_requests
ok finito_core::tests::parses_ranges
ok finito_core::tests::matches_etags
ok finito_core::tests::pushes_http_dates
ok finito_core::tests::maps_content_types
ok finito_core::tests::formats_and_parses_dates
10 passed, 0 failed
```

Integration checks reported by the suite:

```
PASS basic 200 and headers
PASS query string and content types
PASS directory index and nested files
PASS HEAD
PASS If-None-Match 304
PASS If-Modified-Since and precedence
PASS ranges
PASS large bodies (writev and sendfile paths)
PASS 404 and symlink refusal
PASS 405
PASS malformed and hostile request shapes
PASS header limit 431
PASS keep-alive reuse
PASS 1000-request connection cap
PASS HTTP/1.0 keep-alive reuse
PASS Connection: close
PASS 200 sequential connections
PASS pipelined requests
PASS 40 concurrent requests
PASS graceful shutdown on SIGTERM
ALL 109 CHECKS PASSED
```

Manual request against the demo container restarted on the new binary
(`curl.exe -i http://127.0.0.1:8080/`, 2026-12-21 07:35 UTC):

```
HTTP/1.1 200 OK
Date: Mon, 21 Dec 2026 07:35:05 GMT
Server: Finito
Content-Type: text/html; charset=utf-8
Content-Length: 249
Accept-Ranges: bytes
ETag: "249-1797829139"
Last-Modified: Mon, 21 Dec 2026 04:58:59 GMT
Cache-Control: public, max-age=60
Connection: keep-alive
```

and the server's startup line:

```
Finito listening on 0.0.0.0:8080 serving /site
```

### Notes from the build

- An early build with the Stage 2 compiler flagged two real issues, both fixed
  before the final run: `Result::unwrap` requires the error type to implement
  `Debug` in Rattle (added `Debug` to the `Method`, `ParseError` and
  `RangeResult` derives), and a `&str` receiver does not have `as_str` (the
  segment fetch became `relative.get(i..j)`).
- During the rename rebuild, one integration run timed out on the second
  pipelined response. The cause was the test client, not the server: its
  `read_response` read up to 4096 bytes and discarded everything past the first
  body, which can include the next pipelined response when responses coalesce
  on loopback. The client now keeps a per-connection receive buffer and the
  pipelining test sends a batch of 8 requests; the timeout did not recur in 10
  consecutive runs.
- While preparing the benchmark, wrk reported socket read errors on Finito
  keep-alive runs. The cause was real: after the 1000th request the server
  closed the socket without a `Connection: close` header on the final
  response. The server now sets that header on the 1000-request response, and
  `tests/test_finito.py` checks the header and the subsequent EOF (the suite
  went from 83 to 86 checks). Read errors did not recur.
- `std::os::linux::sendfile` carries a proof obligation about its `None`
  offset that the default proof search did not discharge by itself;
  `finito/proofs/Lib.antt` selects `Rattle.core.specs.Lemmas.Auto.auto` as the
  default tactic, and the binary's theorem/verdict build passes with it.
- The first benchmark pass of the new worker pool showed RSS staying at
  113.8 MB after the c=1000 sweep and workers over-spawning under
  `Connection: close` churn. Fixed by growing the body buffer lazily, counting
  spawning workers when deciding to grow, keeping at most 32 idle workers and
  timing out idle workers after 2 s (RSS settled to 2.8 MB / 5 threads after
  idle). The tables in `PERFORMANCE.md` use the fixed binary.
- Single-threaded clients (`ab`, `wrk -t1`) top out around 89k req/s against
  Finito while multi-threaded `wrk -t4` reaches ~491k on the same binary; the
  `ab` HTTP/1.0 row is documented as that client-side ceiling rather than a
  server capacity limit (see `PERFORMANCE.md`).
- The verification above is a memory-safety verdict for the two prototype
  crates. It is not a functional-correctness proof, and the limitations in
  "What is verified, and what is not" still apply. The benchmark numbers in
  `PERFORMANCE.md` are loopback prototype measurements, not production claims.
