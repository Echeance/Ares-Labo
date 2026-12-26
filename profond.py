"""profond.py : modules de fond d'Ares Labo (processeur, verrous, disque, veille, tas, ouverture d'appli, démarrage, sources).
Appelés par labo.py. Lecture seule ; chaque sonde et chaque fichier est retiré, même après une erreur."""
import collections, os, re, subprocess, sys, tempfile, time

def outils():
    import labo
    return labo

EVENTS = {  # groupes courts : au-delà, le processeur partage ses compteurs et les chiffres deviennent des estimations
    'base': 'cpu-cycles,instructions,branch-misses,task-clock,context-switches,cpu-migrations,page-faults',
    'attente': 'cpu-cycles,raw-stall-frontend,raw-stall-backend,raw-stall-backend-mem',
    'memoire': 'instructions,raw-l1d-cache-refill,raw-l2d-cache-refill,raw-l3d-cache-refill,raw-ll-cache-miss-rd',
    'tlb': 'instructions,raw-dtlb-walk,raw-itlb-walk,raw-l1i-cache-refill'}

def processeur(proc='tout', s=2):
    L = outils(); s = float(s); who = '-a' if proc == 'tout' else f'-p {L.pid(proc)}'; v = {}; missing = []
    for n, ev in EVENTS.items():
        o = L.script(f'E=$(simpleperf list raw hw sw 2>/dev/null); L=; for e in {ev.replace(",", " ")}; do echo "$E" | grep -qw -- "$e" && L="$L,$e" || echo "ABSENT $e"; done; simpleperf stat --csv -e "${{L#,}}" {who} --duration {s} 2>&1')
        missing += re.findall(r'ABSENT (\S+)', o)
        for l in o.splitlines():
            q = l.split(',')
            if len(q) > 1 and re.fullmatch(r'[\d.]+', q[0]): v.setdefault(q[1].split(':')[0], float(q[0]))
    g = lambda k: v.get(k, 0); d = {}
    if g('cpu-cycles') and g('instructions'): d['instructions_par_cycle'] = round(g('instructions') / g('cpu-cycles'), 2)
    for k, n in (('raw-stall-frontend', 'attente_code_%'), ('raw-stall-backend', 'attente_donnees_%'), ('raw-stall-backend-mem', 'dont_memoire_%')):
        if k in v and g('cpu-cycles'): d[n] = round(100 * v[k] / g('cpu-cycles'), 1)
    for k in ('branch-misses', 'raw-l1d-cache-refill', 'raw-l2d-cache-refill', 'raw-l3d-cache-refill', 'raw-ll-cache-miss-rd', 'raw-dtlb-walk', 'raw-itlb-walk', 'raw-l1i-cache-refill'):
        if k in v and g('instructions'): d[k.replace('raw-', '') + '_pour_1000'] = round(1000 * v[k] / g('instructions'), 2)
    for k in ('context-switches', 'cpu-migrations', 'page-faults'):
        if k in v: d[k + '_par_s'] = round(v[k] / s, 1)
    faux = d.get('attente_code_%', 0) + d.get('attente_donnees_%', 0) > 100
    if not d: sys.exit('aucun compteur lisible : ' + ', '.join(missing))
    L.save(f'processeur_{proc}', f'# Compteurs du processeur : {proc}, {s:.0f} s par groupe\n\n' + L.tab(['mesure', 'valeur'], d.items()) + ('\n**Attentes non fiables ici : plus de 100 % au total. Les cœurs étaient surtout au repos, refaire sous charge ou sur un processus actif.**\n' if faux else '') + '\nLecture : moins de 1 instruction par cycle avec beaucoup d\'attente mémoire = le code attend la mémoire, pas le calcul.\n\nCompteurs absents de ce noyau : ' + (', '.join(missing) or 'aucun') + '\n', d)

