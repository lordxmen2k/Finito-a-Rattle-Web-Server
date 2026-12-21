# Finito Phase A — Operations Shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Finito a production-shaped operations shell: validated config file/CLI, access/error logging, Prometheus metrics, SIGHUP reload, versioning and packaging, while keeping both crates `#![dialect(Rust)]`, FFI-free and proved.

**Architecture:** Add pure config/CLI parsing and request metadata helpers to `finito_core`. Extend the proved event-loop server with a shared `RuntimeConfig`/`Logs`/`Metrics` state behind a small module split (`logging.rt`, `metrics.rt`), multiple listeners, request-level config reads and a signal wait loop that handles SIGHUP reload. Add integration tests using raw sockets, logs and metrics files, then packaging/docs.

**Tech Stack:** Rattle (`#![dialect(Rust)]`), Bazel via `prototype/verify.sh`, Python 3 stdlib integration tests, Bash packaging scripts, Linux epoll/sendfile std wrappers.

## Global Constraints

- Both crates stay `#![dialect(Rust)]` and declare **no `extern` block**; all new code is safe, FFI-free Rattle using only `std` and `finito_core`.
- `bash /work/rattle-repo/rattle/prototype/verify.sh all` must exit 0 with the proof/verdict checks; never weaken or bypass the proof tactic (`prototype/finito/proofs/Lib.antt`).
- Copyright header in every new source file: `// Copyright 2026 Tico Internet LLC` and `// SPDX-License-Identifier: Apache-2.0`.
- Do not use `//`-prefixed Bazel target literals directly in shell tool commands (local policy blocks them); drive Bazel through `verify.sh`.
- Build/sync/test inside container `rattle-dev`, workspace source of truth `G:\Projects\Finito a Rattle Web Server`.
- Keep existing HTTP behaviour and the 11 unit tests / 139 integration checks green; preserve defaults (`root="."`, `bind="127.0.0.1:8080"`, 10 s/30 s timeouts, 1000 requests, 16384/8192 limits, index `index.html`, `Server: Finito`, access/metrics off, error log stderr).
- Recorded artifacts in `prototype/results/` must be refreshed from real runs, never fabricated.
- TLS/HTTP2/3, reverse proxy/CGI/SSI/WebDAV and dynamic brotli/zstd are out of scope for Phase A per the owner decision.

---

## File map

- **Create** `prototype/finito_core/src/config.rt` — `LogFormat`, `ConfigError`, `CliError`, `FileConfig`, `CliOptions`, `Settings`, `parse_config`, `parse_cli`, `resolve_settings`, `usage_text`, `version_text`.
- **Modify** `prototype/finito_core/src/lib.rt` — `pub mod config; pub use config::{...};`, limited parse wrappers, request metadata fields, CLF/ISO timestamp helpers, unit tests.
- **Create** `prototype/finito/src/logging.rt` — log sinks, `Logs::open`, `write_access`, `write_error`, formatting/sanitising.
- **Create** `prototype/finito/src/metrics.rt` — atomic `Metrics` struct and Prometheus text rendering.
- **Modify** `prototype/finito/src/main.rt` — CLI/config loading, multi-listener setup, `RuntimeConfig`/`Logs`/`Metrics` in `Shared`, logging/metrics wiring, SIGHUP reload, response/header/index/limit/timeout settings.
- **Modify** `prototype/tests/test_finito.py` — helper to launch with arbitrary args/config; CLI/config/logging/metrics/reload checks.
- **Create** `prototype/config/finito.conf.example`, `prototype/Dockerfile`, `prototype/contrib/finito.service`, `prototype/release.sh`.
- **Modify** `README.md`, `prototype/README.md`, `prototype/CAPABILITIES.md`, `prototype/PERFORMANCE.md`, `prototype/bench/README.md`, `prototype/results/*` for final docs/logs.

---

### Task 1: Core config and CLI parsing

**Files:**
- Create: `prototype/finito_core/src/config.rt`
- Modify: `prototype/finito_core/src/lib.rt` (add `pub mod config;` and re-export types after existing constants)
- Test: unit tests inside `prototype/finito_core/src/config.rt` `#[cfg(test)] mod tests`

**Interfaces:**
- Consumes: `finito_core::MAX_HEAD_BYTES`, `MAX_TARGET_BYTES` existing constants for defaults.
- Produces: exactly these public items:
```rust
pub const DEFAULT_ROOT: &str = ".";
pub const DEFAULT_BIND: &str = "127.0.0.1:8080";
pub const DEFAULT_LOOPS_MAX: usize = 8;
pub const DEFAULT_MAX_CONNS: usize = 4096;
pub const DEFAULT_READ_TIMEOUT_MS: u64 = 10000;
pub const DEFAULT_WRITE_TIMEOUT_MS: u64 = 30000;
pub const DEFAULT_KEEPALIVE_REQUESTS: u32 = 1000;
pub const DEFAULT_MAX_HEAD_BYTES: usize = 16384;
pub const DEFAULT_MAX_TARGET_BYTES: usize = 8192;
pub const DEFAULT_INDEX_FILE: &str = "index.html";
pub const DEFAULT_SERVER_HEADER: bool = true;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum LogFormat { Combined, Common }

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct ConfigError { pub line: usize, pub message: String }

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct CliError { pub message: String }

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct FileConfig {
    pub root: Option<String>,
    pub binds: Vec<String>,
    pub loops: Option<usize>,
    pub max_connections_per_loop: Option<usize>,
    pub read_timeout_ms: Option<u64>,
    pub write_timeout_ms: Option<u64>,
    pub keepalive_requests: Option<u32>,
    pub max_head_bytes: Option<usize>,
    pub max_target_bytes: Option<usize>,
    pub index_file: Option<String>,
    pub access_log: Option<String>,
    pub error_log: Option<String>,
    pub log_format: Option<LogFormat>,
    pub metrics_path: Option<String>,
    pub server_header: Option<bool>,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct CliOptions {
    pub config_path: Option<String>,
    pub root: Option<String>,
    pub binds: Vec<String>,
    pub loops: Option<usize>,
    pub check: bool,
    pub version: bool,
    pub help: bool,
    pub positional_root: Option<String>,
    pub positional_bind: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Settings {
    pub root: String,
    pub binds: Vec<String>,
    pub loops: usize,
    pub max_connections_per_loop: usize,
    pub read_timeout_ms: u64,
    pub write_timeout_ms: u64,
    pub keepalive_requests: u32,
    pub max_head_bytes: usize,
    pub max_target_bytes: usize,
    pub index_file: String,
    pub access_log: String,
    pub error_log: String,
    pub log_format: LogFormat,
    pub metrics_path: String,
    pub server_header: bool,
}

pub fn parse_config(text: &str) -> Result<FileConfig, ConfigError>;
pub fn parse_cli(args: &[String]) -> Result<CliOptions, CliError>;
pub fn resolve_settings(file: &FileConfig, cli: &CliOptions, default_loops: usize) -> Result<Settings, ConfigError>;
pub fn usage_text() -> String;
pub fn version_text(version: &str) -> String;
```
- `parse_cli` takes the full `env::args()` slice (index 0 is program name and skipped). Supported flags: `--config PATH`, `--root PATH`, `--bind ADDR` (repeatable), `--loops N`, `--check`, `--version`, `--help`; at most 2 positional args (`ROOT [BIND]`).
- `parse_config`: `#` comments, blank lines, `key = value`, trimmed OWS, quoted string escapes `\\ \" \n \t \r`, bare tokens without spaces, integers with optional `_` and optional suffix `K`/`M`/`G`/`Ki`/`Mi`/`Gi` (binary 1024), booleans strictly `true`/`false`. Exact keys in `FileConfig` map to snake_case names: `root`, `bind`, `loops`, `max_connections_per_loop`, `read_timeout_ms`, `write_timeout_ms`, `keepalive_requests`, `max_head_bytes`, `max_target_bytes`, `index_file`, `access_log`, `error_log`, `log_format`, `metrics_path`, `server_header`. `bind` is repeatable; every other key duplicates an error.
- Exact error message forms: `line {n}: unknown key '{key}'`, `line {n}: duplicate key '{key}'`, `line {n}: invalid integer for '{key}'`, `line {n}: invalid boolean for '{key}'`, `line {n}: unterminated quoted value`, `line {n}: unknown escape in quoted value`, `line {n}: unexpected text after quoted value`, `line {n}: missing '='`, `line {n}: missing value for '{key}'`.
- `resolve_settings` range checks (line 0 messages): `loops: expected 1..=8`, `max_connections_per_loop: expected 16..=4096`, `read_timeout_ms: expected 100..=600000`, `write_timeout_ms: expected 100..=600000`, `keepalive_requests: expected 1..=1000000`, `max_head_bytes: expected 1024..=65536`, `max_target_bytes: expected 256..=16384`, `index_file: must be non-empty and contain no '/'`, `metrics_path: must start with '/'`, `bind: must be non-empty`, `root: must be non-empty`. Precedence: CLI flags (`root`, `binds`, `loops`) > positional legacy (`positional_root` overrides config root; `positional_bind` is used as bind only when no `--bind`) > config > defaults. Multiple `--bind` values replace config binds. `loops` defaults to `min(max(default_loops,1),8)`. Trailing `/` trimmed from root except single `/`. Defaults: access_log `""`, error_log `""`, log_format `Combined`, metrics_path `""`.

