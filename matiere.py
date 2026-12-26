"""matiere.py : modules matériels d'Ares Labo (énergie, puce endormie, carte graphique, bus mémoire, interruptions, doigt, tas Java, verdict)."""
import collections, json, os, re, subprocess, sys, time

def outils():
    import labo
    return labo

def prive(L, text, t=60):
    """Commandes dans un espace de montage privé où debugfs est visible : il disparaît avec le script, le reste du système ne le voit pas."""
    return L.script("unshare -m sh <<'LABO'\nmount -o rprivate none / 2>/dev/null; grep -E ' /sys(/kernel(/debug)?)? ' /proc/self/mountinfo | grep -q 'shared:' && { echo 'PARTAGÉ'; exit 1; }; mount -t debugfs labo /sys/kernel/debug 2>/dev/null\n" + text + '\nLABO\n', t)

def trace(L, events, s, kb=16384):
    """Événements du noyau dans une instance à part, toujours retirée."""
    on = '\n'.join(f'echo 1 > $I/events/{e}/enable 2>/dev/null || echo "ABSENT {e}"' for e in events)
    o = L.script(f'''I=/sys/kernel/tracing/instances/labo; mkdir $I || exit; trap 'echo 0 > $I/tracing_on; echo 0 > $I/events/enable; rmdir $I' EXIT
echo 0 > $I/tracing_on; echo {kb} > $I/buffer_size_kb; echo mono > $I/trace_clock\n{on}\necho 1 > $I/tracing_on; sleep {s}; echo 0 > $I/tracing_on; cat $I/trace; echo "PERDUS $(cat $I/per_cpu/cpu*/stats | grep -E '^overrun' | cut -d' ' -f2 | tr '\\n' '+')0"''', s + 90)
    if 'PERDUS' not in o: sys.exit('suivi impossible : instance de trace refusée')
    r = [(m[1].strip(), int(m[3]), float(m[4]), m[5], m[6]) for m in re.finditer(r'^\s*(.+)-(\d+)\s+\[(\d+)\].*?\s(\d+\.\d+): (\w+): (.*)$', o, re.M)]
    return r, sum(map(int, re.findall(r'\d+', o.rsplit('PERDUS', 1)[1]))), re.findall(r'ABSENT (\S+)', o)

def attente(proc, s=5):
    """Hors processeur : où un processus attend, avec la pile qui l'a mis en attente (méthode « off-CPU »)."""
    L = outils(); p = L.pid(proc); s = float(s); D = '/data/local/tmp/labo_attente.data'
    L.script(f'simpleperf record -e task-clock -c 1000000 --trace-offcpu -g -p {p} --duration {s} -m 4096 -o {D} >/dev/null 2>&1'); f = L.fetch(D)
    sys.path.insert(0, L.G.NDK); from simpleperf_report_lib import ReportLib
    l = ReportLib(); l.SetRecordFile(f); l.ShowArtFrames(False); l.SetTraceOffCpuMode('off-cpu'); th, st, lng = collections.Counter(), collections.Counter(), {}
    idle = re.compile(r'epoll_pwait|nativePollOnce|joinThreadPool|binder_thread_read|threadLoop|WaitHoldingLocks.*(Daemon|TaskProcessor)|ThreadPoolWorker|BufferWriterQueue::processCommands')
    try:
        while (x := l.GetNextSample()):
            c = l.GetCallChainOfCurrentSample(); k = [y for y in [l.GetSymbolOfCurrentSample().symbol_name] + [c.entries[i].symbol.symbol_name for i in range(c.nr)] if y != 'unknown']; j = ' < '.join(k[:22])
            if idle.search(j): continue
            ms = x.period / 1e6; th[x.thread_comm] += ms; q = ' < '.join(y.split('(')[0] for y in k if not L.G.NOISE.match(y) and not re.match(r'(schedule|el0|do_el0|invoke_|finish_task|futex_|art_)', y))[:330]; st[(x.thread_comm, q)] += ms; lng[(x.thread_comm, q)] = max(ms, lng.get((x.thread_comm, q), 0))
    finally: l.Close(); os.unlink(f)
    d = {'attente_utile_ms_par_s': round(sum(th.values()) / s, 1), 'plus_longue_ms': round(max(lng.values(), default=0), 1)}
    L.save(f'attente_{proc}', f'# Attentes hors processeur : {proc}, {s:.0f} s\n\nLes fils simplement au repos (file de messages vide) sont retirés.\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Par fil (ms)\n' + L.tab(['fil', 'ms'], [(k, round(v, 1)) for k, v in th.most_common(20)]) + '\n## Par endroit\n' + '\n'.join(f'- {v:.1f} ms (max {lng[k]:.1f}) {k[0]} : {k[1]}' for k, v in st.most_common(30)), d)

