/* Copyright 2026 Tico Internet LLC
 * SPDX-License-Identifier: Apache-2.0
 *
 * Small multi-threaded HTTP keep-alive load client used by run_bench.sh for
 * HEAD (wrk cannot parse bodyless HEAD responses) and for HTTP/1.0 keep-alive
 * (single-threaded ab is client-limited). One pthread owns one connection and
 * issues requests sequentially, so the offered concurrency equals
 * --connections. Output follows the wrk/head_load.py summary lines that
 * summarize.py parses.
 *
 * Build: gcc -O2 -pthread -o load_client load_client.c
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define BUF_CAP 65536

struct worker {
    int id;
    char host[128];
    int port;
    char path[512];
    int is_head;
    char version[4];
    double start_sec;
    double end_sec;
    char request[1024];
    size_t request_len;
    unsigned long long count;
    unsigned long long connect_errors;
    unsigned long long read_errors;
    unsigned long long write_errors;
    unsigned long long timeouts;
};

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static void sleep_ms(int ms) {
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (long)(ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

static int connect_server(const char *host, int port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        return -1;
    }
    struct timeval tv;
    tv.tv_sec = 5;
    tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    int one = 1;
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
    struct sockaddr_in sa;
    memset(&sa, 0, sizeof(sa));
    sa.sin_family = AF_INET;
    sa.sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, host, &sa.sin_addr) != 1) {
        close(fd);
        return -1;
    }
    if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static int send_all(int fd, const char *data, size_t len) {
    size_t sent = 0;
    while (sent < len) {
        ssize_t n = send(fd, data + sent, len - sent, MSG_NOSIGNAL);
        if (n > 0) {
            sent += (size_t)n;
            continue;
        }
        if (n < 0 && errno == EINTR) {
            continue;
        }
        return -1;
    }
    return 0;
}

static int find_content_length(const char *buf, size_t head_len, long *out) {
    size_t pos = 0;
    while (pos + 1 < head_len) {
        size_t end = pos;
        while (end + 1 < head_len && !(buf[end] == '\r' && buf[end + 1] == '\n')) {
            end++;
        }
        if (end - pos >= 15 && strncasecmp(buf + pos, "content-length:", 15) == 0) {
            char *parsed = NULL;
            long value = strtol(buf + pos + 15, &parsed, 10);
            if (parsed != buf + pos + 15 && value >= 0) {
                *out = value;
                return 0;
            }
            return -1;
        }
        pos = end + 2;
    }
    return -1;
}

/* Returns: 0 complete response, 1 clean close before response, 2 timeout,
 * 3 read/parse error. */
static int read_response(int fd, char *buf, int is_head) {
    size_t have = 0;
    int head_done = 0;
    size_t head_len = 0;
    long content_length = -1;

    while (1) {
        if (!head_done) {
            for (size_t i = 0; i + 3 < have; i++) {
                if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' &&
                    buf[i + 3] == '\n') {
                    head_len = i + 4;
                    head_done = 1;
                    break;
                }
            }
            if (head_done) {
                if (head_len < 12 || memcmp(buf, "HTTP/", 5) != 0) {
                    return 3;
                }
                char *space = memchr(buf, ' ', head_len);
                if (space == NULL || (size_t)(space - buf) + 4 > head_len) {
                    return 3;
                }
                if (!(space[1] == '2' && space[2] == '0' && space[3] == '0')) {
                    return 3;
                }
                if (!is_head) {
                    if (find_content_length(buf, head_len, &content_length) != 0) {
                        return 3;
                    }
                }
            }
        }
        if (head_done) {
            size_t need = head_len;
            if (!is_head) {
                if (content_length < 0 || (unsigned long)content_length > BUF_CAP) {
                    return 3;
                }
                need = head_len + (size_t)content_length;
                if (need > BUF_CAP) {
                    return 3;
                }
            }
            if (have >= need) {
                return 0;
            }
        }
        ssize_t n = recv(fd, buf + have, BUF_CAP - have, 0);
        if (n > 0) {
            have += (size_t)n;
            continue;
        }
        if (n == 0) {
            return have == 0 ? 1 : 3;
        }
        if (errno == EINTR) {
            continue;
        }
        if (errno == EAGAIN || errno == EWOULDBLOCK) {
            return 2;
        }
        if ((errno == ECONNRESET || errno == EPIPE || errno == ECONNABORTED) && have == 0) {
            return 1;
        }
        return 3;
    }
}

static void *worker_main(void *arg) {
    struct worker *w = (struct worker *)arg;
    char *buf = (char *)malloc(BUF_CAP);
    if (buf == NULL) {
        return NULL;
    }
    while (now_sec() < w->start_sec) {
        sleep_ms(1);
    }
    int fd = -1;
    while (now_sec() < w->end_sec) {
        if (fd < 0) {
            fd = connect_server(w->host, w->port);
            if (fd < 0) {
                w->connect_errors++;
                sleep_ms(1);
                continue;
            }
        }
        if (send_all(fd, w->request, w->request_len) != 0) {
            if (errno != EPIPE && errno != ECONNRESET && errno != ECONNABORTED) {
                w->write_errors++;
            }
            close(fd);
            fd = -1;
            continue;
        }
        int result = read_response(fd, buf, w->is_head);
        if (result == 0) {
            w->count++;
            continue;
        }
        if (result == 2) {
            w->timeouts++;
        } else if (result == 3) {
            w->read_errors++;
        }
        close(fd);
        fd = -1;
    }
    if (fd >= 0) {
        close(fd);
    }
    free(buf);
    return NULL;
}

