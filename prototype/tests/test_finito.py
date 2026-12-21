#!/usr/bin/env python3
"""End-to-end tests for the Finito prototype.

Runs a built `finito` binary against a scratch content root and verifies HTTP/1.1
behaviour with raw sockets, including malformed-request handling and concurrency.

Usage: python3 test_finito.py /path/to/finito
"""

import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

EXPECTED_INDEX = b"<h1>hello</h1>\n"
EXPECTED_DATA = b"0123456789abcdef"
EXPECTED_SUB = b"<p>sub</p>"
EXPECTED_CSS = b"body{}\n"
EXPECTED_JS = b"console.log(1);\n"
BIG_SIZE = 200000
BIG = bytes((index * 37 + 11) % 256 for index in range(BIG_SIZE))
BOUNDARY = bytes((index * 13 + 7) % 256 for index in range(65536))
BOUNDARY_PLUS = bytes((index * 13 + 7) % 256 for index in range(65537))
GZIP_SIDECAR = b"\x1f\x8b\x08\x00fake-gzip-representation-bytes"
BR_SIDECAR = b"fake-brotli-representation-bytes"


def free_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def make_root(base):
    root = os.path.join(base, "root")
    os.makedirs(os.path.join(root, "sub"), exist_ok=True)
    os.makedirs(os.path.join(root, "assets"), exist_ok=True)
    os.makedirs(os.path.join(root, "dir.with.dot"), exist_ok=True)

    def write(relative, data):
        path = os.path.join(root, relative)
        with open(path, "wb") as handle:
            handle.write(data)

    write("index.html", EXPECTED_INDEX)
    write("data.txt", EXPECTED_DATA)
    write("empty.bin", b"")
    write("style.css", EXPECTED_CSS)
    write("plain", b"no extension\n")
    write("sub/index.html", EXPECTED_SUB)
    write("assets/app.js", EXPECTED_JS)
    write("dir.with.dot/file", b"dotted directory\n")
    write("big.bin", BIG)
    write("boundary.bin", BOUNDARY)
    write("boundary_plus.bin", BOUNDARY_PLUS)
    # Precompressed sidecars: the test client never decodes them, it only checks
    # negotiation, headers, ETag/Range/HEAD behavior and that bodies match the sidecar.
    write("data.txt.gz", GZIP_SIDECAR)
    write("data.txt.br", BR_SIDECAR)
    write("gzip-only.txt", b"plain\n")
    write("gzip-only.txt.gz", GZIP_SIDECAR)
    outside_gz = os.path.join(base, "outside-sidecar.gz")
    with open(outside_gz, "wb") as handle:
        handle.write(b"outside sidecar\n")
    os.symlink(outside_gz, os.path.join(root, "linked.txt.gz"))
    write("linked.txt", b"linked plain\n")

    outside = os.path.join(base, "outside.txt")
    with open(outside, "wb") as handle:
        handle.write(b"secret\n")
    os.symlink(outside, os.path.join(root, "link-out"))
    os.symlink(os.path.join(root, "data.txt"), os.path.join(root, "link-in"))
    return root


def run_cli(binary, args, timeout=5):
    return subprocess.run(
        [binary] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )


