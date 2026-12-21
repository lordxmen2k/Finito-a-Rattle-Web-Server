#!/usr/bin/env python3
"""Summarize benchmark raw logs into median tables.

Usage: python3 summarize.py [/work/bench/raw] [output.md]

Reads wrk logs, head_load logs, ab logs and sampler JSON files. The summary is
grouped by workload; medians are across runs (default 3).
"""
import glob
import json
import os
import re
import statistics
import sys

UNIT = {"us": 1e-3, "ms": 1.0, "s": 1000.0}
STYLE_ORDER = ["finito", "nginx", "lighttpd", "caddy"]
FILES = ["1k.bin", "64k.bin", "1m.bin", "8m.bin"]
SWEEP = [("ka1", "1", "1k.bin"), ("ka16", "16", "1k.bin"), ("ka", "100", "1k.bin"), ("ka1000", "1000", "1k.bin")]
WORKLOADS = [
    ("HEAD 1m.bin", "head", "1m.bin"),
    ("Range bytes=0-1023 on 1m.bin", "range", "1m.bin"),
    ("If-None-Match on 1k.bin", "cond", "1k.bin"),
    ("Mixed paths (hello/1k/64k/1m/sub/index.html)", "mix", "mix"),
]


def parse_time(value, unit):
    return float(value) * UNIT[unit]


def parse_wrk(text):
    rps = re.search(r"Requests/sec:\s+([\d.]+)", text)
    if not rps:
        return None
    transfer_m = re.search(r"Transfer/sec:\s+([\d.]+)([KMG]?B)", text)
    transfer = 0.0
    if transfer_m:
        transfer = float(transfer_m.group(1)) * {
            "B": 1,
            "KB": 1024,
            "MB": 1024**2,
            "GB": 1024**3,
        }[transfer_m.group(2)]
    lat = re.search(
        r"Latency\s+([\d.]+)(us|ms|s)\s+([\d.]+)(us|ms|s)\s+([\d.]+)(us|ms|s)", text
    )
    p50 = re.search(r"50%\s+([\d.]+)(us|ms|s)", text)
    p99 = re.search(r"99%\s+([\d.]+)(us|ms|s)", text)
    errors = {"connect": 0, "read": 0, "write": 0, "timeout": 0}
    em = re.search(r"Socket errors: connect (\d+), read (\d+), write (\d+), timeout (\d+)", text)
    if em:
        errors = {
            k: int(em.group(i))
            for i, k in enumerate(["connect", "read", "write", "timeout"], 1)
        }
    total = re.search(r"(\d+) requests in", text)
    return {
        "rps": float(rps.group(1)),
        "transfer": transfer,
        "lat_avg_ms": parse_time(lat.group(1), lat.group(2)) if lat else None,
        "lat_max_ms": parse_time(lat.group(5), lat.group(6)) if lat else None,
        "p50_ms": parse_time(p50.group(1), p50.group(2)) if p50 else None,
        "p99_ms": parse_time(p99.group(1), p99.group(2)) if p99 else None,
        "errors": errors,
        "total": int(total.group(1)) if total else 0,
    }


def parse_ab(text):
    rps = re.search(r"Requests per second:\s+([\d.]+)", text)
    if not rps:
        return None
    failed = re.search(r"Failed requests:\s+(\d+)", text)
    keepalive = re.search(r"Keep-Alive requests:\s+(\d+)", text)
    complete = re.search(r"Complete requests:\s+(\d+)", text)
    transfer = re.search(r"Transfer rate:\s+([\d.]+)\s+\[Kbytes/sec\]", text)
    return {
        "rps": float(rps.group(1)),
        "transfer": float(transfer.group(1)) * 1024 if transfer else 0.0,
        "lat_avg_ms": None,
        "lat_max_ms": None,
        "p50_ms": None,
        "p99_ms": None,
        "errors": {"failed": int(failed.group(1)) if failed else 0},
        "total": int(complete.group(1)) if complete else 0,
        "keepalive": int(keepalive.group(1)) if keepalive else 0,
    }


def parse_log(path):
    text = open(path, "r", encoding="utf-8", errors="replace").read()
    if "Requests per second:" in text:
        return parse_ab(text)
    return parse_wrk(text)


