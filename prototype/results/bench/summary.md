# Benchmark summary (median of runs)

## Keep-alive (c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 516,539 | 576,473, 502,005, 516,539 | 656.65 MB/s | 166 us | 591 us | 3.96 cores | 1.6 MB | none |
| nginx | 1k.bin | 414,953 | 414,953, 418,091, 344,040 | 509.30 MB/s | 228 us | 627 us | 3.96 cores | 20.6 MB | none |
| lighttpd | 1k.bin | 155,094 | 162,780, 142,851, 155,094 | 184.45 MB/s | 616 us | 1.28 ms | 0.99 cores | 3.2 MB | timeout 97 |
| caddy | 1k.bin | 88,726 | 86,767, 88,726, 90,545 | 107.72 MB/s | 1.04 ms | 6.48 ms | 3.73 cores | 60.4 MB | timeout 56 |
| finito | 64k.bin | 220,762 | 226,253, 220,762, 216,389 | 13.54 GB/s | 367 us | 1.32 ms | 3.96 cores | 10.7 MB | none |
| nginx | 64k.bin | 234,899 | 236,403, 234,899, 234,783 | 14.40 GB/s | 139 us | 43.74 ms | 3.36 cores | 20.6 MB | timeout 15 |
| lighttpd | 64k.bin | 104,154 | 106,562, 104,154, 103,541 | 6.38 GB/s | 930 us | 1.77 ms | 0.99 cores | 3.2 MB | timeout 96 |
| caddy | 64k.bin | 50,107 | 50,107, 48,825, 50,310 | 3.07 GB/s | 1.84 ms | 11.73 ms | 3.62 cores | 69.9 MB | none |
| finito | 1m.bin | 24,725 | 23,549, 24,725, 26,262 | 24.15 GB/s | 2.11 ms | 5.17 ms | 2.10 cores | 8.9 MB | none |
| nginx | 1m.bin | 31,653 | 31,195, 31,653, 32,040 | 30.92 GB/s | 1.62 ms | 3.45 ms | 1.44 cores | 20.6 MB | none |
| lighttpd | 1m.bin | 15,256 | 15,256, 14,575, 15,278 | 14.91 GB/s | 6.51 ms | 9.29 ms | 0.99 cores | 3.2 MB | none |
| caddy | 1m.bin | 6,244 | 6,244, 6,236, 6,397 | 6.10 GB/s | 17.32 ms | 100.75 ms | 3.60 cores | 72.6 MB | timeout 1 |
| finito | 8m.bin | 3,611 | 3,691, 3,441, 3,611 | 28.23 GB/s | 19.06 ms | 52.13 ms | 0.90 cores | 9.0 MB | none |
| nginx | 8m.bin | 3,621 | 3,620, 3,652, 3,621 | 28.29 GB/s | 13.63 ms | 59.17 ms | 0.75 cores | 21.7 MB | none |
| lighttpd | 8m.bin | 2,146 | 2,146, 2,040, 2,164 | 16.85 GB/s | 47.71 ms | 60.03 ms | 0.99 cores | 3.2 MB | none |
| caddy | 8m.bin | 770 | 832, 770, 764 | 6.07 GB/s | 118.64 ms | 456.36 ms | 3.58 cores | 78.4 MB | none |

## Connection: close (1k.bin, c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 140,841 | 140,108, 142,209, 140,841 | 178.37 MB/s | 281 us | 1.03 ms | 2.87 cores | 9.1 MB | timeout 63 |
| nginx | 1k.bin | 156,603 | 156,603, 155,857, 157,776 | 191.46 MB/s | 269 us | 1.04 ms | 3.02 cores | 21.6 MB | timeout 55 |
| lighttpd | 1k.bin | 83,161 | 83,161, 81,946, 88,408 | 100.40 MB/s | 1.13 ms | 1.84 ms | 0.99 cores | 3.9 MB | none |
| caddy | 1k.bin | 54,338 | 50,639, 54,338, 54,928 | 66.95 MB/s | 1.49 ms | 6.09 ms | 3.64 cores | 61.1 MB | none |

