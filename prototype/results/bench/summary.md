# Benchmark summary (median of runs)

## Keep-alive (c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 465,723 | 478,005, 465,723, 436,477 | 592.05 MB/s | 179 us | 747 us | 3.97 cores | 1.7 MB | timeout 88 |
| nginx | 1k.bin | 406,740 | 412,761, 405,179, 406,740 | 499.22 MB/s | 225 us | 739 us | 3.96 cores | 20.8 MB | none |
| lighttpd | 1k.bin | 151,217 | 154,376, 139,178, 151,217 | 179.84 MB/s | 626 us | 1.44 ms | 0.99 cores | 3.2 MB | none |
| caddy | 1k.bin | 89,497 | 85,591, 89,497, 92,298 | 108.65 MB/s | 1.02 ms | 6.86 ms | 3.73 cores | 60.6 MB | timeout 5 |
| finito | 64k.bin | 208,345 | 208,345, 215,413, 201,770 | 12.78 GB/s | 390 us | 1.41 ms | 3.95 cores | 10.7 MB | none |
| nginx | 64k.bin | 227,075 | 225,822, 227,075, 232,002 | 13.92 GB/s | 152 us | 43.60 ms | 3.41 cores | 20.8 MB | timeout 24 |
| lighttpd | 64k.bin | 107,434 | 100,390, 107,434, 107,483 | 6.58 GB/s | 900 us | 1.62 ms | 0.99 cores | 3.2 MB | timeout 51 |
| caddy | 64k.bin | 49,360 | 49,360, 50,269, 48,942 | 3.02 GB/s | 1.86 ms | 12.28 ms | 3.63 cores | 68.7 MB | none |
| finito | 1m.bin | 26,498 | 23,950, 26,745, 26,498 | 25.89 GB/s | 1.92 ms | 4.68 ms | 1.76 cores | 8.9 MB | timeout 1 |
| nginx | 1m.bin | 29,374 | 29,663, 28,083, 29,374 | 28.69 GB/s | 1.73 ms | 4.14 ms | 1.59 cores | 20.8 MB | none |
| lighttpd | 1m.bin | 14,671 | 14,671, 14,580, 14,786 | 14.34 GB/s | 6.82 ms | 10.05 ms | 0.99 cores | 3.2 MB | none |
| caddy | 1m.bin | 6,486 | 6,436, 6,486, 6,550 | 6.34 GB/s | 17.05 ms | 101.86 ms | 3.62 cores | 72.0 MB | none |
| finito | 8m.bin | 3,790 | 3,790, 3,778, 3,829 | 29.63 GB/s | 17.36 ms | 48.10 ms | 0.86 cores | 8.9 MB | none |
| nginx | 8m.bin | 3,536 | 3,565, 3,536, 3,438 | 27.63 GB/s | 14.00 ms | 61.45 ms | 0.78 cores | 21.9 MB | none |
| lighttpd | 8m.bin | 2,219 | 2,230, 2,219, 2,041 | 17.42 GB/s | 47.29 ms | 55.23 ms | 0.98 cores | 3.2 MB | none |
| caddy | 8m.bin | 870 | 878, 870, 857 | 6.86 GB/s | 105.17 ms | 409.99 ms | 3.57 cores | 78.1 MB | none |

## Connection: close (1k.bin, c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 144,153 | 143,659, 144,612, 144,153 | 182.57 MB/s | 261 us | 860 us | 2.79 cores | 9.2 MB | timeout 58 |
| nginx | 1k.bin | 151,790 | 151,790, 150,538, 156,652 | 185.58 MB/s | 291 us | 1.18 ms | 3.12 cores | 21.7 MB | timeout 59 |
| lighttpd | 1k.bin | 80,593 | 81,481, 78,688, 80,593 | 97.30 MB/s | 1.16 ms | 2.25 ms | 0.99 cores | 3.9 MB | none |
| caddy | 1k.bin | 60,312 | 53,448, 60,312, 61,609 | 74.31 MB/s | 1.31 ms | 5.94 ms | 3.64 cores | 59.6 MB | none |