def ordonnanceur(s=5):
    """Temps entre « prête » et « sur un cœur », pour chaque tâche réveillée : histogramme, et pires cas."""
    L = outils(); s = float(s); r, lost, _ = trace(L, ['sched/sched_wakeup', 'sched/sched_wakeup_new', 'sched/sched_switch'], s, 32768); w, lat, by, pr = {}, [], collections.defaultdict(list), {}
    for _, cpu, t, e, x in r:
        if e.startswith('sched_wakeup'):
            m = re.search(r'comm=(.*?) pid=(\d+) prio=(\d+)', x)
            if m: w.setdefault(m[2], t); pr[m[2]] = int(m[3])
        else:
            m = re.search(r'prev_pid=(\d+) prev_prio=(\d+) prev_state=(\S+)', x)
            if m and m[1] != '0':  # réveillée alors qu'elle tournait : pas une attente ; évincée (R) : elle attend à partir de maintenant
                w.pop(m[1], None)
                if m[3].startswith('R'): w[m[1]] = t; pr[m[1]] = int(m[2])
            m = re.search(r'next_comm=(.*?) next_pid=(\d+)', x)
            if m and m[2] in w: v = (t - w.pop(m[2])) * 1e6; lat.append(v); by[(m[1], pr[m[2]])].append(v)
    q = quant(lat); h = collections.Counter(max(0, int(x)).bit_length() for x in lat); mx = max(h.values(), default=1); d = {'reveils_par_s': round(len(lat) / s), 'p50_us': round(q[1], 1), 'p99_us': round(q[2], 1), 'max_us': round(q[3], 1), 'plus_de_1_ms': sum(x > 1000 for x in lat), 'evenements_perdus': lost}
    L.save('ordonnanceur', f'# Ordonnanceur, {s:.0f} s\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Répartition\n```\n' + '\n'.join(f'{2 ** (b - 1) if b else 0:>7} µs et plus {h[b]:>7} {"#" * round(50 * h[b] / mx)}' for b in range(max(h, default=0) + 1)) + '\n```\n\n## Tâches qui attendent le plus longtemps\nPriorité : moins de 100 = temps réel, 120 = normale.\n\n' + L.tab(['tâche', 'priorité', 'fois', 'médiane µs', 'p99 µs', 'max µs'], [(*k, *(round(x, 1) for x in quant(v))) for k, v in sorted(by.items(), key=lambda a: -max(a[1]))[:25]]), d)

def pilotes():
    """Santé du noyau et des pilotes : appareils en attente, erreurs mémoire (KFENCE), domaines d'énergie et tampons laissés actifs."""
    L = outils(); D = '/sys/kernel/debug'; o = prive(L, f"""cat {D}/devices_deferred; echo ==; cat {D}/kfence/stats; echo ==; cat {D}/pm_genpd/pm_genpd_summary | head -120; echo ==; cat {D}/regulator/regulator_summary | head -400 | wc -l; tail -3 {D}/dma_buf/bufinfo; echo ==; cat /proc/sys/kernel/tainted; echo ==; dmesg | grep -vE 'eBPF|fsck.f2fs' | grep -E 'WARNING:|BUG:|Oops|Internal error|Unable to handle|rcu.*stall|hung task|call trace' | head; echo ==; for x in /sys/class/ufshcd /sys/bus/platform/devices/*ufshc; do grep -s . $x/err_stats/* 2>/dev/null; done | head -20; for z in ce_count ue_count; do find /sys/devices/system/edac -name $z -exec grep -H . {{}} \\;; done 2>/dev/null; cat /sys/block/zram0/mm_stat""").split('==\n')
    if len(o) < 7: sys.exit('debugfs indisponible sur ce noyau')
    k = re.search(r'total bugs:\s*(\d+)', o[1]); dma = re.search(r'Total (\d+) objects, (\d+) bytes', o[3]); act = [l.split()[0] for l in o[2].splitlines() if re.match(r'\S+\s+on\b', l)]
    d = {'appareils_en_attente': len(o[0].split('\n')) - 1, 'erreurs_memoire_kfence': int(k[1]) if k else -1, 'domaines_allumes': len(act), 'tampons_dma': int(dma[1]) if dma else -1, 'tampons_dma_mo': round(int(dma[2]) / 1048576) if dma else -1, 'alertes_noyau': len(o[5].strip().splitlines())}
    L.save('pilotes', '# Pilotes et santé du noyau\n\n' + L.tab(['mesure', 'valeur'], d.items()) + ''.join(f'\n## {t}\n```\n{x.strip()[:3500] or "rien"}\n```\n' for t, x in (('Appareils dont le pilote attend', o[0]), ('KFENCE', o[1]), ('Domaines d\'énergie allumés', '\n'.join(act)), ('Alertes', o[5]), ('Erreurs de stockage, de mémoire, et zram', o[6]))) + f'\nMarque du noyau (tainted) : {o[4].strip()}\n', d)

