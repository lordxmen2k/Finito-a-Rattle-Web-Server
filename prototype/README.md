# Finito

Finito is a bounded, verified static-origin HTTP/1.1 server written in
Anthropic's Rattle, built and tested on Linux (x86-64, AVX2) inside Docker.

- **Core library** (`finito_core`): pure request-head parsing, URL path
  normalization, byte ranges, conditional-request ETag/date handling,
  `Accept-Encoding` negotiation, MIME mapping, log timestamp formatting, and
  configuration-file/CLI parsing. No I/O, no foreign function calls.
- **Server binary** (`finito`): an HTTP/1.1 `GET`/`HEAD` file server over
  `std::net`, `std::fs`, `std::io`, `std::sync`, `std::thread` and
  `std::os::linux::{epoll_*, sendfile}`: epoll event loops with nonblocking
  sockets, multiple bind listeners with `EPOLLEXCLUSIVE`, per-connection
  read/write/sendfile state machines and configurable deadlines, precompressed
  `.br`/`.gz` sidecars, validated CLI/config file, access/error logs,
  Prometheus metrics, safe `SIGHUP` reload and graceful signal-driven shutdown.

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
    src/config.rt       pure configuration-file and CLI parsing, validation, unit tests
  finito/
    BUILD.bazel
    proofs/Lib.antt     default proof tactic (solves sendfile's offset proof goal)
    src/main.rt         server: epoll loops, connection state machines, path containment, sendfile, sidecars, responses, setup, reload, shutdown
    src/logging.rt      access/error log formatting, sanitisation and sinks
    src/metrics.rt      Prometheus atomic counters and text exposition
  config/
    finito.conf.example commented sample covering every configuration key
  contrib/
    finito.service      hardened systemd unit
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
  Dockerfile            minimal debian:bookworm-slim runtime image (non-root user)
  release.sh            offline release directory, checksums and VERSION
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
- Request head limit: 16384 bytes by default (`max_head_bytes`, `431` past
  that). Request target limit: 8192 bytes by default (`max_target_bytes`, `414`
  past that). Both are runtime configuration values.
- Keep-alive: default on HTTP/1.1; HTTP/1.0 needs `Connection: keep-alive`;
  `Connection: close` wins over `keep-alive`. At most 1000 requests per
  connection by default (`keepalive_requests`); the limit response carries
  `Connection: close` and the server then closes the connection. Leftover bytes
  after a head are kept, so pipelined requests work.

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
- A directory (with or without a trailing slash) serves its configured index
  file (default `index.html`) if that is a regular file; otherwise `404`. There
  are no redirects and no listings.

Responses

- Every response carries `Server: Finito` when `server_header` is true (the
  default; setting `server_header = false` omits it on all responses, including
  errors, 304, 416 and metrics). Successful responses also carry `Date`,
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

- `loops` epoll event-loop threads (default `min(available_parallelism, 8)`,
  configurable `1..=8`; 4 in the benchmark container) each own an epoll
  descriptor, clones of every configured nonblocking listener and a table of up
  to `max_connections_per_loop` nonblocking connections (default 4096,
  `16..=4096`). Each `bind` line creates a listener; all loops accept from all
  listeners. Listeners are registered with `EPOLLEXCLUSIVE`, so each newly ready
  connection wakes one loop; accepts are capped at 64 per event for fairness.
- Each connection is a small state machine (`Reading` / `Writing`): head/body
  writes resume on partial writes or `EAGAIN` via `EPOLLOUT`, and large bodies
  continue with nonblocking `sendfile`; per-connection input/output `Vec`s are
  reused across keep-alive requests and pipelined data. Per-loop scratch
  buffers hold the path, sidecar path and ETag.
- `TCP_NODELAY` enabled on accepted sockets; deadlines are `read_timeout_ms`
  (default 10 s) for reading a request and `write_timeout_ms` (default 30 s) for
  writing a response, swept every 100 ms (the epoll wait timeout).
- Signals `SIGINT`, `SIGTERM` and `SIGHUP` are subscribed before any thread
  starts. `SIGHUP` reloads configuration and log files (see Reload below).
  `SIGINT`/`SIGTERM` stop accepting, close idle/partial `Reading` connections
  immediately, let in-flight responses finish (forcing `Connection: close` on
  requests processed after the signal), wait up to 2 s for outstanding
  connections, log `shutting down`, then exit with status 0.
- Startup writes an `info listening on <addr> serving <root> (version 0.2.0)`
  line to the error log (stderr by default).

## What is verified, and what is not

Rattle's verdict for a pure Rust-dialect crate covers memory safety (the
absence of undefined behaviour) of that crate and everything it calls, given the
compiler's trusted base. Finito adds explicit bounds (configurable head/target
limits, keep-alive request cap, single range, printable-ASCII path policy) to
keep its own parsing total and simple. Configuration-file and CLI parsing live
in pure `finito_core` and are unit-tested; the server resolves settings,
validates the root, opens logs and binds listeners before spawning threads.

