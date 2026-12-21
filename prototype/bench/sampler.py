#!/usr/bin/env python3
"""Sample CPU time and resident memory of a server process tree.

Usage: python3 sampler.py <root_pid> <output.json>

Samples /proc every 100 ms until SIGTERM/SIGINT, then writes a JSON summary:
elapsed seconds, summed CPU seconds across the process tree, average CPU cores
used (cpu_s / elapsed_s), and the peak summed RSS in KiB. Ticks come from
utime+stime (fields 14 and 15 of /proc/<pid>/stat); descendants are discovered
through /proc/<pid>/task/*/children, so nginx worker processes are included.
"""
import glob
import json
import os
import signal
import sys
import time

CLK_TCK = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
STOP = False


def on_signal(signum, frame):
    global STOP
    STOP = True


def descendants(root):
    pids = []
    queue = [root]
    seen = set()
    while queue:
        pid = queue.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        pids.append(pid)
        for task in glob.glob(f"/proc/{pid}/task/*/children"):
            try:
                with open(task, "r", encoding="ascii", errors="replace") as handle:
                    for token in handle.read().split():
                        child = int(token)
                        if child not in seen:
                            queue.append(child)
            except OSError:
                continue
    return pids


def read_stat(pid):
    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            raw = handle.read()
    except OSError:
        return None
    close = raw.rfind(b")")
    if close < 0:
        return None
    fields = raw[close + 2 :].split()
    if len(fields) < 13:
        return None
    try:
        utime = int(fields[11])
        stime = int(fields[12])
    except ValueError:
        return None
    return utime + stime


def read_rss_kb(pid):
    try:
        with open(f"/proc/{pid}/status", "r", encoding="ascii", errors="replace") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except (OSError, ValueError):
        return 0
    return 0


def snapshot(root):
    ticks = 0
    rss = 0
    for pid in descendants(root):
        value = read_stat(pid)
        if value is not None:
            ticks += value
        rss += read_rss_kb(pid)
    return ticks, rss


def main():
    if len(sys.argv) != 3:
        print("usage: sampler.py <root_pid> <output.json>", file=sys.stderr)
        return 2
    root = int(sys.argv[1])
    out_path = sys.argv[2]
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    start = time.monotonic()
    start_ticks, peak_rss = snapshot(root)
    while not STOP:
        time.sleep(0.1)
        ticks, rss = snapshot(root)
        if rss > peak_rss:
            peak_rss = rss
        del ticks
    end = time.monotonic()
    end_ticks, rss = snapshot(root)
    if rss > peak_rss:
        peak_rss = rss
    elapsed = max(end - start, 1e-6)
    cpu_s = max(end_ticks - start_ticks, 0) / CLK_TCK
    summary = {
        "elapsed_s": round(elapsed, 3),
        "cpu_s": round(cpu_s, 3),
        "cpu_cores": round(cpu_s / elapsed, 3),
        "peak_rss_kb": peak_rss,
    }
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