def rapport(dossier=None):
    """Tous les relevés d'un dossier dans une seule page, sans rien charger d'Internet."""
    import html
    L = outils(); D = dossier or L.OUT
    if not os.path.isdir(D): sys.exit(f'dossier introuvable : {D}')
    F = sorted(x for x in os.listdir(D) if x.endswith('.md'))
    if not F: sys.exit(f'aucun relevé dans {D}')
    def conv(t):
        r, tb, pre = [], [], False
        def flush():
            if tb: r.append('<div class=t><table>' + ''.join('<tr>' + ''.join(f'<{"th" if i == 0 else "td"}>{c.strip()}</{"th" if i == 0 else "td"}>' for c in l.strip('|').split(' | ')) + '</tr>' for i, l in enumerate(x for x in tb if not re.fullmatch(r'[|\s:-]+', x))) + '</table></div>'); tb.clear()
        for l in html.escape(t).splitlines():
            if l.startswith('```'): flush(); pre = not pre; r.append('<pre>' if pre else '</pre>')
            elif pre: r.append(l)
            elif l.startswith('|'): tb.append(l)
            else:
                flush(); m = re.match(r'(#+) (.*)', l); l = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', l)
                r.append(f'<h{len(m[1]) + 1}>{m[2]}</h{len(m[1]) + 1}>' if m else f'<p>{l}</p>' if l.strip() else '')
        flush(); return '\n'.join(r)
    T = {x: open(f'{D}/{x}').read() for x in F}; name = lambda x: html.escape(T[x].splitlines()[0].lstrip('# '))
    out = f'{D}/rapport.html'
    open(out, 'w').write('<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Ares Labo</title><style>:root{color-scheme:light dark}body{font:15px/1.5 system-ui;margin:0 auto;max-width:1100px;padding:16px}nav a{display:inline-block;margin:0 14px 6px 0}.t{overflow-x:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:3px 12px 3px 0;text-align:left;border-bottom:1px solid #8883;max-width:640px;overflow-wrap:anywhere}pre{overflow-x:auto;font-size:13px;background:#8881;padding:10px}summary{font-size:20px;font-weight:600;cursor:pointer;padding:8px 0}</style><h1>Ares Labo</h1><nav>' + ''.join(f'<a href="#{i}">{name(x)}</a>' for i, x in enumerate(F)) + '</nav>' + ''.join(f'<details id="{i}" {"open" if i < 3 else ""}><summary>{name(x)}</summary>{conv(chr(10).join(T[x].splitlines()[1:]))}</details>' for i, x in enumerate(F)) + '<script>addEventListener("hashchange",()=>{let e=document.getElementById(location.hash.slice(1));if(e)e.open=true})</script></html>'); print(out)

