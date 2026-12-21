#!/usr/bin/env python3
"""Small keep-alive HEAD load generator (wrk cannot parse HEAD responses).

Usage: python3 head_load.py <url> <connections> <seconds> <processes>

Spawns worker processes, each with an even share of the connections as threads.
Every connection sends sequential `HEAD <path>` requests and reads until the
end of the response head. A server closing a keep-alive connection (for
example at a per-connection request cap) is reconnected and retried, not
counted as an error. Prints a wrk-like summary so summarize.py can parse the
request rate and socket errors.

This is a Python client and is slower than wrk; use it only to compare servers
under the same client, never as an absolute server ceiling.
"""
import multiprocessing
import socket
import sys
import threading
import time
from urllib.parse import urlparse


def connect(host, port):
    sock = socket.create_connection((host, port), timeout=5)
    sock.settimeout(5)
    return sock


def connection_worker(host, port, path, deadline, results, errors, slot):
    count = 0
    sock = None
    request = f"HEAD {path} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("ascii")
    try:
        sock = connect(host, port)
        while time.monotonic() < deadline:
            try:
                sock.sendall(request)
                buffer = b""
                while b"\r\n\r\n" not in buffer:
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise ConnectionError("closed")
                    buffer += chunk
                    if len(buffer) > 65536:
                        raise ConnectionError("response head too large")
            except (ConnectionError, OSError):
                try:
                    sock.close()
                except OSError:
                    pass
                try:
                    sock = connect(host, port)
                except OSError:
                    errors[slot] += 1
                    sock = None
                    break
                continue
            if not buffer.startswith(b"HTTP/1.1 200"):
                errors[slot] += 1
                break
            count += 1
    except Exception:  # noqa: BLE001 - socket errors are reported as counts
        errors[slot] += 1
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
    results[slot] = count


def process_main(host, port, path, connections, seconds, results, errors, offset, start_at):
    while time.monotonic() < start_at:
        time.sleep(0.005)
    deadline = start_at + seconds
    workers = []
    for index in range(connections):
        slot = offset + index
        thread = threading.Thread(
            target=connection_worker,
            args=(host, port, path, deadline, results, errors, slot),
            daemon=True,
        )
        workers.append(thread)
        thread.start()
    for thread in workers:
        thread.join()


def main():
    if len(sys.argv) != 5:
        print("usage: head_load.py <url> <connections> <seconds> <processes>", file=sys.stderr)
        return 2
    url = sys.argv[1]
    connections = int(sys.argv[2])
    seconds = int(sys.argv[3])
    processes = max(1, int(sys.argv[4]))
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80
    path = parsed.path or "/"
    partitions = [connections // processes for _ in range(processes)]
    for i in range(connections % processes):
        partitions[i] += 1

    manager = multiprocessing.Manager()
    results = manager.list([0] * connections)
    errors = manager.list([0] * connections)
    start_at = time.monotonic() + 0.2
    procs = []
    offset = 0
    for part in partitions:
        proc = multiprocessing.Process(
            target=process_main,
            args=(host, port, path, part, seconds, results, errors, offset, start_at),
        )
        proc.start()
        procs.append(proc)
        offset += part
    for proc in procs:
        proc.join()
    elapsed = max(time.monotonic() - start_at, 1e-6)
    total = sum(results)
    failed = sum(errors)
    rate = total / elapsed
    print(f"Running HEAD test @ {url}")
    print(f"  {processes} processes and {connections} connections")
    print(f"{total} requests in {elapsed:.2f}s")
    print(f"Requests/sec: {rate:.2f}")
    print("Socket errors: connect 0, read %d, write 0, timeout 0" % failed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
