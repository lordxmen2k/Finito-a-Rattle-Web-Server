# Capability probe results

Observed over raw HTTP against the shared fixture with the same configs as
`run_bench.sh` (server defaults except keep-alive limits and logging disabled).

| Probe | Finito | nginx | Caddy | lighttpd |
|---|---|---|---|---|
| GET /1k.bin | 200 (1024 bytes) | 200 (1024 bytes) | 200 (1024 bytes) | 200 (1024 bytes) |
| HEAD /1k.bin | 200 (0 body bytes) | 200 (0 body bytes) | 200 (0 body bytes) | 200 (0 body bytes) |
| POST /1k.bin | 405 Allow: GET, HEAD | 405 | 405 Allow: GET, HEAD | 411 |
| OPTIONS /1k.bin | 405 Allow: GET, HEAD | 405 | 405 Allow: GET, HEAD | 200 Allow: OPTIONS, GET, HEAD, POST |
| GET /sub (dir, no slash) | 200 | 301 Location: http://127.0.0.1:9002/sub/ | 308 Location: /sub/ | 301 Location: /sub/ |
| GET /sub/ (dir index) | 200 index | 200 index | 200 index | 200 index |
| GET /empty/ (no index) | 404 | 403 | 404 | 403 |
| GET /missing | 404 | 404 | 404 | 404 |
| GET /link-inside.bin | 403 | 200 | 200 | 200 |
| GET /link-outside.bin | 403 | 200 | 200 | 200 |
| GET /hello.txt gzip | 200 content-encoding: identity | 200 content-encoding: identity | 200 content-encoding: identity | 200 content-encoding: identity |
| Range bytes=0-9 | 206 bytes 0-9/1024 (10 bytes) | 206 bytes 0-9/1024 (10 bytes) | 206 bytes 0-9/1024 (10 bytes) | 206 bytes 0-9/1024 (10 bytes) |
| Range multi 0-9,20-29 | 200 application/octet-stream (1024 bytes) | 206 multipart/byteranges (248 bytes) | 206 multipart/byteranges (366 bytes) | 206 application/octet-stream (30 bytes) |
| Range unsatisfiable | 416 bytes */1024 | 416 bytes */1024 | 416 bytes */1024 | 416 - |
| Range suffix -10 | 206 bytes 1014-1023/1024 (10 bytes) | 206 bytes 1014-1023/1024 (10 bytes) | 206 bytes 1014-1023/1024 (10 bytes) | 206 bytes 1014-1023/1024 (10 bytes) |
| Range + If-Range wrong | 206 (10 bytes) | 200 (1024 bytes) | 200 (1024 bytes) | 200 (1024 bytes) |
| If-None-Match match | 304 | 304 | 304 | 304 |
| If-Modified-Since match | 304 | 304 | 304 | 304 |
| If-Match wrong | 200 | 412 | 412 | 200 |
| If-Unmodified-Since old | 200 | 412 | 412 | 200 |
| GET /../etc/passwd | 400 | 400 | 404 | 404 |
| GET /%2e%2e/etc/passwd | 400 | 400 | 404 | 404 |
| GET //1k.bin | 200 | 200 | 200 | 200 |
| Pipelined 2 requests | 2 responses | 2 responses | 2 responses | 2 responses |
| HTTP/1.0 keep-alive | conn: keep-alive, second: 200 | conn: keep-alive, second: 200 | conn: keep-alive, second: 200 | conn: keep-alive, second: 200 |
| Missing Host HTTP/1.1 | 400 | 400 | 400 | 400 |
| 20 KB header | 431 | 400 | 200 | 431 |
| 10 KB request target | 414 | 414 | 400 | 431 |
| Server header | Finito | nginx/1.24.0 (Ubuntu) | Caddy | lighttpd |