def start_server_args(binary, args, ports=None):
    process = subprocess.Popen(
        [binary] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    wait_ports = list(ports or [])
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if process.poll() is not None:
            out, err = process.communicate()
            raise RuntimeError(
                f"server exited early: {process.returncode}\nstdout={out!r}\nstderr={err!r}"
            )
        if wait_ports:
            probes = []
            ready = True
            for wait_port in wait_ports:
                try:
                    probes.append(
                        socket.create_connection(("127.0.0.1", wait_port), timeout=0.5)
                    )
                except OSError:
                    ready = False
                    break
            for probe in probes:
                probe.close()
            if ready:
                return process
        time.sleep(0.05)
    process.kill()
    out, err = process.communicate()
    raise RuntimeError(
        f"server did not start listening\nstdout={out!r}\nstderr={err!r}"
    )


def start_server(binary, root, port):
    return start_server_args(binary, [root, f"127.0.0.1:{port}"], ports=[port])


class Client:
    """One TCP connection with its own receive buffer, so pipelined responses are not lost."""

    def __init__(self, port, timeout=5):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""

    def sendall(self, raw):
        self.sock.sendall(raw)

    def close(self):
        self.sock.close()

    def _fill(self):
        chunk = self.sock.recv(4096)
        if not chunk:
            raise AssertionError("connection closed before the response was complete")
        self.buf += chunk

    def read_head(self):
        while b"\r\n\r\n" not in self.buf:
            self._fill()
            if len(self.buf) > 65536:
                raise AssertionError(f"response head too large: {self.buf[:64]!r}...")
        head, _, self.buf = self.buf.partition(b"\r\n\r\n")
        lines = head.split(b"\r\n")
        status = int(lines[0].split(b" ")[1])
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(b": ")
            headers[name.lower().decode("latin1")] = value.decode("latin1")
        return status, headers

    def read_response(self, head_only=False):
        status, headers = self.read_head()
        length = int(headers.get("content-length", "0"))
        if head_only or status == 304:
            return status, headers, b""
        while len(self.buf) < length:
            self._fill()
        body = self.buf[:length]
        self.buf = self.buf[length:]
        return status, headers, body

    def read_until_eof(self):
        while True:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            self.buf += chunk
        rest = self.buf
        self.buf = b""
        return rest


def send(root_port, raw, head_only=False):
    client = Client(root_port)
    client.sendall(raw)
    result = client.read_response(head_only=head_only)
    client.close()
    return result


def request(root_port, path, extra="", method="GET", head_only=False):
    raw = f"{method} {path} HTTP/1.1\r\nHost: test\r\n{extra}\r\n".encode("ascii")
    return send(root_port, raw, head_only=head_only)


def metric_value(body, name):
    for line in body.decode().splitlines():
        if line.startswith(name + " "):
            return int(line.split()[1])
    raise AssertionError(f"missing metric {name}: {body!r}")


CHECKS = 0


def check(condition, message):
    global CHECKS
    CHECKS += 1
    if not condition:
        raise AssertionError(message)


def run_tests(binary):
    with tempfile.TemporaryDirectory(prefix="finito-") as base:
        root = make_root(base)
        port = free_port()
        process = start_server(binary, root, port)
        try:
            status, headers, body = request(port, "/")
            check(status == 200, f"GET / status {status}")
            check(headers.get("server") == "Finito", "server header")
            check(body == EXPECTED_INDEX, "GET / body")
            check(headers.get("content-type") == "text/html; charset=utf-8", "index content-type")
            check(headers.get("content-length") == str(len(EXPECTED_INDEX)), "index length")
            check(headers.get("accept-ranges") == "bytes", "accept-ranges")
            check("etag" in headers and "last-modified" in headers and "date" in headers, "validators")
            check(headers.get("connection") == "keep-alive", "HTTP/1.1 default keep-alive")
            print("PASS basic 200 and headers")

            status, headers, body = request(port, "/data.txt?cachebust=1")
            check(status == 200 and body == EXPECTED_DATA, "query string ignored")
            check(headers.get("content-type") == "text/plain; charset=utf-8", "txt content-type")
            print("PASS query string and content types")

            status, headers, body = request(port, "/sub/")
            check(status == 200 and body == EXPECTED_SUB, "directory with trailing slash")
            status, headers, body = request(port, "/sub")
            check(status == 200 and body == EXPECTED_SUB, "directory without trailing slash")
            status, headers, body = request(port, "/assets/app.js")
            check(status == 200 and body == EXPECTED_JS, "nested file")
            status, headers, body = request(port, "/plain")
            check(status == 200 and headers.get("content-type") == "application/octet-stream", "no extension")
            status, headers, body = request(port, "/dir.with.dot/file")
            check(status == 200 and body == b"dotted directory\n", "file in dotted directory")
            check(headers.get("content-type") == "application/octet-stream", "no extension in dotted dir")
            status, _, _ = request(port, "/dir.with.dot/")
            check(status == 404, f"directory without index {status}")
            status, _, body = request(port, "/sub%2Findex.html")
            check(status == 200 and body == EXPECTED_SUB, "percent-encoded slash")
            status, _, body = request(port, "/%2e/index.html")
            check(status == 200 and body == EXPECTED_INDEX, "percent-encoded dot segment")
            print("PASS directory index and nested files")

            status, headers, body = request(port, "/data.txt", method="HEAD", head_only=True)
            check(status == 200 and headers.get("content-length") == "16", "HEAD headers")
            check(body == b"", "HEAD body")
            status, headers, _ = request(port, "/missing", method="HEAD", head_only=True)
            check(status == 404 and headers.get("content-length") == "0", "HEAD missing")
            print("PASS HEAD")

            _, headers, _ = request(port, "/data.txt")
            etag = headers["etag"]
            last_modified = headers["last-modified"]

            status, headers, body = request(port, "/data.txt", f"If-None-Match: {etag}\r\n")
            check(status == 304 and body == b"", f"ETag conditional {status}")
            check(headers.get("etag") == etag, "304 keeps ETag")
            print("PASS If-None-Match 304")

            status, _, _ = request(port, "/data.txt", f"If-Modified-Since: {last_modified}\r\n")
            check(status == 304, f"If-Modified-Since 304 ({status})")
            status, _, body = request(
                port, "/data.txt", "If-Modified-Since: Thu, 01 Jan 1970 00:00:00 GMT\r\n"
            )
            check(status == 200 and body == EXPECTED_DATA, "old If-Modified-Since ignored")
            status, _, _ = request(
                port, "/data.txt", f"If-None-Match: \"other\"\r\nIf-Modified-Since: {last_modified}\r\n"
            )
            check(status == 200, "If-None-Match takes precedence over If-Modified-Since")
            status, _, _ = request(port, "/data.txt", "If-None-Match: *\r\n")
            check(status == 304, "If-None-Match star")
            status, _, body = request(
                port, "/data.txt", f"If-None-Match: {etag}\r\nRange: bytes=0-3\r\n"
            )
            check(status == 304 and body == b"", "If-None-Match precedes Range")
            print("PASS If-Modified-Since and precedence")

            status, headers, body = request(port, "/data.txt", "Range: bytes=0-3\r\n")
            check(status == 206 and body == b"0123", f"range 0-3: {status} {body!r}")
            check(headers.get("content-range") == "bytes 0-3/16", "content-range 0-3")
            check(headers.get("content-length") == "4", "range content-length")
            status, headers, body = request(port, "/data.txt", "Range: bytes=4-\r\n")
            check(status == 206 and body == b"456789abcdef", "open-ended range")
            check(headers.get("content-range") == "bytes 4-15/16", "open-ended content-range")
            status, headers, body = request(port, "/data.txt", "Range: bytes=-4\r\n")
            check(status == 206 and body == b"cdef", "suffix range")
            check(headers.get("content-range") == "bytes 12-15/16", "suffix content-range")
            status, headers, body = request(port, "/data.txt", "Range: bytes=16-\r\n")
            check(status == 416, f"unsatisfiable range {status}")
            check(headers.get("content-range") == "bytes */16", "416 content-range")
            status, _, body = request(port, "/data.txt", "Range: bytes=0-1,4-5\r\n")
            check(status == 200 and body == EXPECTED_DATA, "multi-range ignored")
            status, headers, body = request(port, "/data.txt", "Range: bytes=0-999\r\n")
            check(status == 206 and body == EXPECTED_DATA, "range end clamped")
            check(headers.get("content-range") == "bytes 0-15/16", "clamped content-range")
            status, headers, body = request(port, "/empty.bin", "Range: bytes=0-0\r\n")
            check(status == 416, f"range on empty file {status}")
            status, headers, body = request(port, "/empty.bin")
            check(status == 200 and body == b"" and headers.get("content-length") == "0", "empty file")
            print("PASS ranges")

            # Bodies at and above the 64 KiB buffer boundary exercise both the
            # writev path and the sendfile path.
            status, headers, body = request(port, "/boundary.bin")
            check(status == 200 and body == BOUNDARY, f"64 KiB writev body ({status}, {len(body)})")
            check(headers.get("content-length") == str(len(BOUNDARY)), "64 KiB content-length")
            status, headers, body = request(port, "/boundary_plus.bin")
            check(
                status == 200 and body == BOUNDARY_PLUS,
                f"64 KiB + 1 sendfile body ({status}, {len(body)})",
            )
            status, headers, body = request(port, "/big.bin")
            check(status == 200 and body == BIG, f"big sendfile body ({status}, {len(body)})")
            check(headers.get("content-length") == str(BIG_SIZE), "big content-length")
            status, headers, body = request(port, "/big.bin", "Range: bytes=0-999\r\n")
            check(status == 206 and body == BIG[:1000], "big range inside first buffer")
            status, headers, body = request(port, "/big.bin", "Range: bytes=65000-70000\r\n")
            check(status == 206 and body == BIG[65000:70001], "big range across buffer boundary")
            status, headers, body = request(port, "/big.bin", "Range: bytes=-100000\r\n")
            check(status == 206 and body == BIG[-100000:], "big suffix range")
            check(
                headers.get("content-range") == f"bytes {BIG_SIZE - 100000}-{BIG_SIZE - 1}/{BIG_SIZE}",
                "big suffix content-range",
            )
            status, headers, body = request(port, "/big.bin", "Range: bytes=150000-\r\n")
            check(status == 206 and body == BIG[150000:], "big open-ended range")
            status, headers, body = request(port, "/big.bin", method="HEAD", head_only=True)
            check(
                status == 200 and headers.get("content-length") == str(BIG_SIZE) and body == b"",
                "big HEAD",
            )
            status, headers, body = request(port, "/big.bin", f"If-None-Match: {headers['etag']}\r\n")
            check(status == 304 and body == b"", "big conditional 304")
            client = Client(port, timeout=10)
            client.sendall(b"GET /big.bin HTTP/1.1\r\nHost: x\r\nRange: bytes=0-99\r\n\r\n")
            status, _, body = client.read_response()
            check(status == 206 and body == BIG[:100], "keep-alive big small range")
            client.sendall(b"GET /big.bin HTTP/1.1\r\nHost: x\r\n\r\n")
            status, _, body = client.read_response()
            check(status == 200 and body == BIG, "keep-alive big full body")
            client.sendall(b"GET /data.txt HTTP/1.1\r\nHost: x\r\n\r\n")
            status, _, body = client.read_response()
            check(status == 200 and body == EXPECTED_DATA, "keep-alive after big body")
            client.close()
            print("PASS large bodies (buffered and sendfile paths)")

            status, headers, _ = request(port, "/missing")
            check(status == 404, f"missing file {status}")
            status, headers, _ = request(port, "/data.txt/x")
            check(status == 404, f"file as directory {status}")
            status, headers, _ = request(port, "/assets/missing")
            check(status == 404, f"missing nested {status}")
            status, headers, _ = request(port, "/link-out")
            check(status == 403, f"symlink out {status}")
            status, headers, _ = request(port, "/link-in")
            check(status == 403, f"symlink in {status}")
            print("PASS 404 and symlink refusal")

            status, headers, _ = request(port, "/", method="POST")
            check(status == 405, f"POST status {status}")
            check(headers.get("allow") == "GET, HEAD", "405 Allow header")
            print("PASS 405")

            raw_cases = [
                ("missing host", b"GET / HTTP/1.1\r\n\r\n", 400),
                ("http/1.0 no host", b"GET / HTTP/1.0\r\n\r\n", 200),
                ("bad version", b"GET / HTTP/2.0\r\nHost: x\r\n\r\n", 505),
                ("transfer-encoding", b"GET / HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n", 400),
                ("body on GET", b"GET / HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\n", 400),
                ("duplicate content-length", b"GET / HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\nContent-Length: 0\r\n\r\n", 400),
                ("obs-fold", b"GET / HTTP/1.1\r\nHost: x\r\n folded: yes\r\n\r\n", 400),
                ("duplicate host", b"GET / HTTP/1.1\r\nHost: x\r\nHost: y\r\n\r\n", 400),
                ("expect", b"GET / HTTP/1.1\r\nHost: x\r\nExpect: 100-continue\r\n\r\n", 400),
                ("double space", b"GET  / HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("raw traversal", b"GET /../etc/passwd HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("encoded traversal", b"GET /%2e%2e/etc/passwd HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("double-encoded traversal", b"GET /%252e%252e/etc/passwd HTTP/1.1\r\nHost: x\r\n\r\n", 404),
                ("encoded nul", b"GET /a%00b HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("encoded slash traversal", b"GET /a%2f..%2f..%2fetc/passwd HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("non-ascii path", b"GET /caf%C3%A9 HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("relative target", b"GET data.txt HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("absolute-form target", b"GET http://x/ HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("bad percent", b"GET /%zz HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("truncated percent", b"GET /a%2 HTTP/1.1\r\nHost: x\r\n\r\n", 400),
                ("connection close", b"GET /data.txt HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n", 200),
            ]
            for name, raw, expected in raw_cases:
                status, _, _ = send(port, raw)
                check(status == expected, f"{name}: expected {expected}, got {status}")
            print("PASS malformed and hostile request shapes")

            # Double-encoded traversal must be a literal filename, which does not exist.
            status, _, _ = send(port, b"GET /%252e%252e/etc/passwd HTTP/1.1\r\nHost: x\r\n\r\n")
            check(status == 404, f"double-encoded traversal should miss: {status}")

            # Precompressed sidecar negotiation: br preferred when both allowed, gzip
            # fallback when only gzip exists, q=0 exclusion, identity without header,
            # sidecar metadata (length/etag), HEAD, Range, conditional and symlink refusal.
            status, headers, body = request(port, "/data.txt", "Accept-Encoding: gzip, br\r\n")
            check(status == 200 and body == BR_SIDECAR, "br sidecar body")
            check(headers.get("content-encoding") == "br", "br content-encoding")
            check(headers.get("vary") == "Accept-Encoding", "vary header on br")
            check(headers.get("content-type") == "text/plain; charset=utf-8", "br keeps type")
            check(headers.get("content-length") == str(len(BR_SIDECAR)), "br content-length")
            br_etag = headers.get("etag")

            status, headers, body = request(port, "/data.txt", "Accept-Encoding: gzip, br;q=0.5\r\n")
            check(status == 200 and body == GZIP_SIDECAR, "gzip preferred by q-value")
            check(headers.get("content-encoding") == "gzip", "gzip content-encoding")

            status, headers, body = request(port, "/data.txt", "Accept-Encoding: gzip\r\n")
            check(status == 200 and body == GZIP_SIDECAR, "gzip sidecar body")
            check(headers.get("content-encoding") == "gzip", "gzip encoding header")

            status, headers, body = request(port, "/data.txt", "Accept-Encoding: br;q=0, gzip\r\n")
            check(status == 200 and body == GZIP_SIDECAR, "excluded br falls back to gzip")

            status, headers, body = request(port, "/data.txt", "Accept-Encoding: br;q=0, gzip;q=0\r\n")
            check(status == 200 and body == EXPECTED_DATA, "q=0 serves identity")
            check("content-encoding" not in headers, "identity has no content-encoding")
            check(headers.get("vary") == "Accept-Encoding", "vary header on identity")

            status, headers, body = request(port, "/data.txt")
            check(status == 200 and body == EXPECTED_DATA, "no header serves identity")
            check("content-encoding" not in headers, "no header has no content-encoding")

            status, headers, body = request(port, "/gzip-only.txt", "Accept-Encoding: br, gzip\r\n")
            check(status == 200 and body == GZIP_SIDECAR, "missing br falls back to gzip")
            check(headers.get("content-encoding") == "gzip", "fallback gzip content-encoding")

            status, headers, body = request(port, "/gzip-only.txt", "Accept-Encoding: br\r\n")
            check(status == 200 and body == b"plain\n", "missing requested sidecar serves identity")
            check("content-encoding" not in headers, "missing sidecar no encoding")

            status, headers, body = request(
                port, "/data.txt", "Accept-Encoding: br\r\n", method="HEAD", head_only=True
            )
            check(status == 200 and body == b"", "HEAD compressed has no body")
            check(headers.get("content-encoding") == "br", "HEAD compressed encoding")
            check(headers.get("content-length") == str(len(BR_SIDECAR)), "HEAD compressed length")

            status, headers, body = request(
                port, "/data.txt", "Accept-Encoding: gzip\r\nRange: bytes=0-5\r\n"
            )
            check(status == 206 and body == GZIP_SIDECAR[:6], "range on compressed sidecar")
            check(
                headers.get("content-range") == f"bytes 0-5/{len(GZIP_SIDECAR)}",
                "compressed range",
            )
            check(headers.get("content-encoding") == "gzip", "range compressed encoding")

            status, headers, body = request(
                port, "/data.txt", f"Accept-Encoding: br\r\nIf-None-Match: {br_etag}\r\n"
            )
            check(status == 304 and body == b"", "conditional on compressed ETag")
            check(headers.get("content-encoding") == "br", "304 keeps content-encoding")
            check(headers.get("vary") == "Accept-Encoding", "304 keeps vary")

            status, headers, body = request(port, "/linked.txt", "Accept-Encoding: gzip\r\n")
            check(status == 200 and body == b"linked plain\n", "symlink sidecar ignored")
            check("content-encoding" not in headers, "symlink sidecar no encoding")
            print("PASS precompressed sidecars (br/gzip negotiation, HEAD, Range, 304)")

            big = b"GET / HTTP/1.1\r\nHost: x\r\nX-Big: " + b"a" * 20000 + b"\r\n\r\n"
            status, _, _ = send(port, big)
            check(status == 431, f"oversized head {status}")
            print("PASS header limit 431")

            client = Client(port)
            client.sendall(b"GET /data.txt HTTP/1.1\r\nHost: x\r\n\r\n")
            status1, _, body1 = client.read_response()
            client.sendall(b"GET /style.css HTTP/1.1\r\nHost: x\r\n\r\n")
            status2, _, body2 = client.read_response()
            client.close()
            check(status1 == 200 and body1 == EXPECTED_DATA, "keep-alive first")
            check(status2 == 200 and body2 == EXPECTED_CSS, "keep-alive second")
            print("PASS keep-alive reuse")

            # The 1000-request connection cap must be announced on the final response.
            client = Client(port)
            cap_ok = True
            final_headers = None
            for index in range(1000):
                client.sendall(b"GET /data.txt HTTP/1.1\r\nHost: x\r\n\r\n")
                status, headers, body = client.read_response()
                if status != 200 or body != EXPECTED_DATA:
                    cap_ok = False
                    break
                if index < 999:
                    if headers.get("connection") != "keep-alive":
                        cap_ok = False
                        break
                else:
                    final_headers = headers
            check(cap_ok, "999 responses keep the connection alive")
            check(
                final_headers is not None and final_headers.get("connection") == "close",
                f"1000th response carries Connection: close ({final_headers})",
            )
            eof = client.read_until_eof()
            client.close()
            check(eof == b"", f"connection closes after the 1000th response: {eof!r}")
            print("PASS 1000-request connection cap")

            client = Client(port)
            client.sendall(b"GET /data.txt HTTP/1.0\r\nConnection: keep-alive\r\n\r\n")
            status1, headers1, body1 = client.read_response()
            client.sendall(b"GET /style.css HTTP/1.0\r\nConnection: keep-alive\r\n\r\n")
            status2, headers2, body2 = client.read_response()
            client.close()
            check(status1 == 200 and body1 == EXPECTED_DATA, "http/1.0 keep-alive first")
            check(headers1.get("connection") == "keep-alive", "http/1.0 keep-alive header")
            check(status2 == 200 and body2 == EXPECTED_CSS, "http/1.0 keep-alive second")
            print("PASS HTTP/1.0 keep-alive reuse")

            client = Client(port)
            client.sendall(b"GET /data.txt HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            status, headers, body = client.read_response()
            check(status == 200 and body == EXPECTED_DATA, "connection close response")
            check(headers.get("connection") == "close", "response close header")
            eof = client.read_until_eof()
            check(eof == b"", f"no bytes after close response: {eof!r}")
            client.close()
            print("PASS Connection: close")

            churn_ok = True
            for _ in range(200):
                status, headers, body = request(port, "/data.txt")
                if (
                    status != 200
                    or body != EXPECTED_DATA
                    or headers.get("connection") != "keep-alive"
                ):
                    churn_ok = False
                    break
            check(churn_ok, "200 sequential new connections served with keep-alive")
            print("PASS 200 sequential connections")

            client = Client(port)
            batch = [
                ("/data.txt", EXPECTED_DATA),
                ("/style.css", EXPECTED_CSS),
                ("/plain", b"no extension\n"),
                ("/sub/", EXPECTED_SUB),
            ] * 2
            client.sendall(
                b"".join(
                    f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode("ascii") for path, _ in batch
                )
            )
            pipeline_ok = True
            for path, expected in batch:
                status, _, body = client.read_response()
                if status != 200 or body != expected:
                    pipeline_ok = False
                    break
            client.close()
            check(pipeline_ok, "pipelined batch of 8 requests")
            print("PASS pipelined requests")

            failures = []
            lock = threading.Lock()

            def worker():
                try:
                    status, _, body = request(port, "/data.txt")
                    if status != 200 or body != EXPECTED_DATA:
                        raise AssertionError(f"concurrent status={status} len={len(body)}")
                except Exception as error:  # noqa: BLE001
                    with lock:
                        failures.append(repr(error))

            threads = [threading.Thread(target=worker) for _ in range(40)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            check(not failures, f"concurrency failures: {failures[:5]}")
            print("PASS 40 concurrent requests")

            help_run = run_cli(binary, ["--help"])
            check(
                help_run.returncode == 0 and b"Usage" in help_run.stdout,
                f"CLI --help rc={help_run.returncode} stdout={help_run.stdout[:80]!r}",
            )
            version_run = run_cli(binary, ["--version"])
            check(
                version_run.returncode == 0
                and version_run.stdout.startswith(b"Finito "),
                f"CLI --version rc={version_run.returncode} stdout={version_run.stdout[:80]!r}",
            )
            bad_flag = run_cli(binary, ["--bogus"])
            check(
                bad_flag.returncode != 0 and b"unknown option" in bad_flag.stderr,
                f"CLI bad flag rc={bad_flag.returncode} stderr={bad_flag.stderr[:80]!r}",
            )
            cfg_path = os.path.join(base, "finito.conf")
            extra_root = os.path.join(base, "extra_root")
            os.makedirs(extra_root, exist_ok=True)
            with open(os.path.join(extra_root, "custom.html"), "wb") as handle:
                handle.write(b"custom index\n")
            with open(cfg_path, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{extra_root}"\n'
                    f'bind = "127.0.0.1:{free_port()}"\n'
                    "index_file = custom.html\n"
                    "server_header = false\n"
                )
            valid_check = run_cli(binary, ["--config", cfg_path, "--check"])
            check(
                valid_check.returncode == 0 and b"config ok" in valid_check.stdout,
                f"CLI --check valid config rc={valid_check.returncode} "
                f"stderr={valid_check.stderr[:80]!r}",
            )
            bad_cfg = os.path.join(base, "bad.conf")
            with open(bad_cfg, "w", encoding="utf-8") as handle:
                handle.write("bogus = 1\n")
            bad_check = run_cli(binary, ["--config", bad_cfg, "--check"])
            check(
                bad_check.returncode != 0 and b"unknown key" in bad_check.stderr,
                f"CLI --check rejects bad config rc={bad_check.returncode} "
                f"stderr={bad_check.stderr[:80]!r}",
            )
            config_port = free_port()
            with open(cfg_path, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{extra_root}"\n'
                    f'bind = "127.0.0.1:{config_port}"\n'
                    "index_file = custom.html\n"
                    "server_header = false\n"
                )
            cfg_process = start_server_args(
                binary, ["--config", cfg_path], ports=[config_port]
            )
            try:
                status, headers, body = request(config_port, "/")
                check(
                    status == 200 and body == b"custom index\n",
                    f"config file root and index_file status={status} body={body!r}",
                )
                check("server" not in headers, "server_header = false omits Server")
            finally:
                cfg_process.terminate()
                cfg_process.communicate(timeout=5)

            multi_port_a = free_port()
            multi_port_b = free_port()
            while multi_port_b == multi_port_a:
                multi_port_b = free_port()
            multi_cfg = os.path.join(base, "multi.conf")
            with open(multi_cfg, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{extra_root}"\n'
                    f'bind = "127.0.0.1:{multi_port_a}"\n'
                    f'bind = "127.0.0.1:{multi_port_b}"\n'
                    "index_file = custom.html\n"
                )
            multi_process = start_server_args(
                binary,
                ["--config", multi_cfg],
                ports=[multi_port_a, multi_port_b],
            )
            try:
                status_a, _, body_a = request(multi_port_a, "/")
                check(
                    status_a == 200 and body_a == b"custom index\n",
                    f"multi-bind first listener status={status_a} body={body_a!r}",
                )
                status_b, _, body_b = request(multi_port_b, "/")
                check(
                    status_b == 200 and body_b == b"custom index\n",
                    f"multi-bind second listener status={status_b} body={body_b!r}",
                )
            finally:
                multi_process.terminate()
                multi_process.communicate(timeout=5)
            print("PASS CLI and config file")

            log_root = os.path.join(base, "log_root")
            os.makedirs(log_root, exist_ok=True)
            with open(os.path.join(log_root, "index.html"), "wb") as handle:
                handle.write(b"logged\n")
            access_path = os.path.join(base, "access.log")
            error_path = os.path.join(base, "error.log")
            log_port = free_port()
            log_cfg = os.path.join(base, "log.conf")
            with open(log_cfg, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{log_root}"\n'
                    f'bind = "127.0.0.1:{log_port}"\n'
                    f'access_log = "{access_path}"\n'
                    f'error_log = "{error_path}"\n'
                    "log_format = combined\n"
                )
            log_process = start_server_args(
                binary, ["--config", log_cfg], ports=[log_port]
            )
            try:
                status, _, body = request(log_port, "/index.html")
                check(
                    status == 200 and body == b"logged\n",
                    f"log server basic request status={status} body={body!r}",
                )
                raw_logged = (
                    b"GET /index.html HTTP/1.1\r\n"
                    b"Host: x\r\n"
                    b"Referer: http://r/\r\n"
                    b"User-Agent: ua-test\r\n"
                    b"Connection: close\r\n\r\n"
                )
                client = Client(log_port)
                client.sendall(raw_logged)
                raw_status, _, raw_body = client.read_response()
                client.close()
                check(
                    raw_status == 200 and raw_body == b"logged\n",
                    f"log server raw request status={raw_status} body={raw_body!r}",
                )
                deadline = time.time() + 3.0
                access_text = ""
                while time.time() < deadline:
                    if os.path.exists(access_path):
                        with open(access_path, "r", encoding="utf-8") as handle:
                            access_text = handle.read()
                        if "ua-test" in access_text:
                            break
                    time.sleep(0.05)
                check(
                    '"GET /index.html HTTP/1.1" 200 7' in access_text
                    and '"http://r/" "ua-test"' in access_text,
                    f"access log combined: {access_text!r}",
                )
                with open(error_path, "r", encoding="utf-8") as handle:
                    error_text = handle.read()
                check(
                    "info" in error_text and "listening" in error_text,
                    f"error log startup: {error_text!r}",
                )
            finally:
                log_process.terminate()
                log_process.communicate(timeout=5)

            common_access = os.path.join(base, "common_access.log")
            common_port = free_port()
            common_cfg = os.path.join(base, "common.conf")
            with open(common_cfg, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{log_root}"\n'
                    f'bind = "127.0.0.1:{common_port}"\n'
                    f'access_log = "{common_access}"\n'
                    "log_format = common\n"
                )
            common_process = start_server_args(
                binary, ["--config", common_cfg], ports=[common_port]
            )
            try:
                raw_common = (
                    b"GET /index.html HTTP/1.1\r\n"
                    b"Host: x\r\n"
                    b"Referer: http://r/\r\n"
                    b"User-Agent: ua-common\r\n"
                    b"Connection: close\r\n\r\n"
                )
                client = Client(common_port)
                client.sendall(raw_common)
                common_status, _, common_body = client.read_response()
                client.close()
                check(
                    common_status == 200 and common_body == b"logged\n",
                    f"common log request status={common_status} body={common_body!r}",
                )
                deadline = time.time() + 3.0
                common_text = ""
                while time.time() < deadline:
                    if os.path.exists(common_access):
                        with open(common_access, "r", encoding="utf-8") as handle:
                            common_text = handle.read()
                        if "200 7" in common_text:
                            break
                    time.sleep(0.05)
                check(
                    '"GET /index.html HTTP/1.1" 200 7' in common_text
                    and "ua-common" not in common_text
                    and "http://r/" not in common_text,
                    f"access log common: {common_text!r}",
                )
            finally:
                common_process.terminate()
                common_process.communicate(timeout=5)
            print("PASS access and error logs")

            metric_root = os.path.join(base, "metric_root")
            os.makedirs(metric_root, exist_ok=True)
            with open(os.path.join(metric_root, "index.html"), "wb") as handle:
                handle.write(b"m\n")
            metric_port = free_port()
            metric_cfg = os.path.join(base, "metric.conf")
            with open(metric_cfg, "w", encoding="utf-8") as handle:
                handle.write(
                    f'root = "{metric_root}"\n'
                    f'bind = "127.0.0.1:{metric_port}"\n'
                    'metrics_path = "/metrics"\n'
                )
            metric_process = start_server_args(
                binary, ["--config", metric_cfg], ports=[metric_port]
            )
            try:
                status, _, body = request(metric_port, "/index.html")
                check(status == 200 and body == b"m\n", "metrics fixture request")
                status, _, body = request(metric_port, "/missing")
                check(status == 404, "metrics 404 fixture")
                status, headers, body = request(metric_port, "/metrics")
                check(
                    status == 200 and "text/plain" in headers.get("content-type", ""),
                    f"metrics endpoint content type status={status} "
                    f"headers={headers!r}",
                )
                check(
                    metric_value(body, "finito_requests_total") >= 2,
                    "metrics requests_total",
                )
                check(
                    metric_value(body, "finito_responses_4xx_total") >= 1,
                    "metrics 4xx counter",
                )
                check(
                    metric_value(body, "finito_responses_2xx_total") >= 1,
                    "metrics 2xx counter",
                )
                check(
                    metric_value(body, "finito_bytes_sent_total") >= 2,
                    "metrics bytes counter",
                )
                check(
                    metric_value(body, "finito_connections_accepted_total") >= 1,
                    "metrics connections counter",
                )
                status, headers, body = send(
                    metric_port,
                    b"HEAD /metrics HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n",
                    head_only=True,
                )
                check(
                    status == 200 and "content-length" in headers,
                    f"metrics HEAD status={status} headers={headers!r}",
                )
            finally:
                metric_process.terminate()
                metric_process.communicate(timeout=5)
            print("PASS metrics endpoint")

            reload_root_a = os.path.join(base, "reload_a")
            reload_root_b = os.path.join(base, "reload_b")
            os.makedirs(reload_root_a, exist_ok=True)
            os.makedirs(reload_root_b, exist_ok=True)
            with open(os.path.join(reload_root_a, "index.html"), "wb") as handle:
                handle.write(b"root-a\n")
            with open(os.path.join(reload_root_b, "index.html"), "wb") as handle:
                handle.write(b"root-b\n")
            reload_port = free_port()
            reload_cfg = os.path.join(base, "reload.conf")
            reload_err = os.path.join(base, "reload-err.log")

            def write_reload_cfg(root_path, bind_port, extra=""):
                with open(reload_cfg, "w", encoding="utf-8") as handle:
                    handle.write(
                        f'root = "{root_path}"\n'
                        f'bind = "127.0.0.1:{bind_port}"\n'
                        f'error_log = "{reload_err}"\n'
                        'metrics_path = "/metrics"\n' + extra
                    )

            write_reload_cfg(reload_root_a, reload_port)
            reload_process = start_server_args(
                binary, ["--config", reload_cfg], ports=[reload_port]
            )
            try:
                status, _, body = request(reload_port, "/")
                check(
                    status == 200 and body == b"root-a\n",
                    f"reload fixture root A status={status} body={body!r}",
                )
                write_reload_cfg(reload_root_b, reload_port)
                reload_process.send_signal(signal.SIGHUP)
                deadline = time.time() + 5.0
                body = b""
                while time.time() < deadline:
                    try:
                        status, _, body = request(reload_port, "/")
                        if status == 200 and body == b"root-b\n":
                            break
                    except OSError:
                        pass
                    time.sleep(0.05)
                check(body == b"root-b\n", f"SIGHUP reloads root: {body!r}")
                time.sleep(0.1)
                with open(reload_err, "r", encoding="utf-8") as handle:
                    err_text = handle.read()
                check("config reloaded" in err_text, f"reload log line: {err_text!r}")
                status, _, body = request(reload_port, "/metrics")
                check(
                    metric_value(body, "finito_config_reloads_total") >= 1,
                    "reload counter",
                )
                with open(reload_cfg, "w", encoding="utf-8") as handle:
                    handle.write("unknown_key = 1\n")
                reload_process.send_signal(signal.SIGHUP)
                time.sleep(0.2)
                status, _, body = request(reload_port, "/")
                check(
                    status == 200 and body == b"root-b\n",
                    f"invalid reload keeps old config body={body!r}",
                )
                with open(reload_err, "r", encoding="utf-8") as handle:
                    err_text = handle.read()
                check(
                    "config reload failed" in err_text,
                    f"invalid reload logged: {err_text!r}",
                )
                new_bind = free_port()
                write_reload_cfg(reload_root_a, new_bind)
                reload_process.send_signal(signal.SIGHUP)
                time.sleep(0.2)
                status, _, body = request(reload_port, "/")
                check(
                    status == 200 and body == b"root-b\n",
                    f"bind reload rejected body={body!r}",
                )
                with open(reload_err, "r", encoding="utf-8") as handle:
                    err_text = handle.read()
                check(
                    "requires restart" in err_text,
                    f"bind reload rejection logged: {err_text!r}",
                )
                write_reload_cfg(reload_root_b, reload_port)
                reload_process.send_signal(signal.SIGHUP)
                deadline = time.time() + 5.0
                reloads = 0
                while time.time() < deadline:
                    status, _, body = request(reload_port, "/metrics")
                    if status == 200:
                        reloads = metric_value(body, "finito_config_reloads_total")
                        if reloads >= 2:
                            break
                    time.sleep(0.05)
                check(reloads >= 2, f"unchanged reload counter {reloads}")
                status, _, body = request(reload_port, "/")
                check(
                    status == 200 and body == b"root-b\n",
                    f"unchanged reload keeps serving body={body!r}",
                )
            finally:
                reload_process.terminate()
                reload_process.communicate(timeout=5)
            print("PASS SIGHUP reload")

            shutdown_port = free_port()
            shutdown_process = start_server(binary, root, shutdown_port)
            try:
                client = Client(shutdown_port, timeout=10)
                client.sendall(b"GET /data.txt HTTP/1.1\r\nHost: x\r\n\r\n")
                status, headers, body = client.read_response()
                check(status == 200 and body == EXPECTED_DATA, "pre-shutdown request")
                check(headers.get("connection") == "keep-alive", "pre-shutdown keep-alive")
                started = time.time()
                shutdown_process.send_signal(signal.SIGTERM)
                deadline = time.time() + 5.0
                while time.time() < deadline and shutdown_process.poll() is None:
                    time.sleep(0.02)
                check(shutdown_process.poll() is not None, "server exits after SIGTERM within 5s")
                check(
                    shutdown_process.returncode == 0,
                    f"graceful exit code {shutdown_process.returncode}",
                )
                elapsed = time.time() - started
                check(elapsed < 4.5, f"graceful shutdown took {elapsed:.2f}s")
                leftover = client.read_until_eof()
                check(leftover == b"", f"idle keep-alive connection closed: {leftover!r}")
                client.close()
                out, err = shutdown_process.communicate(timeout=5)
                err_text = err.decode("utf-8", "replace")
                check(
                    "info" in err_text
                    and "listening" in err_text
                    and "shutting down" in err_text,
                    f"shutdown error log on stderr: {err_text!r}",
                )
                print("PASS graceful shutdown on SIGTERM")
            finally:
                if shutdown_process.poll() is None:
                    shutdown_process.kill()
                shutdown_process.communicate(timeout=5)

            print(f"ALL {CHECKS} CHECKS PASSED")
        finally:
            process.terminate()
            try:
                out, err = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                out, err = process.communicate()
            if err:
                sys.stderr.write(err.decode("utf-8", "replace"))


def main():
    if len(sys.argv) != 2:
        print("usage: test_finito.py /path/to/finito", file=sys.stderr)
        return 2
    run_tests(sys.argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
