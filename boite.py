"""boite.py : lit la boîte noire du téléphone (boite/) et la présente : ce qui a bloqué, quand, dans quel appel, et qui a débloqué."""
import collections, os, re, subprocess, sys, time

B = 'for b in /system_ext/bin/ares_boite /system/bin/ares_boite /data/local/tmp/boite; do [ -x $b ] && break; done; '
LOCAL = ''
GENRE = {1: 'attente', 2: 'attend un cœur', 3: 'calcul sans pause'}

def lire(texte):
    """Texte de « boite vider » -> (heure réelle - heure du noyau, nombre total, faits, sommes). Une ligne abîmée est comptée, pas devinée."""
    dec, tot, F, S, bad = 0, 0, [], [], 0
    for l in texte.splitlines():
        x = l.split('\t')
        try:
            if x[0] == 'T': dec, tot = int(x[2]) - int(x[1]), int(x[3])
            elif x[0] == 'F': F.append((*map(int, x[1:11]), x[11], x[12], x[13]))
            elif x[0] == 'S': S.append((*map(int, x[1:6]), x[6]))
            elif x[0]: bad += 1
        except (ValueError, IndexError): bad += 1
    return dec, tot, F, S, bad

def episodes(F, trou=300_000_000):
    """Regroupe les faits qui se touchent : un blocage ressenti en produit souvent plusieurs."""
    out, fin = [], 0
    for f in sorted(F, key=lambda f: f[0] - f[1]):
        if out and f[0] - f[1] - fin < trou: out[-1].append(f); fin = max(fin, f[0])
        else: out.append([f]); fin = f[0]
    return out

def boite(action='lire', *a):
    """Boîte noire : lire [minutes] | allumer | eteindre | etat | seuils ATTENTE COEUR CALCUL (µs)."""
    import labo as L
    if action not in ('lire', 'allumer', 'eteindre', 'etat', 'seuils') or action == 'seuils' and (len(a) != 3 or not all(x.isdigit() for x in a)): sys.exit('boite lire [minutes] | allumer | eteindre | etat | seuils ATTENTE COEUR CALCUL')
    if action != 'lire': print(L.script(B + f'$b {action} {" ".join(a)} 2>&1').strip()); return
    dec, tot, F, S, bad = lire(LOCAL or L.script(B + '$b vider'))
    if not tot and not S: sys.exit('boîte éteinte ou vide : labo.py boite allumer')
    if a: lim = time.time_ns() - dec - float(a[0]) * 60e9; F = [f for f in F if f[0] > lim]
    nom = lambda n: APPELS.get(n, f'n°{n}'); h = lambda t: time.strftime('%d/%m %H:%M:%S', time.localtime((t + dec) / 1e9)) + f'.{(t + dec) // 1000000 % 1000:03d}'
    E = sorted(episodes(F), key=lambda e: -max(f[1] for f in e)); md = []
    for e in E[:25]:
        md.append(f'\n### {h(min(f[0] - f[1] for f in e))} : {max(f[1] for f in e) / 1e6:.0f} ms')
        P = collections.defaultdict(list)
        for f in e: P[(f[11], f[5])].append(f)
        for (g, p), v in sorted(P.items(), key=lambda a: -max(f[1] for f in a[1])):
            md.append(f'- {g} ({p})')
            for f in sorted(v, key=lambda f: -f[1])[:8]: md.append(f'  - {f[10]} : {GENRE.get(f[2], "?")} {f[1] / 1e6:.1f} ms' + (f' dans {nom(f[3])}, débloqué par {f[12]} (fil {f[6]}, processus {f[7]})' if f[2] == 1 and f[6] else f' dans {nom(f[3])}, fin du délai ou du matériel' if f[2] == 1 else ''))
    who = collections.defaultdict(list)
    for f in F: who[(f[11], f[10], GENRE.get(f[2], '?'), nom(f[3]) if f[2] == 1 else '', f[12] if f[2] == 1 else '')].append(f[1] / 1e6)
    d = {'faits': len(F), 'faits_depuis_allumage': tot, 'remplaces': max(0, tot - 32768), 'plus_de_100_ms': sum(f[1] > 1e8 for f in F), 'lignes_abimees': bad}
    L.save('boite', '# Boîte noire\n\n' + L.tab(['mesure', 'valeur'], d.items()) + '\n## Ce qui revient le plus\n' + L.tab(['appli', 'fil', 'genre', 'appel', 'débloqué par', 'fois', 'total ms', 'max ms'], [(*k, len(v), round(sum(v)), round(max(v), 1)) for k, v in sorted(who.items(), key=lambda a: -sum(a[1]))[:30]]) + '\n## Les pires moments\n' + '\n'.join(md) + '\n\n## Attentes depuis l\'allumage, tous processus (le repos compris)\n' + L.tab(['appli', 'processus', 'appel', 'fois', 'moyenne ms', 'max ms'], [(g, p, nom(n), c, round(t / c / 1e6, 2), round(m / 1e6, 1)) for p, n, c, t, m, g in sorted(S, key=lambda x: -x[2])[:40] if c]), d)

