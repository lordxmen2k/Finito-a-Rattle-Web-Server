# Benchmark summary (median of runs)

## Keep-alive (c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 416,990 | 416,990, 419,241, 413,105 | 520.95 MB/s | 193 us | 1.18 ms | 3.92 cores | 5.6 MB | none |
| nginx | 1k.bin | 399,432 | 403,491, 397,695, 399,432 | 490.25 MB/s | 233 us | 751 us | 3.96 cores | 21.0 MB | none |
| lighttpd | 1k.bin | 142,362 | 141,213, 142,362, 154,932 | 169.44 MB/s | 668 us | 1.36 ms | 0.99 cores | 3.0 MB | timeout 98 |
| caddy | 1k.bin | 83,762 | 85,770, 83,762, 83,749 | 101.69 MB/s | 1.08 ms | 6.89 ms | 3.75 cores | 60.7 MB | timeout 21 |
| finito | 64k.bin | 193,946 | 199,854, 193,372, 193,946 | 11.89 GB/s | 421 us | 1.93 ms | 3.91 cores | 12.7 MB | timeout 83 |
| nginx | 64k.bin | 235,391 | 235,391, 233,072, 236,575 | 14.43 GB/s | 136 us | 43.66 ms | 3.38 cores | 21.0 MB | none |
| lighttpd | 64k.bin | 102,322 | 102,322, 102,655, 101,127 | 6.27 GB/s | 940 us | 1.65 ms | 0.99 cores | 3.1 MB | none |
| caddy | 64k.bin | 46,338 | 46,338, 46,012, 46,361 | 2.84 GB/s | 1.99 ms | 13.42 ms | 3.64 cores | 68.5 MB | none |
| finito | 1m.bin | 23,205 | 23,205, 23,366, 22,647 | 22.67 GB/s | 2.12 ms | 4.80 ms | 2.32 cores | 5.5 MB | none |
| nginx | 1m.bin | 26,464 | 26,464, 26,737, 26,232 | 25.85 GB/s | 2.33 ms | 8.34 ms | 3.36 cores | 21.0 MB | none |
| lighttpd | 1m.bin | 14,199 | 14,199, 14,182, 14,827 | 13.88 GB/s | 7.09 ms | 8.71 ms | 0.99 cores | 3.1 MB | none |
| caddy | 1m.bin | 6,085 | 6,085, 5,912, 6,156 | 5.95 GB/s | 17.78 ms | 104.74 ms | 3.58 cores | 72.5 MB | timeout 2 |
| finito | 8m.bin | 3,390 | 3,227, 3,390, 3,410 | 26.50 GB/s | 15.38 ms | 60.37 ms | 0.96 cores | 6.7 MB | none |
| nginx | 8m.bin | 3,534 | 3,412, 3,534, 3,719 | 27.61 GB/s | 15.16 ms | 52.70 ms | 0.95 cores | 21.9 MB | none |
| lighttpd | 8m.bin | 2,075 | 2,075, 2,070, 2,137 | 16.32 GB/s | 49.09 ms | 60.82 ms | 0.99 cores | 3.1 MB | none |
| caddy | 8m.bin | 799 | 793, 808, 799 | 6.29 GB/s | 114.57 ms | 442.31 ms | 3.58 cores | 76.7 MB | none |

## Connection: close (1k.bin, c=100)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | 1k.bin | 127,217 | 124,774, 130,671, 127,217 | 158.33 MB/s | 389 us | 14.48 ms | 3.42 cores | 10.0 MB | none |
| nginx | 1k.bin | 153,934 | 153,635, 153,934, 154,299 | 188.20 MB/s | 285 us | 1.11 ms | 3.08 cores | 22.2 MB | timeout 20 |
| lighttpd | 1k.bin | 80,935 | 80,935, 79,584, 81,699 | 97.79 MB/s | 1.17 ms | 1.79 ms | 0.99 cores | 3.8 MB | timeout 17 |
| caddy | 1k.bin | 56,785 | 54,164, 57,608, 56,785 | 69.97 MB/s | 1.45 ms | 5.66 ms | 3.66 cores | 60.6 MB | none |

## Concurrency sweep (keep-alive, 1k.bin)

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | c=1 | 29,584 | 29,584, 30,225, 29,255 | 36.96 MB/s | 30 us | 136 us | 0.46 cores | 4.8 MB | timeout 1 |
| nginx | c=1 | 27,046 | 27,046, 26,955, 27,256 | 33.19 MB/s | 32 us | 130 us | 0.50 cores | 22.2 MB | timeout 1 |
| lighttpd | c=1 | 31,357 | 30,587, 31,924, 31,357 | 37.32 MB/s | 28 us | 145 us | 0.45 cores | 3.5 MB | timeout 1 |
| caddy | c=1 | 14,170 | 14,170, 14,024, 14,488 | 17.20 MB/s | 65 us | 243 us | 1.11 cores | 55.5 MB | none |
| finito | c=16 | 288,761 | 288,761, 277,582, 290,004 | 360.75 MB/s | 44 us | 217 us | 3.53 cores | 4.8 MB | none |
| nginx | c=16 | 270,945 | 261,783, 273,936, 270,945 | 332.55 MB/s | 49 us | 206 us | 3.45 cores | 22.2 MB | none |
| lighttpd | c=16 | 121,711 | 129,036, 119,349, 121,711 | 144.86 MB/s | 125 us | 331 us | 0.99 cores | 3.0 MB | timeout 16 |
| caddy | c=16 | 81,110 | 81,110, 80,386, 81,728 | 98.47 MB/s | 165 us | 2.97 ms | 3.63 cores | 62.6 MB | timeout 16 |
| finito | c=100 | 416,990 | 416,990, 419,241, 413,105 | 520.95 MB/s | 193 us | 1.18 ms | 3.92 cores | 5.6 MB | none |
| nginx | c=100 | 399,432 | 403,491, 397,695, 399,432 | 490.25 MB/s | 233 us | 751 us | 3.96 cores | 21.0 MB | none |
| lighttpd | c=100 | 142,362 | 141,213, 142,362, 154,932 | 169.44 MB/s | 668 us | 1.36 ms | 0.99 cores | 3.0 MB | timeout 98 |
| caddy | c=100 | 83,762 | 85,770, 83,762, 83,749 | 101.69 MB/s | 1.08 ms | 6.89 ms | 3.75 cores | 60.7 MB | timeout 21 |
| finito | c=1000 | 294,210 | 294,210, 288,664, 310,803 | 367.56 MB/s | 2.58 ms | 621.97 ms | 3.88 cores | 51.3 MB | timeout 201 |
| nginx | c=1000 | 397,531 | 397,531, 401,284, 394,493 | 487.92 MB/s | 2.36 ms | 5.18 ms | 3.90 cores | 22.3 MB | none |
| lighttpd | c=1000 | 83,536 | 83,536, 83,037, 94,796 | 99.42 MB/s | 11.66 ms | 14.27 ms | 0.98 cores | 6.4 MB | none |
| caddy | c=1000 | 79,642 | 79,642, 78,644, 80,408 | 96.69 MB/s | 12.06 ms | 49.04 ms | 3.76 cores | 102.1 MB | none |

