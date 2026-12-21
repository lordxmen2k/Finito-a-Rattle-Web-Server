# Finito

Finito is a bounded, verified static-origin HTTP/1.1 server written in
Anthropic's Rattle, built and tested on Linux (x86-64, AVX2) inside Docker.

- **Core library** (`finito_core`): pure request-head parsing, URL path
  normalization, byte ranges, conditional-request ETag/date handling,
  `Accept-Encoding` negotiation and MIME mapping. No I/O, no foreign function
  calls.
- **Server binary** (`finito`): an HTTP/1.1 `GET`/`HEAD` file server over
  `std::net`, `std::fs`, `std::io`, `std::sync`, `std::thread` and
  `std::os::linux::{epoll_*, sendfile}`: epoll event loops with nonblocking
  sockets, a shared listener with `EPOLLEXCLUSIVE`, per-connection
  read/write/sendfile state machines and deadlines, precompressed `.br`/`.gz`
  sidecars, and graceful signal-driven shutdown.

Both crates are `#![dialect(Rust)]`, the Rattle dialect whose memory safety is
proved automatically, and neither crate declares any `extern` block. The only
low-level calls (`epoll_*`, `sendfile`) go through Rattle's own safe
standard-library wrappers, so the intended claim is the one Rattle can make on
its own: no undefined behaviour in this code, for the inputs the code admits,
with no FFI in the data path.

## Layout

