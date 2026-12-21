# Finito capabilities: comparison and gap backlog

Status date: 2026-12-21. Comparison servers: **nginx 1.24.0 (Ubuntu build)**,
**Caddy 2.11.9**, **lighttpd 1.4.74 (Ubuntu package)**. Finito column describes
the verified prototype in `prototype/finito/` and `prototype/finito_core/`.

This is a living matrix. When a gap is closed, change its status and add the
test or probe that proves it.

## How to read the statuses

- ✅ supported in the shipped binary/module (configuration may be required)
- ⚠️ partial, limited, or not verified in this environment
- ❌ not supported in the version tested
- — not evaluated / not applicable

Evidence for competitor columns comes from the installed artifacts, not
memory: `nginx -V` (compiled modules), `caddy list-modules` and `caddy adapt`
(Caddyfile acceptance), `lighttpd -V`, the lighttpd package file list and
binary strings, plus config parse tests for individual directives. Behavioural
evidence comes from the raw probe run in
[`../results/bench/probe.md`](../results/bench/probe.md) (JSON alongside it),
produced by `bench/probe.py` against the same shared fixture and configs used
for the benchmark. Probe results are **default-config observations**; a ✅ in
the matrix does not mean the feature was enabled in the benchmark config.

## Capability matrix

### Protocols and transport

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| HTTP/1.0 | ✅ | ✅ | ✅ | ✅ |
| HTTP/1.1 | ✅ | ✅ | ✅ | ✅ |
| Keep-alive (HTTP/1.1 default, HTTP/1.0 opt-in) | ✅ | ✅ | ✅ | ✅ |
| HTTP pipelining | ✅ | ✅ | ✅ | ✅ |
| HTTP/2 | ❌ | ✅ (http_v2_module; TLS) | ✅ | ✅ (mod_h2.so) |
| HTTP/3 / QUIC | ❌ | ❌ (not in 1.24.0 build) | ✅ (built-in; TLS) | ❌ (no H3 module in this build) |
| TLS / HTTPS | ❌ | ✅ (OpenSSL 3.0.13) | ✅ | ✅ (mod_openssl.so) |
| Automatic TLS (ACME) | ❌ | ❌ (external client) | ✅ (built-in) | ❌ (external client) |
| IPv6 | ⚠️ IPv6 literal accepted syntactically, not exercised; multiple IPv4 binds tested | ✅ | ✅ | ✅ |
| Unix domain sockets | ❌ | ✅ | ✅ | ✅ |
| Multiple listening addresses | ✅ repeatable `bind`; every listener cloned into every loop | ✅ | ✅ | ✅ |
| Virtual hosts (name-based routing) | ❌ (one root) | ✅ | ✅ | ✅ (mod_evhost / mod_simple_vhost) |
| Strict request-head limits | ✅ configurable `max_head_bytes` (1024..65536, default 16 KiB) and `max_target_bytes` (256..16384, default 8 KiB) | ✅ configurable | ✅ configurable | ✅ configurable |
| Configurable timeouts | ✅ `read_timeout_ms` / `write_timeout_ms` (100..600000, defaults 10 s / 30 s) | ✅ | ✅ | ✅ |
| Configurable per-IP rate / connection limits | ❌ | ✅ (limit_req / limit_conn) | ❌ standard build (plugin) | ⚠️ global `server.max-connections` only |

