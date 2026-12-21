# Finito MVP — Phase A: Operations shell design

Date: 2026-12-21
Status: approved design, pending implementation plan
Authors: Finito project

## 1. Goal

Turn the verified plain-HTTP/1.1 prototype into a strong production-shaped MVP
by working through the agreed priority order:

1. **P1a — Operations shell (this spec):** config file and validated CLI,
   access/error logs, metrics, safe `SIGHUP` reload, versioning and packaging.
2. P1b — Network surface: IPv6, multiple bind addresses, Unix sockets,
   multi-root/virtual-host routing.
3. P2 — Static HTTP parity: conditional headers, multi-range, directory and
   error-page behaviour, configurable MIME/cache/security headers, method
   policy, UTF-8 paths, opt-in root-confined symlinks, basic auth/IP access
   control/rate limits.
4. P3 — Performance and evidence: close the 1 MiB keep-alive gap, tuned-server
   comparisons, compression fixtures, bare-metal/real-disk/multi-host runs.
5. P4 — Reliability: differential tests, parser fuzzing, slowloris/backpressure
   and soak tests, load-regression gates.
6. P5 — Pure-Rattle dynamic gzip (sidecars already cover `.br`/`.zst`/`.gz`).

**Scope decisions (owner, 2026-12-21):**

- Finito stays **FFI-free plain HTTP/1.1**. TLS, HTTP/2 and HTTP/3 remain out of
  scope and are expected to sit behind a TLS-terminating front proxy.
- Reverse proxy, FastCGI/CGI, SSI, WebDAV, WebSocket proxying, ACME and a
  third-party module API are out of scope for the MVP.
- Dynamic compression is limited to a **pure safe Rattle gzip/DEFLATE
  encoder** in `finito_core` (no `extern`, no FFI, no unsafe). Brotli and zstd
  remain precompressed-sidecar formats.
- The server stays a foreground process (systemd-style supervision); no
  daemonisation.

Every phase keeps the Rattle memory-safety verdict for both crates and ships
with unit/integration tests plus updated documentation and recorded results.

## 2. Phase A requirements

### 2.1 Configuration file

A deliberately small, total, line-oriented format that is easy to validate in
pure Rattle:

- UTF-8 text; lines separated by `\n` (a trailing `\r` is accepted).
- Blank lines and lines whose first non-space byte is `#` are ignored.
- `key = value` entries; spaces around `=` are ignored.
- Values are either bare tokens (no spaces) or double-quoted strings with
  escapes `\\`, `\"`, `\n`, `\t` and `\r`. Unterminated quotes, unknown
  escapes, trailing characters after a quoted string, or non-printable bytes
  are errors.
- Integer keys accept optional `_` separators and optional size suffix
  `K`, `M`, `G`, `Ki`, `Mi`, `Gi` (binary powers of 1024). Malformed numbers
  and overflow are errors.
- Boolean keys accept exactly `true` or `false`.
- Keys are case-sensitive lowercase. Unknown keys, duplicate non-repeatable
  keys and empty required values fail closed with a `line: message` error and
  non-zero exit.
- Repeatable keys: `bind` (one or more addresses). A single unquoted value per
  line; an empty `bind` list uses the default.

Config file keys (Phase A):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `root` | string | `.` | Document root (must be a directory at startup) |
| `bind` | string, repeatable | `127.0.0.1:8080` | Listener address(es); each address gets its own nonblocking listener cloned into every loop, and all loops accept from all listeners |
| `loops` | integer `1..=8` | `min(available_parallelism, 8)` | Epoll event-loop threads |
| `max_connections_per_loop` | integer `16..=4096` | `4096` | Connection slot cap per loop |
| `read_timeout_ms` | integer `100..=600000` | `10000` | Request-read deadline |
| `write_timeout_ms` | integer `100..=600000` | `30000` | Response-write deadline |
| `keepalive_requests` | integer `1..=1000000` | `1000` | Requests per connection cap |
| `max_head_bytes` | integer `1024..=65536` | `16384` | Request-head limit (431 past it) |
| `max_target_bytes` | integer `256..=16384` | `8192` | Request-target limit (414 past it) |
| `index_file` | string | `index.html` | Directory index filename |
| `access_log` | string | empty (off) | Access-log path; `-` means stdout |
| `error_log` | string | empty (stderr) | Error-log path; `-` means stderr |
| `log_format` | `combined` or `common` | `combined` | Access-log format |
| `metrics_path` | string | empty (off) | Reserved path for Prometheus metrics; enabled when non-empty; must start with `/` |
| `server_header` | boolean | `true` | Send `Server: Finito` (false omits the header) |

`max_head_bytes` and `max_target_bytes` become runtime values (not compile-time
constants) passed to `finito_core` parser calls; existing defaults and
behaviour are unchanged.

### 2.2 CLI

Accepted invocations:

```
finito [--config PATH] [--root PATH] [--bind ADDR]... [--loops N]
       [--check] [--version] [--help] [ROOT [BIND_ADDR]]
```