def parse_cpu(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def median_opt(values):
    present = [v for v in values if v is not None]
    return statistics.median(present) if present else None


def collect_cell(raw_dir, server, kind, file):
    pattern = os.path.join(raw_dir, f"{server}_{kind}_{file}_run*.log")
    paths = sorted(glob.glob(pattern))
    runs = []
    cpu = []
    for path in paths:
        parsed = parse_log(path)
        if parsed is None:
            continue
        runs.append(parsed)
        base = os.path.basename(path)[: -len(".log")]
        cpu_info = parse_cpu(os.path.join(raw_dir, f"cpu_{base}.json"))
        if cpu_info is not None:
            cpu.append(cpu_info)
    if not runs:
        return None
    error_keys = sorted({key for run in runs for key in run["errors"]})
    errors = {key: sum(run["errors"].get(key, 0) for run in runs) for key in error_keys}
    return {
        "rps_median": statistics.median(r["rps"] for r in runs),
        "rps_runs": [r["rps"] for r in runs],
        "transfer_median": statistics.median(r["transfer"] for r in runs),
        "p50_median": median_opt([r["p50_ms"] for r in runs]),
        "p99_median": median_opt([r["p99_ms"] for r in runs]),
        "lat_avg_median": median_opt([r["lat_avg_ms"] for r in runs]),
        "lat_max_median": median_opt([r["lat_max_ms"] for r in runs]),
        "cpu_cores_median": median_opt([c.get("cpu_cores") for c in cpu]),
        "peak_rss_kb_median": median_opt([c.get("peak_rss_kb") for c in cpu]),
        "errors": errors,
        "total_requests": sum(r["total"] for r in runs),
        "keepalive_total": sum(r.get("keepalive", 0) for r in runs),
        "runs": len(runs),
    }


def fmt_ms(v):
    if v is None:
        return "-"
    if v < 1:
        return f"{v * 1000:.0f} us"
    return f"{v:.2f} ms"


def fmt_rate(v):
    return "-" if v is None else f"{v:,.0f}"


def fmt_bytes(v):
    if not v:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024 or unit == "GB":
            return f"{v:.2f} {unit}/s"
        v /= 1024


def fmt_cpu(v):
    return "-" if v is None else f"{v:.2f} cores"


def fmt_rss(kb):
    if kb is None:
        return "-"
    return f"{kb / 1024:.1f} MB"


def fmt_errors(errors):
    parts = [f"{k} {v}" for k, v in errors.items() if v]
    return "none" if not parts else ", ".join(parts)


def wrk_table(lines, raw_dir, title, cells):
    """cells: list of (label, kind, file)."""
    lines.append(f"## {title}")
    lines.append("")
    lines.append(
        "| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |"
    )
    lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|---|")
    for label, kind, file in cells:
        for server in STYLE_ORDER:
            row = collect_cell(raw_dir, server, kind, file)
            if not row:
                lines.append(f"| {server} | {label} | - | - | - | - | - | - | - | - |")
                continue
            runs_txt = ", ".join(f"{r:,.0f}" for r in row["rps_runs"])
            lines.append(
                f"| {server} | {label} | {fmt_rate(row['rps_median'])} | {runs_txt} | "
                f"{fmt_bytes(row['transfer_median'])} | {fmt_ms(row['p50_median'])} | "
                f"{fmt_ms(row['p99_median'])} | {fmt_cpu(row['cpu_cores_median'])} | "
                f"{fmt_rss(row['peak_rss_kb_median'])} | {fmt_errors(row['errors'])} |"
            )
    lines.append("")


def ab_table(lines, raw_dir):
    lines.append("## HTTP/1.0 keep-alive via ab (1k.bin, c=100)")
    lines.append("")
    lines.append(
        "| Server | Requests/sec (median) | Runs (req/s) | Failed requests (3 runs) | Keep-Alive requests (3 runs) | CPU | Peak RSS |"
    )
    lines.append("|---|---:|---|---:|---:|---:|---:|")
    for server in STYLE_ORDER:
        row = collect_cell(raw_dir, server, "http10", "1k.bin")
        if not row:
            lines.append(f"| {server} | - | - | - | - | - | - |")
            continue
        runs_txt = ", ".join(f"{r:,.0f}" for r in row["rps_runs"])
        lines.append(
            f"| {server} | {fmt_rate(row['rps_median'])} | {runs_txt} | "
            f"{row['errors'].get('failed', 0)} | {row['keepalive_total']} | "
            f"{fmt_cpu(row['cpu_cores_median'])} | {fmt_rss(row['peak_rss_kb_median'])} |"
        )
    lines.append("")


def cold_table(lines, raw_dir):
    lines.append("## Cold-cache GET latency (posix_fadvise eviction before each request)")
    lines.append("")
    lines.append("| Server | File | Size | Median TTFB | Median total | p95 total | OK/iterations |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for server in STYLE_ORDER:
        for name in ("1m.bin", "8m.bin"):
            path = os.path.join(raw_dir, f"cold_{server}_{name}.json")
            if not os.path.isfile(path):
                lines.append(f"| {server} | {name} | - | - | - | - | - |")
                continue
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                lines.append(f"| {server} | {name} | - | - | - | - | - |")
                continue
            def cold_fmt(value):
                return "-" if value is None else f"{value:.2f} ms"
            size = data.get("bytes")
            size_txt = "-" if not size else f"{size / (1024 * 1024):.1f} MiB"
            lines.append(
                f"| {server} | {name} | {size_txt} | {cold_fmt(data.get('ttfb_ms_median'))} | "
                f"{cold_fmt(data.get('total_ms_median'))} | {cold_fmt(data.get('total_ms_p95'))} | "
                f"{data.get('ok', 0)}/{data.get('iterations', 0)} |"
            )
    lines.append("")


def main():
    raw_dir = sys.argv[1] if len(sys.argv) > 1 else "/work/bench/raw"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "/work/bench/summary.md"
    lines = []
    lines.append("# Benchmark summary (median of runs)")
    lines.append("")
    wrk_table(lines, raw_dir, "Keep-alive (c=100)", [(f, "ka", f) for f in FILES])
    wrk_table(lines, raw_dir, "Connection: close (1k.bin, c=100)", [("1k.bin", "close", "1k.bin")])
    wrk_table(
        lines,
        raw_dir,
        "Concurrency sweep (keep-alive, 1k.bin)",
        [(f"c={conns}", kind, file) for kind, conns, file in SWEEP],
    )
    wrk_table(lines, raw_dir, "Additional workloads", WORKLOADS)
    ab_table(lines, raw_dir)
    wrk_table(
        lines,
        raw_dir,
        "HTTP/1.0 keep-alive via multi-threaded load_client (1k.bin, c=100)",
        [("1k.bin", "http10c", "1k.bin")],
    )
    cold_table(lines, raw_dir)
    md = "\n".join(lines)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
