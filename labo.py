#!/usr/bin/env python3
"""labo.py : la suite d'analyse d'Ares. Une seule commande, un rapport lisible (.md) et des chiffres comparables (.json).

  labo.py gestes [scènes]           images de l'interface : calcul, attentes, travaux répétés (goulots.py ; téléphone déverrouillé)
  labo.py syscalls PROC [s]         syscalls d'un processus : nombre, par nom, par thread, par auteur
  labo.py memoire PROC              mémoire : répartition, plus grosses zones, heap Java et natif, threads, fichiers ouverts
  labo.py stacks PROC [n]           n photos des stacks : threads coincés au même endroit, attentes dans le kernel
  labo.py chaud PROC|tout [s]       fonctions les plus coûteuses, kernel compris
  labo.py kernel [s]                attente des tâches, interrupts, pression, pages, caches du kernel, journal
  labo.py materiel [s]              matériel sous-utilisé ou bloqué : fréquences, repos, GPU, températures
  labo.py cpu PROC|tout [s]         compteurs : instructions par cycle, attentes mémoire, caches, TLB, branches
  labo.py locks [s]                 locks du kernel : attente par lock et par tâche
  labo.py disque [s]                temps de réponse de chaque requête de stockage, par auteur
  labo.py veille                    ce qui tient le téléphone éveillé depuis le démarrage
  labo.py heap PROC [s]             allocations natives, par fonction
  labo.py appli PAQUET [n]          ouverture à froid et à chaud, compilation, erreurs, mémoire, appels (déverrouillé)
  labo.py demarrage                 étapes du dernier démarrage, services et drivers lents
  labo.py energie [s]               courant et puissance de la batterie
  labo.py puce [s]                  sommeil de la puce et des sous-systèmes
  labo.py gpu [s]                   GPU : travaux, attentes, fréquences, pannes
  labo.py bus [s]                   RAM, cache système, L3 : fréquences et votes
  labo.py irq [s]                   durée de chaque interrupt
  labo.py doigt [n]                 du geste à l'image (déverrouillé)
  labo.py java PROC                 heap Java par classe
  labo.py offcpu PROC [s]           off-CPU : où un processus attend, avec sa stack
  labo.py scheduler [s]             délai entre « prête » et « sur un cœur » : histogramme et pires cas
  labo.py drivers                   santé du kernel : drivers en attente, erreurs mémoire, buffers, alertes
  labo.py rapport [dossier]         tous les relevés dans une seule page
  labo.py blackbox [lire [min]]     blackbox : blocages notés en usage réel (allumer, eteindre, etat, seuils)
  labo.py edl [etat|lire|sortir]    mode de secours Qualcomm : le firehose marche-t-il ? lecture seule, redémarre le téléphone
  labo.py signalements [NOM|dernier] moments rangés par la tuile « J'ai vu un problème »
  labo.py verdict [dossier]         relevés comparés aux limites de seuils.json
  labo.py sources                   ce que ce kernel laisse mesurer, et les angles morts
  labo.py tout                      kernel, materiel, puis memoire et syscalls de system_server, SystemUI, lanceur, surfaceflinger
  labo.py comparer A B              écarts entre deux dossiers de résultats (A = référence)

PROC : nom ou pid. Lecture seule : aucun réglage changé, probes retirées à la fin. Résultats : <SSD>/travail_fluidite/<date>.
Les relevés portent des noms d'applis et des bouts de mémoire : ils restent sur ce PC."""
import subprocess, sys, os, time, collections, re, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goulots as G, profond as P, matiere as M, boite as N, edl as E
sh, su = G.sh, G.su
OUT = os.environ.get('LABO_OUT') or G.OUT
KEY = ['system_server', 'com.android.systemui', 'com.android.launcher3', 'surfaceflinger']
num = lambda x: float(x) if '.' in x else int(x)

def script(text, t=90):
    """Script root de plusieurs lignes, par l'entrée standard : aucun fichier laissé sur le téléphone."""
    return subprocess.run(['adb', 'shell', 'su', '-c', 'sh'], input=text, capture_output=True, text=True, timeout=t).stdout

def pid(proc):
    p = proc if proc.isdigit() else (sh(f'pidof {proc}').split() or [''])[0] if re.fullmatch(r'[\w.:@-]+', proc) else ''
    if not p or not script(f'[ -d /proc/{p} ] && echo oui').strip(): sys.exit(f'processus introuvable : {proc}')
    return p

