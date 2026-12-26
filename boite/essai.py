#!/usr/bin/env python3
"""Épreuve de la boîte noire sur le téléphone. EPREUVE = binaire compilé."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import boite as B, labo as L
D = '/data/local/tmp'; subprocess.run(['adb', 'push', os.environ['EPREUVE'], f'{D}/epreuve'], capture_output=True, check=True)
R = []; ok = lambda n, c, x='': (R.append(bool(c)), print(('OK ' if c else 'KO ') + n, x))
def tour(uid):
    o = L.script(f'chmod 755 {D}/epreuve; ' + B.B + f'$b allumer >/dev/null; su {uid} -c {D}/epreuve; $b vider')
    return [f for f in B.lire(o)[2] if f[10] == 'epreuve']
f = tour(10999); w = [x for x in f if x[2] == 1 and x[3] == 98]; c = [x for x in f if x[2] == 3]
ok('attente de 120 ms notée', any(100e6 < x[1] < 160e6 for x in w), [round(x[1] / 1e6, 1) for x in w]); ok('le coupable est nommé', any(x[12] == 'coupable' for x in w))
ok('calcul de 80 ms noté', any(75e6 < x[1] < 130e6 for x in c), [round(x[1] / 1e6, 1) for x in c]); ok('repos de 200 ms non noté', not any(x[1] > 180e6 for x in f))
n = len(f); ok('programme système (uid shell) ignoré', len(tour(2000)) == n)
b = lambda a: L.script(B.B + f'$b {a} 2>&1; echo "code $?"')
ok('seuil nul refusé', 'code 2' in b('seuils 0 1 1')); ok('commande inconnue refusée', 'code 2' in b('nimporte')); ok('allumer deux fois sans dégât', 'déjà' in b('allumer'))
b('eteindre'); ok('éteinte : vider refuse', 'code 1' in b('vider')); ok('éteinte : rien ne reste', 'ares_boite' not in L.sh('ls /sys/fs/bpf', root=True) if 'root' in L.sh.__code__.co_varnames else 'ares' not in L.script('ls /sys/fs/bpf; ls /sys/fs/bpf/ares_boite 2>/dev/null'))
b('allumer'); d = B.lire('T\t1\t2\t3\nF\tabc\nZ\t1\n'); ok('lignes abîmées comptées', d[4] == 2 and not d[2])
L.script(f'rm {D}/epreuve'); sys.exit(not all(R))