```
prototype/
  finito_core/
    BUILD.bazel
    src/lib.rt          HTTP/1.1 parsing, path policy, ranges, ETags, dates, MIME, Accept-Encoding, unit tests
  finito/
    BUILD.bazel
    proofs/Lib.antt     default proof tactic (solves sendfile's offset proof goal)
    src/main.rt         server: epoll loops, connection state machines, path containment, sendfile, sidecars, responses, shutdown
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
    README.md, run_bench.sh, fixture.py, summarize.py, sampler.py,
    load_client.c, head_load.py, cold_probe.py, probe.py, configs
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
  `Cache-Control: public, max-age=60`, `Vary: Accept-Encoding` and
  `Connection`.
- `Accept-Encoding` negotiation (`br`, `gzip`, q-values, explicit `q=0`
  exclusions, wildcard fallback): Finito serves a `*.br` or `*.gz` sidecar
  next to the identity file when present, preferring the higher q-value and
  falling back between br/gzip and then identity. The selected sidecar's
  length, mtime/ETag and bytes are used for `Content-Length`, validators,
  ranges and `HEAD`; `Content-Encoding` is sent for compressed selections.
  Sidecar symlinks are ignored (identity is served instead). Dynamic
  compression is not implemented.
- `ETag` is the strong-form `"<length>-<mtime-seconds>"` of the selected
  representation.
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
  connection's output buffer after the head and written with one nonblocking
  write; larger bodies write the head and stream the file with
  `std::os::linux::sendfile` (1 GiB chunks, `EINTR` retried, `EAGAIN` arms
  `EPOLLOUT`).

Connection handling

- `min(available_parallelism, 8)` epoll event-loop threads (4 in the benchmark
  container) each own an epoll descriptor, a cloned nonblocking listener and a
  table of up to 4096 nonblocking connections. The listener is registered with
  `EPOLLEXCLUSIVE`, so each newly ready connection wakes one loop; accepts are
  capped at 64 per event for fairness.
- Each connection is a small state machine (`Reading` / `Writing`): head/body
  writes resume on partial writes or `EAGAIN` via `EPOLLOUT`, and large bodies
  continue with nonblocking `sendfile`; per-connection input/output `Vec`s are
  reused across keep-alive requests and pipelined data. Per-loop scratch
  buffers hold the path, sidecar path and ETag.
- `TCP_NODELAY` enabled on accepted sockets; deadlines are 10 s for reading a
  request and 30 s for writing a response, swept every 100 ms (the epoll wait
  timeout).
- Signals `SIGINT`, `SIGTERM` and `SIGHUP` are subscribed before any thread
  starts. On a signal the server stops accepting, closes idle/partial
  `Reading` connections immediately, lets in-flight responses finish (forcing
  `Connection: close` on requests processed after the signal), waits up to 2 s
  for outstanding connections, then exits with status 0.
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
  dynamic (on-the-fly) compression, caching proxy behaviour, logging,
  configuration, privilege dropping, daemonisation, IPv6 dual-stack, and
  production hardening in general. TLS/HTTP2/3 are out of scope by owner
  decision (Finito stays FFI-free plain HTTP); Rattle's standard library
  exposes no crypto/TLS primitives. See gap #10 in `CAPABILITIES.md`.
  Precompressed sidecars are supported (see Responses above).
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

- Keep-alive, median requests/sec at c=100: **Finito 516,539 (1 KiB, 124% of
  nginx), 220,762 (64 KiB, 94%), 24,725 (1 MiB, 78%) and 3,611 (8 MiB,
  100%)**; nginx 414,953 / 234,899 / 31,653 / 3,621; lighttpd 155,094 /
  104,154 / 15,256 / 2,146; Caddy 88,726 / 50,107 / 6,244 / 770. Finito also
  leads at c=16 (308,789 vs 245,453) and c=1000 (528,063 vs 417,045; p99
  4.10 ms vs 5.13 ms, 19.3 vs 21.6 MB RSS, no timeouts); lighttpd leads c=1
  narrowly (30,624 vs 28,049).
- `Connection: close`, 1 KiB: Finito 140,841 req/s — 90% of nginx (156,603),
  ahead of lighttpd (83,161) and Caddy (54,338).
- Additional workloads: Range 490,654 (123% of nginx), If-None-Match 528,199
  (105%), HEAD 1m 419,749 via compiled `load_client.c` (111%), mixed paths
  135,925 (96%, p99 1.46 ms vs nginx 37.32 ms). HTTP/1.0 via `ab`: Finito
  297,741 vs nginx 294,734 (client-limited near ~300k); HTTP/1.0 via
  multi-threaded `load_client.c`: 380,461 vs 315,221 (121%). Cold-cache GET
  (`posix_fadvise`, 11 iterations, best-effort guest page cache): lowest TTFB
  (0.05 ms for 1 MiB, 0.08 ms for 8 MiB) and lowest 8 MiB total median
  (4.51 ms vs nginx 4.95, lighttpd 4.98, Caddy 5.62 ms). Precompressed
  `.br`/`.gz` sidecars are implemented and tested but have no benchmark row
  (clients send no `Accept-Encoding`). TLS/HTTP/2/HTTP/3 rows do not exist by
  design: Finito stays FFI-free plain HTTP/1.1 (owner decision; Rattle's std
  has no crypto/TLS primitives). Results are loopback prototype measurements
  on WSL2, not production claims.

## Capabilities and gaps

[`CAPABILITIES.md`](CAPABILITIES.md) tracks Finito against nginx, Caddy and
lighttpd across protocols, HTTP semantics, performance model, operations,
security and integrations, with observed probe results
(`results/bench/probe.md`) and a prioritised backlog. Headline gaps:

- **Closed (P0 items 1, 2, 5; precompressed part of P1 #9):** epoll event
  loops + graceful shutdown, multi-loop shared-listener accepting with
  `EPOLLEXCLUSIVE`, `sendfile` body path, reused per-loop/per-connection
  buffers, and `.br`/`.gz` sidecar negotiation. Still open in P0:
  configuration file, access/error logging and metrics.
- **P1:** `If-Match` / `If-Unmodified-Since` / `If-Range` / multi-range
  correctness, directory redirect/listing/error pages, configurable MIME and
  cache headers, dynamic (on-the-fly) compression (std has no compressor),
  IPv6/Unix sockets/virtual hosts. TLS/HTTP2/3 are out of scope by decision:
  Finito stays FFI-free plain HTTP (see `CAPABILITIES.md` #10).
- **Out of scope (recommended):** reverse proxy, FastCGI/CGI, WebDAV, SSI and
  automatic ACME; keeping these out protects the small proved codebase.

## Tests

- `src/lib.rt` `#[cfg(test)] mod tests` (11 tests): head-end search, path
  normalization, traversal and bad-byte refusal, request parsing (keep-alive,
  Host, conditionals, Accept-Encoding), bad requests (missing Host, method,
  version, transfer encoding, content length, obs-fold, duplicate Host,
  Expect, double space), ranges, ETags (both `&str` and byte-slice matchers),
  Accept-Encoding negotiation (q-values, exclusions, wildcard fallback), MIME
  mapping, HTTP date format/parse round-trip, and allocation-free
  `push_http_date` byte-equality with `format_http_date`.
