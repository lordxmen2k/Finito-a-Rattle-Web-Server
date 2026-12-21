#!/usr/bin/env bash
# Benchmark Finito against nginx, lighttpd and Caddy on loopback.
#
# Expected layout in the build container:
#   /work/bench/bin/finito     verified Finito binary
#   /work/bench/*.conf, Caddyfile, run_bench.sh, fixture.py
#   /work/bench/site/          generated fixture (by fixture.py)
#   /work/bench/logs, raw/     output
#
# Server processes are pinned to CPUs 0-3 and wrk to CPUs 4-7, so client and
# server never share a core.  Override with SERVER_CPUS=... CLIENT_CPUS=...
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
FILES=(1k.bin 64k.bin 1m.bin)
CLOSE_FILE="1k.bin"

mkdir -p "$LOGS" "$RAW"

echo "== environment =="
uname -a
nproc
grep -m1 'model name' /proc/cpuinfo || true
echo "nginx: $(nginx -v 2>&1)"
echo "lighttpd: $(lighttpd -v 2>&1 | head -1)"
echo "caddy: $(/opt/caddy/caddy version)"
echo "wrk: $(wrk --version 2>&1 | head -1)"
echo "finito: $(sha256sum "$BIN")"
echo "pinning: server=$SERVER_CPUS client=$CLIENT_CPUS t=$THREADS c=$CONNS warmup=${WARMUP}s duration=${DURATION}s runs=$RUNS"
echo

python3 "$BENCH/fixture.py" "$SITE" > "$LOGS/fixture.log"
# Warm the page cache for the fixture files.
cat "$SITE/1k.bin" "$SITE/64k.bin" "$SITE/1m.bin" > /dev/null

SERVER_PID=""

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

run_wrk() {
    # run_wrk <name> <port> <mode> <file> <label> <duration>
    local name="$1" port="$2" mode="$3" file="$4" label="$5" dur="$6"
    local out="$RAW/${name}_${mode}_${file}_${label}.log"
    local args=(-t"$THREADS" -c"$CONNS" -d"${dur}s" --latency)
    if [ "$mode" = "close" ]; then
        args+=(-H "Connection: close")
    fi
    taskset -c "$CLIENT_CPUS" wrk "${args[@]}" "http://127.0.0.1:$port/$file" > "$out" 2>&1
    echo "  [$name $mode $file $label] $(grep -E 'Requests/sec|Non-2xx|Socket errors' "$out" | tr '\n' ' ')"
}

bench_keepalive() {
    local name="$1" port="$2"
    for file in "${FILES[@]}"; do
        run_wrk "$name" "$port" ka "$file" warmup "$WARMUP"
        for r in $(seq 1 "$RUNS"); do
            run_wrk "$name" "$port" ka "$file" "run$r" "$DURATION"
        done
    done
}

bench_close() {
    local name="$1" port="$2"
    run_wrk "$name" "$port" close "$CLOSE_FILE" warmup "$WARMUP"
    for r in $(seq 1 "$RUNS"); do
        run_wrk "$name" "$port" close "$CLOSE_FILE" "run$r" "$DURATION"
    done
}

declare -A PORTS=([finito]=9001 [nginx]=9002 [lighttpd]=9003 [caddy]=9004)

for name in finito nginx lighttpd caddy; do
    stop_current
    echo "== server: $name =="
    "start_$name" || { echo "failed to start $name"; stop_current; continue; }
    bench_keepalive "$name" "${PORTS[$name]}"
    bench_close "$name" "${PORTS[$name]}"
    stop_current
done

echo
echo "done; raw logs in $RAW"
