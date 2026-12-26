#!/usr/bin/env python3
"""goulots.py [scènes...] : où passe le temps de chaque image, par geste. Trois passages identiques par scène :
  1. trace perfetto  : calcul / attente / qui réveille / appels au système / verrous / travaux répétés à chaque image
  2. simpleperf cpu  : fonctions les plus coûteuses du fil principal (temps propre et temps total)
  3. simpleperf sys_enter : appels au noyau, par nom et par auteur
Rapport : <SSD>/travail_fluidite/<date>/<scène>.md. Les traces contiennent des noms d'applis : ne jamais les envoyer.
Le suivi (persist.traced.enable) est allumé pour la mesure puis remis comme avant ; les fichiers du téléphone sont effacés."""
import subprocess, sys, os, time, collections, re
SSD = os.path.expanduser(os.environ.get('LABO_BASE', '~/Developpement-SSD/RM10Air')); OUT = os.environ.get('LABO_OUT') or f'{SSD}/travail_fluidite/{time.strftime("%m%d_%H%M")}'
NDK = os.environ.get('LABO_SIMPLEPERF', f'{SSD}/travail_llm/ndk/android-ndk-r29/simpleperf'); TP = os.path.expanduser(os.environ.get('LABO_TRACE_PROCESSOR', '~/.claude/skills/perfetto/bin/trace_processor'))
SUI, LAU, SET = 'com.android.systemui', 'com.android.launcher3', 'com.android.settings'
H = 'input keyevent HOME; sleep 0.8'
OPEN = 'am start -a android.settings.SETTINGS >/dev/null'
SCENES = {  # nom : (processus, préparation, geste)
    'volet': ([SUI], H, 'cmd statusbar expand-notifications; sleep .6; cmd statusbar collapse; sleep .6'),
    'fil': ([SUI], H, 'input swipe 558 5 558 1300 180; sleep .7; input keyevent BACK; sleep .7'),
    'accueil': ([LAU, SET], H, OPEN + '; sleep .8; input keyevent HOME; sleep .8'),
    'recentes': ([LAU, SUI], H, 'input keyevent APP_SWITCH; sleep .8; input keyevent HOME; sleep .8'),
    'pages': ([LAU], H, 'input swipe 900 1300 200 1300 120; sleep .6; input swipe 200 1300 900 1300 120; sleep .6'),
    'reglages': ([SET], f'{H}; am force-stop {SET}; {OPEN}; sleep 1.5', 'input swipe 550 1900 550 600 120; sleep .5; input swipe 550 700 550 2000 120; sleep .5'),
}
N = 5
sh = lambda c, t=60: subprocess.run(['adb', 'shell', c], capture_output=True, text=True, timeout=t).stdout.strip()
su = lambda c, t=60: sh(f"su -c '{c}'", t)

def probe(x):  # sonde du noyau : raw_syscalls ne suit que les processus lancés après coup sur 7.3
    subprocess.run(['adb', 'shell', 'su', '-c', 'sh'], input=f"echo '{x}' >> /sys/kernel/tracing/kprobe_events\n", text=True, capture_output=True)

def pull(src, dst):
    with open(dst, 'wb') as f: subprocess.run(['adb', 'exec-out', f"su -c 'cat {src}'"], stdout=f, check=True)
    su(f'rm -f {src}')

def cfg(ms, apps):
    ev = ''.join(f' ftrace_events: "{e}"' for e in ('sched/sched_switch', 'sched/sched_waking', 'sched/sched_blocked_reason', 'power/cpu_frequency'))
    at = ''.join(f' atrace_categories: "{c}"' for c in ('gfx', 'view', 'input', 'wm', 'am', 'sysui', 'binder_driver', 'dalvik', 'res', 'aidl'))
    return f'''buffers {{ size_kb: 131072 fill_policy: RING_BUFFER }}
data_sources {{ config {{ name: "linux.ftrace" ftrace_config {{{ev}{at} atrace_apps: "*" }} }} }}
data_sources {{ config {{ name: "linux.process_stats" process_stats_config {{ scan_all_processes_on_start: true }} }} }}
data_sources {{ config {{ name: "android.surfaceflinger.frametimeline" }} }}
duration_ms: {ms}
'''