- [ ] **Step 1: Write failing unit tests**

Add `config.rt` with types/signatures returning `Err`/empty defaults and tests:
```rust
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_a_complete_config() {
        let cfg = parse_config(
            "# demo\nroot = \"/srv/site\"\nbind = \"127.0.0.1:8080\"\nbind = \"127.0.0.1:8081\"\nloops = 4\nkeepalive_requests = 1_000\nread_timeout_ms = 10s\n",
        );
        assert!(cfg.is_err(), "10s is not a supported suffix");
        let cfg = parse_config(
            "root = \"/srv/site\"\nbind = \"127.0.0.1:8080\"\nbind = \"[::1]:8081\"\nloops = 4\nkeepalive_requests = 1_000\nmax_head_bytes = 16Ki\nserver_header = false\nmetrics_path = \"/metrics\"\nlog_format = common\n",
        ).unwrap();
        assert_eq!(cfg.root.unwrap(), "/srv/site");
        assert_eq!(cfg.binds, vec!["127.0.0.1:8080".to_string(), "[::1]:8081".to_string()]);
        assert_eq!(cfg.loops, Some(4));
        assert_eq!(cfg.keepalive_requests, Some(1000));
        assert_eq!(cfg.max_head_bytes, Some(16384));
        assert_eq!(cfg.server_header, Some(false));
        assert_eq!(cfg.log_format, Some(LogFormat::Common));
    }

    #[test]
    fn parses_quoted_values_and_comments() {
        let cfg = parse_config("root = \"/a b\\\\c\\\"d\"\n# comment\n\n  root2 = value\n").unwrap();
        assert_eq!(cfg.root.unwrap(), "/a b\\c\"d");
    }

    #[test]
    fn rejects_malformed_lines() {
        assert!(parse_config("nope = 1\n").unwrap_err().message.contains("unknown key 'nope'"));
        assert!(parse_config("root = \"/a\"\nroot = \"/b\"\n").unwrap_err().message.contains("duplicate key 'root'"));
        assert!(parse_config("loops = 4x\n").unwrap_err().message.contains("invalid integer"));
        assert!(parse_config("server_header = yes\n").unwrap_err().message.contains("invalid boolean"));
        assert!(parse_config("root = \"unterminated\n").unwrap_err().message.contains("unterminated"));
        assert!(parse_config("root = \"/a\" junk\n").unwrap_err().message.contains("unexpected text"));
        assert!(parse_config("root noequals\n").unwrap_err().message.contains("missing '='"));
    }

    #[test]
    fn parses_cli_and_precedence() {
        let args = vec!["finito".to_string(), "--config".to_string(), "/etc/finito.conf".to_string(), "--bind".to_string(), "127.0.0.1:9000".to_string(), "--loops".to_string(), "2".to_string()];
        let cli = parse_cli(&args).unwrap();
        assert_eq!(cli.config_path.as_deref(), Some("/etc/finito.conf"));
        assert_eq!(cli.binds, vec!["127.0.0.1:9000".to_string()]);
        assert_eq!(cli.loops, Some(2));

        let legacy = parse_cli(&["finito".to_string(), "/site".to_string(), "127.0.0.1:8081".to_string()]).unwrap();
        assert_eq!(legacy.positional_root.as_deref(), Some("/site"));
        assert_eq!(legacy.positional_bind.as_deref(), Some("127.0.0.1:8081"));

        assert!(parse_cli(&["finito".to_string(), "--nope".to_string()]).unwrap_err().message.contains("unknown option"));
        assert!(parse_cli(&["finito".to_string(), "a".to_string(), "b".to_string(), "c".to_string()]).unwrap_err().message.contains("too many positional"));
    }

    #[test]
    fn resolves_defaults_and_ranges() {
        let file = parse_config("root = \"/site/\"\nloops = 3\n").unwrap();
        let cli = parse_cli(&["finito".to_string()]).unwrap();
        let settings = resolve_settings(&file, &cli, 7).unwrap();
        assert_eq!(settings.root, "/site");
        assert_eq!(settings.binds, vec!["127.0.0.1:8080".to_string()]);
        assert_eq!(settings.loops, 3);
        assert_eq!(settings.max_connections_per_loop, 4096);
        assert_eq!(settings.read_timeout_ms, 10000);
        assert_eq!(settings.index_file, "index.html");
        assert_eq!(settings.log_format, LogFormat::Combined);
        assert_eq!(settings.server_header, true);

        let bad = parse_config("loops = 99\n").unwrap();
        assert!(resolve_settings(&bad, &cli, 4).unwrap_err().message.contains("loops: expected 1..=8"));
        let bad_metrics = parse_config("metrics_path = metrics\n").unwrap();
        assert!(resolve_settings(&bad_metrics, &cli, 4).unwrap_err().message.contains("metrics_path"));
    }
}
```

