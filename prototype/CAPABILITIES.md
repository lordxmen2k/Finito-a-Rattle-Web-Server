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
| IPv6 | ⚠️ single listener only; IPv6 literal untested | ✅ | ✅ | ✅ |
| Unix domain sockets | ❌ | ✅ | ✅ | ✅ |
| Multiple listening addresses | ❌ (one) | ✅ | ✅ | ✅ |
| Virtual hosts (name-based routing) | ❌ (one root) | ✅ | ✅ | ✅ (mod_evhost / mod_simple_vhost) |
| Strict request-head limits | ✅ fixed 16 KiB head / 8 KiB target | ✅ configurable | ✅ configurable | ✅ configurable |
| Configurable timeouts | ❌ fixed 10 s read / 30 s write | ✅ | ✅ | ✅ |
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
| Configurable index file names | ❌ | ✅ | ✅ | ✅ |
| Directory trailing-slash redirect | ❌ (`/sub` and `/sub/` both 200) | ✅ 301 | ✅ 308 | ✅ 301 |
| Directory listing / autoindex | ❌ | ✅ (autoindex) | ⚠️ optional `browse` | ✅ (mod_dirlisting) |
| Custom error pages | ❌ empty bodies | ✅ (error_page) | ✅ (error handler) | ✅ (server.errorfile-prefix) |
| Symlinks under the root served | ❌ always 403 (by design) | ✅ (default; `disable_symlinks` available) | ✅ | ✅ |
| Path traversal refused | ✅ 400 (raw and percent-encoded `..`) | ✅ 400 | ✅ 404 (normalized/refused) | ✅ 404 (normalized/refused) |
| Non-ASCII / UTF-8 paths | ❌ 400 (printable-ASCII policy) | ✅ | ✅ | ✅ |
| `//` path normalization | ✅ 200 | ✅ 200 | ✅ 200 | ✅ 200 |
| On-the-fly gzip | ❌ | ✅ | ✅ | ✅ |
| On-the-fly zstd | ❌ | ❌ (third-party module) | ✅ | ✅ |
| On-the-fly brotli | ❌ | ❌ (third-party module) | ❌ (third-party plugin) | ✅ |
| Precompressed sidecar files | ❌ | ✅ (`gzip_static`; `.gz`) | ✅ (`precompressed gzip zstd`) | — not evaluated |
| SSI / server-side templates | ❌ | ✅ (ssi) | ✅ (templates) | ✅ (mod_ssi) |
| WebDAV | ❌ | ✅ (http_dav_module) | ❌ standard | ❌ (no WebDAV module in package) |

### Architecture and performance

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Event-driven I/O | ❌ thread per connection | ✅ epoll | ✅ Go netpoller | ✅ epoll |
| Zero-copy file transfer (`sendfile`) | ❌ 64 KiB read/write loop | ✅ (sendfile on) | ✅ (Go sendfile path on plain HTTP) | ✅ (linux-sendfile) |
| Multi-core serving model | ⚠️ detached thread per connection, unbounded | ✅ worker processes | ✅ goroutines | ⚠️ single event-loop process |
| Bounded worker/connection pool | ❌ | ✅ | ✅ | ✅ (max connections) |
| Measured keep-alive throughput vs nginx | 64–76% of nginx req/s | 100% (baseline) | 20–24% of nginx req/s | 36–45% of nginx req/s |
| Measured `Connection: close` throughput vs nginx | 18% of nginx req/s | 100% (baseline) | 37% of nginx req/s | 53% of nginx req/s |

See [`PERFORMANCE.md`](PERFORMANCE.md) for method, tables and caveats.

### Operations

| Capability | Finito | nginx 1.24.0 | Caddy 2.11.9 | lighttpd 1.4.74 |
|---|---|---|---|---|
| Configuration file | ❌ CLI args only (`root`, `bind_addr`) | ✅ | ✅ (Caddyfile / JSON / admin API) | ✅ |
| Graceful configuration reload | ❌ | ✅ | ✅ (reload / admin API) | — not verified |
| Graceful shutdown / connection drain | ❌ (no signal handling) | ✅ | ✅ | — not verified |
| Access log | ❌ | ✅ | ✅ (`log` directive) | ✅ (mod_accesslog) |
| Error / diagnostic log | ❌ (startup line only) | ✅ | ✅ | ✅ |
| Metrics endpoint | ❌ | ⚠️ stub_status (basic) | ✅ (metrics handler + admin API) | ⚠️ mod_status (basic) |
| Daemonization | ❌ foreground only | ✅ | ❌ foreground-first (service manager) | ✅ |
| Privilege drop | ❌ | ✅ (master root → worker user) | ❌ built-in (run as service user) | ✅ (`server.username` / `groupname`) |
| systemd service integration | ❌ | ✅ (package unit) | ✅ (service docs/package) | ✅ (package unit) |
| Official container image | ❌ | ✅ | ✅ | ✅ |
| Distribution packaging | ❌ prototype only | ✅ apt etc. | ✅ binaries / apt / containers | ✅ apt / containers |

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