Not covered by the verdict, and out of scope for this prototype:

- The Rattle compiler, its runtime, the standard library's unverified parts, the
  Linux kernel, the CPU, the Bazel/Cargo bootstrap and Docker host.
- Protocol correctness, HTTP conformance beyond the tests below, resource
  exhaustion in general (per-IP limits, slow-client/head-of-line attacks,
  header/body hashing), timing side channels, TLS/HTTPS, HTTP/2 or HTTP/3,
  dynamic (on-the-fly) compression, caching proxy behaviour, privilege dropping,
  daemonisation, IPv6 literal bind support (multiple IPv4 binds are tested; an
  IPv6 literal is accepted syntactically but not exercised by the suite), and
  production hardening in general. TLS/HTTP2/3 are out of scope by owner
  decision (Finito stays FFI-free plain HTTP); Rattle's standard library
  exposes no crypto/TLS primitives. See gap #10 in `CAPABILITIES.md`.
  Precompressed sidecars are supported (see Responses above).
- Operational behaviour (log formats/sinks, metrics counters, reload races
  beyond the integration tests, log rotation, disk-full handling) is covered by
  end-to-end tests, not by a formal refinement proof.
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

The legacy positional arguments are `<root> [bind_addr]`; the defaults are `.`
and `127.0.0.1:8080`. Inside the container the server binds `0.0.0.0:8080` only
because Docker's port publishing reaches the container's loopback-independent
interface; `-p 127.0.0.1:8080:8080` keeps it reachable from the host only.
The mounted content root is read-only and must contain the configured index
file (default `index.html`) to serve a directory. Symlinks anywhere under the
root are refused with `403`, as described above. `docker stop finito` sends
`SIGTERM`, which triggers the graceful shutdown path (stop accepting, drain
outstanding connections up to 2 s, exit 0).

For a configured deployment, pass a config file and validate it first:

```powershell
docker run --rm -v "${PWD}\prototype\config:/etc/finito:ro" `
  --entrypoint /usr/local/bin/finito YOUR_IMAGE --config /etc/finito/finito.conf --check
```

`prototype/Dockerfile` builds a minimal runtime image (Debian bookworm-slim,
numeric non-root user 65534, `/srv/site` content directory, config at
`/etc/finito/finito.conf`). Build it after the binary is copied to
`prototype/dist/finito`:

```powershell
docker build -t finito:local -f prototype/Dockerfile prototype
```

When running from inside the build container instead, the same binary is at
`bazel-bin/prototype/finito/finito` relative to `/work/rattle-repo/rattle`.

## Configuration file

Format: UTF-8 text, one `key = value` entry per line. Blank lines and lines
whose first non-space byte is `#` are ignored. Values are bare tokens or
double-quoted strings with escapes `\\`, `\"`, `\n`, `\t`, `\r`. Integer values
accept `_` separators and binary size suffixes `K`, `M`, `G`, `Ki`, `Mi`, `Gi`
(powers of 1024). Booleans are exactly `true` or `false`. Unknown keys,
duplicate non-repeatable keys, invalid values and out-of-range numbers fail
closed with `line N: message`, exit code 2, and never start the server.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `root` | string | `.` | Document root; must be a directory |
| `bind` | string, repeatable | `127.0.0.1:8080` | Listener address(es); each is bound and cloned into every loop |
| `loops` | integer `1..=8` | `min(available_parallelism, 8)` | Epoll event-loop threads |
| `max_connections_per_loop` | integer `16..=4096` | `4096` | Connection slot cap per loop |
| `read_timeout_ms` | integer `100..=600000` | `10000` | Request-read deadline |
| `write_timeout_ms` | integer `100..=600000` | `30000` | Response-write deadline |
| `keepalive_requests` | integer `1..=1000000` | `1000` | Requests per connection cap |
| `max_head_bytes` | integer `1024..=65536` | `16384` | Request-head limit (431 past it) |
| `max_target_bytes` | integer `256..=16384` | `8192` | Request-target limit (414 past it) |
| `index_file` | string | `index.html` | Directory index filename; no `/` |
| `access_log` | string | empty (off) | Access-log path; `-` means stdout |
| `error_log` | string | empty (stderr) | Error-log path; `-` means stderr |
| `log_format` | `combined` or `common` | `combined` | Access-log format |
| `metrics_path` | string | empty (off) | Prometheus metrics path; must start with `/` |
| `server_header` | boolean | `true` | Send `Server: Finito`; false omits it |

