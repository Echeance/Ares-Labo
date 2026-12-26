// Épreuve de la boîte noire : attente de 120 ms débloquée par « coupable », calcul de 80 ms, puis repos de 200 ms (à ne pas noter).
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER; static int prete[2];
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void *coupable(void *x) { pthread_setname_np(pthread_self(), "coupable"); pthread_mutex_lock(&m); if (write(prete[1], "x", 1) != 1) return 0; usleep(120000); pthread_mutex_unlock(&m); return x; }
int main(void) {
    pthread_t p; char c; if (pipe(prete)) return 1; pthread_create(&p, 0, coupable, 0); if (read(prete[0], &c, 1) != 1) return 1;
    pthread_mutex_lock(&m); pthread_mutex_unlock(&m); pthread_join(p, 0);
    poll(0, 0, 20); double t = now(); while (now() - t < 80) {} poll(0, 0, 200); usleep(200000); puts("fait"); return 0;
}