## Concurrency sweep (keep-alive, 1k.bin)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | c=1 | 28,049 | 27,945, 28,675, 28,049 | 35.66 MB/s | 31 us | 211 us | 0.47 cores | 9.9 MB | none |
| nginx | c=1 | 27,163 | 26,722, 27,163, 27,791 | 33.34 MB/s | 32 us | 263 us | 0.51 cores | 21.6 MB | none |
| lighttpd | c=1 | 30,624 | 31,150, 29,968, 30,624 | 36.42 MB/s | 29 us | 259 us | 0.45 cores | 3.6 MB | timeout 1 |
| caddy | c=1 | 14,602 | 14,602, 14,556, 14,702 | 17.73 MB/s | 64 us | 250 us | 1.11 cores | 56.6 MB | timeout 1 |
| finito | c=16 | 308,789 | 317,663, 308,789, 303,414 | 392.55 MB/s | 42 us | 189 us | 3.27 cores | 9.9 MB | none |
| nginx | c=16 | 245,453 | 276,217, 241,420, 245,453 | 301.26 MB/s | 53 us | 247 us | 3.39 cores | 21.6 MB | timeout 14 |
| lighttpd | c=16 | 121,168 | 121,168, 124,215, 116,491 | 144.10 MB/s | 127 us | 379 us | 0.99 cores | 3.6 MB | none |
| caddy | c=16 | 81,543 | 81,543, 82,926, 79,817 | 99.00 MB/s | 165 us | 3.00 ms | 3.62 cores | 62.4 MB | none |
| finito | c=100 | 516,539 | 576,473, 502,005, 516,539 | 656.65 MB/s | 166 us | 591 us | 3.96 cores | 1.6 MB | none |
| nginx | c=100 | 414,953 | 414,953, 418,091, 344,040 | 509.30 MB/s | 228 us | 627 us | 3.96 cores | 20.6 MB | none |
| lighttpd | c=100 | 155,094 | 162,780, 142,851, 155,094 | 184.45 MB/s | 616 us | 1.28 ms | 0.99 cores | 3.2 MB | timeout 97 |
| caddy | c=100 | 88,726 | 86,767, 88,726, 90,545 | 107.72 MB/s | 1.04 ms | 6.48 ms | 3.73 cores | 60.4 MB | timeout 56 |
| finito | c=1000 | 528,063 | 520,083, 529,271, 528,063 | 671.30 MB/s | 1.79 ms | 4.10 ms | 3.91 cores | 19.3 MB | none |
| nginx | c=1000 | 417,045 | 404,604, 420,931, 417,045 | 511.87 MB/s | 2.16 ms | 5.13 ms | 3.90 cores | 21.6 MB | none |
| lighttpd | c=1000 | 97,406 | 85,202, 116,210, 97,406 | 115.84 MB/s | 10.20 ms | 13.44 ms | 0.98 cores | 6.7 MB | none |
| caddy | c=1000 | 79,448 | 80,366, 79,328, 79,448 | 96.45 MB/s | 12.06 ms | 49.52 ms | 3.73 cores | 104.9 MB | timeout 1 |

## Additional workloads

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | HEAD 1m.bin | 419,749 | 419,749, 423,668, 408,501 | - | - | - | 3.82 cores | 9.2 MB | none |
| nginx | HEAD 1m.bin | 378,549 | 378,549, 368,161, 388,595 | - | - | - | 3.81 cores | 21.6 MB | none |
| lighttpd | HEAD 1m.bin | 86,984 | 86,984, 88,250, 83,146 | - | - | - | 0.96 cores | 3.8 MB | none |
| caddy | HEAD 1m.bin | 89,376 | 89,376, 89,269, 89,771 | - | - | - | 3.58 cores | 63.1 MB | none |
| finito | Range bytes=0-1023 on 1m.bin | 490,654 | 486,823, 490,654, 497,193 | 648.54 MB/s | 177 us | 570 us | 3.97 cores | 9.2 MB | timeout 99 |
| nginx | Range bytes=0-1023 on 1m.bin | 399,147 | 399,752, 399,147, 388,755 | 501.70 MB/s | 235 us | 734 us | 3.96 cores | 21.6 MB | timeout 94 |
| lighttpd | Range bytes=0-1023 on 1m.bin | 149,688 | 150,582, 145,934, 149,688 | 185.30 MB/s | 615 us | 1.47 ms | 0.99 cores | 3.8 MB | none |
| caddy | Range bytes=0-1023 on 1m.bin | 78,088 | 78,088, 77,162, 78,302 | 98.67 MB/s | 1.16 ms | 7.10 ms | 3.75 cores | 63.8 MB | none |
| finito | If-None-Match on 1k.bin | 528,199 | 528,199, 523,441, 531,826 | 118.37 MB/s | 163 us | 534 us | 3.96 cores | 9.2 MB | timeout 89 |
| nginx | If-None-Match on 1k.bin | 501,533 | 509,028, 501,533, 493,965 | 90.40 MB/s | 180 us | 591 us | 3.95 cores | 21.6 MB | none |
| lighttpd | If-None-Match on 1k.bin | 168,496 | 174,465, 152,167, 168,496 | 30.37 MB/s | 557 us | 1.25 ms | 0.99 cores | 3.8 MB | none |
| caddy | If-None-Match on 1k.bin | 98,660 | 97,500, 99,013, 98,660 | 12.14 MB/s | 920 us | 5.86 ms | 3.73 cores | 62.7 MB | timeout 1 |
| finito | Mixed paths (hello/1k/64k/1m/sub/index.html) | 135,925 | 138,510, 114,425, 135,925 | 23.62 GB/s | 458 us | 1.46 ms | 3.33 cores | 12.2 MB | none |
| nginx | Mixed paths (hello/1k/64k/1m/sub/index.html) | 142,011 | 143,080, 138,697, 142,011 | 24.67 GB/s | 380 us | 37.32 ms | 2.53 cores | 21.6 MB | timeout 61 |
| lighttpd | Mixed paths (hello/1k/64k/1m/sub/index.html) | 55,326 | 58,118, 55,326, 55,124 | 9.61 GB/s | 1.13 ms | 6.33 ms | 0.99 cores | 3.8 MB | timeout 51 |
| caddy | Mixed paths (hello/1k/64k/1m/sub/index.html) | 23,528 | 23,466, 23,856, 23,528 | 4.09 GB/s | 3.46 ms | 32.42 ms | 3.59 cores | 72.3 MB | none |

