#!/usr/bin/env python3
"""Probe observable HTTP behaviour of Finito and the reference servers.

Starts each server with the same configs used by run_bench.sh, sends raw HTTP
probes against the shared fixture and writes a Markdown table plus JSON.

Usage: python3 probe.py [output.md]
"""
import json
import os
import socket
import subprocess
import sys
import time

BENCH = os.environ.get("BENCH", "/work/bench")
SITE = os.path.join(BENCH, "site")
LOGS = os.path.join(BENCH, "logs")
RAW = os.path.join(BENCH, "raw")
BIN = os.path.join(BENCH, "bin", "finito")

SERVERS = [
    ("Finito", 9001),
    ("nginx", 9002),
    ("Caddy", 9004),
    ("lighttpd", 9003),
]


def wait_port(port):
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"port {port} did not open")


def start_server(name, port):
    log = open(os.path.join(LOGS, f"probe-{name.lower()}.log"), "wb")
    if name == "Finito":
        cmd = [BIN, SITE, f"127.0.0.1:{port}"]
        proc = subprocess.Popen(cmd, stdout=log, stderr=log)
    elif name == "nginx":
        proc = subprocess.Popen(
            ["nginx", "-c", os.path.join(BENCH, "nginx.conf")], stdout=log, stderr=log
        )
    elif name == "lighttpd":
        proc = subprocess.Popen(
            ["lighttpd", "-D", "-f", os.path.join(BENCH, "lighttpd.conf")],
            stdout=log, stderr=log,
        )
    elif name == "Caddy":
        env = dict(os.environ)
        env.update(
            HOME=os.path.join(BENCH, "caddy-home"),
            XDG_DATA_HOME=os.path.join(BENCH, "caddy-data"),
            XDG_CONFIG_HOME=os.path.join(BENCH, "caddy-config"),
        )
        for d in ("caddy-home", "caddy-data", "caddy-config"):
            os.makedirs(os.path.join(BENCH, d), exist_ok=True)
        proc = subprocess.Popen(
            ["/opt/caddy/caddy", "run", "--config", os.path.join(BENCH, "Caddyfile"),
             "--adapter", "caddyfile"],
            stdout=log, stderr=log, env=env,
        )
    else:
        raise ValueError(name)
    wait_port(port)
    return proc, log


def stop_server(name, proc, log):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    log.close()
    subprocess.run(["pkill", "-x", "nginx"], capture_output=True)
    subprocess.run(["pkill", "-f", "nginx: worker process"], capture_output=True)
    time.sleep(0.3)


class Conn:
    def __init__(self, port, timeout=2.0):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""

    def send(self, data):
        self.sock.sendall(data)

    def _fill(self):
        chunk = self.sock.recv(65536)
        if not chunk:
            raise EOFError("closed")
        self.buf += chunk

    def read_response(self, head_request=False):
        while b"\r\n\r\n" not in self.buf:
            self._fill()
        head, _, self.buf = self.buf.partition(b"\r\n\r\n")
        lines = head.split(b"\r\n")
        status = int(lines[0].split(b" ")[1])
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(b": ")
            headers[name.lower().decode("latin1")] = value.decode("latin1")
        body = b""
        if not head_request and status not in (204, 304) and status >= 200:
            if "content-length" in headers:
                length = int(headers["content-length"])
                while len(self.buf) < length:
                    try:
                        self._fill()
                    except EOFError:
                        break
                body = self.buf[:length]
                self.buf = self.buf[length:]
            elif headers.get("transfer-encoding", "").lower() == "chunked":
                raw = self.buf
                while b"\r\n0\r\n\r\n" not in raw:
                    try:
                        self._fill()
                    except EOFError:
                        break
                    raw = self.buf
                self.buf = b""
                body = raw
            elif headers.get("connection", "").lower() == "close":
                try:
                    while True:
                        self._fill()
                except EOFError:
                    pass
                body = self.buf
                self.buf = b""
        return status, headers, body

    def close(self):
        self.sock.close()