def save(name, md, data):
    os.makedirs(OUT, exist_ok=True); name = re.sub(r'[^\w.-]', '_', name)
    open(f'{OUT}/{name}.md', 'w').write(md.rstrip() + '\n'); json.dump(data, open(f'{OUT}/{name}.json', 'w'), ensure_ascii=False, indent=1); print(f'{OUT}/{name}.md', flush=True)

def tab(head, rows): return '\n'.join(['| ' + ' | '.join(map(str, r)) + ' |' for r in ([head, ['---'] * len(head)] + [list(r) for r in rows])]) + '\n'

def samples(path):
    sys.path.insert(0, G.NDK); from simpleperf_report_lib import ReportLib
    l = ReportLib(); l.SetRecordFile(path); l.ShowArtFrames(False)
    while (s := l.GetNextSample()):
        c = l.GetCallChainOfCurrentSample(); yield l, s, [l.GetSymbolOfCurrentSample().symbol_name] + [c.entries[i].symbol.symbol_name for i in range(c.nr)]
    l.Close()

def fetch(remote):
    f = tempfile.NamedTemporaryFile(delete=False, suffix='.data'); f.close(); G.pull(remote, f.name); return f.name

def appels(proc, s=3):
    p, s = pid(proc), float(s); out = script(f'''K=/sys/kernel/tracing/kprobe_events; O=/data/local/tmp/labo_sys.data
echo 'p:labo_sys do_el0_svc nr=+64(%x0):u32' >> $K; trap 'echo "-:kprobes/labo_sys" >> $K' EXIT
simpleperf record -e kprobes:labo_sys -c 1 --call-graph fp -p {p} --duration {s} -m 4096 -o $O 2>&1 | grep Samples''')
    f = fetch('/data/local/tmp/labo_sys.data'); n = collections.Counter(); who = collections.Counter(); th = collections.Counter()
    try:
        for l, x, st in samples(f):
            k = G.NR.get(l.GetTracingDataOfCurrentSample()['nr'], '?'); n[k] += 1; th[x.thread_comm] += 1
            who[k + ' < ' + ' < '.join([y for y in st if not G.NOISE.match(y) and not y.startswith(('el0', 'do_el0', 'invoke_', 'java.', 'android.os.', 'libcore'))][:4])] += 1
    finally: os.unlink(f)
    lost = re.search(r'lost: (\d+)', out); tot = sum(n.values())
    md = f'# Syscalls : {proc}\n\n{tot} en {s:.0f} s, soit {tot / s:.0f} par seconde. Relevés perdus : {lost[1] if lost else "?"}\n\n## Par nom\n' + tab(['appel', 'par s'], [(k, round(v / s, 1)) for k, v in n.most_common(20)]) + '\n## Par fil\n' + tab(['fil', 'par s'], [(k, round(v / s, 1)) for k, v in th.most_common(15)]) + '\n## Par auteur\n' + '\n'.join(f'- {v / s:.1f}/s {k[:260]}' for k, v in who.most_common(25))
    save(f'appels_{proc}', md, {'appels_par_s': round(tot / s, 1), **{f'appel {k}': round(v / s, 1) for k, v in n.most_common(20)}})

