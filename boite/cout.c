// Coût d'un traçage : appels système vides, et allers-retours entre deux fils (deux changements de contexte chacun). Même cœur.
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
static int a[2], b[2]; static int N = 60000;
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
static void *echo(void *x) { char c; for (int i = 0; i < N; i++) { if (read(a[0], &c, 1) != 1 || write(b[1], &c, 1) != 1) break; } return x; }
int main(int n, char **v) {
    cpu_set_t s; CPU_ZERO(&s); CPU_SET(n > 1 ? atoi(v[1]) : 4, &s); if (sched_setaffinity(0, sizeof s, &s)) return 1;
    double best = 1e18, bp = 1e18; char c = 0;
    for (int r = 0; r < 7; r++) { double t = now(); for (int i = 0; i < 1000000; i++) syscall(SYS_getppid); t = (now() - t) / 1e6; if (t < best) best = t; }
    for (int r = 0; r < 5; r++) {
        pthread_t p; if (pipe(a) || pipe(b)) return 1; pthread_create(&p, 0, echo, 0); double t = now();
        for (int i = 0; i < N; i++) if (write(a[1], &c, 1) != 1 || read(b[0], &c, 1) != 1) return 1;
        t = (now() - t) / N; pthread_join(p, 0); close(a[0]); close(a[1]); close(b[0]); close(b[1]); if (t < bp) bp = t;
    }
    printf("%.1f %.1f\n", best, bp);
}