`prototype/config/finito.conf.example` is a commented sample covering every key.

## CLI

```
finito [--config PATH] [--root PATH] [--bind ADDR]... [--loops N]
       [--check] [--version] [--help] [ROOT [BIND_ADDR]]
```

- Precedence: explicit CLI flags > positional legacy arguments > config file >
  built-in defaults. Positional arguments and `--config` may be combined.
- `--config PATH` loads and validates the file; unreadable or invalid config is
  a startup error with exit code 2 and a stderr message.
- `--check` validates CLI, config, ranges and root directory existence, prints
  `config ok` and exits 0 without binding a socket.
- `--help` prints usage to stdout and exits 0. `--version` prints
  `Finito 0.2.0` and exits 0. Neither starts the server.
- Unknown options, missing values, invalid values and extra positional
  arguments exit with status 2 and a stderr message.

## Logging

- **Access log** (enabled when `access_log` is non-empty): one line per
  request. `combined` format:
  `remote - - [DD/Mon/YYYY:HH:MM:SS +0000] "METHOD TARGET HTTP/1.x" STATUS BYTES "Referer" "User-Agent"`.
  `common` omits the last two quoted fields. Missing headers log as `-`.
  Control bytes, DEL and `"` in log fields are replaced defensively so one
  record stays on one line. `-` path means stdout.
- **Error log** (stderr by default, or `error_log` path; `-` also means stderr):
  `YYYY-MM-DDTHH:MM:SSZ level message` lines for startup, config reload
  outcomes, bind/listener errors and shutdown. No per-connection error spam.
- Log files are opened append+create; writes are serialised by a mutex. A
  failed file write is reported once to stderr and that sink is disabled until
  a successful reload. Disabled access logging does no I/O or formatting.

## Metrics

When `metrics_path` is non-empty, a `GET` or `HEAD` whose target path equals it
(query ignored) is answered internally with `200 OK`,
`Content-Type: text/plain; version=0.0.4; charset=utf-8`, `Cache-Control:
no-store`, and Prometheus text exposition containing, in order:

```
finito_requests_total
finito_responses_2xx_total
finito_responses_3xx_total
finito_responses_4xx_total
finito_responses_5xx_total
finito_bytes_sent_total
finito_connections_accepted_total
finito_connections_active
finito_config_reloads_total
finito_uptime_seconds
```

Counters are lock-free atomics in `Shared`. The metrics path takes precedence
over filesystem lookup; `HEAD` sends headers only; range/conditional headers are
ignored. The snapshot excludes the metrics request itself. Like any path, it is
only reachable on the configured listener(s).

## Reload

`SIGHUP` reparses the same CLI arguments and `--config` file. It validates the
new settings, rejects changes to `bind`, `loops` or
`max_connections_per_loop` (`error config reload requires restart`), opens the
new log files, then atomically swaps the runtime configuration and logs and
increments `finito_config_reloads_total`. Failures (unreadable/invalid config,
log open failure, immutable change) are logged and the old configuration and
logs stay active; the server keeps serving. `SIGHUP` never triggers shutdown.
When no config file is used, reload re-applies the effective CLI/default
settings and reopens logs. `SIGINT`/`SIGTERM` still perform graceful shutdown.

## Packaging

- `prototype/Dockerfile` — minimal runtime image from `dist/finito`.
- `prototype/contrib/finito.service` — systemd unit with `ExecStart` on
  `/etc/finito/finito.conf`, `ExecReload=/bin/kill -HUP $MAINPID`,
  `Restart=on-failure` and hardening directives.
- `prototype/release.sh` — `bash prototype/release.sh [OUTPUT_DIR]` copies the
  binary, sample config, unit file, README and PERFORMANCE, writes `VERSION`
  and `SHA256SUMS`; it fails if `prototype/dist/finito` is missing and needs no
  network access.

## Performance

Benchmarked on 2026-12-21 (UTC) against nginx 1.24.0, Caddy 2.11.9 and
lighttpd 1.4.74 on loopback in the build container (server pinned to 4 CPUs
and all load generators to 4 other CPUs, 100 keep-alive connections, warm page
cache, 2 s warmup then 3 x 5 s runs, median reported). Full method, tables,
CPU/RSS samples and caveats: [`PERFORMANCE.md`](PERFORMANCE.md); raw logs in
`results/bench/raw/`.