def memoire(proc):
    p = pid(proc); name = script(f"tr '\\0' ' ' < /proc/{p}/cmdline").split() or [proc]; mi = script(f'dumpsys meminfo {p}'); d = {}
    for k, r in {'total_ko': r'TOTAL PSS:\s+(\d+)', 'java_ko': r'Java Heap:\s+(\d+)', 'natif_ko': r'Native Heap:\s+(\d+)', 'code_ko': r'Code:\s+(\d+)', 'graphique_ko': r'Graphics:\s+(\d+)', 'pile_ko': r'Stack:\s+(\d+)', 'echange_ko': r'TOTAL SWAP PSS:\s+(\d+)', 'vues': r'Views:\s+(\d+)', 'fenetres': r'ViewRootImpl:\s+(\d+)', 'activites': r'Activities:\s+(\d+)', 'binders_locaux': r'Local Binders:\s+(\d+)', 'binders_proxy': r'Proxy Binders:\s+(\d+)'}.items():
        m = re.search(r, mi)
        if m: d[k] = int(m[1])
    x = script(f'ls /proc/{p}/task | wc -l; ls /proc/{p}/fd | wc -l; ls -l /proc/{p}/fd | sed "s/.*-> //; s/[0-9]\\{{3,\\}}/N/g; s/:\\[.*//" | sort | uniq -c | sort -rn | head -12; echo ==; cat /proc/{p}/smaps').split('==\n', 1)
    h = x[0].splitlines(); d['fils'], d['fichiers_ouverts'] = int(h[0]), int(h[1]); z = collections.defaultdict(lambda: [0, 0, 0, 0]); cur = '?'
    for l in x[1].splitlines() if len(x) > 1 else []:
        m = re.match(r'[0-9a-f]+-[0-9a-f]+ \S+ \S+ \S+ \d+\s*(.*)', l)
        if m: cur = re.sub(r'\d{4,}', 'N', m[1]) or '[anonyme]'; z[cur][3] += 1; continue
        for i, k in enumerate(('Pss:', 'Private_Dirty:', 'Swap:')):
            if l.startswith(k): z[cur][i] += int(l.split()[1])
    d['zones'] = sum(v[3] for v in z.values()); d['prive_modifie_ko'] = sum(v[1] for v in z.values())
    md = f'# Mémoire : {name[0]}\n\n' + tab(['mesure', 'valeur'], d.items()) + '\n## Plus grosses zones (Ko)\n' + tab(['zone', 'PSS', 'privé modifié', 'échange', 'nombre'], [(k[-90:], *v) for k, v in sorted(z.items(), key=lambda a: -(a[1][0] + a[1][2]))[:25]]) + '\n## Fichiers ouverts\n```\n' + '\n'.join(h[2:]) + '\n```\n'
    save(f'memoire_{proc}', md, d)

def piles(proc, n=4):
    p, n = pid(proc), int(n); seen = collections.defaultdict(list); kern = collections.defaultdict(list)
    for _ in range(n):
        for b in re.split(r'\n(?=")', script(f'debuggerd -b {p}')):
            m = re.search(r'^"(.*?)".*?[Tt]id=(\d+)', b, re.M)
            if m: seen[(m[1], m[2])].append(' < '.join(x for x in re.findall(r'#\d+ pc \S+\s+\S+(?: \((.*?)\+\d+\))?', b) if x)[:400])
        t = collections.defaultdict(lambda: ['?', '?', []])
        for l in script(f'cd /proc/{p}/task; grep -s . */comm; grep -s ^State */status; grep -s . */stack').splitlines():
            m = re.match(r'(\d+)/(comm|status|stack):(.*)', l)
            if not m: continue
            if m[2] == 'comm': t[m[1]][0] = m[3]
            elif m[2] == 'status': t[m[1]][1] = m[3].split()[1]
            elif len(t[m[1]][2]) < 4: t[m[1]][2].append(re.sub(r'.*\] |\+0x.*', '', m[3]))
        for k, (c, st, stack) in t.items(): kern[(c, k)].append((st, '<'.join(stack)))
        time.sleep(.3)
    idle = re.compile(r'epoll|futex|binder_(thread|wait)|do_sys_poll|sigtimedwait|nanosleep|pipe_read|eventfd|inotify')
    stuck = [(k, v[0]) for k, v in seen.items() if len(v) == n and len(set(v)) == 1]; odd = [(k, v) for k, v in kern.items() if any(s in 'DR' for s, _ in v) or not idle.search(v[0][1])]
    locks = [(k, v[0]) for k, v in seen.items() if len(v) == n and all(re.search(r'MutexLock|Monitor::(Lock|MonitorEnter)|Mutex::(Exclusive)?Lock|pthread_mutex_lock|pthread_rwlock_', x) for x in v)]
    md = f'# Stacks : {proc} ({n} photos)\n\n{len(seen)} fils, {len(stuck)} immobiles (normal au repos).\n\n## En attente d\'un verrou à chaque photo\n' + ('\n'.join(f'- {k[0]} : {v}' for k, v in locks) or 'aucun') + '\n\n## Fils actifs ou bloqués dans le noyau hors attente ordinaire\n' + ('\n'.join(f'- {k[0]} ({k[1]}) : ' + ' ; '.join(f'{s} {t}' for s, t in v) for k, v in odd[:40]) or 'aucun') + '\n\n## Fil principal\n' + '\n'.join(f'- {x}' for x in seen.get(next((k for k in seen if k[1] == p), None), [])) + '\n'
    save(f'piles_{proc}', md, {'fils': len(seen), 'verrous': len(locks), 'bloques_disque': sum(any(s == 'D' for s, _ in v) for v in kern.values())})