def record(name):
    procs, prep, move = SCENES[name]; d = f'{OUT}/{name}'
    sh(prep); time.sleep(1); g = '; '.join([move] * N)
    t = time.time(); sh(g); ms = int((time.time() - t) * 1000) + 1500       # durée réelle du geste
    open(f'{d}.cfg', 'w').write(cfg(ms, procs)); subprocess.run(['adb', 'push', f'{d}.cfg', '/data/local/tmp/goulots.cfg'], capture_output=True)
    T = '/data/misc/perfetto-traces/goulots.pftrace'
    sh(f'cat /data/local/tmp/goulots.cfg | perfetto --txt -c - -o {T} >/dev/null 2>&1 & sleep .8; {g}; wait'); pull(T, f'{d}.pftrace')
    pids = ','.join(x for p in procs for x in sh(f'pidof {p}').split()[:1])
    for kind, opt in (('cpu', '-e cpu-clock -f 2000 --call-graph dwarf'), ('sys', '-e kprobes:labo_sys -c 1 --call-graph fp')):
        F = f'/data/local/tmp/goulots_{kind}.data'
        sh(f"su -c 'simpleperf record {opt} -p {pids} --duration {ms / 1000 - .5:.1f} -m 4096 -o {F}' >/dev/null 2>&1 & sleep .8; {g}; wait"); pull(F, f'{d}.{kind}')

FR = """create or replace perfetto table fr as select s.id, s.ts, s.dur, t.utid, p.upid, p.name p from slice s join thread_track tt on s.track_id=tt.id
 join thread t using(utid) join process p using(upid) where t.is_main_thread=1 and s.dur>0 and s.name glob 'Choreographer#doFrame [0-9]*' and p.name='{p}';"""
Q = [
 ('Images', "select count(*) images, round(avg(dur)/1e6,2) moy_ms, round(max(dur)/1e6,1) max_ms, sum(dur>8300000) trop_longues from fr;"),
 ('Calcul ou attente (Running = calcul, S = attend, R = prêt mais pas servi, D = disque ou noyau)', "select st.state, round(sum(min(st.ts+st.dur,fr.ts+fr.dur)-max(st.ts,fr.ts))/1e6/(select count(*) from fr),2) ms_par_image from fr join thread_state st on st.utid=fr.utid and st.ts<fr.ts+fr.dur and st.ts+st.dur>fr.ts group by 1 order by 2 desc;"),
 ('Qui fait attendre le fil principal', "select coalesce(wp.name,'?') processus, wt.name fil, count(*) fois, round(sum(st.dur)/1e6/(select count(*) from fr),3) ms_par_image, round(max(st.dur)/1e6,1) max_ms from fr join thread_state st on st.utid=fr.utid and st.ts>=fr.ts and st.ts<fr.ts+fr.dur and st.state='S' join thread_state n on n.utid=st.utid and n.ts=st.ts+st.dur left join thread wt on wt.utid=n.waker_utid left join process wp on wp.upid=wt.upid group by 1,2 order by 4 desc limit 14;"),
 ('Travaux répétés (par image)', "select s.name, count(*) n, round(1.0*count(*)/(select count(*) from fr),2) par_image, round(sum(s.dur)/1e6/(select count(*) from fr),3) ms_par_image, round(max(s.dur)/1e6,1) max_ms from fr join thread_track tt on tt.utid=fr.utid join slice s on s.track_id=tt.id and s.ts>=fr.ts and s.ts<fr.ts+fr.dur and s.id!=fr.id where s.name not glob 'Choreographer#doFrame*' group by 1 having n>2 order by 4 desc limit 24;"),
 ('Appels bloquants à un autre processus', "select coalesce(dp.name,'?') vers, count(*) n, round(1.0*count(*)/(select count(*) from fr),2) par_image, round(sum(s.dur)/1e6/(select count(*) from fr),3) ms_par_image from fr join thread_track tt on tt.utid=fr.utid join slice s on s.track_id=tt.id and s.ts>=fr.ts and s.ts<fr.ts+fr.dur and s.name='binder transaction' left join flow f on f.slice_out=s.id left join slice r on r.id=f.slice_in left join thread_track rt on rt.id=r.track_id left join thread dt on dt.utid=rt.utid left join process dp on dp.upid=dt.upid group by 1 order by 4 desc limit 10;"),
 ('Verrous attendus (toute la trace)', "select substr(s.name,1,150) verrou, count(*) n, round(sum(s.dur)/1e6,2) total_ms, round(max(s.dur)/1e6,2) max_ms from slice s join thread_track tt on s.track_id=tt.id join thread t using(utid) where t.upid in (select distinct upid from fr) and (s.name glob '*contention*' or s.name glob 'Lock contention*') group by 1 order by 3 desc limit 10;"),
 ('À qui la faute (chronologie des images d’Android : appli, SurfaceFlinger ou écran)', "select jank_type cause, count(*) images, round(avg(dur)/1e6,2) moy_ms, round(max(dur)/1e6,1) max_ms from actual_frame_timeline_slice where upid in (select distinct upid from fr) group by 1 order by 2 desc limit 10;"),
 ('Les 6 pires images et leur plus long morceau', "select round(fr.dur/1e6,1) ms, (select group_concat(substr(x.name,1,70)||' '||round(x.dur/1e6,1),' > ') from (select s.name,s.dur from slice s join thread_track tt on s.track_id=tt.id where tt.utid=fr.utid and s.ts>=fr.ts and s.ts<fr.ts+fr.dur and s.id!=fr.id and s.dur>1500000 and s.name not glob 'Choreographer#doFrame*' order by s.dur desc limit 5) x) morceaux from fr order by fr.dur desc limit 6;"),
]
NR = {}
for l in open(next(p for p in ('/usr/include/asm-generic/unistd.h',) if os.path.exists(p))):
    m = re.match(r'#define __NR(?:3264)?_(\w+)\s+(\d+)', l)
    if m: NR.setdefault(int(m[2]), m[1])