def verrous(s=5):
    """Verrous du noyau : durée d'attente par verrou, tracepoints lock:contention_begin / contention_end."""
    L = outils(); s = float(s); o = L.script(f'''I=/sys/kernel/tracing/instances/labo; mkdir $I || exit; trap 'echo 0 > $I/tracing_on; echo 0 > $I/events/enable; rmdir $I' EXIT
echo 0 > $I/tracing_on; echo 32768 > $I/buffer_size_kb; echo mono > $I/trace_clock; echo 1 > $I/events/lock/contention_begin/enable; echo 1 > $I/events/lock/contention_end/enable; echo 1 > $I/tracing_on; sleep {s}; echo 0 > $I/tracing_on
cat $I/trace; echo; echo "PERDUS $(cat $I/per_cpu/cpu*/stats | grep -E '^overrun' | cut -d' ' -f2 | tr '\\n' '+')0"''', 120)
    if 'PERDUS' not in o: sys.exit('suivi impossible : instance de trace refusée')
    beg = {}; w = collections.defaultdict(list); kind = collections.Counter(); who = collections.Counter()
    for l in o.splitlines():
        m = re.match(r'\s*(.+)-(\d+)\s+.*?\s(\d+\.\d+): contention_(begin|end): (\S+)(.*)', l)
        if not m: continue
        k = (m[2], m[5])
        if m[4] == 'begin': beg[k] = (float(m[3]), m[6])
        elif k in beg:
            t, fl = beg.pop(k); us = (float(m[3]) - t) * 1e6; w[m[5]].append(us); who[m[1].strip()] += us; kind[fl.replace('(flags=', '').strip(' )') or '?'] += us
    allv = sorted(x for v in w.values() for x in v); lost = sum(map(int, re.findall(r'\d+', o.split('PERDUS')[1]))); n = len(allv)
    d = {'attentes_par_s': round(n / s, 1), 'attente_ms_par_s': round(sum(allv) / 1000 / s, 3), 'p99_us': round(allv[n * 99 // 100], 1) if n else 0, 'max_us': round(allv[-1], 1) if n else 0, 'evenements_perdus': lost}
    L.save('verrous', f'# Verrous du noyau, {s:.0f} s\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Par tâche (µs perdues)\n' + L.tab(['tâche', 'µs'], [(k, round(v)) for k, v in who.most_common(20)]) + '\n## Par type\n' + L.tab(['type', 'µs'], [(k, round(v)) for k, v in kind.most_common(10)]) + '\n## Verrous les plus attendus\n' + L.tab(['adresse', 'fois', 'total µs', 'max µs'], [(k, len(v), round(sum(v)), round(max(v))) for k, v in sorted(w.items(), key=lambda a: -sum(a[1]))[:15]]), d)

def disque(s=8):
    """Stockage : temps de réponse de chaque requête (block_rq_issue / complete), par taille et par auteur."""
    L = outils(); s = float(s); o = L.script(f'''I=/sys/kernel/tracing/instances/labo; mkdir $I || exit; trap 'echo 0 > $I/tracing_on; echo 0 > $I/events/enable; rmdir $I' EXIT
echo 0 > $I/tracing_on; echo 16384 > $I/buffer_size_kb; for e in block_rq_issue block_rq_complete; do echo 1 > $I/events/block/$e/enable; done; echo 1 > $I/tracing_on; sleep {s}; echo 0 > $I/tracing_on; cat $I/trace; echo FIN; cat /proc/pressure/io; for q in /sys/block/sda/queue; do echo "file: $(cat $q/scheduler) profondeur $(cat $q/nr_requests) lecture_avance $(cat $q/read_ahead_kb)"; done''', 120)
    if 'FIN' not in o: sys.exit('suivi impossible : instance de trace refusée')
    beg, lat, who = {}, collections.defaultdict(list), collections.Counter()
    for l in o.splitlines():
        m = re.match(r'\s*(.+)-(\d+)\s+.*?\s(\d+\.\d+): block_rq_(issue|complete): (\d+,\d+) (\S+) (.*)', l)
        if not m: continue
        a = re.search(r'(\d+) \+ (\d+)', m[7])
        if not a: continue
        k = (m[5], a[1])
        if m[4] == 'issue': beg[k] = float(m[3]); who[m[1].strip()] += int(a[2]) // 2
        elif k in beg: lat[('lecture' if 'R' in m[6] else 'écriture' if 'W' in m[6] else 'autre') + (' attendue' if 'S' in m[6] else '')].append((float(m[3]) - beg.pop(k)) * 1000)
    d = {}; rows = []
    for k, v in lat.items(): v.sort(); rows.append((k, len(v), f'{v[len(v) // 2]:.2f}', f'{v[len(v) * 99 // 100]:.2f}', f'{v[-1]:.2f}')); d[f'{k} p99 ms'] = round(v[len(v) * 99 // 100], 2)
    d['requetes_par_s'] = round(sum(len(v) for v in lat.values()) / s, 1)
    L.save('disque', f'# Stockage, {s:.0f} s\n\n' + L.tab(['genre', 'requêtes', 'médiane ms', 'p99 ms', 'max ms'], rows) + '\n## Auteurs (Ko demandés)\n' + L.tab(['tâche', 'Ko'], who.most_common(15)) + '\n```\n' + o.split('FIN')[1].strip() + '\n```\n', d)

def veille():
    """Ce qui empêche ou interrompt la veille, depuis le démarrage."""
    L = outils(); o = L.script('cat /sys/kernel/debug/suspend_stats 2>/dev/null || grep -s . /sys/power/suspend_stats/*; echo ==; cat /sys/kernel/debug/wakeup_sources 2>/dev/null || (cd /sys/class/wakeup; for w in *; do echo "$(cat $w/name) $(cat $w/active_count) $(cat $w/event_count) $(cat $w/wakeup_count) $(cat $w/expire_count) $(cat $w/active_time_ms) $(cat $w/total_time_ms) $(cat $w/max_time_ms)"; done); echo ==; cat /proc/uptime; echo ==; dumpsys power | grep -A20 "Wake Locks:"; echo ==; dumpsys alarm | grep -A30 "Top Alarms"; echo ==; dumpsys jobscheduler | grep -A25 "Active jobs"; echo ==; for i in /sys/power/soc_sleep/stats /sys/kernel/debug/qcom_stats/* /sys/power/system_sleep/stats; do [ -f $i ] && echo "$i: $(cat $i | tr "\\n" " ")"; done').split('==\n')
    rows = []
    for l in o[1].splitlines():
        q = l.split()
        if len(q) >= 8 and all(x.isdigit() for x in q[-7:]): rows.append((int(q[-2]), ' '.join(q[:-7]), int(q[-7]), int(q[-1])))
    rows.sort(reverse=True); up = [float(x) for x in o[2].split()]; m = re.search(r'success\D+(\d+)', o[0]); f = re.search(r'\bfail\D+(\d+)', o[0])
    d = {'allume_h': round(up[0] / 3600, 2), 'veilles_reussies': int(m[1]) if m else -1, 'veilles_ratees': int(f[1]) if f else -1, 'bloquants_ms': sum(x[0] for x in rows)}
    L.save('veille', '# Veille depuis le démarrage\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Sources qui tiennent le téléphone éveillé\n' + L.tab(['total ms', 'source', 'fois', 'plus long ms'], rows[:25]) + ''.join(f'\n## {t}\n```\n{x.strip()[:3500]}\n```\n' for t, x in zip(('Blocages demandés par les applis', 'Alarmes', 'Travaux en cours', 'Sommeil de la puce'), o[3:])) + f'\n## Compte du noyau\n```\n{o[0].strip()[:1500]}\n```\n', d)

def tas(proc, s=8):
    """Tas natif (heapprofd) : qui alloue et ne rend pas, pendant s secondes ; puis tas Java en chiffres."""
    L = outils(); p = L.pid(proc); s = float(s); name = L.script(f"tr '\\0' ' ' < /proc/{p}/cmdline").split()[0]; T = '/data/misc/perfetto-traces/labo_tas.pftrace'; old = L.sh('getprop persist.traced.enable') or '0'
    cfg = f'buffers {{ size_kb: 65536 }}\ndata_sources {{ config {{ name: "android.heapprofd" heapprofd_config {{ sampling_interval_bytes: 4096 process_cmdline: "{name}" shmem_size_bytes: 8388608 block_client: true }} }} }}\nduration_ms: {int(s * 1000)}\n'
    try:
        L.script('setprop persist.traced.enable 1; sleep 1.5')
        subprocess.run(['adb', 'shell', f'perfetto --txt -c - -o {T}'], input=cfg, capture_output=True, text=True, timeout=s + 40); f = L.fetch(T)
    finally: L.script(f'setprop persist.traced.enable {old}')
    try: o = subprocess.run([L.G.TP, 'query', f, "select coalesce(f.deobfuscated_name,f.name,'?') fonction, m.name biblio, sum(a.count) nombre, sum(a.size)/1024 ko_gardes, sum(case when a.size>0 then a.size else 0 end)/1024 ko_demandes from heap_profile_allocation a join stack_profile_callsite c on a.callsite_id=c.id join stack_profile_frame f on c.frame_id=f.id join stack_profile_mapping m on f.mapping=m.id group by 1,2 order by 5 desc limit 40;"], capture_output=True, text=True).stdout
    finally: os.unlink(f)
    rows = '\n'.join(x for x in o.splitlines() if x.startswith('|')); mi = L.script(f'dumpsys meminfo {p} | grep -A40 "App Summary" | head -45')
    if rows.count('\n') < 2: rows = 'aucune allocation relevée (processus non analysable ou au repos)'
    L.save(f'tas_{proc}', f'# Tas : {name}, {s:.0f} s\n\n## Allocations natives\n{rows}\n\n## Résumé\n```\n{mi}\n```\n', {'lignes': max(rows.count(chr(10)) - 1, 0)})

def appli(pkg, n=5):
    """Ouverture à froid : durées, puis mémoire, appels, compteurs une fois ouverte. Téléphone déverrouillé."""
    L = outils(); n = int(n)
    if not re.fullmatch(r'[\w.]+', pkg) or not L.sh(f'pm path {pkg}'): sys.exit(f'appli absente : {pkg}')
    if 'isKeyguardShowing=true' in L.sh('dumpsys window'): sys.exit('téléphone verrouillé')
    a = L.sh(f'cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {pkg}').splitlines()[-1:]
    if not a or '/' not in a[0]: sys.exit(f'aucun écran à ouvrir : {pkg}')
    t = []
    for _ in range(n):
        m = re.search(r'TotalTime: (\d+)', L.sh(f'am start -W -S -n {a[0]}')); t += [int(m[1])] if m else []; L.sh('input keyevent HOME; sleep 0.8')
    w = [int(m[1]) for _ in range(3) if (m := re.search(r'TotalTime: (\d+)', L.sh(f'am start -W -n {a[0]}'))) and not L.sh('sleep .8; input keyevent HOME; sleep .8')]
    dex = re.findall(r'status=([\w-]+)\] \[reason=([\w-]+)', L.sh(f'dumpsys package dexopt | grep -A6 "\\[{pkg}\\]"')); t.sort(); w.sort()
    d = {'froid_median_ms': t[len(t) // 2] if t else -1, 'froid_max_ms': t[-1] if t else -1, 'chaud_median_ms': w[len(w) // 2] if w else -1}; err = L.sh(f'logcat -d -t 400 --pid=$(pidof {pkg}) *:E')
    L.save(f'appli_{pkg}', f'# Appli : {pkg}\n\n' + L.tab(['mesure', 'valeur'], d.items()) + f'\nCompilation : {dex[:3]}\nOuvertures à froid (ms) : {t}\n\n## Erreurs récentes\n```\n{err[:3000]}\n```\n', d)
    if L.sh(f'pidof {pkg}'): L.memoire(pkg); L.appels(pkg)

def demarrage():
    """Dernier démarrage : étapes d'Android, services lents, actions d'init, pilotes lents."""
    L = outils(); ev = L.sh('logcat -d -b events | grep -E "boot_progress|sf_stop_bootanim|wm_boot_animation_done" | tail -20'); st = re.findall(r'(boot_progress_\w+|sf_stop_bootanim|wm_boot_animation_done): (\d+)', ev)
    pr = L.script("getprop | grep -E 'ro.boottime|bootstat|ro.boot.bootreason'"); init = sorted(((int(m[1]), m[0]) for m in re.findall(r'\[ro\.boottime\.(\S+?)\]: \[(\d+)\]', pr)), key=lambda x: x[0]); km = L.script('dmesg | grep -E "init: (Command|Service).*took [0-9]{3,}ms|probe of .* returned|deferred probe" | head -40')
    d = {k: int(v) for k, v in st}
    L.save('demarrage', '# Démarrage\n\n' + L.tab(['étape', 'ms depuis le noyau'], sorted(d.items(), key=lambda x: x[1])) + '\n## Derniers services lancés\n' + L.tab(['s', 'service'], [(round(a / 1e9, 2), b) for a, b in init[-20:]]) + f'\n## Commandes d\'init lentes, pilotes refusés ou en attente\n```\n{km[:4000]}\n```\n', d)

SOURCES = {'compteurs du processeur': 'simpleperf list hw | grep -c cpu-cycles', 'verrous du noyau': 'ls /sys/kernel/tracing/events/lock | grep -c contention', 'requêtes disque': 'ls /sys/kernel/tracing/events/block | grep -c block_rq', 'sondes du noyau': '[ -w /sys/kernel/tracing/kprobe_events ] && echo 1', 'BPF': 'ls /sys/fs/bpf | grep -c .', 'types du noyau (BTF)': 'ls /sys/kernel/btf/vmlinux | grep -c .', 'pression': 'ls /proc/pressure | grep -c .', 'caches du noyau': 'grep -c . /proc/slabinfo', 'KFENCE': 'ls /sys/kernel/debug/kfence | grep -c .', 'propriétaires de pages': 'ls /sys/kernel/debug/page_owner | grep -c .', 'carte graphique (kgsl)': 'ls /sys/kernel/tracing/events/kgsl | grep -c .', 'UFS': 'ls /sys/kernel/tracing/events/ufs | grep -c .', 'f2fs': 'ls /sys/kernel/tracing/events/f2fs | grep -c .', 'thermique': 'ls /sys/class/thermal | grep -c thermal_zone', 'bus mémoire (DDR, LLCC, L3)': 'ls -d /sys/devices/system/cpu/bus_dcvs/* | grep -c .', 'sommeil de la puce': 'ls /sys/kernel/debug/qcom_stats /sys/power/soc_sleep 2>/dev/null | grep -c .', 'rails d\'alimentation': 'ls -d /sys/bus/iio/devices/*/energy_value 2>/dev/null | grep -c .', 'journal de la panne précédente': 'ls /sys/fs/pstore | grep -c .', 'tas natif (heapprofd)': 'which heapprofd | grep -c .', 'images SurfaceFlinger': 'dumpsys SurfaceFlinger --list | grep -c .'}

def sources():
    """Ce que ce noyau laisse mesurer. Une source absente est un angle mort : elle est écrite, jamais tue."""
    L = outils(); o = L.script('\n'.join(f'echo "{i}|$(({c}) 2>/dev/null | head -1)"' for i, c in enumerate(SOURCES.values()))); got = dict(l.split('|', 1) for l in o.splitlines() if '|' in l); rows, d = [], {}
    for i, n in enumerate(SOURCES): v = got.get(str(i), ''); ok = v.isdigit() and int(v) > 0; d[n] = int(ok); rows.append((n, 'oui' if ok else '**angle mort**', v or '0'))
    L.save('sources', '# Sources de mesure\n\n' + L.tab(['source', 'disponible', 'éléments'], rows), d)