def chaud(proc='tout', s=5):
    who = '-a' if proc == 'tout' else f'-p {pid(proc)}'; s = float(s)
    script(f'simpleperf record -e cpu-clock -f 1500 -g {who} --duration {s} -m 4096 -o /data/local/tmp/labo_cpu.data >/dev/null 2>&1'); f = fetch('/data/local/tmp/labo_cpu.data')
    own, tot, pr = collections.Counter(), collections.Counter(), collections.Counter(); n = 0
    try:
        for l, x, st in samples(f):
            if x.pid == 0 or x.thread_comm.startswith(('swapper', 'simpleperf')): continue
            n += 1; own[f'{st[0]} [{os.path.basename(l.GetSymbolOfCurrentSample().dso_name)}]'] += 1; pr[x.thread_comm] += 1
            for y in set(st): tot[y] += 1
    finally: os.unlink(f)
    n = n or 1; pc = lambda v: f'{100 * v / n:.1f} %'
    md = f'# Où va le CPU : {proc}, {s:.0f} s\n\n{n / 1500 / s:.2f} cœur occupé en moyenne\n\n## Par fil\n' + tab(['fil', 'part'], [(k, pc(v)) for k, v in pr.most_common(20)]) + '\n## Temps propre\n' + tab(['fonction', 'part'], [(k[:150], pc(v)) for k, v in own.most_common(30)]) + '\n## Temps total\n' + tab(['fonction', 'part'], [(k[:150], pc(v)) for k, v in tot.most_common(45)])
    save(f'chaud_{proc}', md, {'coeurs_occupes': round(n / 1500 / s, 3)})