### Static file serving and HTTP semantics

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| GET / HEAD | ✅ | ✅ | ✅ | ✅ |
| Other methods rejected | ✅ 405 + `Allow: GET, HEAD` | ✅ 405 | ✅ 405 + Allow | ⚠️ OPTIONS 200 with Allow; POST 411 |
| Configurable method policy | ❌ | ✅ | ✅ | ✅ |
| `If-None-Match` / `If-Modified-Since` (304) | ✅ | ✅ | ✅ | ✅ |
| `If-Match` / `If-Unmodified-Since` (412) | ❌ ignored | ✅ 412 | ✅ 412 | ❌ ignored |
| `If-Range` | ❌ ignored | ✅ | ✅ | ✅ |
| Single byte range (open, suffix, clamp, 416) | ✅ | ✅ | ✅ | ✅ (416 lacks Content-Range in probe) |
| Multi-range / multipart byteranges | ❌ ignored → 200 full | ✅ 206 multipart | ✅ 206 multipart | ⚠️ 206 single merged range (probe) |
| ETag + Last-Modified validators | ✅ (strong `"len-mtime"`) | ✅ | ✅ | ✅ |
| Cache-Control / Expires / custom headers | ❌ fixed `public, max-age=60` | ✅ (add_header, expires) | ✅ (header) | ✅ (mod_expire, mod_setenv) |
| Configurable MIME map | ❌ fixed table | ✅ | ✅ | ✅ |
| Directory index (`index.html`) | ✅ | ✅ | ✅ | ✅ |
| Configurable index file names | ✅ `index_file` (default `index.html`) | ✅ | ✅ | ✅ |
| Directory trailing-slash redirect | ❌ (`/sub` and `/sub/` both 200) | ✅ 301 | ✅ 308 | ✅ 301 |
| Directory listing / autoindex | ❌ | ✅ (autoindex) | ⚠️ optional `browse` | ✅ (mod_dirlisting) |
| Custom error pages | ❌ empty bodies | ✅ (error_page) | ✅ (error handler) | ✅ (server.errorfile-prefix) |
| Symlinks under the root served | ❌ always 403 (by design) | ✅ (default; `disable_symlinks` available) | ✅ | ✅ |
| Path traversal refused | ✅ 400 (raw and percent-encoded `..`) | ✅ 400 | ✅ 404 (normalized/refused) | ✅ 404 (normalized/refused) |
| Non-ASCII / UTF-8 paths | ❌ 400 (printable-ASCII policy) | ✅ | ✅ | ✅ |
| `//` path normalization | ✅ 200 | ✅ 200 | ✅ 200 | ✅ 200 |
| On-the-fly gzip | ❌ (no compressor in std) | ✅ | ✅ | ✅ |
| On-the-fly zstd | ❌ | ❌ (third-party module) | ✅ | ✅ |
| On-the-fly brotli | ❌ | ❌ (third-party module) | ❌ (third-party plugin) | ✅ |
| Precompressed sidecar files | ✅ `.br` / `.gz` via `Accept-Encoding` (q-values, fallback, `Vary`, representation ETag/Length/Range/HEAD/304; sidecar symlinks ignored) | ✅ (`gzip_static`; `.gz`) | ✅ (`precompressed gzip zstd`) | — not evaluated |
| SSI / server-side templates | ❌ | ✅ (ssi) | ✅ (templates) | ✅ (mod_ssi) |
| WebDAV | ❌ | ✅ (http_dav_module) | ❌ standard | ❌ (no WebDAV module in package) |

