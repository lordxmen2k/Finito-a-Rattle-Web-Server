#!/usr/bin/env python3
"""Summarize wrk raw logs from run_bench.sh into median tables.

Usage: python3 summarize.py [/work/bench/raw] [output.md]
"""
import glob
import os
import re
import statistics
import sys

UNIT = {"us": 1e-3, "ms": 1.0, "s": 1000.0}
STYLE_ORDER = ["finito", "nginx", "lighttpd", "caddy"]
FILES = ["1k.bin", "64k.bin", "1m.bin"]


def parse_log(path):
    text = open(path, "r", encoding="utf-8", errors="replace").read()
    rps = re.search(r"Requests/sec:\s+([\d.]+)", text)
    if not rps:
        return None
    m = re.search(r"Transfer/sec:\s+([\d.]+)([KMG]?B)", text)
    transfer = float(m.group(1)) * {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}[m.group(2)]
    lat = re.search(
        r"Latency\s+([\d.]+)(us|ms|s)\s+([\d.]+)(us|ms|s)\s+([\d.]+)(us|ms|s)", text
    )
    p50 = re.search(r"50%\s+([\d.]+)(us|ms|s)", text)
    p99 = re.search(r"99%\s+([\d.]+)(us|ms|s)", text)
    errors = {"connect": 0, "read": 0, "write": 0, "timeout": 0}
    em = re.search(r"Socket errors: connect (\d+), read (\d+), write (\d+), timeout (\d+)", text)
    if em:
        errors = {k: int(em.group(i)) for i, k in enumerate(["connect", "read", "write", "timeout"], 1)}
    total = re.search(r"(\d+) requests in", text)
    return {
        "rps": float(rps.group(1)),
        "transfer": transfer,
        "lat_avg_ms": float(lat.group(1)) * UNIT[lat.group(2)] if lat else None,
        "lat_max_ms": float(lat.group(5)) * UNIT[lat.group(6)] if lat else None,
        "p50_ms": float(p50.group(1)) * UNIT[p50.group(2)] if p50 else None,
        "p99_ms": float(p99.group(1)) * UNIT[p99.group(2)] if p99 else None,
        "errors": errors,
        "total": int(total.group(1)) if total else 0,
    }


def fmt_ms(v):
    if v is None:
        return "-"
    if v < 1:
        return f"{v * 1000:.0f} us"
    return f"{v:.2f} ms"


def fmt_rate(v):
    return f"{v:,.0f}"


def fmt_bytes(v):
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024 or unit == "GB":
            return f"{v:.2f} {unit}"
        v /= 1024


def summarize(raw_dir):
    rows = {}
    for server in STYLE_ORDER:
        for mode in ("ka", "close"):
            files = FILES if mode == "ka" else ["1k.bin"]
            for file in files:
                runs = []
                missing = False
                for i in (1, 2, 3):
                    path = os.path.join(raw_dir, f"{server}_{mode}_{file}_run{i}.log")
                    if not os.path.isfile(path):
                        missing = True
                        break
                    parsed = parse_log(path)
                    if parsed is None:
                        missing = True
                        break
                    runs.append(parsed)
                if missing or not runs:
                    continue
                errors = {k: sum(r["errors"][k] for r in runs) for k in runs[0]["errors"]}
                rows[(server, mode, file)] = {
                    "rps_median": statistics.median(r["rps"] for r in runs),
                    "rps_runs": [r["rps"] for r in runs],
                    "transfer_median": statistics.median(r["transfer"] for r in runs),
                    "p50_median": statistics.median(r["p50_ms"] for r in runs),
                    "p99_median": statistics.median(r["p99_ms"] for r in runs),
                    "lat_avg_median": statistics.median(r["lat_avg_ms"] for r in runs),
                    "lat_max_median": statistics.median(r["lat_max_ms"] for r in runs),
                    "errors": errors,
                    "total_requests": sum(r["total"] for r in runs),
                }
    return rows


def main():
    raw_dir = sys.argv[1] if len(sys.argv) > 1 else "/work/bench/raw"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "/work/bench/summary.md"
    rows = summarize(raw_dir)

    lines = []
    lines.append("# Benchmark summary (median of 3 runs)")
    lines.append("")
    for mode, label in (("ka", "keep-alive (default)"), ("close", "Connection: close")):
        lines.append(f"## {label}")
        lines.append("")
        lines.append("| Server | File | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | Socket errors (3 runs) |")
        lines.append("|---|---|---:|---|---:|---:|---:|---|")
        files = FILES if mode == "ka" else ["1k.bin"]
        for file in files:
            for server in STYLE_ORDER:
                row = rows.get((server, mode, file))
                if not row:
                    lines.append(f"| {server} | {file} | - | - | - | - | - | - |")
                    continue
                runs_txt = ", ".join(f"{r:,.0f}" for r in row["rps_runs"])
                errs = row["errors"]
                err_txt = "none" if not any(errs.values()) else ", ".join(
                    f"{k} {v}" for k, v in errs.items() if v
                )
                lines.append(
                    f"| {server} | {file} | {fmt_rate(row['rps_median'])} | {runs_txt} | "
                    f"{fmt_bytes(row['transfer_median'])}/s | {fmt_ms(row['p50_median'])} | "
                    f"{fmt_ms(row['p99_median'])} | {err_txt} |"
                )
        lines.append("")
    md = "\n".join(lines)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