static void usage(FILE *out) {
    fprintf(out, "usage: load_client --url http://host:port/path --connections N "
                 "--seconds S [--method HEAD|GET] [--version 1.1|1.0]\n");
}

int main(int argc, char **argv) {
    const char *url = NULL;
    const char *method = "GET";
    const char *version = "1.1";
    int connections = 100;
    double seconds = 5.0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--url") == 0 && i + 1 < argc) {
            url = argv[++i];
        } else if (strcmp(argv[i], "--connections") == 0 && i + 1 < argc) {
            connections = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--seconds") == 0 && i + 1 < argc) {
            seconds = atof(argv[++i]);
        } else if (strcmp(argv[i], "--method") == 0 && i + 1 < argc) {
            method = argv[++i];
        } else if (strcmp(argv[i], "--version") == 0 && i + 1 < argc) {
            version = argv[++i];
        } else {
            usage(stderr);
            return 2;
        }
    }
    if (url == NULL || connections < 1 || connections > 4096 || seconds <= 0) {
        usage(stderr);
        return 2;
    }

    char host[128] = "127.0.0.1";
    int port = 80;
    char path[512] = "/";
    if (strncmp(url, "http://", 7) == 0) {
        const char *rest = url + 7;
        const char *slash = strchr(rest, '/');
        char hostport[128];
        if (slash != NULL) {
            size_t len = (size_t)(slash - rest);
            if (len >= sizeof(hostport)) {
                return 2;
            }
            memcpy(hostport, rest, len);
            hostport[len] = '\0';
            snprintf(path, sizeof(path), "%s", slash);
        } else {
            if (strlen(rest) >= sizeof(hostport)) {
                return 2;
            }
            snprintf(hostport, sizeof(hostport), "%s", rest);
        }
        char *port_colon = strrchr(hostport, ':');
        if (port_colon != NULL) {
            *port_colon = '\0';
            port = atoi(port_colon + 1);
        }
        if (strlen(hostport) >= sizeof(host)) {
            return 2;
        }
        snprintf(host, sizeof(host), "%s", hostport);
    } else {
        usage(stderr);
        return 2;
    }
    if (port <= 0 || port > 65535) {
        usage(stderr);
        return 2;
    }

    int is_head = strcmp(method, "HEAD") == 0;
    if (!is_head && strcmp(method, "GET") != 0) {
        usage(stderr);
        return 2;
    }
    if (strcmp(version, "1.1") != 0 && strcmp(version, "1.0") != 0) {
        usage(stderr);
        return 2;
    }

    pthread_t *threads = (pthread_t *)calloc((size_t)connections, sizeof(pthread_t));
    struct worker *workers = (struct worker *)calloc((size_t)connections, sizeof(struct worker));
    if (threads == NULL || workers == NULL) {
        fprintf(stderr, "out of memory\n");
        return 1;
    }

    double start_sec = now_sec() + 0.2;
    double end_sec = start_sec + seconds;
    for (int i = 0; i < connections; i++) {
        struct worker *w = &workers[i];
        w->id = i;
        snprintf(w->host, sizeof(w->host), "%s", host);
        w->port = port;
        snprintf(w->path, sizeof(w->path), "%s", path);
        w->is_head = is_head;
        snprintf(w->version, sizeof(w->version), "%s", version);
        w->start_sec = start_sec;
        w->end_sec = end_sec;
        const char *connection_header = "";
        if (strcmp(version, "1.0") == 0) {
            connection_header = "Connection: Keep-Alive\r\n";
        }
        int written = snprintf(w->request, sizeof(w->request),
                               "%s %s HTTP/%s\r\nHost: %s:%d\r\n%s\r\n",
                               method, w->path, version, w->host, w->port,
                               connection_header);
        if (written <= 0 || (size_t)written >= sizeof(w->request)) {
            fprintf(stderr, "request too long\n");
            return 2;
        }
        w->request_len = (size_t)written;
        if (pthread_create(&threads[i], NULL, worker_main, w) != 0) {
            fprintf(stderr, "pthread_create failed\n");
            return 1;
        }
    }
    for (int i = 0; i < connections; i++) {
        pthread_join(threads[i], NULL);
    }
    double elapsed = now_sec() - start_sec;
    if (elapsed < 1e-6) {
        elapsed = 1e-6;
    }
    unsigned long long total = 0, ce = 0, re = 0, we = 0, to = 0;
    for (int i = 0; i < connections; i++) {
        total += workers[i].count;
        ce += workers[i].connect_errors;
        re += workers[i].read_errors;
        we += workers[i].write_errors;
        to += workers[i].timeouts;
    }
    double rate = (double)total / elapsed;
    printf("Running %s test @ %s\n", method, url);
    printf("  1 process and %d connections\n", connections);
    printf("%llu requests in %.2fs\n", total, elapsed);
    printf("Requests/sec: %.2f\n", rate);
    printf("Socket errors: connect %llu, read %llu, write %llu, timeout %llu\n", ce, re,
           we, to);
    free(threads);
    free(workers);
    return 0;
}