def request(port, raw, head_request=False, timeout=2.0):
    conn = Conn(port, timeout)
    try:
        conn.send(raw)
        return conn.read_response(head_request=head_request)
    finally:
        conn.close()


def get(port, path, extra="", method="GET", version="HTTP/1.1", host=None):
    if host is None:
        host = f"Host: 127.0.0.1:{port}\r\n"
    raw = f"{method} {path} {version}\r\n{host}{extra}\r\n".encode("ascii")
    return request(port, raw, head_request=(method == "HEAD"))


def first_etag(port):
    _, headers, _ = get(port, "/hello.txt")
    return headers.get("etag", '"none"')


def probe(port):
    out = {}
    st, h, b = get(port, "/1k.bin")
    out["GET /1k.bin"] = f"{st} ({len(b)} bytes)"
    st, h, b = get(port, "/1k.bin", method="HEAD")
    out["HEAD /1k.bin"] = f"{st} ({len(b)} body bytes)"
    st, h, _ = get(port, "/1k.bin", method="POST")
    out["POST /1k.bin"] = f"{st}" + (f" Allow: {h['allow']}" if "allow" in h else "")
    st, h, _ = get(port, "/1k.bin", method="OPTIONS")
    out["OPTIONS /1k.bin"] = f"{st}" + (f" Allow: {h['allow']}" if "allow" in h else "")
    st, h, _ = get(port, "/sub")
    out["GET /sub (dir, no slash)"] = f"{st}" + (f" Location: {h['location']}" if "location" in h else "")
    st, h, b = get(port, "/sub/")
    out["GET /sub/ (dir index)"] = f"{st}" + (" index" if b == b"<!doctype html><title>sub</title><h1>sub index</h1>\n" else "")
    st, h, _ = get(port, "/empty/")
    out["GET /empty/ (no index)"] = f"{st}"
    st, h, _ = get(port, "/missing")
    out["GET /missing"] = f"{st}"
    st, h, _ = get(port, "/link-inside.bin")
    out["GET /link-inside.bin"] = f"{st}"
    st, h, _ = get(port, "/link-outside.bin")
    out["GET /link-outside.bin"] = f"{st}"
    st, h, b = get(port, "/hello.txt", "Accept-Encoding: gzip\r\n")
    enc = h.get("content-encoding", "identity")
    out["GET /hello.txt gzip"] = f"{st} content-encoding: {enc}"

    st, h, b = get(port, "/1k.bin", "Range: bytes=0-9\r\n")
    cr = h.get("content-range", "-")
    out["Range bytes=0-9"] = f"{st} {cr} ({len(b)} bytes)"
    st, h, b = get(port, "/1k.bin", "Range: bytes=0-9,20-29\r\n")
    ct = h.get("content-type", "-").split(";")[0]
    out["Range multi 0-9,20-29"] = f"{st} {ct} ({len(b)} bytes)"
    st, h, _ = get(port, "/1k.bin", "Range: bytes=2000-\r\n")
    out["Range unsatisfiable"] = f"{st} " + h.get("content-range", "-")
    st, h, b = get(port, "/1k.bin", "Range: bytes=-10\r\n")
    out["Range suffix -10"] = f"{st} {h.get('content-range', '-')} ({len(b)} bytes)"
    etag = first_etag(port)
    st, h, b = get(port, "/1k.bin", 'Range: bytes=0-9\r\nIf-Range: "bogus"\r\n')
    out["Range + If-Range wrong"] = f"{st} ({len(b)} bytes)"
    st, h, _ = get(port, "/hello.txt", f"If-None-Match: {etag}\r\n")
    out["If-None-Match match"] = f"{st}"
    lm = get(port, "/hello.txt")[1].get("last-modified", "Thu, 01 Jan 1970 00:00:00 GMT")
    st, h, _ = get(port, "/hello.txt", f"If-Modified-Since: {lm}\r\n")
    out["If-Modified-Since match"] = f"{st}"
    st, h, _ = get(port, "/hello.txt", 'If-Match: "bogus"\r\n')
    out["If-Match wrong"] = f"{st}"
    st, h, _ = get(port, "/hello.txt", "If-Unmodified-Since: Thu, 01 Jan 1970 00:00:00 GMT\r\n")
    out["If-Unmodified-Since old"] = f"{st}"

    st, _, _ = get(port, "/../etc/passwd")
    out["GET /../etc/passwd"] = f"{st}"
    st, _, _ = get(port, "/%2e%2e/etc/passwd")
    out["GET /%2e%2e/etc/passwd"] = f"{st}"
    st, h, _ = get(port, "//1k.bin")
    out["GET //1k.bin"] = f"{st}" + (f" Location: {h['location']}" if "location" in h else "")

    # Pipelined pair.
    conn = Conn(port)
    try:
        host = f"Host: 127.0.0.1:{port}\r\n\r\n".encode("ascii")
        conn.send(
            b"GET /1k.bin HTTP/1.1\r\n" + host
            + b"GET /1k.bin HTTP/1.1\r\n" + host
        )
        got = 0
        try:
            for _ in range(2):
                s, _, body = conn.read_response()
                if s == 200 and len(body) == 1024:
                    got += 1
        except (socket.timeout, EOFError):
            pass
        out["Pipelined 2 requests"] = f"{got} responses"
    finally:
        conn.close()

    # HTTP/1.0 keep-alive.
    conn = Conn(port)
    try:
        conn.send(b"GET /hello.txt HTTP/1.0\r\nConnection: keep-alive\r\n\r\n")
        s1, h1, _ = conn.read_response()
        second = "closed"
        try:
            conn.send(b"GET /hello.txt HTTP/1.0\r\nConnection: keep-alive\r\n\r\n")
            s2, _, _ = conn.read_response()
            second = str(s2)
        except (socket.timeout, EOFError, ConnectionResetError, BrokenPipeError):
            pass
        out["HTTP/1.0 keep-alive"] = f"conn: {h1.get('connection', 'none')}, second: {second}"
    finally:
        conn.close()

    st, _, _ = request(port, b"GET /1k.bin HTTP/1.1\r\n\r\n")
    out["Missing Host HTTP/1.1"] = f"{st}"
    st, _, _ = get(port, "/1k.bin", "X-Big: " + "a" * 20000 + "\r\n")
    out["20 KB header"] = f"{st}"
    st, _, _ = get(port, "/" + "a" * 10000)
    out["10 KB request target"] = f"{st}"
    st, h, _ = get(port, "/1k.bin")
    out["Server header"] = h.get("server", "(none)")
    return out


def main():
    os.makedirs(LOGS, exist_ok=True)
    os.makedirs(RAW, exist_ok=True)
    results = {}
    for name, port in SERVERS:
        proc, log = start_server(name, port)
        try:
            results[name] = probe(port)
            print(f"probed {name}")
        finally:
            stop_server(name, proc, log)

    keys = list(results["Finito"].keys())
    lines = []
    lines.append("# Capability probe results")
    lines.append("")
    lines.append("Observed over raw HTTP against the shared fixture with the same configs as")
    lines.append("`run_bench.sh` (server defaults except keep-alive limits and logging disabled).")
    lines.append("")
    lines.append("| Probe | " + " | ".join(n for n, _ in SERVERS) + " |")
    lines.append("|---|" + "---|" * len(SERVERS))
    for key in keys:
        cells = [str(results[name][key]).replace("|", "\\|") for name, _ in SERVERS]
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    lines.append("")

    md = "\n".join(lines)
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BENCH, "probe.md")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    with open(out_path + ".json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(results, f, indent=2, sort_keys=True)
        f.write("\n")
    print(md)


if __name__ == "__main__":
    main()
