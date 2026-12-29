#!/usr/bin/env python3
"""Essais de la suite, refus compris. Sans téléphone : ceux d'avant adb seulement. Rien n'est changé sur le téléphone."""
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
D = tempfile.mkdtemp()
ok('verdict sans relevé : pas de faux succès', run('verdict', D).returncode == 2); ok('verdict, dossier absent refusé', run('verdict', '/nexiste').returncode == 1)
json.dump({'pannes': 0, 'duree_p99_ms': 1, 'bride_thermique': 0}, open(f'{D}/graphique.json', 'w')); ok('verdict sain accepté', run('verdict', D).returncode == 0)
json.dump({'pannes': 2, 'duree_p99_ms': 1, 'bride_thermique': 0}, open(f'{D}/graphique.json', 'w')); r = run('verdict', D); ok('verdict : panne vue', r.returncode == 1 and 'À VOIR' in r.stdout)
ok('rapport sans relevé refusé', run('rapport', D).returncode != 0); open(f'{D}/x.md', 'w').write('# T <script>alert(1)</script>\n\n| a |\n| --- |\n| <b>x</b> |\n'); run('rapport', D); h = open(f'{D}/rapport.html').read(); ok('rapport : texte piégé neutralisé', '<script>alert' not in h and '&lt;b&gt;x' in h)
ok('boîte : seuil non numérique refusé', run('boite', 'seuils', '1', 'a', '2').returncode != 0)
sys.path.insert(0, R); import boite, matiere
import edl
def refuse(f, *x):
    try: f(*x)
    except SystemExit as e: return bool(e.code)
P7 = edl.profil('NX779J')
ok('EDL : autre téléphone refusé', refuse(edl.profil, 'NX769J')); ok('EDL : modèle piégé refusé', refuse(edl.profil, '../NX779J')); ok('EDL : modèle vide refusé', refuse(edl.profil, ''))
for n in ('userdata', 'persist', 'modemst1', 'abl_b', 'abl_a;reboot', '--storage=nand'): ok(f'EDL : « {n} » refusée', refuse(edl.demandees, P7, [n]))
ok('EDL : essai par défaut', edl.demandees(P7, []) == P7['essai']); ok('EDL : commande d’écriture inexistante', refuse(edl.edl, 'ecrire', 'abl_a'))
edl.PRIVE = tempfile.mkdtemp(); ok('EDL : qdl absent, refus', refuse(edl.outils, P7)); open(edl.PRIVE + '/qdl', 'w').close(); os.chmod(edl.PRIVE + '/qdl', 0o755)
ok('EDL : firehose fourni reconnu', edl.outils(P7)[1].endswith(P7['firehose'])); edl.FIREHOSE = edl.PRIVE; ok('EDL : firehose absent, refus', refuse(edl.outils, P7)); open(f"{edl.PRIVE}/{P7['firehose']}", 'w').write('faux'); ok('EDL : firehose modifié refusé', refuse(edl.outils, P7))
ok('EDL : aucun ordre d’écriture dans le code', not re.search(r"\[q[^\]]*'(write|erase|flash)'|cmd \+= \['(write|erase)'", open(f'{R}/edl.py').read()))
ok('EDL : qdl compilé et journaux hors du dépôt', not subprocess.run(['git', '-C', R, 'ls-files', 'edl/prive', '*.img', '*journal*.txt'], capture_output=True, text=True).stdout and not subprocess.run(['git', '-C', R, 'check-ignore', '-q', 'edl/prive/qdl']).returncode)
d = boite.lire('T\t1\t2\t3\nF\tabc\nZ\t1\n'); ok('boîte : lignes abîmées comptées', d[4] == 2 and not d[2]); ok('boîte : blocages regroupés', len(boite.episodes([(100, 10, 1), (150, 20, 1), (9e9, 5, 1)])) == 2); ok('statistiques d’une liste vide', matiere.quant([]) == (0, 0, 0, 0))
if subprocess.run(['adb', 'get-state'], capture_output=True).returncode: sys.exit(ko)
sh = lambda c: subprocess.run(['adb', 'shell', 'su', '-c', 'sh'], input=c, capture_output=True, text=True).stdout
r = run('memoire', 'inexistant'); ok('processus absent refusé', r.returncode != 0 and 'introuvable' in r.stderr)
r = run('memoire', 'a;reboot'); ok('nom piégé refusé', r.returncode != 0 and 'introuvable' in r.stderr)
for c, k in ((('noyau', '3'), 'passages_par_s'), (('materiel', '3'), 'refroidissements_actifs'), (('memoire', 'surfaceflinger'), 'total_ko'), (('appels', 'surfaceflinger', '2'), 'appels_par_s'), (('piles', 'surfaceflinger', '1'), 'fils'), (('energie', '2'), 'puissance_mediane_w'), (('puce', '2'), 'sommeils adsp'), (('graphique', '2'), 'pannes'), (('bus', '2'), 'DDR_moyenne_mhz'), (('interruptions', '2'), 'par_s'), (('ordonnanceur', '2'), 'reveils_par_s'), (('pilotes',), 'erreurs_memoire_kfence')):
    r = run(*c); f = f"{O}/{c[0]}{'_' + c[1] if c[0] in ('memoire', 'appels', 'piles') else ''}.json"; d = json.load(open(f)) if os.path.exists(f) else {}
    ok(f'rapport {c[0]}', r.returncode == 0 and d.get(k) is not None and (k != 'fils' and k != 'total_ko' or d[k] > 0), r.stderr[-200:])
ok('debugfs resté privé', sh('grep -c debugfs /proc/1/mounts').strip() == '0'); ok('aucune instance de trace laissée', 'labo' not in sh('ls /sys/kernel/tracing/instances'))
ok('aucune sonde ni fichier laissé', not sh('cat /sys/kernel/tracing/kprobe_events; ls /data/local/tmp | grep -E "labo_|goulots"').strip())
sys.exit(ko)
