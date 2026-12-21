#!/usr/bin/env python3
"""Cold-cache GET latency probe for one server and one fixture file.

Usage: python3 cold_probe.py <fixture_path> <port> <url_path> <iterations> <out.json>

Before every request, the fixture's page-cache pages are evicted with
os.posix_fadvise(POSIX_FADV_DONTNEED). This container cannot write
/proc/sys/vm/drop_caches, so fadvise is the strongest available eviction: it
drops clean file-backed pages for that inode (not directory/inode caches or
other files' pages) and makes the next server read go to the backing store.
The script measures time to first byte and time to the final byte from a fresh
connection with `Connection: close`, verifies status 200 and exact body size,
and writes medians and p95 in milliseconds as JSON.
"""
import json
import os
import socket
import statistics
import sys
import time


def percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[index]


def evict(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def fetch(port, url_path, expected_size):
    request = (
        f"GET {url_path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")
    sock = socket.create_connection(("127.0.0.1", port), timeout=30)
    sock.settimeout(30)
    started = time.perf_counter()
    sock.sendall(request)
    first_byte = None
    buffer = bytearray()
    try:
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            if first_byte is None:
                first_byte = time.perf_counter()
            buffer.extend(chunk)
    finally:
        sock.close()
    finished = time.perf_counter()
    head, sep, body = bytes(buffer).partition(b"\r\n\r\n")
    if not sep:
        raise RuntimeError("response without head terminator")
    status = int(head.split(b" ", 2)[1])
    if status != 200:
        raise RuntimeError(f"status {status}")
    if len(body) != expected_size:
        raise RuntimeError(f"body size {len(body)} != {expected_size}")
    return (first_byte - started) * 1000.0, (finished - started) * 1000.0


def main():
    if len(sys.argv) != 6:
        print(
            "usage: cold_probe.py <fixture_path> <port> <url_path> <iterations> <out.json>",
            file=sys.stderr,
        )
        return 2
    fixture_path = sys.argv[1]
    port = int(sys.argv[2])
    url_path = sys.argv[3]
    iterations = int(sys.argv[4])
    out_path = sys.argv[5]
    expected_size = os.path.getsize(fixture_path)
    ttfb = []
    totals = []
    errors = 0
    for _ in range(iterations):
        evict(fixture_path)
        try:
            first, total = fetch(port, url_path, expected_size)
        except OSError as error:
            errors += 1
            last_error = repr(error)
            continue
        ttfb.append(first)
        totals.append(total)
    result = {
        "fixture": fixture_path,
        "url_path": url_path,
        "bytes": expected_size,
        "iterations": iterations,
        "ok": len(totals),
        "errors": errors,
        "ttfb_ms_median": statistics.median(ttfb) if ttfb else None,
        "ttfb_ms_p95": percentile(ttfb, 95),
        "total_ms_median": statistics.median(totals) if totals else None,
        "total_ms_p95": percentile(totals, 95),
    }
    if errors and not totals:
        result["last_error"] = last_error
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    print(
        f"cold {url_path}: median total {result['total_ms_median']} ms, "
        f"median TTFB {result['ttfb_ms_median']} ms, ok {result['ok']}/{iterations}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