### Architecture and performance

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Event-driven I/O | ✅ epoll event loops with nonblocking sockets; per-connection read/write/sendfile state machine and deadlines | ✅ epoll | ✅ Go netpoller | ✅ epoll |
| Zero-copy file transfer (`sendfile`) | ✅ `sendfile` for bodies > 64 KiB; head + ≤ 64 KiB body written together in one contiguous buffer write | ✅ (sendfile on) | ✅ (Go sendfile path on plain HTTP) | ✅ (linux-sendfile) |
| Multi-core serving model | ✅ `loops` epoll loops (default `min(available_parallelism, 8)`, 1..8; 4 in the benchmark container), each cloning every configured nonblocking listener via `EPOLLEXCLUSIVE`; accept batches bounded for fairness | ✅ worker processes | ✅ goroutines | ⚠️ single event-loop process |
| Bounded connection count / timeouts | ✅ configurable `max_connections_per_loop` (16..4096, default 4096), 100 ms epoll timeout, configurable read/write deadlines (defaults 10 s / 30 s), idle/partial connections closed on shutdown | ✅ | ✅ | ✅ (max connections) |
| Preallocated response buffers | ✅ per-loop reusable Scratch strings/ETag; per-connection input/output `Vec`s reused across keep-alive requests and pipelining | ✅ | ✅ | ✅ |
| Measured keep-alive throughput vs nginx | See `PERFORMANCE.md`: above nginx at 1 KiB (114%), c=1 (111%), c=16 (106%), c=1000 (123%), 8 MiB (107%), HEAD (107%), Range (120%), If-None-Match (101%), mixed paths (102%) and HTTP/1.0 `load_client` (117%); 92% at 64 KiB, 90% at 1 MiB; `ab` parity (98%, client-limited) | 100% (baseline) | far below | far below |
| Measured `Connection: close` throughput vs nginx | See `PERFORMANCE.md`: 144,153 vs 151,790 req/s (95%), event-loop accept and writes | 100% (baseline) | below | below |

See [`PERFORMANCE.md`](PERFORMANCE.md) for method, tables and caveats.

### Operations

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Configuration file | ✅ strict line format, 15 keys, defaults/ranges/duplicates/unknown keys fail closed with `line N:` messages | ✅ | ✅ (Caddyfile / JSON / admin API) | ✅ |
| Graceful configuration reload | ✅ `SIGHUP` reparses config, rejects `bind`/`loops`/`max_connections_per_loop` changes with restart error, atomically swaps config and reopened logs, logs `config reloaded`/failure, increments counter | ✅ | ✅ (reload / admin API) | — not verified |
| Graceful shutdown / connection drain | ✅ `SIGTERM`/`SIGINT`: stop accepting, drain in-flight work up to 2 s, idle keep-alive connections close; `SIGHUP` reloads instead | ✅ | ✅ | — not verified |
| Access log | ✅ combined/common, stdout via `-` or append file, sanitised fields | ✅ | ✅ (`log` directive) | ✅ (mod_accesslog) |
| Error / diagnostic log | ✅ timestamped `YYYY-MM-DDTHH:MM:SSZ level message` on stderr (`-`) or append file; startup/reload/shutdown events | ✅ | ✅ | ✅ |
| Metrics endpoint | ✅ configurable `metrics_path`, Prometheus text counters, HEAD, no-store (no histograms) | ⚠️ stub_status (basic) | ✅ (metrics handler + admin API) | ⚠️ mod_status (basic) |
| Daemonization | ❌ foreground only | ✅ | ❌ foreground-first (service manager) | ✅ |
| Privilege drop | ❌ no built-in drop; unit/image run as non-root service user | ✅ (master root → worker user) | ❌ built-in (run as service user) | ✅ (`server.username` / `groupname`) |
| systemd service integration | ✅ `contrib/finito.service` with `ExecReload` and hardening directives | ✅ (package unit) | ✅ (service docs/package) | ✅ (package unit) |
| Official container image | ⚠️ minimal `Dockerfile` provided; no published image | ✅ | ✅ | ✅ |
| Distribution packaging | ⚠️ binary, Dockerfile, systemd unit and offline `release.sh` with SHA256SUMS; no distro package yet | ✅ apt etc. | ✅ binaries / apt / containers | ✅ apt / containers |

### Security and assurance

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Memory-safety verdict from a formal compiler proof | ✅ both crates proved by Rattle | ❌ | ❌ (Go GC, not formally verified) | ❌ |
| FFI-free data path | ✅ no `extern` block | ❌ | ❌ (runtime) | ❌ |
| HTTP Basic auth | ❌ | ✅ (auth_basic) | ✅ (http_basic) | ✅ (mod_auth + mod_authn_file) |
| IP allow/deny | ❌ | ✅ (allow / deny) | ✅ (client_ip matcher) | ✅ (mod_access) |
| Security headers (HSTS, CORS, etc.) | ❌ fixed response headers | ✅ (add_header) | ✅ (header) | ✅ (mod_setenv) |
| TLS protocol / cipher configuration | ❌ no TLS | ✅ | ✅ | ✅ |

