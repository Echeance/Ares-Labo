#!/usr/bin/env python3
"""Essais de la suite, refus compris. Sans téléphone : les 4 premiers seulement. Rien n'est changé sur le téléphone."""
import subprocess, sys, os, json, tempfile, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); O = tempfile.mkdtemp(); ko = 0
def run(*a, t=60): return subprocess.run([sys.executable, f'{R}/labo.py', *a], capture_output=True, text=True, timeout=t, env={**os.environ, 'LABO_OUT': O})
def ok(nom, vrai, info=''):
    global ko; ko += not vrai; print('OK' if vrai else 'KO', nom, info, flush=True)
r = run('nimporte'); ok('commande inconnue refusée', r.returncode != 0 and 'suite' in r.stderr)
r = run('comparer', '/x', '/y'); ok('dossier absent refusé', r.returncode != 0 and 'introuvable' in r.stderr)
A, B = tempfile.mkdtemp(), tempfile.mkdtemp()
for d, v in ((A, 100), (B, 150)): json.dump({'mesure': v, 'stable': 10}, open(f'{d}/x.json', 'w'))
r = run('comparer', A, B); ok('écart de 50 % vu, mesure stable tue', '+50 %' in r.stdout and 'stable' not in r.stdout)
r = run('comparer', A, A); ok('aucun écart inventé', 'aucun écart' in r.stdout)
if subprocess.run(['adb', 'get-state'], capture_output=True).returncode: sys.exit(ko)
sh = lambda c: subprocess.run(['adb', 'shell', 'su', '-c', 'sh'], input=c, capture_output=True, text=True).stdout
r = run('memoire', 'inexistant'); ok('processus absent refusé', r.returncode != 0 and 'introuvable' in r.stderr)
r = run('memoire', 'a;reboot'); ok('nom piégé refusé', r.returncode != 0 and 'introuvable' in r.stderr)
for c, k in ((('noyau', '3'), 'passages_par_s'), (('materiel', '3'), 'refroidissements_actifs'), (('memoire', 'surfaceflinger'), 'total_ko'), (('appels', 'surfaceflinger', '2'), 'appels_par_s'), (('piles', 'surfaceflinger', '1'), 'fils')):
    r = run(*c); f = f"{O}/{c[0]}{'_' + c[1] if c[0] not in ('noyau', 'materiel') else ''}.json"; d = json.load(open(f)) if os.path.exists(f) else {}
    ok(f'rapport {c[0]}', r.returncode == 0 and d.get(k) is not None and (k != 'fils' and k != 'total_ko' or d[k] > 0), r.stderr[-200:])
ok('aucune sonde ni fichier laissé', not sh('cat /sys/kernel/tracing/kprobe_events; ls /data/local/tmp | grep -E "labo_|goulots"').strip())
sys.exit(ko)