- Precedence: explicit CLI flags > positional legacy arguments > config file >
  built-in defaults. Positional arguments and `--config` may be combined; an
  explicit `--root`/`--bind` overrides the config value.
- `--config PATH` loads and validates the file; missing/unreadable/invalid
  config is a startup error with a non-zero exit and a message on stderr.
- `--check` validates CLI + config (including root directory existence) and
  exits 0 without binding a socket. On error exits non-zero.
- `--help` prints usage to stdout and exits 0. `--version` prints
  `Finito <version>` (single line) and exits 0. Neither treats the flag as a
  root path (fixes the `finito --help` accidental-server behaviour).
- Unknown options, missing option values and invalid values fail closed with a
  clear stderr message and exit code 2. Multiple positional arguments beyond
  `ROOT [BIND_ADDR]` are an error.
- `--loops N` is a convenience override for `loops`.

### 2.3 Runtime configuration and reload

- Parsing and validation live in `finito_core` (pure, unit-tested). The server
  resolves defaults and applies CLI precedence before building the runtime
  config.
- `Shared` keeps the current effective per-request configuration behind a
  `RwLock<RuntimeConfig>` (or an `Arc` swap protected by the lock). Event loops
  take a read lock once per request/response preparation and copy only the
  needed references/fields; hot-path changes must not add per-request
  allocations beyond what is already there.
- Immutable-at-start settings: `bind`, `loops`, `max_connections_per_loop`.
  Changing them via reload is rejected with a logged error, leaving the old
  config active; restart is required.
- `SIGHUP` reloads the config from the same `--config` path (or re-applies the
  unchanged effective config when no config file is used, which just reopens
  logs), validates it, opens the new log files, then swaps the runtime config
  atomically. On any validation/log-open failure the old config and logs stay
  active, an error is logged, and the server keeps running.
- `SIGINT`/`SIGTERM` keep the existing graceful shutdown (stop accepting,
  close idle/partial connections, drain in-flight responses up to 2 s, exit 0).
- `SIGHUP` no longer initiates shutdown.
- Reload increments a reload counter and logs `config reloaded` or the error.

### 2.4 Logging

- **Access log** (when `access_log` is non-empty): one line per completed
  request, emitted from the loop that finished writing the response headers
  (before or after body completion; bytes reported are the response body bytes
  scheduled/served):
  - `combined`: `remote_addr - - [DD/Mon/YYYY:HH:MM:SS +0000] "METHOD TARGET HTTP/1.x" STATUS BYTES "Referer" "User-Agent"`.
  - `common`: same without the trailing referer/user-agent fields.
  - Missing headers log as `-`. Control bytes in header values are already
    rejected by parsing; log fields are sanitised defensively (replace bytes
    below 0x20 or `"` where they would break the line).
  - Remote address comes from `peer_addr()` at accept time (fallback `-`).
  - Timestamp uses the existing HTTP-date formatter adapted to CLF form
    (`21/Dec/2026:08:45:25 +0000`).
- **Error log** (stderr by default, or `error_log` path when configured):
  timestamped `YYYY-MM-DDTHH:MM:SSZ level message` lines for startup, config
  load/reload results, bind/listener errors, shutdown, and throttled accept
  errors. No per-connection error spam.
- Log files are opened append+create (mode 0644). `-` maps to stdout for
  access logs and stderr for error logs. Writes are serialised by a mutex and
  never panic the server on failure: a failed write is reported once to stderr
  and the log handle is dropped/marked failed until the next successful reload.
- Logging disabled (`access_log` empty) costs no I/O and no formatting.

### 2.5 Metrics

When `metrics_path` is non-empty, a request whose target path equals it
(query ignored) is answered internally with `200 OK`,
`Content-Type: text/plain; version=0.0.4; charset=utf-8`,
`Cache-Control: no-store` and Prometheus text exposition:

```
finito_requests_total <u64>
finito_responses_2xx_total <u64>
finito_responses_3xx_total <u64>
finito_responses_4xx_total <u64>
finito_responses_5xx_total <u64>
finito_bytes_sent_total <u64>
finito_connections_accepted_total <u64>
finito_connections_active <u64>
finito_config_reloads_total <u64>
finito_uptime_seconds <u64>
```

- Counters live as atomics in `Shared`; active connections are an
  `AtomicUsize` increment/decrement around connection lifetime.
- The metrics path takes precedence over filesystem lookup for GET/HEAD when
  enabled. `HEAD` sends headers only. Range/conditional headers are ignored on
  the metrics endpoint.
- Metrics are only exposed on the configured listener(s) like any other path;
  the operator chooses whether to bind publicly.

### 2.6 Packaging and versioning

- `const VERSION: &str = "0.2.0"` (or crate-level constant) printed by
  `--version` and included in the startup log line.