### Integration and extensibility

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Reverse proxy | ❌ | ✅ | ✅ | ✅ (mod_proxy) |
| FastCGI / uWSGI / SCGI | ❌ | ✅ | ✅ (fastcgi transport) | ✅ (mod_fastcgi / mod_scgi built in) |
| CGI | ❌ | ❌ (needs fcgiwrap) | ❌ standard | ✅ (mod_cgi) |
| WebSocket proxy | ❌ | ✅ | ✅ | ✅ (mod_wstunnel) |
| Third-party module / plugin ecosystem | ❌ | ✅ | ✅ (xcaddy plugins) | ✅ |

## Probe highlights (actual observations)

Full table: [`../results/bench/probe.md`](../results/bench/probe.md). Rows
where the servers differ, copied verbatim from that run:

| Probe | Finito | nginx | Caddy | lighttpd |
|---|---|---|---|---|
| `GET /sub` (dir, no slash) | 200 | 301 → `/sub/` | 308 → `/sub/` | 301 → `/sub/` |
| `GET /empty/` (no index) | 404 | 403 | 404 | 403 |
| `GET /link-inside.bin` | 403 | 200 | 200 | 200 |
| `GET /link-outside.bin` | 403 | 200 | 200 | 200 |
| Multi-range `0-9,20-29` | 200 full (1024 B) | 206 multipart | 206 multipart | 206 single 0-29 range (30 B) |
| Range + `If-Range` wrong | 206 (ignores header) | 200 full | 200 full | 200 full |
| `If-Match` wrong | 200 (ignores) | 412 | 412 | 200 (ignores) |
| `If-Unmodified-Since` old | 200 (ignores) | 412 | 412 | 200 (ignores) |
| `POST /1k.bin` | 405 + Allow | 405 | 405 + Allow | 411 |
| `OPTIONS /1k.bin` | 405 + Allow | 405 | 405 + Allow | 200 + Allow |
| 20 KB header | 431 | 400 | 200 | 431 |
| 10 KB target | 414 | 414 | 400 | 431 |
| `GET /../etc/passwd` | 400 | 400 | 404 | 404 |

What stands out:

- **Finito matches nginx on the strict HTTP/1.1 core** (keep-alive, pipelining,
  conditional GET, single ranges, Host enforcement, traversal refusal) and
  differs deliberately on path policy (printable ASCII only, no symlinks
  anywhere, no directory redirects, no URL decoding beyond one pass).
- **Finito is behind on conditional/range completeness**: `If-Match`,
  `If-Unmodified-Since`, `If-Range` and multi-range are unimplemented and
  silently ignored where the RFC expects action. nginx and Caddy implement all
  four; lighttpd implements `If-Range` and multi-range only partially.
- **Header-limit behaviour is the strictest of the four** (431 at 20 KB,
  414 at 10 KB target) but the numbers are not configurable.
- **Symlink refusal is unique to Finito** (all four refusals are intentional
  security choices, but only Finito refuses links inside the root too).

## Gap backlog: what Finito is missing and what to build

Ordered by what most limits the prototype as a deployable static-origin
server. Status of every item is currently **open** unless noted.

### P0 — required for a credible deployment