1. **Connection handling and graceful lifecycle.**
   - Replace unbounded detached-thread-per-connection with a bounded pool or an
     event loop; cap concurrent connections.
   - Handle `SIGTERM`/`SIGINT` and drain in-flight keep-alive connections.
   - Add `SO_REUSEPORT` / accept workers so >1 core sheds accept load.
   - *Why:* 18% of nginx on `Connection: close`, unbounded threads are a DoS
     vector, and there is no clean shutdown today.
2. **Body fast path: `sendfile`/`splice`/`io_uring` or at least `writev`.**
   - Combine response head + first body chunk in one write; eliminate the
     64 KiB userspace copy loop where the Rattle std allows it.
   - *Why:* 1 MiB is 76% of nginx (19.0 vs 25.0 GB/s); `writev` is a smaller
     change that reduces syscalls per request.
3. **Configuration file and validated CLI.**
   - Root(s), bind address(es), limits (head/target), timeouts, keep-alive
     request cap, index file, MIME map, cache headers, error pages, logging.
   - Fail closed on unknown/invalid config at startup.
   - *Why:* nothing operational can be tuned without recompiling today.
4. **Logging and observability.**
   - Access log and error log (at least structured text), request counters,
     bytes, active connections; optional `/metrics` endpoint.
   - *Why:* zero visibility into a running server; every comparison server has
     this.
5. **Preallocated response buffer / fewer allocations.**
   - Reuse a per-connection header buffer instead of building a fresh `String`
     and formatted lines per request.
   - *Why:* small-file keep-alive p50 is 1.4x nginx and this is the cheapest
     hot-path win.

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
9. **Compression and precompressed assets.**
   - Start with precompressed `.gz` sidecars (no runtime dependency), then
     dynamic gzip; zstd/brotli later. Enable per content type.
   - *Why:* all three references compress; static assets are the main use case.
10. **TLS decision.**
    - Either a pure-Rattle TLS 1.3 implementation (keeps the FFI-free proof
      claim) or an explicit decision to accept an FFI dependency and restate
      what the Rattle verdict covers.
    - *Why:* HTTPS is mandatory for any real origin; this is the single
      biggest scope/strategy decision. It gates HTTP/2 and HTTP/3.
11. **IPv6, multiple bind addresses, Unix sockets, virtual hosts.**
    - A single `TcpListener` on one address and one root is a hard ceiling for
      multi-site and local-socket deployments.
12. **Differential tests in the suite.**
    - Adopt `bench/probe.py` expectations as regression checks (add the
      cross-server probe table to local verification when a reference server is
      installed); add parser fuzzing and a load-regression threshold to
      `bench/run_bench.sh`.

### P2 — beyond the static-origin core

13. **HTTP/2 and HTTP/3** (after TLS; HPACK/QPACK and ALPN are substantial).
14. **Access control and abuse controls:** Basic auth, IP allow/deny, per-IP
    rate limiting, request size limits if methods ever expand.
15. **Reload and zero-downtime config changes** (once a config file exists).
16. **Packaging:** minimal runtime container image, systemd unit, release
    artifacts and checksums, reproducible build instructions for the Rattle
    toolchain.
17. **Metrics/tracing** if not already delivered in P0.

### Explicitly out of scope (recommended)

These appear in the matrix to show the distance from general-purpose servers,
but a static-origin server does not need them. Confirm before investing:

- Reverse proxy, FastCGI/uWSGI/SCGI, CGI, WebDAV, SSI/templates, WebSocket
  proxying, third-party module API, automatic ACME issuance, multi-tenant
  admin API.

Keeping them out preserves the two properties that make Finito distinct: a
small pure-Rust-dialect codebase with a Rattle memory-safety verdict and an
FFI-free data path.

## Quick scorecard

| Area | Finito today | Compared with the three references |
|---|---|---|
| HTTP/1.1 static serving | Strong: strict parsing, keep-alive, pipelining, conditional GET, single ranges | Core matches; missing `If-Match`/`If-Unmodified-Since`/`If-Range`/multi-range |
| Path safety | Strongest: ASCII-only, symlink deny, traversal 400 | Stricter than all; less flexible than nginx's configurable symlink policy |
| Performance (plain HTTP/1.1 keep-alive) | 2nd of 4; 64–76% of nginx; 1.4–3.5x lighttpd/Caddy | Gap to nginx is structural (no sendfile, thread per connection) |
| Performance (`Connection: close`) | Last; 18% of nginx | Biggest measurable weakness |
| Protocols beyond HTTP/1.1 | None | nginx/Caddy/lighttpd all have TLS; nginx/lighttpd HTTP/2; Caddy HTTP/3 |
| Operations | Minimal: stdout startup line, CLI args only | No config file, logs, reload, metrics, privilege drop, or packaging |
| Assurance | Unique: formal memory-safety verdict, no FFI | No reference has a machine-checked safety proof |
