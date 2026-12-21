#!/usr/bin/env bash
# Benchmark Finito against nginx, lighttpd and Caddy on loopback.
#
# Expected layout in the build container:
#   /work/bench/bin/finito     verified Finito binary
#   /work/bench/*.conf, Caddyfile, run_bench.sh, fixture.py
#   /work/bench/site/          generated fixture (by fixture.py)
#   /work/bench/logs, raw/     output
#
# Server processes are pinned to CPUs 0-3 and load generators to CPUs 4-7, so
# client and server never share a core.  Override with SERVER_CPUS=... CLIENT_CPUS=...
#
# Measured workloads per server:
#   keep-alive 1k/64k/1m/8m at c=100
#   Connection: close 1k.bin at c=100
#   keep-alive concurrency sweep 1k.bin at c=1, 16, 1000 (100 is the baseline row)
#   HEAD 1m.bin (compiled multi-threaded load_client.c; Python fallback)
#   Range bytes=0-1023 on 1m.bin
#   If-None-Match on 1k.bin (uses the server's own ETag, fetched at startup)
#   mixed paths (hello.txt, 1k, 64k, 1m, sub/index.html)
#   HTTP/1.0 keep-alive via single-threaded ab on 1k.bin
#   HTTP/1.0 keep-alive via compiled multi-threaded load_client.c on 1k.bin
#   cold-cache GET latency on 1m.bin and 8m.bin (posix_fadvise eviction)
# Every timed run also records summed CPU time and peak RSS of the server's
# process tree via sampler.py.
set -u

BENCH="${BENCH:-/work/bench}"
SITE="$BENCH/site"
LOGS="$BENCH/logs"
RAW="$BENCH/raw"
BIN="$BENCH/bin/finito"
SERVER_CPUS="${SERVER_CPUS:-0-3}"
CLIENT_CPUS="${CLIENT_CPUS:-4-7}"
WARMUP="${WARMUP:-2}"
DURATION="${DURATION:-5}"
RUNS="${RUNS:-3}"
CONNS="${CONNS:-100}"
THREADS="${THREADS:-4}"
AB_REQUESTS="${AB_REQUESTS:-200000}"
FILES=(1k.bin 64k.bin 1m.bin 8m.bin)
SWEEP_CONNS=(1 16 1000)