- [ ] **Step 2: Run unit tests and observe failure**

Sync and run:
```powershell
docker cp "G:\Projects\Finito a Rattle Web Server\prototype\finito_core" rattle-dev:/work/rattle-repo/rattle/prototype/
docker exec rattle-dev bash -lc 'bash /work/rattle-repo/rattle/prototype/verify.sh test'
```
Expected: compile fails because functions/module are unimplemented (or test failures for parser cases). Do not proceed until failure is confirmed.

- [ ] **Step 3: Implement the module**

Implement line splitting with `text.lines()`, trim with `trim_ascii`/`trim`, `split_once('=')`, quote parsing over `as_bytes()` (strictly printable ASCII + allowed escapes; error on other bytes), integer parse with `parse::<u64>()` after removing `_` and applying suffix; convert to `usize`/`u32` with explicit range checks. Implement CLI parsing leniently for `--help`/`--version`/`--check` booleans and exact `--opt value` pairs. Implement `resolve_settings` with the precedence and messages above, `usage_text()` returning the usage block from the spec, `version_text(version)` returning `format!("Finito {}", version)`. Add `pub mod config;` and re-exports in `lib.rt`:
```rust
pub mod config;
pub use config::{
    parse_cli, parse_config, resolve_settings, usage_text, version_text, CliError, CliOptions,
    ConfigError, FileConfig, LogFormat, Settings,
};
```
Keep the module free of I/O, environment and threads.

- [ ] **Step 4: Run unit tests until green**

```powershell
docker exec rattle-dev bash -lc 'bash /work/rattle-repo/rattle/prototype/verify.sh test'
```
Expected: `PASSED`; `16 passed, 0 failed` (11 existing + 5 new tests).

- [ ] **Step 5: Commit**

```powershell
git add prototype/finito_core/src/config.rt prototype/finito_core/src/lib.rt
git commit -m "Add core config and CLI parsing"
```

---

### Task 2: Core request metadata, limited parsing and log timestamps

**Files:**
- Modify: `prototype/finito_core/src/lib.rt`
- Test: unit tests in `prototype/finito_core/src/lib.rt` `#[cfg(test)] mod tests`

**Interfaces:**
- Consumes: existing `parse_head`, `normalize_url_path`, `Method`, `ParseError`, `Request`, `Request` header loop.
- Produces:
```rust
// Request gains:
pub http_10: bool,
pub referer: Option<String>,
pub user_agent: Option<String>,
```
- `parse_head(head: &[u8]) -> Result<Request, ParseError>` keeps current default limit; new `parse_head_limited(head: &[u8], max_target_bytes: usize) -> Result<Request, ParseError>`.
- `normalize_url_path(raw: &str) -> Result<UrlPath, ParseError>` keeps default; new `normalize_url_path_limited(raw: &str, max_target_bytes: usize) -> Result<UrlPath, ParseError>`.
- `pub fn target_path_eq(target: &str, path: &str) -> bool` — compares bytes before the first `?` exactly with `path` bytes.
- `pub fn format_clf_date(unix_secs: u64) -> String` -> `"21/Dec/2026:08:45:25 +0000"`.
- `pub fn format_iso8601_utc(unix_secs: u64) -> String` -> `"2026-12-21T08:45:25Z"`.

- [ ] **Step 1: Write failing unit tests**

Add tests asserting:
```rust
#[test]
fn parses_request_metadata_for_logs() {
    let head = b"GET /a.txt?x=1 HTTP/1.0\r\nHost: h\r\nReferer: http://x/y\r\nUser-Agent: test agent\r\n\r\n";
    let req = parse_head(head).unwrap();
    assert!(req.http_10);
    assert_eq!(req.referer.as_deref(), Some("http://x/y"));
    assert_eq!(req.user_agent.as_deref(), Some("test agent"));
    let limited = parse_head_limited(b"GET /12345 HTTP/1.1\r\nHost: h\r\n\r\n", 4);
    assert!(limited.is_err());
    assert!(target_path_eq("/metrics?x=1", "/metrics"));
    assert!(!target_path_eq("/metricsx", "/metrics"));
    assert_eq!(format_clf_date(1797842725), "21/Dec/2026:08:45:25 +0000");
    assert_eq!(format_iso8601_utc(1797842725), "2026-12-21T08:45:25Z");
}
```
Use the exact epoch for `2026-12-21T08:45:25Z` computed from existing HTTP-date round-trip tests (adjust expected if the test epoch differs; verify with `date -u -d @1797842725`).

- [ ] **Step 2: Run tests and verify failure**

Run `bash /work/rattle-repo/rattle/prototype/verify.sh test`; expected compile errors for the new fields/functions.

- [ ] **Step 3: Implement**

- Add fields to `Request` and initialize in `parse_head`; capture `Referer` and `User-Agent` in the existing header loop (store trimmed value as `String`); set `http_10 = !is_1_1`.
- Change the target-length check in `parse_head` and `normalize_url_path` to use the new limited functions; keep existing wrappers passing `MAX_TARGET_BYTES`.
- Extend existing date decomposition helpers to produce CLF and ISO-8601 strings with UTC; add `target_path_eq` byte comparison; update existing tests that construct `Request` literals if any (search `Request {` first).
- Re-run `verify.sh test`; expected all unit tests pass (`22 passed, 0 failed` counting new assertions/tests).

- [ ] **Step 4: Commit**

```powershell
git add prototype/finito_core/src/lib.rt
git commit -m "Add request log metadata, limited parsing and timestamp formats"
```

---

### Task 3: Server CLI/config integration, multi-bind and runtime settings

**Files:**
- Modify: `prototype/finito/src/main.rt`
- Test: `prototype/tests/test_finito.py`
- Modify: `prototype/verify.sh` only if needed for new test invocation (not expected)