1. **Connection handling and graceful lifecycle.** ✅ **Closed (2026-12-21).**
   - Event-driven rewrite: `min(available_parallelism, 8)` epoll loops
     (4 in the benchmark container) own nonblocking sockets; each loop shares
     a cloned nonblocking listener registered with `EPOLLEXCLUSIVE`, accepts
     in bounded batches, and drives per-connection Reading/Writing state
     machines (head/body write, then `sendfile` with `EPOLLOUT` on `EAGAIN`).
   - Connection limits: 4096 per loop; idle/partial Reading connections are
     closed on shutdown, in-flight responses finish, and `SIGTERM`/`SIGINT`/
     `SIGHUP` produce exit 0 within the 2 s drain window. Timeouts are a 10 s
     read deadline and 30 s write deadline swept every 100 ms.
   - `TcpListener::set_nonblocking`, `epoll_create1`, `epoll_wait`,
     `epoll_ctl_{add,del,mod}` and `setsockopt_reuseport` are exposed by
     Rattle's safe std. Finito uses the shared listener with `EPOLLEXCLUSIVE`
     rather than one `SO_REUSEPORT` socket per loop; the measured c=1000 and
     `Connection: close` rows in `PERFORMANCE.md` show this already leads at
     c=1000 (123%) and reaches 95% on `Connection: close`, so separate pre-bind
     listeners were not needed.
   - Evidence: integration suite (`graceful shutdown on SIGTERM`, 1000-request
     connection cap, HTTP/1.0 keep-alive, 200 sequential new connections, 40
     concurrent requests, 8-request pipelining) and `PERFORMANCE.md`.
2. **Body fast path: `sendfile`/`splice`/`io_uring` or at least `writev`.** ✅
   **Closed (2026-12-21).**
   - Bodies ≤ 64 KiB are assembled into the connection's output buffer (head
     followed by file bytes) and written with one nonblocking write; partial
     writes resume on `EPOLLOUT`.
   - Bodies > 64 KiB write the head then stream the file with
     `std::os::linux::sendfile` (chunked at 1 GiB, `EINTR` retried, `EAGAIN`
     arms `EPOLLOUT`). `splice`/`io_uring` are not exposed as safe std APIs.
   - Evidence: integration tests at the 64 KiB boundary (`boundary.bin` 65536
     bytes, `boundary_plus.bin` 65537 bytes, 200 KB `big.bin` full/range/HEAD)
     and the 1 MiB / 8 MiB rows in `PERFORMANCE.md`.