## HTTP/1.0 keep-alive via ab (1k.bin, c=100)

| Server | Requests/sec (median) | Runs (req/s) | Failed requests (3 runs) | Keep-Alive requests (3 runs) | CPU | Peak RSS |
|---|---:|---|---:|---:|---:|---:|
| finito | 297,741 | 307,830, 297,741, 288,485 | 0 | 599545 | 1.48 cores | 9.8 MB |
| nginx | 294,734 | 260,138, 298,559, 294,734 | 0 | 599560 | 1.62 cores | 21.6 MB |
| lighttpd | 298,735 | 298,735, 303,825, 296,459 | 0 | 599562 | 0.82 cores | 3.6 MB |
| caddy | 95,341 | 96,109, 95,341, 94,058 | 0 | 600000 | 3.54 cores | 63.3 MB |

## HTTP/1.0 keep-alive via multi-threaded load_client (1k.bin, c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 380,461 | 379,056, 385,506, 380,461 | - | - | - | 3.83 cores | 9.9 MB | none |
| nginx | 1k.bin | 315,221 | 315,221, 313,445, 317,709 | - | - | - | 3.82 cores | 21.6 MB | none |
| lighttpd | 1k.bin | 85,378 | 85,378, 86,222, 83,447 | - | - | - | 0.96 cores | 3.6 MB | none |
| caddy | 1k.bin | 76,681 | 76,681, 75,035, 77,087 | - | - | - | 3.59 cores | 64.4 MB | none |

## Cold-cache GET latency (posix_fadvise eviction before each request)

| Server | File | Size | Median TTFB | Median total | p95 total | OK/iterations |
|---|---|---:|---:|---:|---:|---:|
| finito | 1m.bin | 1.0 MiB | 0.05 ms | 0.66 ms | 1.47 ms | 11/11 |
| finito | 8m.bin | 8.0 MiB | 0.08 ms | 4.51 ms | 5.91 ms | 11/11 |
| nginx | 1m.bin | 1.0 MiB | 0.26 ms | 0.68 ms | 1.62 ms | 11/11 |
| nginx | 8m.bin | 8.0 MiB | 0.52 ms | 4.95 ms | 7.85 ms | 11/11 |
| lighttpd | 1m.bin | 1.0 MiB | 0.09 ms | 0.45 ms | 1.62 ms | 11/11 |
| lighttpd | 8m.bin | 8.0 MiB | 0.52 ms | 4.98 ms | 5.25 ms | 11/11 |
| caddy | 1m.bin | 1.0 MiB | 0.51 ms | 1.59 ms | 2.57 ms | 11/11 |
| caddy | 8m.bin | 8.0 MiB | 0.65 ms | 5.62 ms | 7.98 ms | 11/11 |