## Concurrency sweep (keep-alive, 1k.bin)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | c=1 | 28,508 | 28,057, 29,183, 28,508 | 36.24 MB/s | 30 us | 162 us | 0.47 cores | 10.8 MB | none |
| nginx | c=1 | 25,690 | 25,117, 26,649, 25,690 | 31.53 MB/s | 33 us | 189 us | 0.50 cores | 21.7 MB | none |
| lighttpd | c=1 | 31,121 | 31,262, 30,945, 31,121 | 37.01 MB/s | 29 us | 136 us | 0.45 cores | 3.6 MB | timeout 1 |
| caddy | c=1 | 14,665 | 14,845, 14,665, 14,618 | 17.80 MB/s | 63 us | 230 us | 1.10 cores | 53.9 MB | timeout 1 |
| finito | c=16 | 277,597 | 263,943, 277,597, 297,586 | 352.89 MB/s | 45 us | 257 us | 3.29 cores | 10.8 MB | none |
| nginx | c=16 | 261,226 | 258,306, 263,799, 261,226 | 320.62 MB/s | 51 us | 223 us | 3.40 cores | 21.7 MB | timeout 14 |
| lighttpd | c=16 | 123,538 | 126,522, 123,538, 118,346 | 146.92 MB/s | 124 us | 322 us | 0.99 cores | 3.6 MB | timeout 15 |
| caddy | c=16 | 79,408 | 77,832, 79,408, 81,667 | 96.40 MB/s | 168 us | 2.84 ms | 3.63 cores | 59.9 MB | none |
| finito | c=100 | 465,723 | 478,005, 465,723, 436,477 | 592.05 MB/s | 179 us | 747 us | 3.97 cores | 1.7 MB | timeout 88 |
| nginx | c=100 | 406,740 | 412,761, 405,179, 406,740 | 499.22 MB/s | 225 us | 739 us | 3.96 cores | 20.8 MB | none |
| lighttpd | c=100 | 151,217 | 154,376, 139,178, 151,217 | 179.84 MB/s | 626 us | 1.44 ms | 0.99 cores | 3.2 MB | none |
| caddy | c=100 | 89,497 | 85,591, 89,497, 92,298 | 108.65 MB/s | 1.02 ms | 6.86 ms | 3.73 cores | 60.6 MB | timeout 5 |
| finito | c=1000 | 502,361 | 514,891, 481,907, 502,361 | 638.62 MB/s | 1.79 ms | 4.86 ms | 3.91 cores | 20.9 MB | timeout 302 |
| nginx | c=1000 | 407,870 | 409,543, 407,870, 406,041 | 500.61 MB/s | 2.35 ms | 4.85 ms | 3.90 cores | 21.7 MB | none |
| lighttpd | c=1000 | 82,137 | 77,622, 82,137, 92,951 | 97.68 MB/s | 11.91 ms | 15.25 ms | 0.98 cores | 6.6 MB | none |
| caddy | c=1000 | 79,142 | 79,142, 78,861, 79,966 | 96.08 MB/s | 12.09 ms | 51.46 ms | 3.76 cores | 101.8 MB | none |

## Additional workloads

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | HEAD 1m.bin | 415,213 | 416,366, 411,994, 415,213 | - | - | - | 3.83 cores | 9.3 MB | none |
| nginx | HEAD 1m.bin | 389,742 | 390,200, 389,742, 388,852 | - | - | - | 3.82 cores | 21.7 MB | none |
| lighttpd | HEAD 1m.bin | 85,949 | 88,515, 82,694, 85,949 | - | - | - | 0.96 cores | 3.9 MB | none |
| caddy | HEAD 1m.bin | 95,377 | 93,187, 97,698, 95,377 | - | - | - | 3.61 cores | 60.3 MB | none |
| finito | Range bytes=0-1023 on 1m.bin | 474,164 | 474,164, 466,169, 479,294 | 626.74 MB/s | 182 us | 606 us | 3.97 cores | 9.3 MB | none |
| nginx | Range bytes=0-1023 on 1m.bin | 393,631 | 409,265, 393,631, 388,182 | 494.77 MB/s | 232 us | 780 us | 3.85 cores | 21.7 MB | timeout 98 |
| lighttpd | Range bytes=0-1023 on 1m.bin | 143,466 | 143,466, 149,105, 143,031 | 177.59 MB/s | 658 us | 1.40 ms | 1.00 cores | 3.9 MB | timeout 24 |
| caddy | Range bytes=0-1023 on 1m.bin | 84,461 | 87,369, 84,461, 80,314 | 106.73 MB/s | 1.08 ms | 6.58 ms | 3.74 cores | 60.9 MB | none |
| finito | If-None-Match on 1k.bin | 503,208 | 516,004, 492,684, 503,208 | 112.77 MB/s | 173 us | 544 us | 3.85 cores | 9.4 MB | timeout 99 |
| nginx | If-None-Match on 1k.bin | 500,413 | 505,548, 487,182, 500,413 | 90.19 MB/s | 179 us | 632 us | 3.96 cores | 21.7 MB | none |
| lighttpd | If-None-Match on 1k.bin | 162,649 | 162,649, 162,332, 167,869 | 29.32 MB/s | 576 us | 1.34 ms | 0.99 cores | 3.9 MB | none |
| caddy | If-None-Match on 1k.bin | 101,456 | 99,556, 101,671, 101,456 | 12.48 MB/s | 900 us | 5.77 ms | 3.75 cores | 60.1 MB | timeout 55 |
| finito | Mixed paths (hello/1k/64k/1m/sub/index.html) | 140,312 | 140,312, 140,693, 137,190 | 24.38 GB/s | 422 us | 1.43 ms | 3.13 cores | 12.2 MB | none |
| nginx | Mixed paths (hello/1k/64k/1m/sub/index.html) | 137,472 | 137,472, 137,469, 141,157 | 23.88 GB/s | 410 us | 37.08 ms | 2.89 cores | 21.7 MB | timeout 52 |
| lighttpd | Mixed paths (hello/1k/64k/1m/sub/index.html) | 52,304 | 52,884, 48,994, 52,304 | 9.08 GB/s | 1.19 ms | 6.41 ms | 0.99 cores | 3.6 MB | timeout 48 |
| caddy | Mixed paths (hello/1k/64k/1m/sub/index.html) | 24,269 | 24,300, 24,269, 21,976 | 4.21 GB/s | 3.36 ms | 32.95 ms | 3.61 cores | 67.7 MB | none |

