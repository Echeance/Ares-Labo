// SPDX-License-Identifier: GPL-2.0
// Boîte noire : suit chaque endormissement, ne garde le détail que des attentes anormales des fils qui dessinent ou répondent.
// Rien n'est écrit sur le stockage et aucun programme ne tourne : tout vit dans des tables du noyau.
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include <bpf/bpf_core_read.h>
#include "format.h"
char LICENSE[] SEC("license") = "GPL";
struct fil { u64 dort, pret, actif; u32 pid; int appel, r_fil, r_proc; u32 suivi; char r_nom[16]; };
struct { __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, N_FILS); __type(key, u32); __type(value, struct fil); } fils SEC(".maps");
struct { __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, N_FAITS); __type(key, u32); __type(value, struct fait); } faits SEC(".maps");
struct { __uint(type, BPF_MAP_TYPE_HASH); __uint(max_entries, 16384); __type(key, struct cle); __type(value, struct somme); } sommes SEC(".maps");
struct { __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1); __type(key, u32); __type(value, u64); } rang SEC(".maps");
struct { __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1); __type(key, u32); __type(value, struct reglage); } reglages SEC(".maps");

static __always_inline struct fil *case_de(u32 pid) { u32 k = pid & (N_FILS - 1); return bpf_map_lookup_elem(&fils, &k); }

// 1 : fil principal ou d'interface. 3 : dessin (il attend chaque image : seuil quadruple). 2 : fil binder (ses attentes dans ioctl et futex sont surtout du repos : elles restent dans les totaux).
static __always_inline u32 genre_de(struct task_struct *t) {
    const struct cred *q = t->cred; if (!q) return 0;
    u32 uid = q->uid.val % 100000; if (uid != 1000 && uid < 10000) return 0;
    // Service lancé par init : son attente dans ioctl est du repos, comme un fil binder.
    struct task_struct *pere = t->group_leader->real_parent; bool service = pere && pere->pid == 1;
    if (t->pid == t->tgid) return service ? 2 : 1;
    u64 n = *(u64 *)t->comm;
    if (n == 0x68547265646e6552ULL /* RenderTh */) return 3;
    if (n == 0x2e64696f72646e61ULL /* android. */) return service ? 2 : 1;
    return (n & 0xffffffffffffffULL) == 0x3a7265646e6962ULL /* binder: */ ? 2 : 0;
}
// Appels où dormir est normal : attendre un message, un minuteur ou un enfant.
static __always_inline bool repos(int a, u32 g) {
    switch (a) { case 22: case 441: case 72: case 73: case 101: case 115: case 137: case 95: case 260: case 202: case 242: case 207: case 212: return true; case 29: case 98: return g == 2; }
    return a < 0;
}
static __always_inline void noter(struct task_struct *t, struct fil *f, int genre, u64 now, u64 duree) {
    u32 z = 0; u64 *r = bpf_map_lookup_elem(&rang, &z); if (!r) return;
    u32 k = __sync_fetch_and_add(r, 1) & (N_FAITS - 1); struct fait *x = bpf_map_lookup_elem(&faits, &k); if (!x) return;
    x->quand = now; x->duree = duree; x->genre = genre; x->appel = f->appel; x->fil = t->pid; x->proc = t->tgid; x->coeur = bpf_get_smp_processor_id(); x->prio = t->prio;
    x->r_fil = genre == ATTENTE ? f->r_fil : 0; x->r_proc = genre == ATTENTE ? f->r_proc : 0;
    __builtin_memcpy(x->r_nom, f->r_nom, 16); __builtin_memcpy(x->nom, t->comm, 16); bpf_probe_read_kernel(x->groupe, 16, t->group_leader->comm);
}

SEC("tp_btf/sched_waking") int BPF_PROG(reveil, struct task_struct *p) {
    struct fil *f = case_de(p->pid); if (!f || f->pid != p->pid || !f->suivi || !f->dort || f->pret) return 0;
    f->pret = bpf_ktime_get_ns(); u64 id = bpf_get_current_pid_tgid(); f->r_fil = (u32)id; f->r_proc = id >> 32; bpf_get_current_comm(f->r_nom, 16);
    return 0;
}

SEC("tp_btf/sched_switch") int BPF_PROG(bascule, bool preempt, struct task_struct *a, struct task_struct *b, unsigned int etat) {
    u64 now = bpf_ktime_get_ns(); u32 z = 0; struct reglage *g = bpf_map_lookup_elem(&reglages, &z); if (!g) return 0;
    struct fil *f;
    if (a->pid && (f = case_de(a->pid))) {
        if (f->pid != a->pid) { f->pid = a->pid; f->actif = 0; }
        f->suivi = genre_de(a);
        if (!preempt && (etat & 3)) {
            struct pt_regs *r = (struct pt_regs *)bpf_task_pt_regs(a); f->appel = (a->flags & 0x00200000 /* PF_KTHREAD */) ? -1 : r->syscallno; f->dort = now; f->pret = 0;
            if ((f->suivi & 1) && f->actif && now - f->actif > g->calcul) noter(a, f, CALCUL, now, now - f->actif);
            f->actif = 0;
        } else { f->dort = 0; f->pret = now; }
    }
    if (b->pid && (f = case_de(b->pid)) && f->pid == b->pid) {
        if (f->dort) {
            u64 d = now - f->dort;
            if (f->appel >= 0) {
                struct cle c = { b->tgid, f->appel }; struct somme *s = bpf_map_lookup_elem(&sommes, &c);
                if (!s) { struct somme n = {}; bpf_probe_read_kernel(n.groupe, 16, b->group_leader->comm); bpf_map_update_elem(&sommes, &c, &n, BPF_NOEXIST); s = bpf_map_lookup_elem(&sommes, &c); }
                if (s) { __sync_fetch_and_add(&s->fois, 1); __sync_fetch_and_add(&s->total, d); if (d > s->max) s->max = d; }
            }
            if (f->suivi && d > (f->suivi == 3 ? g->attente * 4 : g->attente) && !repos(f->appel, f->suivi)) noter(b, f, ATTENTE, now, d);
        }
        if ((f->suivi & 1) && f->pret && now - f->pret > g->coeur) noter(b, f, COEUR, now, now - f->pret);
        if (!f->actif) f->actif = now;
        f->dort = f->pret = 0;
    }
    return 0;
}