- `tests/test_finito.py`: raw-socket end-to-end suite (139 checks) against the
  built binary. Covers 200 headers (including `Server: Finito`), query strings,
  directory indexes, MIME, HEAD, ETag 304, If-Modified-Since and precedence,
  ranges (206/416/clamped/suffix/open-ended/multi-range/empty), large bodies
  through the 64 KiB buffered/`sendfile` boundary (`boundary.bin` 65536 bytes,
  `boundary_plus.bin` 65537 bytes and 200 KB `big.bin` full/range/HEAD/304,
  including a keep-alive sequence of range → full body → small file), 404,
  symlink refusal, 405 with Allow, precompressed `.br`/`.gz` sidecar
  negotiation (q-values, fallback, exclusion, HEAD, Range, conditional 304,
  symlink sidecar ignored), a list of malformed and hostile raw requests (Host
  and version rules, TE/CL/Expect, obs-fold, double space,
  raw/encoded/double-encoded/`%2f` traversal, NUL, non-ASCII, relative and
  absolute-form targets, bad escapes), oversized head 431, keep-alive reuse,
  the 1000-request connection cap (`Connection: close` on the 1000th response
  followed by EOF), HTTP/1.0 keep-alive, `Connection: close` EOF, 200
  sequential new connections, a pipelined batch of 8 requests over one
  connection, 40 concurrent connections, and graceful shutdown (`SIGTERM`:
  exit 0 within 5 s, idle keep-alive connection closed, empty stderr). The
  client keeps a per-connection receive buffer, so pipelined responses are
  parsed deterministically regardless of TCP segmentation.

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
| `bazel build //prototype/finito:finito` | up to date (verdict checked when built from the current sources) | 0.15 s |
| `bazel test --test_output=all //prototype/finito_core:finito_core_test` | `PASSED`; `11 passed, 0 failed` | cached (0.17 s) |
| `python3 prototype/tests/test_finito.py <binary>` | `ALL 139 CHECKS PASSED` (exit 0) | ~2 s |

The recorded run rebuilt nothing because the binary was already up to date
from the event-loop/sidecar changes (that rebuild ran the theorem and verdict
checks successfully). Logs: `results/verify.log` and
`results/integration.log`.

Built server binary: `bazel-bin/prototype/finito/finito`, 345,616 bytes, sha256
`958c61d794c45bfd658fa7cf74522e600350f6b7eae03a37fc59488f23be5e2b`.
Copies of the binary and run logs are in `prototype/dist/finito`,
`prototype/results/verify.log` and `prototype/results/integration.log`;
benchmark outputs are in `prototype/results/bench/`.

Unit test names reported by the harness:

```
ok finito_core::tests::finds_the_head_end
ok finito_core::tests::normalizes_paths
ok finito_core::tests::refuses_traversal_and_bad_bytes
ok finito_core::tests::parses_request_heads
ok finito_core::tests::parses_accept_encodings
ok finito_core::tests::refuses_bad_requests
ok finito_core::tests::parses_ranges
ok finito_core::tests::matches_etags
ok finito_core::tests::pushes_http_dates
ok finito_core::tests::maps_content_types
ok finito_core::tests::formats_and_parses_dates
11 passed, 0 failed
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
PASS large bodies (buffered and sendfile paths)
PASS 404 and symlink refusal
PASS 405
PASS malformed and hostile request shapes
PASS precompressed sidecars (br/gzip negotiation, HEAD, Range, 304)
PASS header limit 431
PASS keep-alive reuse
PASS 1000-request connection cap
PASS HTTP/1.0 keep-alive reuse
PASS Connection: close
PASS 200 sequential connections
PASS pipelined requests
PASS 40 concurrent requests
PASS graceful shutdown on SIGTERM
ALL 139 CHECKS PASSED
```

Manual request against the demo container restarted on the new binary
(`curl.exe -i http://127.0.0.1:8080/`, 2026-12-21 08:45 UTC):

```
HTTP/1.1 200 OK
Date: Mon, 21 Dec 2026 08:45:25 GMT
Server: Finito
Content-Type: text/html; charset=utf-8
Content-Length: 249
Accept-Ranges: bytes
ETag: "249-1797829139"
Last-Modified: Mon, 21 Dec 2026 04:58:59 GMT
Cache-Control: public, max-age=60
Vary: Accept-Encoding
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
- The first benchmark pass of the worker-pool round showed RSS staying at
  113.8 MB after the c=1000 sweep and workers over-spawning under
  `Connection: close` churn. Fixed in that round by growing the body buffer
  lazily, counting spawning workers when deciding to grow, keeping at most 32
  idle workers and timing out idle workers after 2 s; the worker pool was then
  replaced by epoll event loops, which removed the c=1000/p99 gap (528k vs
  nginx 417k; p99 4.10 vs 5.13 ms) and the old ~89k single-threaded `ab`
  ceiling (now 297,741 vs nginx 294,734).
- Precompressed `.br`/`.gz` sidecar negotiation added `Request.accept_encoding`
  and `parse_accept_encodings` to `finito_core` (unit test) and 30 integration
  checks (139 total), including q-value precedence, identity fallback, HEAD,
  Range, 304 and symlink-sidecar refusal. The benchmark clients send no
  `Accept-Encoding`, so compression throughput is not benchmarked.
- The verification above is a memory-safety verdict for the two prototype
  crates. It is not a functional-correctness proof, and the limitations in
  "What is verified, and what is not" still apply. The benchmark numbers in
  `PERFORMANCE.md` are loopback prototype measurements, not production claims.