def noyau(s=10):
    s = float(s); snap = 'cat /proc/interrupts; echo ==; cat /proc/softirqs; echo ==; cat /proc/vmstat; echo ==; cat /proc/pressure/{cpu,io,memory}; echo ==; grep -s . /proc/[0-9]*/task/*/schedstat; echo --; grep -s . /proc/[0-9]*/task/*/comm; echo ==; grep ctxt /proc/stat'
    a, b = (x.split('==\n') for x in script(f'{snap}; echo ++; sleep {s}; {snap}; echo ==; cat /proc/slabinfo; echo ==; dmesg | grep -iE "warn|bug:|error|fail|stall|timeout|lockup" | tail -40', 120).split('++\n')); d = {}
    def cnt(t):
        r = {}
        for l in t.splitlines()[1:]:
            w = l.split()
            v = [int(x) for x in w[1:9] if x.isdigit()]
            if w and v: r[w[0].rstrip(':') + ' ' + ' '.join(w[1 + len(v):])[-50:]] = sum(v)
        return r
    dif = lambda i: sorted(((round((v - cnt(a[i]).get(k, 0)) / s, 1), k) for k, v in cnt(b[i]).items()), reverse=True)
    irq, soft = dif(0), dif(1); vm = lambda t: {k: int(v) for k, v in (l.split() for l in t.splitlines())}; va, vb = vm(a[2]), vm(b[2])
    pages = {k: round((vb[k] - va.get(k, 0)) / s, 1) for k in ('pgfault', 'pgmajfault', 'pswpin', 'pswpout', 'allocstall_normal', 'compact_stall', 'pgsteal_kswapd', 'workingset_refault_file') if k in vb}
    def sched(t):
        x, y = t.split('--\n'); tid = lambda l: l.split('/')[4]; names = {tid(l): l.split(':', 1)[1] for l in y.splitlines() if l.count('/') > 4}
        return {f'{names.get(tid(l), "?")} ({tid(l)})': [int(q) for q in l.split(':', 1)[1].split()] for l in x.splitlines() if l.count('/') > 4}
    sa, sb = sched(a[4]), sched(b[4]); w = [((v[1] - o[1]) / 1e6, (v[0] - o[0]) / 1e6, v[2] - o[2], k) for k, v in sb.items() if (o := sa.get(k)) and v[2] > o[2]]
    w.sort(reverse=True); runs = sum(x[2] for x in w); d['attente_moyenne_us'] = round(1000 * sum(x[0] for x in w) / max(runs, 1), 1); d['passages_par_s'] = round(runs / s); d['interruptions_par_s'] = round(sum(x[0] for x in irq)); d.update({k + '_par_s': v for k, v in pages.items()})
    slab = sorted(((int(q[1]) * int(q[3]) // 1024, q[0]) for l in b[6].splitlines()[2:] if len(q := l.split()) > 4), reverse=True)[:15]; d['caches_noyau_mo'] = round(sum(x[0] for x in slab) / 1024)
    psi = ' ; '.join(b[3].split('\n')); log = b[7].strip().splitlines(); d['lignes_suspectes'] = len(log)
    md = f'# Kernel, {s:.0f} s, {sh("uname -r")}\n\n' + tab(['mesure', 'valeur'], d.items()) + f'\nPression : {psi}\n\n## Tâches qui attendent le plus un cœur\n' + tab(['tâche', 'attente ms', 'calcul ms', 'passages', 'attente moyenne µs'], [(k, f'{q:.1f}', f'{r:.1f}', c, f'{1000 * q / c:.0f}') for q, r, c, k in w[:25]]) + '\n## Tâches les plus réveillées\n' + tab(['tâche', 'réveils par s'], [(x[3], round(x[2] / s, 1)) for x in sorted(w, key=lambda x: -x[2])[:20]]) + '\n## Interruptions par s\n' + tab(['par s', 'source'], irq[:18]) + '\n## Interruptions logicielles par s\n' + tab(['par s', 'source'], soft[:10]) + '\n## Caches du noyau (Ko)\n' + tab(['Ko', 'cache'], slab) + '\n## Journal\n```\n' + '\n'.join(x[:200] for x in log) + '\n```\n'
    save('noyau', md, d)

def materiel(s=8):
    s = float(s); one = 'for p in /sys/devices/system/cpu/cpufreq/policy*; do echo "P ${p##*policy} $(cat $p/scaling_governor) $(cat $p/scaling_min_freq) $(cat $p/scaling_max_freq) $(cat $p/cpuinfo_max_freq)"; while read f t; do echo "F ${p##*policy} $f $t"; done < $p/stats/time_in_state; done; for c in /sys/devices/system/cpu/cpu[0-7]; do for i in $c/cpuidle/state*; do echo "I ${c##*cpu} $(cat $i/name) $(cat $i/time)"; done; done; echo "G $(cat /sys/class/kgsl/kgsl-3d0/gpubusy) $(cat /sys/class/kgsl/kgsl-3d0/gpuclk) $(cat /sys/class/kgsl/kgsl-3d0/max_gpuclk)"'
    a, b = script(f'{one}; echo ++; sleep {s}; {one}; for z in /sys/class/thermal/thermal_zone*; do echo "T $(cat $z/type) $(cat $z/temp)"; done; for z in /sys/class/thermal/cooling_device*; do echo "C $(cat $z/type) $(cat $z/cur_state) $(cat $z/max_state)"; done 2>/dev/null', 60).split('++\n')
    A = {tuple(l.split()[:3]): l.split()[3:] for l in a.splitlines()}; pol, fr, idle, temp, cool, d = [], collections.defaultdict(list), collections.defaultdict(float), [], [], {}; gpu = ''
    for l in b.splitlines():
        q = l.split()
        if q[0] == 'P': pol.append(q[1:]); d[f'plafond_bride_{q[1]}'] = int(int(q[4]) < int(q[5]))
        elif q[0] == 'F' and (t := int(q[3]) - int(A.get(tuple(q[:3]), ['0'])[0])) > 0: fr[q[1]].append((t * 10, int(q[2]) // 1000))
        elif q[0] == 'I': idle[(q[1], q[2])] = (int(q[3]) - int(A.get(tuple(q[:3]), ['0'])[0])) / 1e4 / s
        elif q[0] == 'G': gpu = ' '.join(q[1:])
        elif q[0] == 'T' and len(q) == 3 and q[2].lstrip('-').isdigit() and 0 < int(q[2]) < 150000: temp.append((int(q[2]) / 1000, q[1]))
        elif q[0] == 'C' and len(q) == 4 and q[2] not in ('0', ''): cool.append(q[1:])
    for k, v in fr.items(): d[f'frequence_moyenne_mhz_{k}'] = round(sum(t * f for t, f in v) / sum(t for t, _ in v))
    d['refroidissements_actifs'] = len(cool); temp.sort(reverse=True)
    md = f'# Matériel, {s:.0f} s\n\n' + tab(['mesure', 'valeur'], d.items()) + '\n## Groupes de cœurs\n' + tab(['groupe', 'gouverneur', 'min', 'max permis', 'max du matériel'], pol) + '\n## Temps par fréquence (ms, MHz)\n' + '\n'.join(f'- groupe {k} : ' + ', '.join(f'{f} MHz {t} ms' for t, f in sorted(v, reverse=True)[:7]) for k, v in fr.items()) + '\n\n## Repos des cœurs (% du temps)\n' + tab(['cœur', 'état', '%'], [(*k, round(v, 1)) for k, v in idle.items()]) + f'\nCarte graphique (occupé, total, fréquence, maximum) : {gpu}\n\n## Plus chaud\n' + tab(['°C', 'zone'], temp[:10]) + '\n## Limites en cours\n' + (tab(['nom', 'niveau', 'maximum'], cool[:20]) if cool else 'aucune\n')
    save('materiel', md, d)

def tout():
    P.sources(); P.demarrage(); P.veille(); noyau(); materiel(); P.processeur(); P.verrous(); P.disque(); M.energie(5); M.puce(3); M.graphique(); M.bus(); M.interruptions(); M.ordonnanceur(); M.pilotes()
    for p in KEY:
        if sh(f'pidof {p}'): memoire(p); appels(p)

def comparer(a, b):
    for x in (a, b):
        if not os.path.isdir(x): sys.exit(f'dossier introuvable : {x}')
    rows = []
    for f in sorted(set(os.listdir(a)) & set(os.listdir(b))):
        if not f.endswith('.json'): continue
        x, y = (json.load(open(f'{d}/{f}')) for d in (a, b))
        for k in x:
            if isinstance(x[k], (int, float)) and isinstance(y.get(k), (int, float)) and abs(y[k] - x[k]) > max(.1 * abs(x[k]), .5): rows.append((f[:-5], k, x[k], y[k], f'{100 * (y[k] - x[k]) / x[k]:+.0f} %' if x[k] else 'nouveau'))
    print(tab(['rapport', 'mesure', 'avant', 'après', 'écart'], rows) if rows else 'aucun écart de plus de 10 %')

CMD = dict(edl=E.edl, appels=appels, memoire=memoire, piles=piles, chaud=chaud, noyau=noyau, materiel=materiel, tout=tout, comparer=comparer, processeur=P.processeur, verrous=P.verrous, disque=P.disque, veille=P.veille, tas=P.tas, appli=P.appli, demarrage=P.demarrage, sources=P.sources, energie=M.energie, puce=M.puce, graphique=M.graphique, bus=M.bus, interruptions=M.interruptions, doigt=M.doigt, java=M.java, verdict=M.verdict, attente=M.attente, ordonnanceur=M.ordonnanceur, pilotes=M.pilotes, rapport=M.rapport, boite=N.boite, signalements=N.signalements)
def enregistreur():
    """Allume l'enregistreur et attend que SurfaceFlinger s'y soit déclaré (jusqu'à 2,5 s) : avant, ses images manqueraient."""
    o = script('setprop persist.traced.enable 1; i=0; while [ $i -lt 80 ]; do perfetto --query 2>/dev/null | grep -q android.surfaceflinger.frametimeline && { echo PRET; break; }; sleep .25; i=$((i+1)); done')
    if 'PRET' not in o: sys.exit("SurfaceFlinger ne répond pas à l'enregistreur")

# Noms anglais ; les anciens noms français marchent toujours, et les fichiers de relevés gardent le leur pour rester comparables.
ALIAS = {'syscalls': 'appels', 'stacks': 'piles', 'kernel': 'noyau', 'cpu': 'processeur', 'locks': 'verrous', 'heap': 'tas', 'gpu': 'graphique', 'irq': 'interruptions', 'scheduler': 'ordonnanceur', 'drivers': 'pilotes', 'blackbox': 'boite', 'offcpu': 'attente'}

if __name__ == '__main__':
    sys.modules['labo'] = sys.modules['__main__']; a = sys.argv[1:]
    if a: a[0] = ALIAS.get(a[0], a[0])
    if not a or a[0] not in (*CMD, 'gestes'): sys.exit(__doc__)
    if a[0] == 'gestes': sys.exit(subprocess.run([sys.executable, G.__file__, *a[1:]]).returncode)
    try: CMD[a[0]](*a[1:])
    except TypeError as e: sys.exit(f'arguments : {e}\n\n{__doc__}')