- Keep-alive, median requests/sec at c=100: **Finito 465,723 (1 KiB, 114% of
  nginx), 208,345 (64 KiB, 92%), 26,498 (1 MiB, 90%) and 3,790 (8 MiB,
  107%)**; nginx 406,740 / 227,075 / 29,374 / 3,536; lighttpd 151,217 /
  107,434 / 14,671 / 2,219; Caddy 89,497 / 49,360 / 6,486 / 870. Finito also
  leads at c=1 (28,508 vs nginx 25,690; lighttpd leads c=1 at 31,121), c=16
  (277,597 vs 261,226) and c=1000 (502,361 vs 407,870; p99 4.86 ms vs
  4.85 ms, 20.9 vs 21.7 MB RSS, 302 wrk timeouts vs none).
- `Connection: close`, 1 KiB: Finito 144,153 req/s — 95% of nginx (151,790),
  ahead of lighttpd (80,593) and Caddy (60,312).
- Additional workloads: Range 474,164 (120% of nginx), If-None-Match 503,208
  (101%), HEAD 1m 415,213 via compiled `load_client.c` (107%), mixed paths
  140,312 (102%, p99 1.43 ms vs nginx 37.08 ms). HTTP/1.0 via `ab`: Finito
  253,335 vs nginx 257,266 (lighttpd 283,959; client-limited and noisy across
  runs); HTTP/1.0 via multi-threaded `load_client.c`: 368,732 vs 315,768
  (117%). Cold-cache GET (`posix_fadvise`, 11 iterations, best-effort guest
  page cache): lowest TTFB (0.07 ms for 1 MiB, 0.11 ms for 8 MiB) but slower
  median total than nginx and lighttpd on 1 MiB (0.79 ms vs lighttpd 0.65,
  nginx 0.73; Caddy 1.23) and the slowest 8 MiB total (5.39 ms vs Caddy 4.85,
  lighttpd 4.90, nginx 4.97). Precompressed `.br`/`.gz` sidecars are implemented
  and tested but have no benchmark row (clients send no `Accept-Encoding`).
  TLS/HTTP/2/HTTP/3 rows do not exist by design: Finito stays FFI-free plain
  HTTP/1.1 (owner decision; Rattle's std has no crypto/TLS primitives). Results
  are loopback prototype measurements on WSL2, not production claims.

## Capabilities and gaps

[`CAPABILITIES.md`](CAPABILITIES.md) tracks Finito against nginx, Caddy and
lighttpd across protocols, HTTP semantics, performance model, operations,
security and integrations, with observed probe results
(`results/bench/probe.md`) and a prioritised backlog. Headline gaps:

- **Closed (P0 items 1, 2, 3, 4, 5 and part of P1 #9):** epoll event loops +
  graceful shutdown, multi-loop shared-listener accepting with
  `EPOLLEXCLUSIVE`, `sendfile` body path, reused per-loop/per-connection
  buffers, `.br`/`.gz` sidecar negotiation, configuration file + validated CLI,
  access/error logs, Prometheus metrics endpoint, safe `SIGHUP` reload, and
  packaging (sample config, Dockerfile, systemd unit, release script).
- **P1:** `If-Match` / `If-Unmodified-Since` / `If-Range` / multi-range
  correctness, directory redirect/listing/error pages, configurable MIME/cache/
  security headers, dynamic (on-the-fly) compression (std has no compressor),
  Unix sockets and virtual hosts. IPv6 literal binds are accepted syntactically
  but not exercised by the suite; multiple IPv4 binds are supported. TLS/HTTP2/3
  are out of scope by decision: Finito stays FFI-free plain HTTP (see
  `CAPABILITIES.md` #10).
- **Out of scope (recommended):** reverse proxy, FastCGI/CGI, WebDAV, SSI and
  automatic ACME; keeping these out protects the small proved codebase.

## Tests

- `finito_core` unit tests (17 tests): 12 HTTP tests in `src/lib.rt` (head-end
  search, path normalization, traversal and bad-byte refusal, request parsing
  including log metadata, bad requests, ranges, ETags, dates, Accept-Encoding,
  MIME, conditional/date helpers) and 5 in `src/config.rt` (complete config,
  quoted values/comments, malformed lines, CLI precedence, defaults/ranges).
- `tests/test_finito.py`: raw-socket end-to-end suite (173 checks) against the
  built binary. Covers 200 headers (including `Server: Finito`), query strings,
  directory indexes, MIME, HEAD, ETag 304, If-Modified-Since and precedence,
  ranges (206/416/clamped/suffix/open-ended/multi-range/empty), large bodies
  through the 64 KiB buffered/`sendfile` boundary, 404, symlink refusal, 405
  with Allow, precompressed `.br`/`.gz` sidecar negotiation (q-values,
  fallback, exclusion, HEAD, Range, conditional 304, symlink sidecar ignored),
  malformed and hostile raw requests, oversized head 431, keep-alive reuse, the
  1000-request connection cap, HTTP/1.0 keep-alive, `Connection: close` EOF,
  200 sequential new connections, pipelined batch of 8 requests, 40 concurrent
  connections, CLI (`--help`, `--version`, unknown flag, `--check` valid/invalid
  config), config-file root/index/server-header toggle, two simultaneous bind
  listeners, combined and common access logs with referer/user-agent, error log
  startup/shutdown lines, Prometheus metrics values and `HEAD /metrics`, and
  `SIGHUP` reload (root swap, reload counter, invalid config retained, bind
  change rejected, unchanged reload), plus graceful shutdown (`SIGTERM`: exit 0
  within 5 s, idle keep-alive connection closed, error-log shutdown line). The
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
| `bazel test --test_output=all //prototype/finito_core:finito_core_test` | `PASSED`; `17 passed, 0 failed` | cached (0.17 s) |
| `python3 prototype/tests/test_finito.py <binary>` | `ALL 173 CHECKS PASSED` (exit 0) | ~3 s |

The recorded Phase A run rebuilt both crates and re-ran the theorem and verdict
checks successfully. Logs: `results/verify.log` and
`results/integration.log`.

Built server binary: `bazel-bin/prototype/finito/finito`, 444,584 bytes, sha256
`a07ffee19a099ff5dc29df48492881ca2957e2712abcaf0d0fd1ef2c41c8ee67`.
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
ok finito_core::tests::parses_request_metadata_for_logs
ok finito_core::tests::maps_content_types
ok finito_core::tests::formats_and_parses_dates
ok finito_core::config::tests::parses_a_complete_config
ok finito_core::config::tests::parses_quoted_values_and_comments
ok finito_core::config::tests::rejects_malformed_lines
ok finito_core::config::tests::parses_cli_and_precedence
ok finito_core::config::tests::resolves_defaults_and_ranges
17 passed, 0 failed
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
PASS CLI and config file
PASS access and error logs
PASS metrics endpoint
PASS SIGHUP reload
PASS graceful shutdown on SIGTERM
ALL 173 CHECKS PASSED
```

Manual request against the demo container restarted on the new binary
(`curl.exe -i http://127.0.0.1:8080/`, 2026-12-21 15:28 UTC):

```
HTTP/1.1 200 OK
Date: Mon, 21 Dec 2026 15:28:56 GMT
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

and the server's startup line in the error log (stderr by default):

```
2026-12-21T15:28:55Z info listening on 0.0.0.0:8080 serving /site (version 0.2.0)
```

### Notes from the build

- Phase A (operations shell) added pure config/CLI parsing in
  `finito_core/src/config.rt`, runtime `Arc`-swapped configuration, multiple
  bind listeners, access/error logging, Prometheus metrics, `SIGHUP` reload and
  packaging. The integration suite grew from 139 to 173 checks and the unit
  suite from 11 to 17; both crates still pass Rattle's theorem/verdict checks
  with no `extern` block.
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
  replaced by epoll event loops, which removed the old c=1000/p99 gap
  (current campaign: 502,361 vs nginx 407,870; p99 4.86 vs 4.85 ms, 302 wrk
  timeouts on Finito vs none) and the old ~89k single-threaded `ab` ceiling
  (now at parity: 253,335 vs nginx 257,266 medians, client-limited and noisy).
- Precompressed `.br`/`.gz` sidecar negotiation added `Request.accept_encoding`
  and `parse_accept_encodings` to `finito_core` (unit test) and 30 integration
  checks (139 at that round; 173 in the current suite), including q-value
  precedence, identity fallback, HEAD, Range, 304 and symlink-sidecar refusal.
  The benchmark clients send no `Accept-Encoding`, so compression throughput is
  not benchmarked.
- The verification above is a memory-safety verdict for the two prototype
  crates. It is not a functional-correctness proof, and the limitations in
  "What is verified, and what is not" still apply. The benchmark numbers in
  `PERFORMANCE.md` are loopback prototype measurements, not production claims.