**Interfaces:**
- Consumes: `finito_core::{parse_cli, parse_config, resolve_settings, usage_text, version_text, parse_head_limited, normalize_url_path_limited, target_path_eq, ...}`; `std::fs::read_to_string`, `std::net::SocketAddr`/`TcpListener`.
- Produces:
```rust
const VERSION: &str = "0.2.0";

struct RuntimeConfig {
    root: String,
    index_file: String,
    max_head_bytes: usize,
    max_target_bytes: usize,
    keepalive_requests: u32,
    read_timeout_ms: u64,
    write_timeout_ms: u64,
    metrics_path: String,
    server_header: bool,
}

struct Shared {
    config: RwLock<RuntimeConfig>,
    shutdown: AtomicBool,
    outstanding: AtomicUsize,
    started: Instant,
}
```
- `fn read_settings(args: &[String]) -> Result<Settings, String>` in main: `parse_cli`, read `--config` file if present (`read_to_string`), `parse_config`, `resolve_settings`, requires root metadata `is_dir()`; returns human-readable error. `--check` calls this and prints `config ok` to stdout; errors to stderr with exit code 2.
- Listener token scheme: `const LISTENER_TOKEN_FLAG: u64 = 1 << 63`; listener event token `= LISTENER_TOKEN_FLAG | (index as u64)`; connection token stays `slot as u64 + 1`. `LoopState.listeners: Vec<TcpListener>`; `accept_connections(shared, state, listener_index)`; `handle_event` dispatches listener index vs connection slot. `loop_main(shared, listeners: Vec<TcpListener>)` registers every listener with `epoll_ctl_add` and the flag token; `main` binds each `settings.binds` entry, fails closed on any bind error, clones each listener per loop, and uses `settings.loops`.
- `Shared.config` replaced per request in `process_input`: read guard once per loop iteration, use `cfg.max_head_bytes` for 431 check, `parse_head_limited(head, cfg.max_target_bytes)`, force close when `conn.served >= cfg.keepalive_requests`, pass `cfg` into `prepare_response` (root, `index_file`, `server_header`), and `sweep_timeouts` uses `cfg.read_timeout_ms`/`write_timeout_ms` with `Conn::expired(now, read_ms, write_ms)` comparing `now.duration_since(self.started).as_millis() >= limit_ms as u128` (Rattle's `Duration::as_millis` returns `u128`).
- `build_empty_response`/`build_416_response`/`prepare_response` take `include_server: bool` and `index_file`/config as needed; all response headers respect `server_header`.
- `main()` flow: `let raw_args: Vec<String> = env::args().collect();` -> `parse_cli`; if `help` print `usage_text()` exit 0; if `version` print `version_text(VERSION)` exit 0; `read_settings` -> if `check` print `config ok` exit 0; subscribe signals before spawning any thread; bind listeners; log/print startup line including version once Task 4 exists (keep `println!("Finito listening on {} serving {}", ...)` for now); spawn loops; wait signals; graceful shutdown.
- Startup errors: print to stderr and `process::exit(2)` (not panic/backtrace).

- [ ] **Step 1: Write failing integration tests**

In `prototype/tests/test_finito.py` add helper:
```python
def run_cli(binary, args, timeout=5):
    return subprocess.run([binary] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

def start_server_args(binary, args):
    process = subprocess.Popen([binary] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # poll until listening on the configured port or timeout 10s; raise with output if exited
```
Keep existing `start_server(binary, root, port)` delegating to `start_server_args(binary, [root, f"127.0.0.1:{port}"])`. Add checks inside `run_tests` before the graceful-shutdown block:
```python
help_run = run_cli(binary, ["--help"])
check(help_run.returncode == 0 and b"Usage" in help_run.stdout, "CLI --help")
version_run = run_cli(binary, ["--version"])
check(version_run.returncode == 0 and version_run.stdout.startswith(b"Finito "), "CLI --version")
bad_flag = run_cli(binary, ["--bogus"])
check(bad_flag.returncode != 0 and b"unknown option" in bad_flag.stderr, "CLI bad flag")
cfg_path = os.path.join(base, "finito.conf")
extra_root = os.path.join(base, "extra_root")
os.makedirs(extra_root, exist_ok=True)
with open(os.path.join(extra_root, "custom.html"), "wb") as handle:
    handle.write(b"custom index\n")
with open(cfg_path, "w", encoding="utf-8") as handle:
    handle.write(f'root = "{extra_root}"\nbind = "127.0.0.1:{free_port()}"\nindex_file = custom.html\nserver_header = false\n')
check(run_cli(binary, ["--config", cfg_path, "--check"]).returncode == 0, "CLI --check valid config")
bad_cfg = os.path.join(base, "bad.conf")
with open(bad_cfg, "w", encoding="utf-8") as handle:
    handle.write("bogus = 1\n")
bad_check = run_cli(binary, ["--config", bad_cfg, "--check"])
check(bad_check.returncode != 0 and b"unknown key" in bad_check.stderr, "CLI --check rejects bad config")
config_port = free_port()
with open(cfg_path, "w", encoding="utf-8") as handle:
    handle.write(f'root = "{extra_root}"\nbind = "127.0.0.1:{config_port}"\nindex_file = custom.html\nserver_header = false\n')
cfg_process = start_server_args(binary, ["--config", cfg_path])
try:
    status, headers, body = request(config_port, "/")
    check(status == 200 and body == b"custom index\n", "config file root and index_file")
    check("server" not in headers, "server_header = false omits Server")
finally:
    cfg_process.terminate(); cfg_process.communicate(timeout=5)
print("PASS CLI and config file")
```
Also test multiple binds: config with two `bind` lines on two free ports in the same server process; GET `/` on both returns 200. Add a `bind` reload rejection later in Task 6.

- [ ] **Step 2: Run integration tests and verify failures**

Sync `prototype` to container, build (`verify.sh all` builds binary), then:
```powershell
docker exec rattle-dev bash -lc 'bash /work/rattle-repo/rattle/prototype/verify.sh all'
```
Expected: existing tests pass but new CLI/config checks fail/hang because flags and config are not implemented; ensure `run_cli` timeout catches old `--help` accidental-server behavior.

- [ ] **Step 3: Implement main.rs changes**

Implement `read_settings`, help/version/check exits, signal subscription before threads, multi-listener binding + tokens, `RuntimeConfig` behind `RwLock` (import `std::sync::RwLock`), config read in `process_input` and `sweep_timeouts`, pass config into `prepare_response`, and dynamic head/target/keepalive/index/server-header settings. Keep `sendfile`/state-machine logic unchanged. Handle borrow rules carefully: scope the read guard in a block and copy scalar fields before mutable borrows of `conn`/`scratch` where needed.

- [ ] **Step 4: Run tests**

```powershell
docker exec rattle-dev bash -lc 'bash /work/rattle-repo/rattle/prototype/verify.sh all'
```
Expected: `PASSED` unit tests, all integration checks including `PASS CLI and config file` and multi-bind; proof/verdict passes.

- [ ] **Step 5: Commit**

```powershell
git add prototype/finito/src/main.rt prototype/tests/test_finito.py
git commit -m "Wire config file, CLI flags and multi-bind settings into server"
```

---

### Task 4: Access and error logging

**Files:**
- Create: `prototype/finito/src/logging.rt`
- Modify: `prototype/finito/src/main.rt`
- Test: `prototype/tests/test_finito.py`

**Interfaces:**
- Consumes: `finito_core::{LogFormat, format_clf_date, format_iso8601_utc}`, `std::fs::{File, OpenOptions}`, `std::io::Write`, `std::sync::Mutex`.
- Produces in `logging.rt`:
```rust
pub enum LogSink { Stdout, Stderr, File(File), Failed }

pub struct Logs {
    pub access: Option<LogSink>,
    pub error: LogSink,
    pub format: LogFormat,
    pub line: String,
}

impl Logs {
    pub fn open(access_path: &str, error_path: &str, format: LogFormat) -> io::Result<Logs>;
    pub fn write_access(
        &mut self, remote: &str, unix_secs: u64, method: &str, target: &str,
        http_10: bool, status: u16, body_bytes: u64,
        referer: Option<&str>, user_agent: Option<&str>,
    );
    pub fn write_error(&mut self, unix_secs: u64, level: &str, message: &str);
}
```
- `Logs::open`: access path empty -> `None`; `"-"` -> `LogSink::Stdout`; otherwise `OpenOptions::new().append(true).create(true).open(path)?`. Error path empty or `"-"` -> `LogSink::Stderr`; else open append+create file (fail startup/reload if open fails). `Failed` only after a runtime write error.
- `write_access`: `combined` line:
`{remote} - - [{format_clf_date(unix_secs)}] "{METHOD} {target} HTTP/1.{0|1}" {status} {body_bytes} "{referer or -}" "{user_agent or -}"`
`common` omits the last two quoted fields. Sanitizer replaces bytes `< 0x20` or `== 0x7f` or `"` with `'?'`/`'` so one line is guaranteed; `remote` and target go through sanitizer too.
- `write_error`: `{format_iso8601_utc(unix_secs)} {level} {message}\n`; level `info`/`warn`/`error`.
- Writes use `write_all`; on file write error print one stderr message and set that sink to `Failed` (no recursion, no panic). `Stdout` uses `println!`, `Stderr` uses `eprintln!`.
- `Shared` gains `logs: Mutex<Logs>` and `started: Instant`; main opens `Logs::open(&settings.access_log, &settings.error_log, settings.log_format)?` before binding; stores `current_settings`.
- `Conn` gains `remote: String` set in `add_connection` from `stream.peer_addr()` formatted with `format!("{}", addr)` (fallback `"-"`). No log formatting when `shared.logs` access is disabled (check `shared.logs.lock()` after prepare only if access path configured; keep a `log_access: bool` in `RuntimeConfig` to avoid locking when off).
- Hook in `process_input`: after computing response status and body bytes (including parse errors, file responses, 304, ranges, HEAD), call access log once with method/target/http_10 and body bytes (for parse errors use method `"-"`, target `"-"`); update `metrics.record_response` in Task 5; log errors at startup/reload/shutdown via `write_error`.
- Error log calls: startup `info "listening on ... serving ..."`, config check errors not server, bind error `error ...` (stderr direct acceptable), shutdown `info "shutting down"`; no per-connection errors.

- [ ] **Step 1: Add failing integration checks**

Extend the config-file test (or add a dedicated block):
```python
log_root = os.path.join(base, "log_root"); os.makedirs(log_root, exist_ok=True)
with open(os.path.join(log_root, "index.html"), "wb") as handle: handle.write(b"logged\n")
access_path = os.path.join(base, "access.log")
error_path = os.path.join(base, "error.log")
log_port = free_port()
log_cfg = os.path.join(base, "log.conf")
with open(log_cfg, "w", encoding="utf-8") as handle:
    handle.write(f'root = "{log_root}"\nbind = "127.0.0.1:{log_port}"\naccess_log = "{access_path}"\nerror_log = "{error_path}"\nlog_format = combined\n')
log_process = start_server_args(binary, ["--config", log_cfg])
try:
    req = (f"GET /index.html HTTP/1.1\r\nHost: x\r\nReferer: http://r/\r\nUser-Agent: ua-test\r\nConnection: close\r\n\r\n").encode()
    status, headers, body = request(log_port, "/index.html")  # existing helper
    # send one raw request with headers for combined fields
    client = Client(log_port); client.sendall(req); s,h,b = client.read_response(); client.close()
    deadline = time.time() + 3.0
    while time.time() < deadline and not os.path.exists(access_path):
        time.sleep(0.05)
    time.sleep(0.1)
    access_text = open(access_path, "r", encoding="utf-8").read()
    check('"GET /index.html HTTP/1.1" 200 7' in access_text and '"http://r/" "ua-test"' in access_text, f"access log combined: {access_text!r}")
    error_text = open(error_path, "r", encoding="utf-8").read()
    check("info" in error_text and "listening" in error_text, f"error log startup: {error_text!r}")
finally:
    log_process.terminate(); log_process.communicate(timeout=5)
print("PASS access and error logs")
```
Also add common-format check (no referer/UA in line) in the same block.

- [ ] **Step 2: Run integration tests and verify failure**

Sync + run `verify.sh all`; expect checks fail because no log files are written. Note old server prints startup to stdout; new error log path file must be created.

- [ ] **Step 3: Implement `logging.rt` and wire into `main.rt`**

Add `mod logging;` at top of `main.rt`, create the module, open logs in main, add Mutex to Shared/Conn remote, hook access/error writes. Use existing `format!("{}", addr)` Display; on `peer_addr` error use `"-"`. Keep formatting allocation bounded by reusing `Logs.line` (clear and push_str/push).

- [ ] **Step 4: Run `verify.sh all` until green**

Expected: new `PASS access and error logs` plus all prior checks and unit tests pass; proof/verdict passes.

- [ ] **Step 5: Commit**

```powershell
git add prototype/finito/src/logging.rt prototype/finito/src/main.rt prototype/tests/test_finito.py
git commit -m "Add access and error logging"
```

---

### Task 5: Metrics endpoint

**Files:**
- Create: `prototype/finito/src/metrics.rt`
- Modify: `prototype/finito/src/main.rt`
- Test: `prototype/tests/test_finito.py`

**Interfaces:**
- Produces in `metrics.rt`:
```rust
pub struct Metrics {
    requests_total: AtomicU64,
    responses_2xx: AtomicU64,
    responses_3xx: AtomicU64,
    responses_4xx: AtomicU64,
    responses_5xx: AtomicU64,
    bytes_sent_total: AtomicU64,
    connections_accepted_total: AtomicU64,
    connections_active: AtomicUsize,
    config_reloads_total: AtomicU64,
}

impl Metrics {
    pub fn new() -> Metrics;
    pub fn record_response(&self, status: u16, body_bytes: u64);
    pub fn connection_accepted(&self);
    pub fn connection_closed(&self);
    pub fn reloaded(&self);
    pub fn render_text(&self, uptime_seconds: u64) -> String;
}
```
- `record_response`: `requests_total.fetch_add(1, Ordering::Relaxed)`, class counter by status (200..=299 -> `responses_2xx`, 300..=399 -> `responses_3xx`, 400..=499 -> `responses_4xx`, 500..=599 -> `responses_5xx`), `bytes_sent_total.fetch_add(body_bytes, Ordering::Relaxed)`.
- `connection_accepted`: increment accepted total and active; `connection_closed`: `connections_active.fetch_add(usize::MAX, Ordering::Relaxed)` (wrapping decrement since Rattle atomics expose `fetch_add`); call accepted in `add_connection` and closed in every `close_slot` path (only when slot was occupied).
- `render_text(uptime_seconds)` returns lines in this exact order/names:
```
finito_requests_total <n>
finito_responses_2xx_total <n>
finito_responses_3xx_total <n>
finito_responses_4xx_total <n>
finito_responses_5xx_total <n>
finito_bytes_sent_total <n>
finito_connections_accepted_total <n>
finito_connections_active <n>
finito_config_reloads_total <n>
finito_uptime_seconds <n>
```
each terminated by `\n`.
- `Shared` gains `metrics: Metrics`; `RuntimeConfig` gains `metrics_path: String`.
- In `process_input`, after reading request and cfg, if `cfg.metrics_path.len() > 0 && target_path_eq(request.target.as_str(), cfg.metrics_path.as_str())`:
  - `let uptime = Instant::now().duration_since(shared.started).as_secs();`
  - `let text = shared.metrics.render_text(uptime);` (snapshot is taken before this request is recorded, so the metrics body excludes the metrics request itself)
  - `let body_len = if HEAD { 0 } else { text.len() as u64 };`
  - Build head: status 200, `Content-Type: text/plain; version=0.0.4; charset=utf-8`, `Content-Length: <text.len()>`, `Cache-Control: no-store`, `Connection: keep-alive/close`; include `Server` per `server_header`; for `HEAD` append no body, for `GET` append `text.as_bytes()` into `conn.out`; call `shared.metrics.record_response(200, body_len)` after building; call `begin_writing`.
  - Access log as usual (bytes 0 for HEAD).
  - Skip filesystem lookup for enabled metrics path.
- Existing response paths call `metrics.record_response(status, body_len)` after computing status/body length; parse errors record 4xx/5xx status with 0 bytes.

- [ ] **Step 1: Add failing integration checks**

```python
metric_root = os.path.join(base, "metric_root"); os.makedirs(metric_root, exist_ok=True)
with open(os.path.join(metric_root, "index.html"), "wb") as handle: handle.write(b"m\n")
metric_port = free_port()
metric_cfg = os.path.join(base, "metric.conf")
with open(metric_cfg, "w", encoding="utf-8") as handle:
    handle.write(f'root = "{metric_root}"\nbind = "127.0.0.1:{metric_port}"\nmetrics_path = "/metrics"\n')
metric_process = start_server_args(binary, ["--config", metric_cfg])
def metric_value(body, name):
    for line in body.decode().splitlines():
        if line.startswith(name + " "):
            return int(line.split()[1])
    raise AssertionError(f"missing metric {name}: {body!r}")
try:
    status, headers, body = request(metric_port, "/index.html")
    check(status == 200 and body == b"m\n", "metrics fixture request")
    status, headers, body = request(metric_port, "/missing")
    check(status == 404, "metrics 404 fixture")
    status, headers, body = request(metric_port, "/metrics")
    check(status == 200 and "text/plain" in headers.get("content-type", ""), "metrics endpoint content type")
    check(metric_value(body, "finito_requests_total") >= 2, "metrics requests_total")
    check(metric_value(body, "finito_responses_4xx_total") >= 1, "metrics 4xx counter")
    check(metric_value(body, "finito_responses_2xx_total") >= 1, "metrics 2xx counter")
    check(metric_value(body, "finito_bytes_sent_total") >= 2, "metrics bytes counter")
    check(metric_value(body, "finito_connections_accepted_total") >= 1, "metrics connections counter")
    status, headers, body = send(metric_port, b"HEAD /metrics HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n", head_only=True)
    check(status == 200 and "content-length" in headers, "metrics HEAD")
finally:
    metric_process.terminate(); metric_process.communicate(timeout=5)
print("PASS metrics endpoint")
```
Note: `request()` helper opens a fresh connection per call; the exact counter values depend on implementation order, so assert `>=` as above.

- [ ] **Step 2: Run and confirm failure**

Run `verify.sh all`; new checks fail with 404 on `/metrics`.

- [ ] **Step 3: Implement `metrics.rt`, add to `Shared`, wire handler/counters**

Add `mod metrics;` and `use metrics::Metrics;`; initialize `metrics: Metrics::new()` in Shared. Increment on every response path and connection open/close. Keep metrics disabled fast path: only check target path when `cfg.metrics_path` non-empty.

- [ ] **Step 4: Run tests green and update expected count**

Run `verify.sh all`; expected `ALL <count> CHECKS PASSED` including all prior tests; adjust docs later.

- [ ] **Step 5: Commit**

```powershell
git add prototype/finito/src/metrics.rt prototype/finito/src/main.rt prototype/tests/test_finito.py
git commit -m "Add Prometheus metrics endpoint"
```

---

### Task 6: SIGHUP reload and log reopen

**Files:**
- Modify: `prototype/finito/src/main.rt`
- Modify: `prototype/tests/test_finito.py`

**Interfaces:**
- Consumes: `Task 1-5` types (`Settings`, `Logs`, `RuntimeConfig`, `Metrics`, `read_settings`), `Signals::wait()`.
- Produces:
  - `fn runtime_from_settings(settings: &Settings) -> RuntimeConfig`
  - `fn reload_server(shared: &Arc<Shared>, current: &mut Settings, raw_args: &[String], default_loops: usize)` returning `bool` success.
  - `Shared.config: RwLock<RuntimeConfig>`, `Shared.logs: Mutex<Logs>`, `Shared.metrics: Metrics`, `started: Instant`.
- Main signal loop:
```rust
loop {
    let signal = match signals.wait() { Ok(s) => s, Err(_) => continue };
    match signal {
        Signal::Hangup => { reload_server(&shared, &mut current_settings, &raw_args, default_loops); }
        Signal::Interrupt | Signal::Terminate => { break; }
        _ => {}
    }
}
```
- `reload_server`:
  1. `let new_settings = match read_settings(raw_args) { Ok(s) => s, Err(e) => { log error; return false; } }`.
  2. Reject immutable changes: if `new.binds != current.binds || new.loops != current.loops || new.max_connections_per_loop != current.max_connections_per_loop`, log `error "config reload requires restart: bind/loops/max_connections_per_loop changed"`, return false.
  3. `let new_logs = match Logs::open(...) { Ok(l) => l, Err(e) => { log old error; return false; } }`.
  4. Swap config: `{ let mut guard = shared.config.write(); *guard = runtime_from_settings(&new_settings); }`; swap logs: `{ let mut guard = shared.logs.lock(); *guard = new_logs; }`; `shared.metrics.reloaded(); *current = new_settings;`; write `info "config reloaded"` via new logs; return true.
- Ensure `process_input`/`sweep_timeouts` take read lock per loop iteration and drop it before loop continues; no lock held across blocking syscalls (`sendfile`, `write_chunk` happen outside lock by reading needed scalars first).
- `SIGHUP` must not set shutdown.

- [ ] **Step 1: Add failing integration checks**

```python
reload_root_a = os.path.join(base, "reload_a"); os.makedirs(reload_root_a, exist_ok=True)
reload_root_b = os.path.join(base, "reload_b"); os.makedirs(reload_root_b, exist_ok=True)
with open(os.path.join(reload_root_a, "index.html"), "wb") as handle: handle.write(b"root-a\n")
with open(os.path.join(reload_root_b, "index.html"), "wb") as handle: handle.write(b"root-b\n")
reload_port = free_port()
reload_cfg = os.path.join(base, "reload.conf")
reload_err = os.path.join(base, "reload-err.log")
def write_reload_cfg(root_path, bind_port, extra=""):
    with open(reload_cfg, "w", encoding="utf-8") as handle:
        handle.write(f'root = "{root_path}"\nbind = "127.0.0.1:{bind_port}"\nerror_log = "{reload_err}"\nmetrics_path = "/metrics"\n' + extra)
write_reload_cfg(reload_root_a, reload_port)
reload_process = start_server_args(binary, ["--config", reload_cfg])
try:
    status, _, body = request(reload_port, "/")
    check(status == 200 and body == b"root-a\n", "reload fixture root A")
    write_reload_cfg(reload_root_b, reload_port)
    reload_process.send_signal(signal.SIGHUP)
    deadline = time.time() + 5.0; body = b""
    while time.time() < deadline:
        try:
            status, _, body = request(reload_port, "/")
            if status == 200 and body == b"root-b\n": break
        except OSError: pass
        time.sleep(0.05)
    check(body == b"root-b\n", f"SIGHUP reloads root: {body!r}")
    time.sleep(0.1)
    err_text = open(reload_err, "r", encoding="utf-8").read()
    check("config reloaded" in err_text, f"reload log line: {err_text!r}")
    status, _, body = request(reload_port, "/metrics")
    check(metric_value(body, "finito_config_reloads_total") >= 1, "reload counter")
    # Invalid config keeps old config alive
    with open(reload_cfg, "w", encoding="utf-8") as handle:
        handle.write("unknown_key = 1\n")
    reload_process.send_signal(signal.SIGHUP)
    time.sleep(0.2)
    status, _, body = request(reload_port, "/")
    check(status == 200 and body == b"root-b\n", "invalid reload keeps old config")
    # Immutable bind change rejected, server keeps serving
    new_bind = free_port()
    write_reload_cfg(reload_root_a, new_bind)
    reload_process.send_signal(signal.SIGHUP)
    time.sleep(0.2)
    status, _, body = request(reload_port, "/")
    check(status == 200 and body == b"root-b\n", "bind reload rejected")
finally:
    reload_process.terminate(); reload_process.communicate(timeout=5)
print("PASS SIGHUP reload")
```
Also test config file unchanged `SIGHUP` (reopens logs) and that `SIGTERM` still exits gracefully.

- [ ] **Step 2: Run and verify failure**

Run `verify.sh all`; expected: SIGHUP currently triggers shutdown so check fails/exits early.

- [ ] **Step 3: Implement reload loop and lock discipline**

Implement the signal loop and `reload_server`; update `Shared` to hold `RwLock<RuntimeConfig>` and `Mutex<Logs>`; update every config access to take read/write guards correctly; make startup open `Logs` and use error log for startup; ensure logging in reload uses the new logs after swap (or old logs on failure).

- [ ] **Step 4: Run tests green**

Run `verify.sh all`; ensure `PASS SIGHUP reload` and all prior tests pass; graceful shutdown still passes. Also run the integration suite twice to catch flakiness.

- [ ] **Step 5: Commit**

```powershell
git add prototype/finito/src/main.rt prototype/tests/test_finito.py
git commit -m "Add SIGHUP config reload and log reopen"
```

---

### Task 7: Packaging, sample config, systemd unit and release script

**Files:**
- Create: `prototype/config/finito.conf.example`
- Create: `prototype/Dockerfile`
- Create: `prototype/contrib/finito.service`
- Create: `prototype/release.sh`
- Modify: `prototype/README.md` (usage/config/logging/metrics/packaging sections)
- Modify: `README.md` (summary links/status)
- Modify: `prototype/CAPABILITIES.md` (mark config/logging/metrics/reload/version/packaging closed or partial; update scorecard)

**Interfaces:**
- `finito --version` prints `Finito 0.2.0`.
- Sample config must include every key from Task 1 with comments and defaults.
- `release.sh` usage: `bash prototype/release.sh [OUTPUT_DIR]`; requires `prototype/dist/finito`; copies binary, `config/finito.conf.example`, `contrib/finito.service`, `README.md`, `PERFORMANCE.md`, writes `SHA256SUMS` with `sha256sum` (run from `prototype/` or resolve script directory), exits non-zero on missing binary.

- [ ] **Step 1: Create packaging files**

`prototype/config/finito.conf.example`:
```ini
# Finito configuration (see prototype/README.md)
# Lines are "key = value"; # starts a comment. Unknown or duplicate keys fail startup.
root = "/srv/site"
# Repeat bind lines for multiple addresses, e.g. IPv6 [::1]:8080
bind = "127.0.0.1:8080"
# loops = 4                       # 1..8, default min(available_parallelism, 8)
# max_connections_per_loop = 4096 # 16..4096
# read_timeout_ms = 10000         # 100..600000
# write_timeout_ms = 30000        # 100..600000
# keepalive_requests = 1000       # 1..1000000
# max_head_bytes = 16384          # 1024..65536
# max_target_bytes = 8192         # 256..16384
# index_file = "index.html"
# access_log = ""                 # path, "-" for stdout, empty disables
# error_log = ""                  # path, "-" for stderr, empty uses stderr
# log_format = combined           # combined | common
# metrics_path = ""               # empty disables; "/metrics" enables
# server_header = true
```
`prototype/Dockerfile`:
```dockerfile
FROM debian:bookworm-slim
COPY dist/finito /usr/local/bin/finito
COPY config/finito.conf.example /etc/finito/finito.conf
RUN mkdir -p /srv/site && chmod 0755 /usr/local/bin/finito
USER 65534:65534
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/finito"]
CMD ["--config", "/etc/finito/finito.conf"]
```
(If the binary needs libc from the base and bookworm-slim is not available locally, document the build command in README; do not run network pulls in tests.)

`prototype/contrib/finito.service`:
```ini
[Unit]
Description=Finito verified HTTP/1.1 static origin
After=network.target

[Service]
Type=simple
ExecStart=/usr/local/bin/finito --config /etc/finito/finito.conf
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure
RestartSec=1
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadOnlyPaths=/srv/site
CapabilityBoundingSet=
AmbientCapabilities=
User=www-data
Group=www-data

[Install]
WantedBy=multi-user.target
```
`prototype/release.sh`:
```bash
#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="${1:-$here/release}"
bin="$here/dist/finito"
[ -x "$bin" ] || { echo "missing $bin" >&2; exit 1; }
version="$("$bin" --version 2>/dev/null || true)"
[ -n "$version" ] || version="Finito unknown"
mkdir -p "$out"
cp "$bin" "$out/finito"
cp "$here/config/finito.conf.example" "$out/finito.conf.example"
cp "$here/contrib/finito.service" "$out/finito.service"
cp "$here/README.md" "$out/README.md"
cp "$here/PERFORMANCE.md" "$out/PERFORMANCE.md"
(cd "$out" && sha256sum finito finito.conf.example finito.service README.md PERFORMANCE.md > SHA256SUMS)
printf '%s\n' "$version" > "$out/VERSION"
echo "release written to $out ($version)"
```
(Adjust if running the binary requires Linux; release.sh is run in the container.)

- [ ] **Step 2: Verify packaging artifacts**

Run in container (after syncing prototype):
```powershell
docker exec rattle-dev bash -lc 'cd /work/rattle-repo/rattle/prototype && bash -n release.sh && bash release.sh /work/finito-release && cat /work/finito-release/VERSION && (cd /work/finito-release && sha256sum -c SHA256SUMS)'
```
Expected: `release written ... (Finito 0.2.0)` and all files OK. Validate sample config with `finito --config ... --check` inside container after replacing root/bind? The example uses `/srv/site` which may not exist; create `/srv/site` or use a temp test config in the integration suite; do not run `--check` on the example unless root exists.

- [ ] **Step 3: Update documentation**

Add to `prototype/README.md`: Configuration file (format, keys table/defaults, sample), CLI reference (`--help`, `--version`, `--check`, precedence, legacy args), Logging (formats, paths), Metrics (names, endpoint config), Reload (SIGHUP rules), Packaging (Dockerfile/systemd/release.sh). Update `Verify` and `Run` sections to show `--config`. Update `Results` with new test counts/logs after Task 8. Update `CAPABILITIES.md` rows: configuration file ✅, graceful reload ✅ (SIGHUP with immutable bind/loops caveat), access/error log ✅, metrics ✅ (plain text endpoint, no histogram), distribution packaging ⚠️ (binary/container/systemd/release script exist; no distro package yet), and scorecard operations row. Update root `README.md` summary and binary hash/size/test counts after final build.

- [ ] **Step 4: Commit**

```powershell
git add prototype/config/finito.conf.example prototype/Dockerfile prototype/contrib/finito.service prototype/release.sh prototype/README.md README.md prototype/CAPABILITIES.md
git commit -m "Add config example, packaging artifacts and operations docs"
```

---

### Task 8: Final verification, benchmark smoke, results and commit

**Files:**
- Modify: `prototype/results/verify.log`, `prototype/results/integration.log`, `prototype/results/bench/*` (only if benchmark smoke refreshed; do not alter old 3x5s results unless rerun)
- Modify: `README.md`, `prototype/README.md`, `prototype/CAPABILITIES.md`, `prototype/PERFORMANCE.md` (test counts, binary hash/size, config default path)
- Modify: `prototype/bench/finito.conf` (new config file for benchmark; logging/metrics off, matching defaults) and `prototype/bench/run_bench.sh` (launch Finito via `--config finito.conf` or keep positional args? Prefer config file smoke test only; if run_bench.sh changed, document it)

**Interfaces:** none new; consumes all prior tasks.

- [ ] **Step 1: Sync and run full verification**

```powershell
docker exec rattle-dev bash -lc 'rm -rf /work/rattle-repo/rattle/prototype'
docker cp 'G:\Projects\Finito a Rattle Web Server\prototype' rattle-dev:/work/rattle-repo/rattle/
docker exec rattle-dev bash -lc 'bash /work/rattle-repo/rattle/prototype/verify.sh all > /work/verify.log 2>&1; rc=$?; tail -60 /work/verify.log; echo VERIFY_EXIT=$rc'
```
Expected: exit 0, all unit tests pass (`22+ passed, 0 failed`), all integration checks pass (the suite must print a total greater than 139; record the exact printed count), proof/verdict passes. Record actual counts from output.

- [ ] **Step 2: Run integration suite again for reload flakiness**

```powershell
docker exec rattle-dev bash -lc 'python3 /work/rattle-repo/rattle/prototype/tests/test_finito.py /work/rattle-repo/rattle/bazel-bin/prototype/finito/finito > /work/integration.log 2>&1; rc=$?; tail -5 /work/integration.log; echo INTEG_EXIT=$rc'
```
Expected exit 0. Copy `/work/verify.log` and `/work/integration.log` into `prototype/results/`.

- [ ] **Step 3: Copy final binary and record hash/size**

```powershell
docker cp rattle-dev:/work/rattle-repo/rattle/bazel-bin/prototype/finito/finito 'G:\Projects\Finito a Rattle Web Server\prototype\dist\finito'
docker cp rattle-dev:/work/rattle-repo/rattle/bazel-bin/prototype/finito/finito rattle-dev:/work/bench/bin/finito
docker exec rattle-dev bash -lc 'sha256sum /work/bench/bin/finito; stat -c %s /work/bench/bin/finito'
```
Update every documented binary hash/size (root README, prototype README, PERFORMANCE.md).

- [ ] **Step 4: Benchmark smoke test (no regression)**

In container, run a short smoke with the new binary and a benchmark config (logging/metrics off) or current positional invocation:
```powershell
docker exec rattle-dev bash -lc 'cd /work/bench && SERVER=finito WARMUP=1 DURATION=1 RUNS=1 bash run_bench.sh > /work/bench_smoke.log 2>&1; rc=$?; echo SMOKE_EXIT=$rc; grep -E "finito_ka_1k.bin_run1|Finito" /work/bench_smoke.log | head -10'
```
Check 1k.bin c=100 is within noise of ~516k (roughly >= ~450k on a 1s smoke). If the harness does not support single-server filtering, run the full short sweep only if time permits; record the smoke command/log path in `prototype/README.md` notes. Do not overwrite the recorded 3x5 s benchmark results unless a full run is repeated.

- [ ] **Step 5: Restart demo and verify**

Rebuild/copy binary to `prototype/dist/finito`, restart container `finito` with the new binary (existing volume mounts), `curl.exe -sS -i http://127.0.0.1:8080/`, verify `200 OK` and `Vary: Accept-Encoding`/headers; update the manual request block timestamp in `prototype/README.md` from the actual output.

- [ ] **Step 6: Commit and push**

```powershell
git add -A
git commit -m "Complete Phase A operations shell: config, CLI, logging, metrics, reload, packaging"
git push origin main
```
Verify `git ls-remote origin main` equals `git rev-parse HEAD`.

---

## Self-review notes (completed while writing)

- Spec §2.1 config format/keys/ranges/errors -> Task 1.
- Spec §2.2 CLI flags/precedence/check/help/version -> Task 1 + Task 3.
- Spec §2.3 SIGHUP reload/immutable rejection/graceful shutdown -> Task 6.
- Spec §2.4 access/error logs -> Task 4.
- Spec §2.5 metrics names/endpoint -> Task 5.
- Spec §2.6 version/sample config/Dockerfile/systemd/release script -> Task 7 + Task 3 (`VERSION`).
- Spec §2.7 unit/integration tests -> Tasks 1-6 + Task 8.
- Spec §3 architecture (`finito_core` pure, server modules, data flow) -> Tasks 1-6.
- Spec §4 dynamic gzip boundary documented; no Phase A code.
- Spec §5 acceptance criteria -> Task 8.
- Checked names: `Logs`, `LogSink`, `Metrics`, `RuntimeConfig`, `Settings`, `FileConfig`, `CliOptions`, `parse_head_limited`, `normalize_url_path_limited`, `target_path_eq`, `format_clf_date`, `format_iso8601_utc`, `read_settings`, `reload_server`, `LISTENER_TOKEN_FLAG` are consistent across tasks.
- No placeholder steps; test snippets use actual expected strings; any epoch expectation in Task 2 must be verified against `date -u -d @<epoch>` before committing.
