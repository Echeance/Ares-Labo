// boite : allume, éteint et lit la boîte noire. Le programme se termine aussitôt : c'est le noyau qui garde les tables.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <linux/bpf.h>
#include "boite.skel.h"
#include "format.h"
#define DOS "/sys/fs/bpf/ares_boite"
static const char *NOMS[] = {"faits", "sommes", "rang", "reglages", "l_reveil", "l_bascule"};
static long noyau(int c, union bpf_attr *a) { return syscall(__NR_bpf, c, a, sizeof *a); }
static int epingler(int fd, const char *n) { char p[96]; snprintf(p, sizeof p, DOS "/%s", n); union bpf_attr a = {}; a.pathname = (unsigned long)p; a.bpf_fd = fd; return noyau(BPF_OBJ_PIN, &a); }
static int ouvrir(const char *n) { char p[96]; snprintf(p, sizeof p, DOS "/%s", n); union bpf_attr a = {}; a.pathname = (unsigned long)p; return noyau(BPF_OBJ_GET, &a); }
static int lire(int fd, const void *k, void *v) { union bpf_attr a = {}; a.map_fd = fd; a.key = (unsigned long)k; a.value = (unsigned long)v; return noyau(BPF_MAP_LOOKUP_ELEM, &a); }
static int suivant(int fd, const void *k, void *n) { union bpf_attr a = {}; a.map_fd = fd; a.key = (unsigned long)k; a.next_key = (unsigned long)n; return noyau(BPF_MAP_GET_NEXT_KEY, &a); }
static int ecrire(int fd, const void *k, const void *v) { union bpf_attr a = {}; a.map_fd = fd; a.key = (unsigned long)k; a.value = (unsigned long)v; return noyau(BPF_MAP_UPDATE_ELEM, &a); }
static void retirer(void) { char p[96]; for (unsigned i = 0; i < sizeof NOMS / sizeof *NOMS; i++) { snprintf(p, sizeof p, DOS "/%s", NOMS[i]); unlink(p); } rmdir(DOS); }
static void propre(const char *s, char *o) { int i = 0; for (; i < 15 && s[i]; i++) o[i] = (unsigned char)s[i] < 32 ? '?' : s[i]; o[i] = 0; }

static int allumer(void) {
    if (!access(DOS "/l_bascule", F_OK)) { puts("déjà allumée"); return 0; }
    retirer(); // reste d'un allumage interrompu
    struct boite *b = boite__open_and_load(); if (!b) { fprintf(stderr, "refusée par ce noyau : %s\n", strerror(errno)); return 1; }
    unsigned z = 0; struct reglage g = { 4000000, 4000000, 50000000 }; if (ecrire(bpf_map__fd(b->maps.reglages), &z, &g)) { perror("réglages"); return 1; }
    if (boite__attach(b)) { perror("accrochage"); return 1; }
    if (mkdir(DOS, 0700) && errno != EEXIST) { perror(DOS); return 1; }
    int fds[] = { bpf_map__fd(b->maps.faits), bpf_map__fd(b->maps.sommes), bpf_map__fd(b->maps.rang), bpf_map__fd(b->maps.reglages), bpf_link__fd(b->links.reveil), bpf_link__fd(b->links.bascule) };
    for (unsigned i = 0; i < 6; i++) if (epingler(fds[i], NOMS[i])) { fprintf(stderr, "%s : %s\n", NOMS[i], strerror(errno)); retirer(); return 1; }
    puts("allumée"); return 0;
}
static int vider(void) {
    int f = ouvrir("faits"), s = ouvrir("sommes"), r = ouvrir("rang"); if (f < 0 || s < 0 || r < 0) { fputs("boîte éteinte\n", stderr); return 1; }
    unsigned z = 0; unsigned long long n = 0; lire(r, &z, &n);
    struct timespec m, u; clock_gettime(CLOCK_MONOTONIC, &m); clock_gettime(CLOCK_REALTIME, &u);
    printf("T\t%llu\t%llu\t%llu\n", m.tv_sec * 1000000000ULL + m.tv_nsec, u.tv_sec * 1000000000ULL + u.tv_nsec, n);
    char a[17], b[17], c[17];
    for (unsigned long long i = n > N_FAITS ? n - N_FAITS : 0; i < n; i++) {
        unsigned k = i & (N_FAITS - 1); struct fait x; if (lire(f, &k, &x) || !x.genre) continue; propre(x.nom, a); propre(x.groupe, b); propre(x.r_nom, c);
        printf("F\t%llu\t%llu\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%s\t%s\t%s\n", x.quand, x.duree, x.genre, x.appel, x.fil, x.proc, x.r_fil, x.r_proc, x.coeur, x.prio, a, b, c);
    }
    struct cle k, q; void *p = 0;
    for (int i = 0; i < 20000 && !suivant(s, p, &q); i++) { struct somme v; k = q; p = &k; if (!lire(s, &k, &v)) { propre(v.groupe, a); printf("S\t%u\t%d\t%llu\t%llu\t%llu\t%s\n", k.proc, k.appel, v.fois, v.total, v.max, a); } }
    return 0;
}
int main(int n, char **v) {
    const char *c = n > 1 ? v[1] : "";
    if (!strcmp(c, "allumer")) return allumer();
    if (!strcmp(c, "eteindre")) { retirer(); puts("éteinte"); return 0; }
    if (!strcmp(c, "vider")) return vider();
    if (!strcmp(c, "etat")) { int r = ouvrir("rang"); unsigned z = 0; unsigned long long x = 0; if (r < 0 || lire(r, &z, &x)) { puts("éteinte"); return 1; } printf("allumée, %llu faits\n", x); return 0; }
    if (!strcmp(c, "seuils") && n == 5) { struct reglage g = { strtoull(v[2], 0, 10) * 1000, strtoull(v[3], 0, 10) * 1000, strtoull(v[4], 0, 10) * 1000 }; unsigned z = 0; int r = ouvrir("reglages"); if (!g.attente || !g.coeur || !g.calcul) { fputs("seuil nul refusé\n", stderr); return 2; } if (r < 0 || ecrire(r, &z, &g)) { fputs("boîte éteinte\n", stderr); return 1; } return 0; }
    fputs("boite allumer | eteindre | etat | vider | seuils ATTENTE COEUR CALCUL (µs)\n", stderr); return 2;
}