3. **Configuration file and validated CLI.** ✅ **Closed (2026-12-21) for the
   operations shell.**
   - Pure `finito_core/src/config.rt` parses the line-based config format and
     CLI flags with strict validation, defaults, ranges, quoted escapes and
     `line N:` errors; `config/finito.conf.example` covers every key.
   - Server supports `--config`, `--root`, repeatable `--bind`, `--loops`,
     `--check`, `--version`, `--help` and legacy positional arguments, plus
     runtime head/target limits, timeouts, keep-alive cap, index file, logging,
     metrics and header toggle. MIME map, cache headers and error pages remain
     P1 (#7/#8).
   - Evidence: 5 config unit tests (`parses_a_complete_config`,
     `parses_quoted_values_and_comments`, `rejects_malformed_lines`,
     `parses_cli_and_precedence`, `resolves_defaults_and_ranges`) and the
     `CLI and config file` integration checks.
4. **Logging and observability.** ✅ **Closed (2026-12-21).**
   - Access log (`combined`/`common`, timestamped CLF, referer/UA, sanitised
     fields) and error log (`ISO8601Z` level message) with file or
     stdout/stderr sinks; failed writes disable the sink without crashing.
   - Prometheus text endpoint (`metrics_path`) with requests, 2xx/3xx/4xx/5xx,
     bytes, accepted/active connections, reloads and uptime; atomic counters.
   - Evidence: `PASS access and error logs`, `PASS metrics endpoint` and 15
     associated integration checks.
5. **Preallocated response buffer / fewer allocations.** ✅ **Closed
   (2026-12-21).**
   - Reusable relative-path/path/sidecar strings and ETag live in a per-loop
     `Scratch`; each connection reuses its request input and response output
     `Vec`s across keep-alive requests and pipelining. Dates are appended by
     `push_http_date` and integers by `push_u64` with no `String`/`format!`
     allocation, and the ETag is matched as bytes (`etag_matches_bytes`).
   - Response bodies ≤ 64 KiB reuse the connection output buffer; larger
     bodies are not buffered in user space (`sendfile`).
   - Evidence: unit test `pushes_http_dates` (byte-identical to the formatting
     function for 7 epochs), integration checks, and the 1 KiB keep-alive rows
     in `PERFORMANCE.md`.

### P1 — HTTP correctness and static-serving parity

6. **Conditional requests and ranges.**
   - Implement `If-Match` and `If-Unmodified-Since` (412), `If-Range`, and
     multi-range `multipart/byteranges` responses.
   - *Why:* probes show silent wrong answers today (200/206 instead of 412/full
     response/multipart); nginx and Caddy behave correctly.
7. **Directory and error behaviour made configurable.**
   - Trailing-slash redirect (301), configurable index names, optional
     autoindex (off by default), custom error bodies.
   - *Why:* parity with nginx/Caddy/lighttpd; current fixed behaviours are
     points of surprise for clients and operators.
8. **Response policy knobs.**
   - Configurable MIME map, cache headers, custom/security headers, and an
     opt-in for root-confined symlinks while keeping deny-by-default.
   - *Why:* `Cache-Control: public, max-age=60` is hard-coded; operators need
     control for HTML vs hashed assets.
9. **Compression and precompressed assets.** ⚠️ **Precompressed sidecars
   closed (2026-12-21); dynamic compression open.**
   - `Accept-Encoding` parsing accepts `br`/`gzip` with q-values, explicit
     exclusions (`q=0`), and wildcard fallback. Finito serves `.br`/`.gz`
     sidecars next to the identity file when present (preferring the higher
     q-value, falling back between br/gzip and then identity), with
     `Vary: Accept-Encoding`, sidecar `Content-Length`/ETag/Last-Modified, and
     full support for HEAD, ranges and conditional 304. Sidecar symlinks are
     ignored.
   - Dynamic gzip/zstd/brotli remains open: Rattle's std exposes no compressor
     (no deflate, brotli or zstd primitives). Evidence: unit test
     `parses_accept_encodings` and 30 integration checks added in that round
     (173 checks in the current suite).
10. **TLS / HTTPS and HTTP/2 — out of scope by decision (2026-12-21).**
    - Owner decision: Finito stays **FFI-free plain HTTP**; TLS and the
      HTTP/2/HTTP/3 support that depends on it will not be implemented.
    - Basis: checked the entire Rattle standard library (`library/std/src` and
      `library/third_party/rust/std/src`): there are no SHA-256/HMAC/HKDF, AEAD
      (AES-GCM/ChaCha20-Poly1305), X25519/ECDSA, X.509 or TLS primitives, and
      no TLS module. The FFI-free verdict rules out linking OpenSSL/mbedTLS/
      BoringSSL in the data path. Writing TLS 1.3 and its primitives from
      scratch would ship unaudited cryptography under a "verified" banner.
    - Consequence: HTTPS, ALPN, browser-facing HTTP/2/HTTP/3 and automatic ACME
      remain gaps; deploy Finito behind a TLS-terminating front (or keep it on
      a trusted network) when HTTPS is required. The plain-HTTP rows in
      `PERFORMANCE.md` are the complete scope.
11. **IPv6, multiple bind addresses, Unix sockets, virtual hosts.**
    - Multiple listening addresses: ✅ **Closed (2026-12-21)** — repeatable
      `bind` creates one nonblocking listener per address, each cloned into
      every loop; two simultaneous IPv4 listeners are covered by the
      integration suite.
    - Still open: IPv6 literal end-to-end verification, Unix domain sockets and
      virtual hosts (one root per process). A single root per listener-set is a
      ceiling for multi-site deployments.
12. **Differential tests in the suite.**
    - Adopt `bench/probe.py` expectations as regression checks (add the
      cross-server probe table to local verification when a reference server is
      installed); add parser fuzzing and a load-regression threshold to
      `bench/run_bench.sh`.

### P2 — beyond the static-origin core

13. **HTTP/2 and HTTP/3** — out of scope by the 2026-12-21 decision in #10
    (Finito stays FFI-free plain HTTP/1.1). Cleartext h2c would additionally
    require HPACK and multiplexing state machines not present in Rattle's std.
14. **Access control and abuse controls:** Basic auth, IP allow/deny, per-IP
    rate limiting, request size limits if methods ever expand.
15. **Reload and zero-downtime config changes.** ✅ **Closed (2026-12-21).**
    - `SIGHUP` reparses config/CLI, rejects immutable `bind`/`loops`/
      `max_connections_per_loop` changes, opens new logs, atomically swaps
      `Arc<RuntimeConfig>` and logs, increments reload counter and logs the
      outcome. Invalid reloads retain the old config. Evidence:
      `PASS SIGHUP reload`. Zero-downtime binary upgrades remain out of scope.
16. **Packaging.** ⚠️ **Partial (2026-12-21).** Minimal `Dockerfile`, systemd
    unit (`contrib/finito.service`), offline `release.sh` with `SHA256SUMS` and
    `VERSION`, and `config/finito.conf.example` exist. No published container
    image, distro package or reproducible Rattle toolchain build yet.
17. **Metrics/tracing.** ✅ **Closed (2026-12-21).** Prometheus text counters
    at `metrics_path`; tracing/histograms remain open.

### Explicitly out of scope (recommended)

These appear in the matrix to show the distance from general-purpose servers,
but a static-origin server does not need them. Confirm before investing:

- TLS/HTTPS, HTTP/2 and HTTP/3 — decided out of scope 2026-12-21 (#10); Finito
  stays FFI-free plain HTTP/1.1.
- Reverse proxy, FastCGI/uWSGI/SCGI, CGI, WebDAV, SSI/templates, WebSocket
  proxying, third-party module API, automatic ACME issuance, multi-tenant
  admin API.

Keeping them out preserves the two properties that make Finito distinct: a
small pure-Rust-dialect codebase with a Rattle memory-safety verdict and an
FFI-free data path.

## Quick scorecard

| Area | Finito today | Compared with the three references |
|---|---|---|
| HTTP/1.1 static serving | Strong: strict parsing, keep-alive, pipelining, conditional GET, single ranges, precompressed `.br`/`.gz` sidecars | Core matches; missing `If-Match`/`If-Unmodified-Since`/`If-Range`/multi-range and dynamic compression |
| Path safety | Strongest: ASCII-only, symlink deny (including sidecars), traversal 400 | Stricter than all; less flexible than nginx's configurable symlink policy |
| Performance (plain HTTP/1.1 keep-alive) | Event-driven epoll loops; see `PERFORMANCE.md` for the full updated tables | See `PERFORMANCE.md`: leads nginx at 1 KiB, c=1/16/100/1000, 8 MiB, HEAD, Range, If-None-Match and mixed paths; 92% at 64 KiB, 90% at 1 MiB; operations gaps remain |
| Performance (`Connection: close`) | Event-driven accept/write; 144,153 req/s (95% of nginx) | See `PERFORMANCE.md` |
| Protocols beyond HTTP/1.1 | None by design: plain HTTP/1.1, FFI-free (TLS/HTTP2/3 out of scope, #10) | nginx/Caddy/lighttpd all have TLS; nginx/lighttpd HTTP/2; Caddy HTTP/3 |
| Operations | Good: config file + validated CLI, multiple bind listeners, access/error logs, Prometheus metrics, safe SIGHUP reload, graceful SIGTERM/SIGINT shutdown, sample config/Dockerfile/systemd/release script | Still missing built-in privilege drop, published image/packages, histograms/tracing; no zero-downtime binary upgrade |
| Assurance | Unique: formal memory-safety verdict, no FFI | No reference has a machine-checked safety proof |