def signalements(quoi='liste'):
    """Moments rangés par la tuile « J'ai vu un problème » : liste, ou nom | dernier pour en rapatrier et lire un."""
    import io, tarfile, labo as L
    D = '/data/adb/ares_boite'; noms = sorted(x for x in L.script(f'ls {D} 2>/dev/null').split() if re.fullmatch(r'\d{8}_\d{6}\.tgz', x))
    if quoi == 'liste': print('\n'.join(noms) or 'aucun signalement'); return
    n = noms[-1] if quoi == 'dernier' and noms else quoi + '.tgz' * (not quoi.endswith('.tgz'))
    if n not in noms: sys.exit(f'signalement inconnu : {quoi}')
    raw = subprocess.run(['adb', 'exec-out', f"su -c 'cat {D}/{n}'"], capture_output=True).stdout; out = os.path.join(L.OUT, 'signalement_' + n[:-4]); os.makedirs(out, mode=0o700, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw)) as t: t.extractall(out, filter='data')
    L.OUT = out; global LOCAL; LOCAL = open(f'{out}/boite.tsv', errors='replace').read(); boite('lire'); print(open(f'{out}/ecran.txt').read())

APPELS = {0: 'io_setup', 1: 'io_destroy', 2: 'io_submit', 3: 'io_cancel', 4: 'io_getevents', 5: 'setxattr', 6: 'lsetxattr', 7: 'fsetxattr', 8: 'getxattr', 9: 'lgetxattr', 10: 'fgetxattr', 11: 'listxattr', 12: 'llistxattr', 13: 'flistxattr', 14: 'removexattr', 15: 'lremovexattr', 16: 'fremovexattr', 17: 'getcwd', 18: 'lookup_dcookie', 19: 'eventfd2', 20: 'epoll_create1', 21: 'epoll_ctl', 22: 'epoll_pwait', 23: 'dup', 24: 'dup3', 25: 'fcntl', 26: 'inotify_init1', 27: 'inotify_add_watch', 28: 'inotify_rm_watch', 29: 'ioctl (binder, pilote)', 30: 'ioprio_set', 31: 'ioprio_get', 32: 'flock', 33: 'mknodat', 34: 'mkdirat', 35: 'unlinkat', 36: 'symlinkat', 37: 'linkat', 38: 'renameat', 39: 'umount2', 40: 'mount', 41: 'pivot_root', 42: 'nfsservctl', 43: 'statfs', 44: 'fstatfs', 45: 'truncate', 46: 'ftruncate', 47: 'fallocate', 48: 'faccessat', 49: 'chdir', 50: 'fchdir', 51: 'chroot', 52: 'fchmod', 53: 'fchmodat', 54: 'fchownat', 55: 'fchown', 56: 'openat', 57: 'close', 58: 'vhangup', 59: 'pipe2', 60: 'quotactl', 61: 'getdents64', 62: 'lseek', 63: 'read', 64: 'write', 65: 'readv', 66: 'writev', 67: 'pread64', 68: 'pwrite64', 69: 'preadv', 70: 'pwritev', 71: 'sendfile', 72: 'pselect6', 73: 'ppoll', 74: 'signalfd4', 75: 'vmsplice', 76: 'splice', 77: 'tee', 78: 'readlinkat', 79: 'fstatat', 80: 'fstat', 81: 'sync', 82: 'fsync', 83: 'fdatasync', 84: 'sync_file_range', 85: 'timerfd_create', 86: 'timerfd_settime', 87: 'timerfd_gettime', 88: 'utimensat', 89: 'acct', 90: 'capget', 91: 'capset', 92: 'personality', 93: 'exit', 94: 'exit_group', 95: 'waitid', 96: 'set_tid_address', 97: 'unshare', 98: 'futex', 99: 'set_robust_list', 100: 'get_robust_list', 101: 'nanosleep', 102: 'getitimer', 103: 'setitimer', 104: 'kexec_load', 105: 'init_module', 106: 'delete_module', 107: 'timer_create', 108: 'timer_gettime', 109: 'timer_getoverrun', 110: 'timer_settime', 111: 'timer_delete', 112: 'clock_settime', 113: 'clock_gettime', 114: 'clock_getres', 115: 'clock_nanosleep', 116: 'syslog', 117: 'ptrace', 118: 'sched_setparam', 119: 'sched_setscheduler', 120: 'sched_getscheduler', 121: 'sched_getparam', 122: 'sched_setaffinity', 123: 'sched_getaffinity', 124: 'sched_yield', 125: 'sched_get_priority_max', 126: 'sched_get_priority_min', 127: 'sched_rr_get_interval', 128: 'restart_syscall', 129: 'kill', 130: 'tkill', 131: 'tgkill', 132: 'sigaltstack', 133: 'rt_sigsuspend', 134: 'rt_sigaction', 135: 'rt_sigprocmask', 136: 'rt_sigpending', 137: 'rt_sigtimedwait', 138: 'rt_sigqueueinfo', 139: 'rt_sigreturn', 140: 'setpriority', 141: 'getpriority', 142: 'reboot', 143: 'setregid', 144: 'setgid', 145: 'setreuid', 146: 'setuid', 147: 'setresuid', 148: 'getresuid', 149: 'setresgid', 150: 'getresgid', 151: 'setfsuid', 152: 'setfsgid', 153: 'times', 154: 'setpgid', 155: 'getpgid', 156: 'getsid', 157: 'setsid', 158: 'getgroups', 159: 'setgroups', 160: 'uname', 161: 'sethostname', 162: 'setdomainname', 163: 'getrlimit', 164: 'setrlimit', 165: 'getrusage', 166: 'umask', 167: 'prctl', 168: 'getcpu', 169: 'gettimeofday', 170: 'settimeofday', 171: 'adjtimex', 172: 'getpid', 173: 'getppid', 174: 'getuid', 175: 'geteuid', 176: 'getgid', 177: 'getegid', 178: 'gettid', 179: 'sysinfo', 180: 'mq_open', 181: 'mq_unlink', 182: 'mq_timedsend', 183: 'mq_timedreceive', 184: 'mq_notify', 185: 'mq_getsetattr', 186: 'msgget', 187: 'msgctl', 188: 'msgrcv', 189: 'msgsnd', 190: 'semget', 191: 'semctl', 192: 'semtimedop', 193: 'semop', 194: 'shmget', 195: 'shmctl', 196: 'shmat', 197: 'shmdt', 198: 'socket', 199: 'socketpair', 200: 'bind', 201: 'listen', 202: 'accept', 203: 'connect', 204: 'getsockname', 205: 'getpeername', 206: 'sendto', 207: 'recvfrom', 208: 'setsockopt', 209: 'getsockopt', 210: 'shutdown', 211: 'sendmsg', 212: 'recvmsg', 213: 'readahead', 214: 'brk', 215: 'munmap', 216: 'mremap', 217: 'add_key', 218: 'request_key', 219: 'keyctl', 220: 'clone', 221: 'execve', 222: 'mmap', 223: 'fadvise64', 224: 'swapon', 225: 'swapoff', 226: 'mprotect', 227: 'msync', 228: 'mlock', 229: 'munlock', 230: 'mlockall', 231: 'munlockall', 232: 'mincore', 233: 'madvise', 234: 'remap_file_pages', 235: 'mbind', 236: 'get_mempolicy', 237: 'set_mempolicy', 238: 'migrate_pages', 239: 'move_pages', 240: 'rt_tgsigqueueinfo', 241: 'perf_event_open', 242: 'accept4', 243: 'recvmmsg', 244: 'arch_specific_syscall', 260: 'wait4', 261: 'prlimit64', 262: 'fanotify_init', 263: 'fanotify_mark', 264: 'name_to_handle_at', 265: 'open_by_handle_at', 266: 'clock_adjtime', 267: 'syncfs', 268: 'setns', 269: 'sendmmsg', 270: 'process_vm_readv', 271: 'process_vm_writev', 272: 'kcmp', 273: 'finit_module', 274: 'sched_setattr', 275: 'sched_getattr', 276: 'renameat2', 277: 'seccomp', 278: 'getrandom', 279: 'memfd_create', 280: 'bpf', 281: 'execveat', 282: 'userfaultfd', 283: 'membarrier', 284: 'mlock2', 285: 'copy_file_range', 286: 'preadv2', 287: 'pwritev2', 288: 'pkey_mprotect', 289: 'pkey_alloc', 290: 'pkey_free', 291: 'statx', 292: 'io_pgetevents', 293: 'rseq', 294: 'kexec_file_load', 403: 'clock_gettime64', 404: 'clock_settime64', 405: 'clock_adjtime64', 406: 'clock_getres_time64', 407: 'clock_nanosleep_time64', 408: 'timer_gettime64', 409: 'timer_settime64', 410: 'timerfd_gettime64', 411: 'timerfd_settime64', 412: 'utimensat_time64', 413: 'pselect6_time64', 414: 'ppoll_time64', 416: 'io_pgetevents_time64', 417: 'recvmmsg_time64', 418: 'mq_timedsend_time64', 419: 'mq_timedreceive_time64', 420: 'semtimedop_time64', 421: 'rt_sigtimedwait_time64', 422: 'futex_time64', 423: 'sched_rr_get_interval_time64', 424: 'pidfd_send_signal', 425: 'io_uring_setup', 426: 'io_uring_enter', 427: 'io_uring_register', 428: 'open_tree', 429: 'move_mount', 430: 'fsopen', 431: 'fsconfig', 432: 'fsmount', 433: 'fspick', 434: 'pidfd_open', 435: 'clone3', 436: 'close_range', 437: 'openat2', 438: 'pidfd_getfd', 439: 'faccessat2', 440: 'process_madvise', 441: 'epoll_pwait2', 442: 'mount_setattr', 443: 'quotactl_fd', 444: 'landlock_create_ruleset', 445: 'landlock_add_rule', 446: 'landlock_restrict_self', 447: 'memfd_secret', 448: 'process_mrelease', 449: 'futex_waitv', 450: 'set_mempolicy_home_node', 451: 'cachestat', 452: 'fchmodat2', 453: 'map_shadow_stack', 454: 'futex_wake', 455: 'futex_wait', 456: 'futex_requeue', 457: 'statmount', 458: 'listmount', 459: 'lsm_get_self_attr', 460: 'lsm_set_self_attr', 461: 'lsm_list_modules', 462: 'mseal', 463: 'setxattrat', 464: 'getxattrat', 465: 'listxattrat', 466: 'removexattrat', 467: 'open_tree_attr', 468: 'file_getattr', 469: 'file_setattr', 470: 'listns', 471: 'syscalls'}