mkdir -p "$LOGS" "$RAW"
rm -f "$RAW"/*.log "$RAW"/*.json "$RAW"/*.txt

LOADER="$BENCH/bin/load_client"
LOADER_OK=0
if [ -f "$BENCH/load_client.c" ] && command -v gcc >/dev/null 2>&1; then
    if gcc -O2 -pthread -o "$LOADER" "$BENCH/load_client.c" > "$LOGS/load_client-build.log" 2>&1; then
        LOADER_OK=1
    else
        echo "load_client build failed; see $LOGS/load_client-build.log" >&2
    fi
fi

cat > "$BENCH/range.lua" <<'EOF'
wrk.method = "GET"
wrk.headers["Range"] = "bytes=0-1023"
EOF

cat > "$BENCH/mix.lua" <<'EOF'
local paths = {"/hello.txt", "/1k.bin", "/64k.bin", "/1m.bin", "/sub/index.html", "/1k.bin"}
local index = 0
function request()
    index = index + 1
    return wrk.format("GET", paths[(index % #paths) + 1])
end
EOF

echo "== environment =="
uname -a
nproc
grep -m1 'model name' /proc/cpuinfo || true
echo "nginx: $(nginx -v 2>&1)"
echo "lighttpd: $(lighttpd -v 2>&1 | head -1)"
echo "caddy: $(/opt/caddy/caddy version)"
echo "wrk: $(wrk --version 2>&1 | head -1)"
echo "ab: $(ab -V 2>&1 | head -1)"
echo "python: $(python3 --version)"
if [ "$LOADER_OK" = "1" ]; then
    echo "load_client: $(sha256sum "$LOADER")"
else
    echo "load_client: unavailable (HEAD uses Python fallback; http10c skipped)"
fi
echo "finito: $(sha256sum "$BIN")"
echo "pinning: server=$SERVER_CPUS client=$CLIENT_CPUS t=$THREADS c=$CONNS warmup=${WARMUP}s duration=${DURATION}s runs=$RUNS ab_requests=$AB_REQUESTS"
echo

python3 "$BENCH/fixture.py" "$SITE" > "$LOGS/fixture.log"
# Warm the page cache for the fixture files.
cat "$SITE/1k.bin" "$SITE/64k.bin" "$SITE/1m.bin" "$SITE/8m.bin" > /dev/null

SERVER_PID=""
SAMPLER_PID=""

wait_port() {
    local port="$1"
    for _ in $(seq 1 100); do
        if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$port/1k.bin"; then
            return 0
        fi
        sleep 0.1
    done
    echo "server on port $port did not become ready" >&2
    return 1
}

stop_current() {
    stop_sampler
    if [ -n "$SERVER_PID" ]; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
        SERVER_PID=""
    fi
    pkill -x finito 2>/dev/null || true
    pkill -x lighttpd 2>/dev/null || true
    pkill -f '/opt/caddy/caddy' 2>/dev/null || true
    pkill -f 'nginx: master process' 2>/dev/null || true
    pkill -f 'nginx: worker process' 2>/dev/null || true
    sleep 0.5
}

start_finito() {
    taskset -c "$SERVER_CPUS" "$BIN" "$SITE" 127.0.0.1:9001 > "$LOGS/finito.log" 2>&1 &
    SERVER_PID=$!
    wait_port 9001
}

start_nginx() {
    rm -f "$LOGS/nginx.pid"
    taskset -c "$SERVER_CPUS" nginx -c "$BENCH/nginx.conf" > "$LOGS/nginx-stdout.log" 2>&1 &
    SERVER_PID=$!
    wait_port 9002
}

start_lighttpd() {
    taskset -c "$SERVER_CPUS" lighttpd -D -f "$BENCH/lighttpd.conf" > "$LOGS/lighttpd-stdout.log" 2>&1 &
    SERVER_PID=$!
    wait_port 9003
}

start_caddy() {
    mkdir -p "$BENCH/caddy-home" "$BENCH/caddy-data" "$BENCH/caddy-config"
    taskset -c "$SERVER_CPUS" env HOME="$BENCH/caddy-home" \
        XDG_DATA_HOME="$BENCH/caddy-data" XDG_CONFIG_HOME="$BENCH/caddy-config" \
        GOMAXPROCS=4 /opt/caddy/caddy run --config "$BENCH/Caddyfile" --adapter caddyfile \
        > "$LOGS/caddy.log" 2>&1 &
    SERVER_PID=$!
    wait_port 9004
}

write_cond_script() {
    local name="$1" port="$2"
    local etag
    etag=$(curl -sI --max-time 2 "http://127.0.0.1:$port/1k.bin" | tr -d '\r' | awk -F': *' 'tolower($1)=="etag" {print $2; exit}')
    if [ -z "$etag" ]; then
        etag="*"
    fi
    python3 - "$etag" "$BENCH/cond_${name}.lua" <<'PY'
import json
import sys

etag, out = sys.argv[1], sys.argv[2]
with open(out, "w", encoding="utf-8", newline="\n") as handle:
    handle.write('wrk.method = "GET"\n')
    handle.write('wrk.headers["If-None-Match"] = ' + json.dumps(etag) + "\n")
PY
    echo "  conditional ETag for $name: $etag"
}

start_sampler() {
    local out="$1"
    python3 "$BENCH/sampler.py" "$SERVER_PID" "$out" &
    SAMPLER_PID=$!
}

stop_sampler() {
    if [ -n "$SAMPLER_PID" ]; then
        kill -TERM "$SAMPLER_PID" 2>/dev/null || true
        wait "$SAMPLER_PID" 2>/dev/null || true
        SAMPLER_PID=""
    fi
}

run_measure() {
    # run_measure <name> <port> <kind> <file> <label> <duration> <connections>
    local name="$1" port="$2" kind="$3" file="$4" label="$5" dur="$6" conns="$7"
    local base="${name}_${kind}_${file}_${label}"
    local out="$RAW/${base}.log"
    if [ "$label" != "warmup" ]; then
        start_sampler "$RAW/cpu_${base}.json"
    fi
    if [ "$kind" = "head" ] && [ "$LOADER_OK" = "1" ]; then
        taskset -c "$CLIENT_CPUS" "$LOADER" --url "http://127.0.0.1:$port/$file" \
            --connections "$conns" --seconds "$dur" --method HEAD --version 1.1 > "$out" 2>&1
    elif [ "$kind" = "http10c" ] && [ "$LOADER_OK" = "1" ]; then
        taskset -c "$CLIENT_CPUS" "$LOADER" --url "http://127.0.0.1:$port/$file" \
            --connections "$conns" --seconds "$dur" --method GET --version 1.0 > "$out" 2>&1
    elif [ "$kind" = "head" ]; then
        taskset -c "$CLIENT_CPUS" python3 "$BENCH/head_load.py" \
            "http://127.0.0.1:$port/$file" "$conns" "$dur" "$THREADS" > "$out" 2>&1
    else
        local threads="$THREADS"
        if [ "$conns" -lt "$threads" ]; then threads="$conns"; fi
        local args=(-t"$threads" -c"$conns" -d"${dur}s" --latency)
        case "$kind" in
            close) args+=(-H "Connection: close") ;;
            range) args+=(-s "$BENCH/range.lua") ;;
            cond) args+=(-s "$BENCH/cond_${name}.lua") ;;
            mix) args+=(-s "$BENCH/mix.lua") ;;
        esac
        local url="http://127.0.0.1:$port/$file"
        if [ "$kind" = "mix" ]; then url="http://127.0.0.1:$port/"; fi
        taskset -c "$CLIENT_CPUS" wrk "${args[@]}" "$url" > "$out" 2>&1
    fi
    if [ "$label" != "warmup" ]; then
        stop_sampler
    fi
    echo "  [$base] $(grep -E 'Requests/sec|Non-2xx|Socket errors' "$out" | head -3 | tr '\n' ' ')"
}

measure_cell() {
    local name="$1" port="$2" kind="$3" file="$4" conns="$5"
    run_measure "$name" "$port" "$kind" "$file" warmup "$WARMUP" "$conns"
    local r
    for r in $(seq 1 "$RUNS"); do
        run_measure "$name" "$port" "$kind" "$file" "run$r" "$DURATION" "$conns"
    done
}

run_ab() {
    local name="$1" port="$2" label="$3"
    local base="${name}_http10_1k.bin_${label}"
    local out="$RAW/${base}.log"
    if [ "$label" != "warmup" ]; then
        start_sampler "$RAW/cpu_${base}.json"
    fi
    taskset -c "$CLIENT_CPUS" ab -n "$AB_REQUESTS" -c "$CONNS" -k \
        "http://127.0.0.1:$port/1k.bin" > "$out" 2>&1
    if [ "$label" != "warmup" ]; then
        stop_sampler
    fi
    echo "  [$base] $(grep -E 'Requests per second|Failed requests' "$out" | tr '\n' ' ')"
}

measure_ab() {
    local name="$1" port="$2"
    run_ab "$name" "$port" warmup
    local r
    for r in $(seq 1 "$RUNS"); do
        run_ab "$name" "$port" "run$r"
    done
}

measure_cold() {
    local name="$1" port="$2" file="$3"
    local out="$RAW/cold_${name}_${file}.json"
    python3 "$BENCH/cold_probe.py" "$SITE/$file" "$port" "/$file" 11 "$out" > /dev/null 2>&1 || true
    echo "  [cold_${name}_${file}] $(grep -E '"total_ms_median"|"ttfb_ms_median"|"ok"|"last_error"' "$out" 2>/dev/null | tr '\n' ' ')"
}

bench_server() {
    local name="$1" port="$2"
    local file conns
    for file in "${FILES[@]}"; do
        measure_cell "$name" "$port" ka "$file" "$CONNS"
    done
    measure_cell "$name" "$port" close 1k.bin "$CONNS"
    measure_cell "$name" "$port" head 1m.bin "$CONNS"
    measure_cell "$name" "$port" range 1m.bin "$CONNS"
    measure_cell "$name" "$port" cond 1k.bin "$CONNS"
    measure_cell "$name" "$port" mix mix "$CONNS"
    measure_ab "$name" "$port"
    if [ "$LOADER_OK" = "1" ]; then
        measure_cell "$name" "$port" http10c 1k.bin "$CONNS"
    fi
    for conns in "${SWEEP_CONNS[@]}"; do
        measure_cell "$name" "$port" "ka${conns}" 1k.bin "$conns"
    done
    measure_cold "$name" "$port" 1m.bin
    measure_cold "$name" "$port" 8m.bin
}

declare -A PORTS=([finito]=9001 [nginx]=9002 [lighttpd]=9003 [caddy]=9004)

for name in finito nginx lighttpd caddy; do
    stop_current
    echo "== server: $name =="
    "start_$name" || { echo "failed to start $name"; stop_current; continue; }
    write_cond_script "$name" "${PORTS[$name]}"
    bench_server "$name" "${PORTS[$name]}"
    stop_current
done

echo
echo "done; raw logs in $RAW"