def quant(v): v = sorted(v); return (len(v), v[len(v) // 2], v[len(v) * 99 // 100], v[-1]) if v else (0, 0, 0, 0)

def energie(s=10):
    """Courant et tension de la batterie, 5 fois par seconde. Câble branché : bilan net, pas la consommation."""
    L = outils(); n = int(float(s) * 5); B = '/sys/class/power_supply'
    o = L.script(f'i=0; while [ $i -lt {n} ]; do read c < {B}/battery/current_now; read v < {B}/battery/voltage_now; echo "$c $v"; i=$((i+1)); sleep 0.2; done; echo ==; cat {B}/battery/status {B}/battery/charge_counter {B}/battery/temp; cat {B}/usb/online; echo ==; dumpsys batterystats --charged | sed -n "/Estimated power use/,/^\\$/p" | head -30', float(s) + 60).split('==\n')
    v = [tuple(map(int, l.split())) for l in o[0].splitlines() if len(l.split()) == 2]; p = [abs(c) / 1e6 * u / 1e6 for c, u in v]; q = o[1].split(); plug = q[-1] == '1'
    if not p: sys.exit('courant de la batterie illisible')
    d = {'courant_moyen_ma': round(sum(c for c, _ in v) / len(v) / 1000), 'puissance_mediane_w': round(quant(p)[1], 3), 'puissance_max_w': round(max(p), 3), 'temperature_c': int(q[2]) / 10, 'cable': int(plug)}
    L.save('energie', f'# Énergie, {s} s\n\n' + ('**Câble branché : ces chiffres sont la charge moins la consommation. Débrancher (adb par Wi-Fi) pour mesurer la consommation.**\n\n' if plug else '') + L.tab(['mesure', 'valeur'], d.items()) + '\n## Estimation d\'Android depuis la dernière charge\n```\n' + (o[2][:3500] if len(o) > 2 else '') + '\n```\n', d)

def puce(s=5):
    """Sommeil de la puce et de chaque sous-système (modem, audio, capteurs), par qcom_stats."""
    L = outils(); r = 'for f in /sys/kernel/debug/qcom_stats/*; do echo "@${f##*/}"; cat $f; done 2>/dev/null'; o = prive(L, f'{r}; echo ++; sleep {s}; {r}')
    def read(t):
        x = {}
        for b in t.split('@')[1:]:
            l = b.splitlines(); x[l[0]] = {m[1].strip(): int(m[2]) for m in re.finditer(r'^(.+?)\s*:\s*(\d+)', '\n'.join(l[1:]), re.M)}
        return x
    if '++' not in o or '@' not in o: sys.exit('qcom_stats absent de ce noyau : sommeil de la puce non mesurable')
    a, b = map(read, o.split('++\n')); rows, d = [], {}
    for k, v in b.items():
        c = v.get('Count'); dur = v.get('Accumulated Duration') or v.get('Accumulated Duration(sec)') or v.get('Accumulated_duration')
        if c is None: continue
        rows.append((k, c, c - a.get(k, {}).get('Count', 0), dur)); d[f'sommeils {k}'] = c
    L.save('puce', f'# Sommeil de la puce, écart sur {s} s\n\nUn sous-système à 0 n\'a jamais dormi depuis le démarrage.\n\n' + L.tab(['partie', 'sommeils', 'pendant la mesure', 'durée cumulée'], rows) + '\n```\n' + o.split('++\n')[1][:4000] + '\n```\n', d)

def graphique(s=5):
    """Carte graphique : occupation, fréquences, durée de chaque travail et attente avant son départ."""
    L = outils(); s = float(s); K = '/sys/class/kgsl/kgsl-3d0'; pre = L.script(f'cat {K}/devfreq/trans_stat'); r, lost, miss = trace(L, ['kgsl/adreno_cmdbatch_queued', 'kgsl/adreno_cmdbatch_submitted', 'kgsl/adreno_cmdbatch_retired', 'kgsl/adreno_cmdbatch_fault', 'kgsl/kgsl_pwrlevel', 'kgsl/kgsl_pwr_set_state'], s)
    post = L.script(f'cat {K}/devfreq/trans_stat; echo ==; cat {K}/thermal_pwrlevel {K}/max_pwrlevel {K}/min_pwrlevel {K}/temp')
    tim = lambda t: {int(m[1]) // 1000000: int(m[2]) for m in re.finditer(r'^\*?\s*(\d+):(?:\s+\d+)*\s+(\d+)\s*$', t, re.M)}
    a, b = tim(pre), tim(post.split('==')[0]); fr = sorted(((b[k] - a.get(k, 0), k) for k in b if b[k] > a.get(k, 0)), reverse=True); q, sub, wait, run, who, bad = {}, {}, [], [], collections.Counter(), 0
    for c, _, t, e, x in r:
        k = tuple(re.findall(r'\b(?:ctx|ts)=(\d+)', x)[:2]); bad += e.endswith('fault')
        if e.endswith('queued'): q[k] = t; who[c] += 1
        elif e.endswith('submitted'):
            sub[k] = t
            if k in q: wait.append((t - q.pop(k)) * 1000)
        elif e.endswith('retired') and k in sub: run.append((t - sub.pop(k)) * 1000)
    w, u = quant(wait), quant(run); th = post.split('==')[1].split()
    d = {'travaux_par_s': round(len(run) / s, 1), 'duree_mediane_ms': round(u[1], 3), 'duree_p99_ms': round(u[2], 3), 'attente_p99_ms': round(w[2], 3), 'pannes': bad, 'bride_thermique': int(th[0]) if th else -1, 'evenements_perdus': lost}
    L.save('graphique', f'# Carte graphique, {s:.0f} s\n\n' + L.tab(['mesure', 'valeur'], d.items()) + ('\nÉvénements absents : ' + ', '.join(miss) + '\n' if miss else '') + '\n## Temps par fréquence\n' + L.tab(['ms', 'MHz'], fr or [('0', 'éteinte pendant la mesure')]) + '\n## Travaux demandés par\n' + L.tab(['tâche', 'nombre'], who.most_common(12)), d)

def bus(s=5):
    """Mémoire vive, cache système et L3 : fréquence, 20 fois par seconde, sans lancer de programme à chaque lecture."""
    L = outils(); n = int(float(s) * 20); D = '/sys/devices/system/cpu/bus_dcvs'
    o = L.script(f'i=0; while [ $i -lt {n} ]; do read a < {D}/DDR/cur_freq; read b < {D}/LLCC/cur_freq; read c < {D}/L3/cur_freq; echo "$a $b $c"; i=$((i+1)); sleep 0.05; done; echo ==; for x in DDR LLCC L3; do cat {D}/$x/hw_max_freq; done; echo ==; grep -s . {D}/*/*/min_freq {D}/*/*/max_freq {D}/*/boost_freq', float(s) + 40).split('==\n')
    v = [list(map(int, l.split())) for l in o[0].splitlines() if len(l.split()) == 3]; mx = list(map(int, o[1].split())); d, md = {}, ''
    if not v: sys.exit('fréquences des bus illisibles')
    for i, k in enumerate(('DDR', 'LLCC', 'L3')):
        c = collections.Counter(x[i] // 1000 for x in v); d[f'{k}_moyenne_mhz'] = round(sum(x[i] for x in v) / len(v) / 1000); d[f'{k}_au_maximum_%'] = round(100 * sum(x[i] >= mx[i] for x in v) / len(v), 1); md += f'\n## {k} (maximum {mx[i] // 1000} MHz)\n' + L.tab(['MHz', '% du temps'], [(f, round(100 * n / len(v), 1)) for f, n in c.most_common(8)])
    L.save('bus', f'# Bus mémoire, {s} s\n\n' + L.tab(['mesure', 'valeur'], d.items()) + md + f'\n## Qui vote\n```\n{o[2][:3500].replace(D + "/", "")}\n```\n', d)

def interruptions(s=5):
    """Durée de chaque interruption : pendant ce temps, le cœur ne peut rien faire d'autre."""
    L = outils(); s = float(s); r, lost, _ = trace(L, ['irq/irq_handler_entry', 'irq/irq_handler_exit', 'irq/softirq_entry', 'irq/softirq_exit'], s, 32768); beg, dur, names = {}, collections.defaultdict(list), {}
    for _, cpu, t, e, x in r:
        m = re.search(r'(?:irq|vec)=(\d+)', x); k = ('irq ' if e.startswith('irq') else 'softirq ') + m[1]; n = re.search(r'(?:name=|action=)([^\]\s]+)', x)
        if n: names[k] = n[1]
        if e.endswith('entry'): beg[(cpu, k)] = t
        elif (cpu, k) in beg: dur[f'{k} {names.get(k, "")}'].append((t - beg.pop((cpu, k))) * 1e6)
    al = [x for v in dur.values() for x in v]; q = quant(al); d = {'par_s': round(len(al) / s), 'temps_processeur_%': round(sum(al) / 1e6 / s / 8 * 100, 3), 'p99_us': round(q[2], 1), 'max_us': round(q[3], 1), 'plus_de_1_ms': sum(x > 1000 for x in al), 'evenements_perdus': lost}
    L.save('interruptions', f'# Interruptions, {s:.0f} s\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Par source\n' + L.tab(['source', 'fois', 'médiane µs', 'p99 µs', 'max µs', 'total µs'], [(k, *(round(x, 1) for x in quant(v)), round(sum(v))) for k, v in sorted(dur.items(), key=lambda a: -sum(a[1]))[:25]]), d)

GESTE = '/data/local/tmp/labo_geste'

def doigt(n=6, hz=240):
    """Du mouvement envoyé par Android à l'image montrée. Gestes simulés : la dalle tactile elle-même n'est pas comptée. Déverrouillé."""
    L = outils(); n = int(n); hz = int(hz); g = os.path.expanduser('~/.cache/ares-labo/geste')
    if not os.path.exists(g): sys.exit('compiler doigt/geste.c vers ~/.cache/ares-labo/geste')
    subprocess.run(['adb', 'push', g, GESTE], capture_output=True); L.script(f'chmod 755 {GESTE}')
    if 'isKeyguardShowing=true' in L.sh('dumpsys window'): sys.exit('téléphone verrouillé')
    if 'mWakefulness=Awake' not in L.sh('dumpsys power'): sys.exit('écran éteint')
    A = 'com.android.settings'; T = '/data/misc/perfetto-traces/labo_doigt.pftrace'; old = L.sh('getprop persist.traced.enable') or '0'; ms = 2500 + n * 1300
    cfg = f'''buffers {{ size_kb: 65536 }}
data_sources {{ config {{ name: "linux.ftrace" ftrace_config {{ ftrace_events: "sched/sched_switch" atrace_categories: "input" atrace_categories: "view" atrace_categories: "gfx" atrace_apps: "*" }} }} }}
data_sources {{ config {{ name: "android.surfaceflinger.frametimeline" }} }}
data_sources {{ config {{ name: "linux.process_stats" process_stats_config {{ scan_all_processes_on_start: true }} }} }}
duration_ms: {ms}
'''
    try:
        L.enregistreur(); L.sh('input keyevent HOME; am start -W -a android.settings.SETTINGS; sleep 1')
        q = subprocess.run(['adb', 'shell', f'perfetto --background-wait --txt -c - -o {T}'], input=cfg, capture_output=True, text=True, timeout=30).stdout.split()  # rend la main quand tout est vraiment lancé
        if not q or not q[-1].isdigit(): sys.exit('enregistrement refusé par perfetto')
        end = time.time() + ms / 1000 + 1
        L.script(f'{GESTE} {hz} 400 200 ' + '550 1900 550 700 550 700 550 1900 ' * n); time.sleep(max(0, end - time.time())); f = L.fetch(T)
    finally: L.script(f'setprop persist.traced.enable {old}; rm {GESTE}'); L.sh('input keyevent HOME')
    try: o = subprocess.run([L.G.TP, 'query', f, """
with g as (select str_split(str_split(s.name,'inputEventId=',1),')',0) id, cast(str_split(str_split(s.name,'vsyncId=',1),',',0) as int) image from slice s join thread_track tt on s.track_id=tt.id join thread t using(utid) join process p using(upid) where s.name glob 'frameTimelineInfo(*' and p.name='com.android.settings'),
e as (select str_split(str_split(str_split(str_split(name,'id=0x',1),')',0),',',0),' ',0) x, min(ts) ts from slice where name glob '*id=0x*' and name not glob 'frameTimelineInfo*' group by 1),
d as (select display_frame_token k, max(ts+dur) fin from actual_frame_timeline_slice where dur>0 and surface_frame_token is null group by 1),
f as (select a.surface_frame_token k, max(d.fin) fin, max(a.ts+a.dur) debut, max(a.jank_type glob '*Buffer Stuffing*') file from actual_frame_timeline_slice a join d on d.k=a.display_frame_token where a.dur>0 and a.surface_frame_token is not null group by 1)
select 'mouvement' genre, count(*) n, round(avg(f.debut-e.ts)/1e6,2) avant_l_image, round(avg(f.fin-f.debut)/1e6,2) appli_et_ecran, round(avg(f.fin-e.ts)/1e6,2) jusqu_a_l_image, round(percentile(f.fin-e.ts,99)/1e6,2) p99, round(max(f.fin-e.ts)/1e6,2) maxi, round(percentile(f.fin-e.ts,50)/1e6,2) mediane, round(100.0*avg(f.file),1) en_file from g join e on e.x=replace(g.id,'0x','') join f on f.k=g.image where g.id!='0x0';"""], capture_output=True, text=True); o = o.stdout or o.stderr
    finally: os.unlink(f) if not os.environ.get('LABO_GARDER') else __import__('shutil').move(f, os.environ['LABO_GARDER'])
    rows = '\n'.join(x for x in o.splitlines() if x.startswith('|')); q = [x.strip() for x in rows.splitlines()[-1].strip('|').split('|')] if rows else []
    if len(q) < 9 or q[1] in ('0', 'NULL') or q[4] == 'NULL': sys.exit('délai non relevé : ' + (o[-600:] or 'trace vide'))
    if int(q[1]) < n * 15: sys.exit(f'relevé trop maigre ({q[1]} mouvements) : à refaire')
    d = {'mouvements': int(q[1]), 'image_prete_ms': float(q[2]), 'composition_et_ecran_ms': float(q[3]), 'jusqu_a_l_image_ms': float(q[4]), 'p99_ms': float(q[5]), 'maximum_ms': float(q[6]), 'mediane_ms': float(q[7]), 'images_en_file_%': float(q[8])}
    L.save('doigt', f'# Du geste à l\'image (ms)\n\nGestes simulés dans Réglages : ajouter le temps de la dalle (4,2 ms à 240 Hz, 2,1 à 480, 1 à 960).\n\n' + L.tab(['mesure', 'valeur'], d.items()), d)

def java(proc):
    """Tas Java : classes qui prennent le plus de place (copie faite par ART, rien d'autre n'est lu)."""
    L = outils(); p = L.pid(proc); name = L.script(f"tr '\\0' ' ' < /proc/{p}/cmdline").split()[0]; T = '/data/misc/perfetto-traces/labo_java.pftrace'; old = L.sh('getprop persist.traced.enable') or '0'
    cfg = f'buffers {{ size_kb: 262144 }}\ndata_sources {{ config {{ name: "android.java_hprof" java_hprof_config {{ process_cmdline: "{name}" dump_smaps: true }} }} }}\nduration_ms: 12000\n'
    try:
        L.enregistreur(); subprocess.run(['adb', 'shell', f'perfetto --txt -c - -o {T}'], input=cfg, capture_output=True, text=True, timeout=60); f = L.fetch(T)
    finally: L.script(f'setprop persist.traced.enable {old}')
    try: o = subprocess.run([L.G.TP, 'query', f, "select coalesce(c.deobfuscated_name,c.name) classe, count(*) objets, sum(o.self_size)/1024 ko, sum(case when o.reachable then 0 else o.self_size end)/1024 ko_a_liberer from heap_graph_object o join heap_graph_class c on o.type_id=c.id group by 1 order by 3 desc limit 45;"], capture_output=True, text=True).stdout
    finally: os.unlink(f)
    rows = [x for x in o.splitlines() if x.startswith('|')]
    if len(rows) < 3: sys.exit(f'{name} : ART refuse la copie du tas (appli non analysable sur une ROM « user »)')
    L.save(f'java_{proc}', f'# Tas Java : {name}\n\n' + '\n'.join(rows), {'classes_listees': len(rows) - 2})

def verdict(dossier=None):
    """Compare un dossier de relevés aux limites de seuils.json : OK, À VOIR ou NON MESURÉ. Sort en erreur si une limite est dépassée."""
    L = outils(); D = dossier or L.OUT
    if not os.path.isdir(D): sys.exit(f'dossier introuvable : {D}')
    rows, bad = [], 0
    for r in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seuils.json'))):
        f = f'{D}/{r["rapport"]}.json'; v = json.load(open(f)).get(r['mesure']) if os.path.exists(f) else None
        ok = None if v is None else (v <= r['max'] if 'max' in r else True) and (v >= r['min'] if 'min' in r else True); bad += ok is False
        rows.append(('NON MESURÉ' if ok is None else 'OK' if ok else '**À VOIR**', r['nom'], '' if v is None else v, ('≤ ' + str(r['max']) if 'max' in r else '') + ('≥ ' + str(r['min']) if 'min' in r else '')))
    print(L.tab(['état', 'mesure', 'valeur', 'limite'], sorted(rows, key=lambda x: {'**': 0, 'NO': 1, 'OK': 2}[x[0][:2]]))); sys.exit(1 if bad else 2 if all(x[0] == 'NON MESURÉ' for x in rows) else 0)
