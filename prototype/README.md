# Finito

Finito is a bounded, verified static-origin HTTP/1.1 server written in
Anthropic's Rattle, built and tested on Linux (x86-64, AVX2) inside Docker.

- **Core library** (`finito_core`): pure request-head parsing, URL path
  normalization, byte ranges, conditional-request ETag/date handling and MIME
  mapping. No I/O, no foreign function calls.
- **Server binary** (`finito`): a thread-per-connection HTTP/1.1 `GET`/`HEAD`
  file server over `std::net`, `std::fs`, `std::io` and `std::thread`.

Both crates are `#![dialect(Rust)]`, the Rattle dialect whose memory safety is
proved automatically, and neither crate declares any `extern` block. The intended
claim is therefore the one Rattle can make on its own: no undefined behaviour in
this code, for the inputs the code admits, with no FFI in the data path.

## Layout

```
prototype/
  finito_core/
    BUILD.bazel
    src/lib.rt          HTTP/1.1 parsing, path policy, ranges, ETags, dates, MIME, unit tests
  finito/
    BUILD.bazel
    src/main.rt         server: accept loop, path containment, file streaming, responses
  tests/
    test_finito.py      raw-socket end-to-end suite (Python 3 stdlib only)
  demo/
    index.html, style.css   sample site for the Run section
  dist/
    finito              verified Linux x86-64 binary
  results/
    verify.log, integration.log   logs from the recorded run
  verify.sh             driver: query, build, test, integration, all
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
  connection. Leftover bytes after a head are kept, so pipelined requests work.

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
- Responses are never chunked; the body is read from the file in 64 KiB chunks
  and written with `TcpStream::write_all`. No `sendfile` is used.

Connection handling

- One detached thread per accepted connection; `TCP_NODELAY` enabled; 10 s read
  timeout, 30 s write timeout.
- A failed accept sleeps 10 ms before retrying.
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
  exhaustion (unbounded thread creation, slow clients, header/body hashing),
  timing side channels, TLS/HTTPS, HTTP/2 or HTTP/3, compression, caching proxy
  behaviour, logging, configuration, privilege dropping, daemonisation,
  `sendfile`/`io_uring`, IPv6 dual-stack, and production hardening in general.
- There are no performance claims. Finito has not been benchmarked against
  nginx, Caddy or any other server.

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
described above.

When running from inside the build container instead, the same binary is at
`bazel-bin/prototype/finito/finito` relative to `/work/rattle-repo/rattle`.

## Tests

- `src/lib.rt` `#[cfg(test)] mod tests` (9 tests): head-end search, path
  normalization, traversal and bad-byte refusal, request parsing (keep-alive,
  Host, conditionals), bad requests (missing Host, method, version, transfer
  encoding, content length, obs-fold, duplicate Host, Expect, double space),
  ranges, ETags, MIME mapping, HTTP date format/parse round-trip.
- `tests/test_finito.py`: raw-socket end-to-end suite against the built binary.
  Covers 200 headers (including `Server: Finito`), query strings, directory
  indexes, MIME, HEAD, ETag 304, If-Modified-Since and precedence, ranges
  (206/416/clamped/suffix/open-ended/multi-range/empty), 404, symlink refusal,
  405 with Allow, a list of malformed and hostile raw requests (Host and version
  rules, TE/CL/Expect, obs-fold, double space, raw/encoded/double-encoded/`%2f`
  traversal, NUL, non-ASCII, relative and absolute-form targets, bad escapes),
  oversized head 431, keep-alive reuse, HTTP/1.0 keep-alive, `Connection: close`
  EOF, a pipelined batch of 8 requests over one connection, and 40 concurrent
  connections. The client keeps a per-connection receive buffer, so pipelined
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
| `bazel build //prototype/finito_core:finito_core` | `Build completed successfully`, 7 actions; theorem and typing checks executed | 2.5 s |
| `bazel build //prototype/finito:finito` | `Build completed successfully`, 4 actions; the verdict check for this binary passed | 1.5 s |
| `bazel test --test_output=all //prototype/finito_core:finito_core_test` | `PASSED`; `9 passed, 0 failed` | 2.5 s |
| `python3 prototype/tests/test_finito.py <binary>` | `ALL 83 CHECKS PASSED` (exit 0) | ~0.05 s |

The first non-cached build after the rename took 5.4 s for the core library
(9 actions) and 5.5 s for the binary; the standard library's theorem checks
were already cached from the earlier full build (148 s after switching to
the final compiler). The integration suite was also run 10 consecutive times
after the buffered-client fix; all 10 runs ended with `ALL 83 CHECKS PASSED`.

Built server binary: `bazel-bin/prototype/finito/finito`, 316,336 bytes, sha256
`63bff6c9305b59e16a8e2bc4460d5d87b2494213c5f7500f9b4194aae749183a`.
Copies of the binary and run logs are in `prototype/dist/finito`,
`prototype/results/verify.log` and `prototype/results/integration.log`.

Unit test names reported by the harness:

```
ok finito_core::tests::finds_the_head_end
ok finito_core::tests::normalizes_paths
ok finito_core::tests::refuses_traversal_and_bad_bytes
ok finito_core::tests::parses_request_heads
ok finito_core::tests::refuses_bad_requests
ok finito_core::tests::parses_ranges
ok finito_core::tests::matches_etags
ok finito_core::tests::maps_content_types
ok finito_core::tests::formats_and_parses_dates
9 passed, 0 failed
```

Manual request against the built binary serving the demo site
(`curl.exe -i http://127.0.0.1:8080/`):

```
HTTP/1.1 200 OK
Date: Mon, 21 Dec 2026 05:03:43 GMT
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
- The verification above is a memory-safety verdict for the two prototype
  crates. It is not a functional-correctness proof, and the limitations in
  "What is verified, and what is not" still apply. No performance measurements
  were taken.