## HTTP/1.0 keep-alive via ab (1k.bin, c=100)

| Server | Requests/sec (median) | Runs (req/s) | Failed requests (3 runs) | Keep-Alive requests (3 runs) | CPU | Peak RSS |
|---|---:|---|---:|---:|---:|---:|
| finito | 253,335 | 180,431, 253,335, 300,029 | 0 | 599592 | 1.32 cores | 10.8 MB |
| nginx | 257,266 | 257,266, 230,491, 297,423 | 0 | 599538 | 1.57 cores | 21.7 MB |
| lighttpd | 283,959 | 268,510, 283,959, 295,076 | 0 | 599555 | 0.86 cores | 3.6 MB |
| caddy | 95,221 | 92,986, 97,479, 95,221 | 0 | 600000 | 3.63 cores | 60.2 MB |

## HTTP/1.0 keep-alive via multi-threaded load_client (1k.bin, c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 368,732 | 378,436, 355,679, 368,732 | - | - | - | 3.83 cores | 10.8 MB | none |
| nginx | 1k.bin | 315,768 | 320,695, 314,702, 315,768 | - | - | - | 3.82 cores | 21.7 MB | none |
| lighttpd | 1k.bin | 83,930 | 83,616, 83,930, 85,239 | - | - | - | 0.96 cores | 3.6 MB | none |
| caddy | 1k.bin | 76,146 | 77,675, 76,146, 74,586 | - | - | - | 3.60 cores | 61.2 MB | none |

## Cold-cache GET latency (posix_fadvise eviction before each request)

| Server | File | Size | Median TTFB | Median total | p95 total | OK/iterations |
|---|---|---:|---:|---:|---:|---:|
| finito | 1m.bin | 1.0 MiB | 0.07 ms | 0.79 ms | 1.21 ms | 11/11 |
| finito | 8m.bin | 8.0 MiB | 0.11 ms | 5.39 ms | 6.34 ms | 11/11 |
| nginx | 1m.bin | 1.0 MiB | 0.36 ms | 0.73 ms | 1.50 ms | 11/11 |
| nginx | 8m.bin | 8.0 MiB | 0.52 ms | 4.97 ms | 5.50 ms | 11/11 |
| lighttpd | 1m.bin | 1.0 MiB | 0.30 ms | 0.65 ms | 1.48 ms | 11/11 |
| lighttpd | 8m.bin | 8.0 MiB | 0.51 ms | 4.90 ms | 5.88 ms | 11/11 |
| caddy | 1m.bin | 1.0 MiB | 0.35 ms | 1.23 ms | 1.84 ms | 11/11 |
| caddy | 8m.bin | 8.0 MiB | 0.59 ms | 4.85 ms | 5.78 ms | 11/11 |
