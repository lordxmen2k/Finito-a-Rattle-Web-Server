# Benchmark summary (median of 3 runs)

## keep-alive (default)

| Server | File | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | Socket errors (3 runs) |
|---|---|---:|---|---:|---:|---:|---|
| finito | 1k.bin | 260,047 | 263,848, 260,047, 259,446 | 324.88 MB/s | 318 us | 2.43 ms | timeout 97 |
| nginx | 1k.bin | 403,769 | 415,935, 402,950, 403,769 | 495.58 MB/s | 223 us | 793 us | none |
| lighttpd | 1k.bin | 149,260 | 149,260, 142,612, 149,502 | 177.65 MB/s | 653 us | 1.50 ms | none |
| caddy | 1k.bin | 86,767 | 86,767, 86,976, 86,413 | 105.34 MB/s | 1.06 ms | 6.72 ms | timeout 24 |
| finito | 64k.bin | 163,836 | 165,041, 163,836, 156,623 | 10.04 GB/s | 521 us | 2.42 ms | none |
| nginx | 64k.bin | 233,016 | 222,751, 233,016, 234,238 | 14.28 GB/s | 151 us | 43.13 ms | timeout 21 |
| lighttpd | 64k.bin | 104,237 | 98,734, 104,237, 105,572 | 6.38 GB/s | 910 us | 1.72 ms | none |
| caddy | 64k.bin | 47,409 | 48,833, 47,409, 46,940 | 2.90 GB/s | 1.91 ms | 12.54 ms | none |
| finito | 1m.bin | 19,469 | 20,463, 19,120, 19,469 | 19.02 GB/s | 4.59 ms | 17.87 ms | none |
| nginx | 1m.bin | 25,570 | 26,702, 25,541, 25,570 | 24.98 GB/s | 2.10 ms | 6.08 ms | none |
| lighttpd | 1m.bin | 14,295 | 14,233, 14,295, 14,491 | 13.97 GB/s | 7.01 ms | 8.60 ms | none |
| caddy | 1m.bin | 6,183 | 6,088, 6,183, 6,216 | 6.04 GB/s | 17.28 ms | 102.41 ms | none |

## Connection: close

| Server | File | Requests/sec (median) | Runs (req/s) | Transfer/sec | p50 | p99 | Socket errors (3 runs) |
|---|---|---:|---|---:|---:|---:|---|
| finito | 1k.bin | 27,985 | 24,774, 27,985, 28,070 | 34.83 MB/s | 3.53 ms | 13.65 ms | timeout 2 |
| nginx | 1k.bin | 155,079 | 148,115, 155,115, 155,079 | 189.60 MB/s | 287 us | 1.12 ms | timeout 79 |
| lighttpd | 1k.bin | 81,532 | 82,312, 79,500, 81,532 | 98.52 MB/s | 1.16 ms | 1.92 ms | none |
| caddy | 1k.bin | 57,406 | 54,887, 57,406, 58,913 | 70.73 MB/s | 1.46 ms | 5.83 ms | timeout 52 |