- `prototype/config/finito.conf.example`: commented sample covering every key.
- `prototype/Dockerfile`: multi-stage minimal runtime image copying
  `prototype/dist/finito` (read-only site mount, non-root user if the binary
  supports it; otherwise numeric UID via Docker `USER`).
- `prototype/contrib/finito.service`: systemd unit running the binary in the
  foreground with `Restart=on-failure`, `ExecReload=/bin/kill -HUP $MAINPID`,
  hardened options.
- `prototype/release.sh`: computes checksums and collects `finito`,
  `finito.conf.example`, unit file and docs into a release directory; no
  network access, no external commands beyond standard coreutils/sha256sum.
- README/performance/capability docs updated with config/CLI/logging/metrics
  usage and new test counts.

### 2.7 Testing

- `finito_core` unit tests (pure): config parsing happy path, comments and
  whitespace, quoted escapes, malformed quotes/escapes, duplicate keys, unknown
  keys, integer suffix parsing and overflow, boolean parsing, line numbers in
  errors, empty values; CLI argument parsing tests for flags, precedence,
  positional compatibility, `--check`, `--help`, `--version`, unknown flags.
- Integration tests (`prototype/tests/test_finito.py`):
  - `--help`/`--version` exit 0 and print expected single lines/flags;
  - invalid flag, invalid config, unknown key and `--check` failure exit
    non-zero with stderr message;
  - `--check` success exits 0 without listening;
  - config file starts the server with custom root/bind/index/headers;
  - access log common/combined lines for 200/304/404, including referer/user
    agent and timestamps shaped correctly;
  - error log contains startup and reload lines;
  - metrics endpoint values change after requests and 4xx/5xx counts update;
  - `SIGHUP` reload swaps root/metrics/log settings (e.g. new root file served
    after reload) and rejects bind changes while serving continues; invalid
    reload keeps old config;
  - `SIGTERM` still exits 0 and closes idle connections;
  - `Server` header toggle works.
- Existing 11 unit tests / 139 integration checks remain green; update expected
  counts and recorded logs if output labels change only.
- Benchmark harness gets a smoke config using the new config file (logging
  off, metrics off) to confirm no regression on the 1 KiB/c=100 row within
  noise.

## 3. Architecture and components

- **`finito_core`** (pure, proved):
  - `lib.rt` (existing HTTP parser/helpers) extended with `Config`/`Cli`
    parsing types and functions, and runtime head/target limits passed as
    parameters.
  - Config parsing is total over bytes/chars, returns `Result<_, ConfigError>`
    with line numbers; no filesystem or environment access.
- **`finito`** (proved, FFI-free event loop):
  - `main.rs`-equivalent `main.rt`: CLI/config resolution, listener setup,
    signal thread/main wait loop, loop spawning, reload handling.
  - `Shared`: `config: RwLock<RuntimeConfig>`, `logs: RwLock<Logs>`, atomics
    for metrics/outstanding/shutdown, start `Instant`.
  - `Conn`: adds `remote: String` (or preformatted log address), `requests`
    and response metadata needed for logging; per-loop `Scratch` gains
    reusable buffers for log/metrics/status formatting.
  - Metrics rendering happens on the connection's output buffer without
    allocating beyond the existing `out` Vec where possible.
- **Data flow (request):** read head -> take config read lock -> parse with
  current limits -> if metrics path, render counters -> else serve file with
  current root/headers/index -> build response -> update atomics -> write
  response -> emit access-log line if enabled.
- **Reload data flow:** SIGHUP read by main signal wait -> parse CLI/config
  again from original paths -> reject immutable changes -> open new logs ->
  write-lock swap config + logs -> log result.
- **Error handling:** startup errors print to stderr and exit non-zero;
  per-request errors keep existing HTTP error responses; reload errors log and
  retain old state; log write errors degrade to stderr once and never crash.

## 4. Dynamic gzip (later phase boundary)

Phase P5 will add a pure safe Rattle gzip encoder to `finito_core`:
CRC32 table, LZ77 hash-chain matcher, and DEFLATE fixed-Huffman blocks with a
stored-block fallback, wrapped in the RFC 1952 gzip header/trailer. It will
contain no `extern`, no FFI and no unsafe, and will be proved with the rest of
the crate; dynamic brotli/zstd stay on the precompressed-sidecar path.

## 5. Acceptance criteria for Phase A

- `bash prototype/verify.sh all` exits 0 with the existing proof/verdict
  checks and updated unit/integration test counts.
- A sample config validated by `--check` starts Finito, serves files from the
  configured root and index name, emits the configured access/error log lines,
  exposes metrics when enabled, reloads valid config changes on `SIGHUP`, and
  rejects invalid reloads while continuing to serve.
- The binary remains `#![dialect(Rust)]`, declares no `extern` block, passes
  the Rattle verdict, and the default benchmark configuration (logging and
  metrics off) shows no measurable regression beyond run-to-run noise.
- Packaging artifacts (sample config, Dockerfile, systemd unit, release
  script) exist and are documented; the demo container still serves 200 on the
  rebuilt binary.