NOISE = re.compile(r'^(__|art_|art::|\[|java\.lang\.Thread|syscall|void art|MterpI|nterp|.*\bDEDUPED)')

def perf(path, kind, pids):
    sys.path.insert(0, NDK); from simpleperf_report_lib import ReportLib
    l = ReportLib(); l.SetRecordFile(path); l.ShowArtFrames(False); own = collections.Counter(); tot = collections.Counter(); names = collections.Counter(); who = collections.Counter(); n = 0
    while (s := l.GetNextSample()):
        if s.tid not in pids: continue
        n += 1; c = l.GetCallChainOfCurrentSample(); st = [l.GetSymbolOfCurrentSample().symbol_name] + [c.entries[i].symbol.symbol_name for i in range(c.nr)]
        own[st[0]] += 1
        for x in set(st): tot[x] += 1
        if kind == 'sys':
            k = NR.get(l.GetTracingDataOfCurrentSample()['nr'], '?'); names[k] += 1
            who[k + '  <  ' + ' < '.join([x for x in st if '.' in x and not NOISE.match(x) and not x.startswith(('android.os.', 'java.', 'libcore'))][:3])] += 1
    l.Close(); return n, own, tot, names, who

def report(name):
    procs, _, _ = SCENES[name]; d = f'{OUT}/{name}'; r = [f'# Goulots : {name}\n']
    env = dict(os.environ); s = f'goulots_{name}'; tp = lambda *a: subprocess.run([TP, *a], capture_output=True, text=True, env=env).stdout
    tp('server', 'kill', s); subprocess.run([TP, 'server', 'unix', '--name', s, '--daemonize', f'{d}.pftrace'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    table = lambda q: '\n'.join(x for x in tp('query', '--remote', s, q).splitlines() if x.startswith('|'))
    for p in procs:
        r.append(f'\n## {p}\n'); tp('query', '--remote', s, FR.format(p=p)); r += [f'### {t}\n{table(q) or "rien"}\n' for t, q in Q]
    tp('server', 'kill', s); pids = {int(x) for p in procs for x in sh(f'pidof {p}').split()[:1]}
    for kind, title in (('cpu', 'Fonctions du fil principal'), ('sys', 'Appels au noyau du fil principal')):
        try: n, own, tot, names, who = perf(f'{d}.{kind}', kind, pids)
        except Exception as e: r.append(f'\n## {title}\nillisible : {e}\n'); continue
        r.append(f'\n## {title} ({n} relevés)\n')
        if not n: continue
        if kind == 'cpu':
            r += ['### Temps propre'] + [f'- {100 * v / n:.1f} % {k[:150]}' for k, v in own.most_common(18)]
            r += ['### Temps total (nos paquets et vues)'] + [f'- {100 * v / n:.1f} % {k[:150]}' for k, v in tot.most_common(400) if re.match(r'(com\.android|org\.(nocta|qvymir|lineage)|com\.crdroid|androidx)', k)][:30]
        else:
            r += ['### Par nom'] + [f'- {v} {k}' for k, v in names.most_common(12)] + ['### Par auteur'] + [f'- {v} {k[:230]}' for k, v in who.most_common(20)]
    open(f'{d}.md', 'w').write('\n'.join(r) + '\n'); print(f'{d}.md', flush=True)

if __name__ == '__main__':
    todo = sys.argv[1:] or list(SCENES); bad = [x for x in todo if x not in SCENES]
    if bad: sys.exit(f'scène inconnue : {bad} ; choix : {", ".join(SCENES)}')
    if 'isKeyguardShowing=true' in sh('dumpsys window'): sys.exit('téléphone verrouillé')
    os.makedirs(OUT, exist_ok=True); old = sh('getprop persist.traced.enable') or '0'
    try:
        su('setprop persist.traced.enable 1'); probe('p:labo_sys do_el0_svc nr=+64(%x0):u32')
        for _ in range(40):  # SurfaceFlinger met jusqu'à 2,5 s à se déclarer : avant, ses images manqueraient
            if 'android.surfaceflinger.frametimeline' in su('perfetto --query 2>/dev/null'): break
            time.sleep(.25)
        else: sys.exit("SurfaceFlinger ne répond pas à l'enregistreur")
        for x in todo: record(x)
    finally:
        probe('-:kprobes/labo_sys'); su(f'setprop persist.traced.enable {old}; rm -f /data/local/tmp/goulots.cfg'); sh('input keyevent HOME')
    for x in todo: report(x)
