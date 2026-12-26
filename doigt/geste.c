// geste HZ MS PAUSE_MS X1 Y1 X2 Y2 [...] : glisse un doigt à rythme fixe par le pilote de la dalle (points de l'écran). Aller simple par groupe de 4 nombres.
// Le doigt est toujours levé à la fin, même interrompu.
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
static int fd = -1; static volatile sig_atomic_t stop;
static void fin(int s) { (void)s; stop = 1; }
static void ev(int t, int c, int v) { struct input_event e = {}; e.type = t; e.code = c; e.value = v; if (write(fd, &e, sizeof e) != sizeof e) stop = 1; }
static int ouvrir(void) {
    DIR *d = opendir("/dev/input"); struct dirent *e; char p[300], n[80];
    while (d && (e = readdir(d))) { if (strncmp(e->d_name, "event", 5)) continue; snprintf(p, sizeof p, "/dev/input/%s", e->d_name); int f = open(p, O_RDWR | O_CLOEXEC); if (f < 0) continue; if (ioctl(f, EVIOCGNAME(sizeof n), n) > 0 && !strncmp(n, "gdix_input", 10)) { closedir(d); return f; } close(f); }
    if (d) closedir(d); return -1;
}
int main(int n, char **v) {
    if (n < 8 || (n - 4) % 4) { fputs("geste HZ MS PAUSE_MS X1 Y1 X2 Y2 [...]\n", stderr); return 2; }
    int hz = atoi(v[1]), ms = atoi(v[2]), pause = atoi(v[3]); if (hz < 30 || hz > 1000 || ms < 20 || ms > 5000 || pause < 0 || pause > 5000) { fputs("valeur hors limites\n", stderr); return 2; }
    for (int i = 4; i < n; i++) { int q = atoi(v[i]), y = (i % 4) & 1; if (q < 0 || q >= (y ? 2480 : 1116)) { fputs("point hors de l'écran\n", stderr); return 2; } }
    if ((fd = ouvrir()) < 0) { fputs("dalle introuvable\n", stderr); return 1; }
    signal(SIGINT, fin); signal(SIGTERM, fin); signal(SIGHUP, fin); struct sched_param s = { .sched_priority = 2 }; sched_setscheduler(0, SCHED_FIFO, &s);
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); long pas = 1000000000L / hz; int id = 40000;
    for (int g = 4; g < n && !stop; g += 4) {
        int k = ms * hz / 1000, x1 = atoi(v[g]) * 16, y1 = atoi(v[g + 1]) * 16, x2 = atoi(v[g + 2]) * 16, y2 = atoi(v[g + 3]) * 16;
        for (int i = 0; i <= k && !stop; i++) {
            if (!i) { ev(EV_ABS, ABS_MT_SLOT, 0); ev(EV_ABS, ABS_MT_TRACKING_ID, id++); ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 160); ev(EV_KEY, BTN_TOUCH, 1); ev(EV_KEY, BTN_TOOL_FINGER, 1); }
            ev(EV_ABS, ABS_MT_POSITION_X, x1 + (x2 - x1) * i / k); ev(EV_ABS, ABS_MT_POSITION_Y, y1 + (y2 - y1) * i / k + (i & 1)); ev(EV_SYN, SYN_REPORT, 0);
            t.tv_nsec += pas; if (t.tv_nsec >= 1000000000L) { t.tv_nsec -= 1000000000L; t.tv_sec++; } clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, 0);
        }
        ev(EV_ABS, ABS_MT_TRACKING_ID, -1); ev(EV_KEY, BTN_TOUCH, 0); ev(EV_KEY, BTN_TOOL_FINGER, 0); ev(EV_SYN, SYN_REPORT, 0);
        if (pause && !stop) { usleep(pause * 1000); clock_gettime(CLOCK_MONOTONIC, &t); }
    }
    return stop;
}