## Additional workloads

| Server | Workload | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | CPU | Peak RSS | Socket errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| finito | HEAD 1m.bin | 78,510 | 80,251, 78,510, 73,693 | - | - | - | 1.07 cores | 5.5 MB | none |
| nginx | HEAD 1m.bin | 83,478 | 83,478, 80,076, 83,898 | - | - | - | 1.03 cores | 22.2 MB | none |
| lighttpd | HEAD 1m.bin | 104,240 | 104,240, 100,881, 105,090 | - | - | - | 0.55 cores | 3.8 MB | none |
| caddy | HEAD 1m.bin | 84,121 | 81,264, 85,487, 84,121 | - | - | - | 3.10 cores | 61.2 MB | none |
| finito | Range bytes=0-1023 on 1m.bin | 393,343 | 379,913, 393,343, 393,713 | 511.29 MB/s | 204 us | 1.27 ms | 3.92 cores | 5.6 MB | timeout 77 |
| nginx | Range bytes=0-1023 on 1m.bin | 391,092 | 391,092, 395,660, 390,027 | 491.58 MB/s | 240 us | 718 us | 3.97 cores | 22.2 MB | timeout 100 |
| lighttpd | Range bytes=0-1023 on 1m.bin | 140,448 | 140,448, 141,464, 139,953 | 173.86 MB/s | 690 us | 1.41 ms | 0.99 cores | 3.8 MB | none |
| caddy | Range bytes=0-1023 on 1m.bin | 79,898 | 80,692, 79,898, 79,130 | 100.96 MB/s | 1.15 ms | 7.03 ms | 3.73 cores | 62.9 MB | none |
| finito | If-None-Match on 1k.bin | 416,083 | 427,045, 412,006, 416,083 | 84.12 MB/s | 192 us | 1.22 ms | 3.92 cores | 5.5 MB | none |
| nginx | If-None-Match on 1k.bin | 489,143 | 489,143, 489,512, 485,632 | 88.16 MB/s | 183 us | 639 us | 3.95 cores | 22.2 MB | timeout 94 |
| lighttpd | If-None-Match on 1k.bin | 159,615 | 146,397, 170,388, 159,615 | 28.92 MB/s | 575 us | 1.41 ms | 0.99 cores | 3.5 MB | timeout 25 |
| caddy | If-None-Match on 1k.bin | 98,201 | 95,623, 98,463, 98,201 | 12.08 MB/s | 930 us | 6.08 ms | 3.71 cores | 63.5 MB | timeout 5 |
| finito | Mixed paths (hello/1k/64k/1m/sub/index.html) | 127,589 | 122,214, 127,589, 127,772 | 22.17 GB/s | 467 us | 2.12 ms | 3.53 cores | 13.0 MB | timeout 30 |
| nginx | Mixed paths (hello/1k/64k/1m/sub/index.html) | 134,925 | 135,030, 134,925, 134,699 | 23.44 GB/s | 470 us | 37.09 ms | 3.45 cores | 22.2 MB | none |
| lighttpd | Mixed paths (hello/1k/64k/1m/sub/index.html) | 52,177 | 51,120, 52,948, 52,177 | 9.06 GB/s | 1.18 ms | 6.34 ms | 0.99 cores | 3.5 MB | none |
| caddy | Mixed paths (hello/1k/64k/1m/sub/index.html) | 24,151 | 24,151, 23,833, 24,378 | 4.20 GB/s | 3.32 ms | 31.43 ms | 3.57 cores | 69.7 MB | none |

## HTTP/1.0 keep-alive via ab (1k.bin, c=100)

| Server | Requests/sec (median) | Runs (req/s) | Failed requests (3 runs) | Keep-Alive requests (3 runs) | CPU | Peak RSS |
|---|---:|---|---:|---:|---:|---:|
| finito | 88,737 | 88,922, 88,435, 88,737 | 0 | 599483 | 0.96 cores | 5.9 MB |
| nginx | 281,765 | 269,406, 295,585, 281,765 | 0 | 599546 | 1.68 cores | 22.2 MB |
| lighttpd | 293,086 | 268,924, 295,622, 293,086 | 0 | 599568 | 0.85 cores | 3.5 MB |
| caddy | 93,201 | 93,201, 92,495, 93,544 | 0 | 600000 | 3.61 cores | 62.5 MB |
