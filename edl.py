"""Mode EDL (9008) : dire si le firehose d'un téléphone marche, SANS JAMAIS écrire. Aucune commande d'écriture n'existe ici."""
import glob, hashlib, json, os, re, subprocess, sys, tempfile, time
ICI = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'edl'); PRIVE = os.environ.get('LABO_EDL_PRIVE', f'{ICI}/prive'); FIREHOSE = os.environ.get('LABO_EDL_FIREHOSE', f'{ICI}/firehose')
AIDE = "labo.py edl [etat | lire [PARTITION…] | sortir]"
def sh(*a, t=20):
    try: r = subprocess.run(a, capture_output=True, text=True, timeout=t); return r.returncode, r.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError): return 1, ''
def somme(f): return hashlib.sha256(open(f, 'rb').read()).hexdigest()
def usb():
    """'pret', 'interdit' (droits), ou None."""
    for d in glob.glob('/sys/bus/usb/devices/*/idProduct'):
        p = os.path.dirname(d); r = lambda n: open(f'{p}/{n}').read().strip()
        try:
            if (r('idVendor'), r('idProduct')) == ('05c6', '9008'): return 'pret' if os.access(f"/dev/bus/usb/{int(r('busnum')):03}/{int(r('devnum')):03}", os.W_OK) else 'interdit'
        except (OSError, ValueError): pass
def profil(modele):
    if not re.fullmatch(r'\w+', modele or '') or not os.path.exists(f'{ICI}/{modele}.json'): sys.exit(f"modèle « {modele} » sans profil dans edl/ : refus. Un firehose ne vaut que pour le téléphone prévu.")
    return json.load(open(f'{ICI}/{modele}.json'))
def outils(p):
    q, f = f'{PRIVE}/qdl', f"{FIREHOSE}/{p['firehose']}"
    if not os.access(q, os.X_OK): sys.exit('qdl absent : lancer edl/construire.sh')
    if not os.path.exists(f): sys.exit(f"firehose absent : le placer dans {f}")
    if somme(f) != p['sha256']: sys.exit('firehose différent de celui qui a été essayé : refus')
    return q, f
def demandees(p, noms):
    noms = list(dict.fromkeys(noms or p['essai'])); mal = [n for n in noms if n not in p['lisibles']]
    if mal: sys.exit(f"refusé : {', '.join(mal)}. Lisibles : {', '.join(p['lisibles'])}")
    return noms
def regle(): return any('05c6' in t and '9008' in t and ('uaccess' in t or 'MODE' in t) for t in (open(f, errors='ignore').read() for f in glob.glob('/etc/udev/rules.d/*.rules')))
def attend(cond, s):
    fin = time.time() + s
    while time.time() < fin:
        if cond(): return True
        time.sleep(.5)
def etat():
    m = os.environ.get('LABO_EDL_MODELE') or sh('adb', 'shell', 'getprop ro.product.vendor.model')[1]; print('Android :', m or 'non joignable'); print('Mode EDL :', {'pret': 'oui', 'interdit': 'oui, mais accès USB refusé'}.get(usb(), 'non'))
    print('Accès USB préparé :', 'oui' if regle() else f'non : sudo cp {ICI}/60-edl.rules /etc/udev/rules.d/ && sudo udevadm control --reload')
    if m: outils(profil(m)); print('qdl et firehose : présents, somme vérifiée')
def sortir():
    if usb() != 'pret': sys.exit('aucun téléphone joignable en mode EDL')
    print('redémarrage demandé' if sh(f'{PRIVE}/qdl', 'reset')[0] == 0 else 'sans réponse : maintenir Marche 20 s, puis Marche et Volume +')
def lire(noms):
    m = os.environ.get('LABO_EDL_MODELE') or sh('adb', 'shell', 'getprop ro.product.vendor.model')[1]
    if not m: sys.exit('téléphone non joignable sous Android : sans relevé de référence, rien à comparer')
    p = profil(m); noms = demandees(p, noms); q, f = outils(p)
    if not regle(): sys.exit('accès USB non préparé : voir labo.py edl etat')
    ref = {}
    for n in noms:
        r = sh('adb', 'shell', f"su -c 'sha256sum < /dev/block/by-name/{n}'", t=60)[1].split()
        if not r or not re.fullmatch('[0-9a-f]{64}', r[0]): sys.exit(f'{n} : illisible sous Android (root ?)')
        ref[n] = r[0]
    O = os.path.join(os.environ.get('LABO_OUT') or tempfile.gettempdir(), 'edl_' + time.strftime('%Y%m%d_%H%M%S')); os.makedirs(O, mode=0o700)
    print('passage en mode EDL (écran noir, normal)…', flush=True); sh('adb', 'reboot', 'edl')
    if not attend(lambda: usb() == 'pret', 25): sys.exit("le PC ne joint pas le téléphone en EDL. Maintenir Marche 20 s (puis Marche et Volume +), changer de port USB, recommencer. Rien n'a été écrit.")
    time.sleep(1.5); cmd = [q, '--debug', f"--storage={p['memoire']}", f]
    for n in noms: cmd += ['read', n, f'{O}/{n}.img']
    with open(f'{O}/journal.txt', 'w') as j:
        try: rc = subprocess.run(cmd, stdout=j, stderr=subprocess.STDOUT, timeout=180).returncode
        except subprocess.TimeoutExpired: rc = 124
    t = open(f'{O}/journal.txt', errors='ignore').read(); ecrit = len(re.findall(r'TX:.*<(program|erase|patch|firmwarewrite|fixgpt|setbootablestoragedrive)\b', t))
    bon = {n: os.path.exists(f'{O}/{n}.img') and somme(f'{O}/{n}.img') == ref[n] for n in noms}
    for n, b in bon.items(): print('IDENTIQUE' if b else 'DIFFÉRENT OU ABSENT', n)
    print('ordres d’écriture envoyés :', ecrit, '| dossier :', O)
    if rc: print(f'qdl : code {rc}, voir journal.txt'); sh(q, 'reset') if usb() == 'pret' else None
    print('Android revenu' if attend(lambda: sh('adb', 'shell', 'getprop sys.boot_completed')[1] == '1', 90) else 'Android pas encore revenu : si l’écran reste noir, maintenir Marche 20 s')
    if rc or ecrit or not all(bon.values()): sys.exit(1)
    print('FIREHOSE BON en lecture. L’écriture reste non prouvée.')
def edl(*a):
    if not a or a[0] == 'etat': etat()
    elif a[0] == 'lire': lire(a[1:])
    elif a[0] == 'sortir': sortir()
    else: sys.exit('commande inconnue. ' + AIDE)
