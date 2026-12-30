# Ares Labo

Suite d'analyse de performances pour Android : la ROM, le kernel et chaque appli, avec une seule commande.
Elle répond à trois questions : **où part le temps, qui fait attendre qui, et quel matériel reste inutilisé.**

| Commande | Ce qu'elle montre |
|---|---|
| `labo.py gestes [scènes]` | Pour chaque geste (volet, Fil, accueil, récentes, pages, Réglages) : calcul ou attente par image, qui réveille l'interface, travaux répétés, appels bloquants, pires images |
| `labo.py syscalls PROC [s]` | Syscalls par nom, par thread et par auteur |
| `labo.py memoire PROC` | Répartition de la mémoire, plus grosses zones, threads, fichiers ouverts |
| `labo.py stacks PROC [n]` | Threads bloqués sur un lock ou dans le kernel |
| `labo.py chaud PROC\|tout [s]` | Fonctions les plus coûteuses, kernel compris |
| `labo.py kernel [s]` | Attente des tâches, interrupts, pression, pages, caches, journal |
| `labo.py materiel [s]` | Fréquences, repos des cœurs, GPU, limites de température |
| `labo.py cpu PROC\|tout [s]` | Compteurs : instructions par cycle, attentes mémoire, caches, TLB, branches |
| `labo.py locks [s]` | Locks du kernel, par lock et par tâche |
| `labo.py disque [s]` | Temps de réponse de chaque requête de stockage, par auteur |
| `labo.py veille` | Ce qui tient le téléphone éveillé |
| `labo.py heap PROC [s]` | Allocations natives par fonction |
| `labo.py appli PAQUET [n]` | Ouverture à froid et à chaud, compilation, erreurs, mémoire |
| `labo.py demarrage` | Étapes du dernier démarrage |
| `labo.py sources` | Ce que le kernel laisse mesurer, et les angles morts |
| `labo.py offcpu PROC [s]` | Off-CPU : où un processus attend, avec sa stack (méthode « off-CPU » de Brendan Gregg) |
| `labo.py scheduler [s]` | Délai entre « prête » et « sur un cœur » : histogramme, pires tâches (idée de `runqlat`) |
| `labo.py irq [s]` | Durée de chaque interrupt |
| `labo.py gpu [s]` | GPU : travaux, attentes, fréquences, pannes |
| `labo.py bus [s]` | RAM, cache système, L3 |
| `labo.py energie [s]`, `labo.py puce [s]` | Puissance de la batterie ; sommeil de la puce et des sous-systèmes |
| `labo.py drivers` | Drivers en attente, erreurs mémoire (KFENCE), buffers, alertes du kernel |
| `labo.py doigt [n] [hz]` | Du geste à l'image affichée, et part des frames en file. Doigt simulé à rythme fixe par la vraie dalle (`doigt/geste.c`, à compiler vers `~/.cache/ares-labo/geste`). Dispersion entre passages identiques : 27 à 34 ms ; comparer en alternance, 6 passages par réglage au moins |
| `labo.py java PROC` | Heap Java par classe (applis analysables seulement) |
| `labo.py blackbox …`, `labo.py signalements` | Blackbox, voir plus bas |
| `labo.py edl [etat\|lire\|sortir]` | Mode de secours Qualcomm : le firehose du téléphone marche-t-il ? Lecture seule. **Redémarre le téléphone** |
| `labo.py verdict [dossier]` | Relevés comparés à `seuils.json` : 0 = bon, 1 = limite dépassée, 2 = rien de mesuré |
| `labo.py rapport [dossier]` | Tous les relevés dans une seule page HTML |
| `labo.py tout` | Tour complet du système |
| `labo.py comparer A B` | Écarts de plus de 10 % entre deux relevés |

Chaque commande écrit un rapport `.md` à lire et un `.json` à comparer.

## Besoins
Téléphone en root (KernelSU), `adb`, Python 3, simpleperf du NDK et `trace_processor` de Perfetto. Chemins : `LABO_BASE`,
`LABO_SIMPLEPERF`, `LABO_TRACE_PROCESSOR`, `LABO_OUT` (dossier des résultats).

## Règles
- `edl lire` est la seule commande qui redémarre le téléphone.
- Lecture seule : aucun réglage n'est modifié durablement, probes et fichiers sont retirés à la fin.
- Les relevés contiennent des noms d'applis et des données privées : ils ne sont ni commités ni envoyés.
- Une commande à la fois : deux mesures en même temps se faussent l'une l'autre.

## Kernels
`noyaux/` compare plusieurs kernels (deux tours en ordre inversé) : `comparer.sh`, `mesurer.py`, programme de mesure `noyau.c`.

## Essais
`python3 tests/essais.py` : refus compris, les premiers sans téléphone.

## Secours EDL
`edl/` vérifie que le firehose du téléphone est accepté, avant d'en avoir besoin : lecture en mode 9008, comparée aux sommes relevées sous Android.
Prouvé en lecture sur le RedMagic 10 Air le 29/12/2026. Le firehose fourni est un fichier propriétaire de ZTE et Qualcomm, public, tiré de la « ZTE Family Toolbox » 1.2.8 ; la licence du dépôt ne le couvre pas. Installation, garanties, pannes et ajout d'un téléphone : [edl/README.md](edl/README.md).

## Blackbox
`boite/` : un programme eBPF que le kernel vérifie avant de l'accepter. Il compte **toutes** les attentes par processus et par syscall depuis l'allumage, et garde le détail des 32 768 dernières attentes anormales : quand, quel thread, dans quel appel, et **qui l'a débloqué**. Rien n'est écrit et aucun programme ne tourne.

- Coût mesuré (RedMagic 10 Air, kernel 7.3) : 0 ns par syscall, 0,2 µs par context switch, soit 0,2 % d'un cœur en plein défilement. Janky frames : aucun écart (3 passages avec, 3 sans). Environ 7 Mo de mémoire.
- Pourquoi ne pas tout écrire : 78 000 syscalls par seconde en défilant, soit environ 25 Go par heure.
- Fabrication : `boite/construire.sh VMLINUX.BTF SORTIE`. Épreuve : `EPREUVE=… boite/essai.py` (attente, calcul et repos de durées connues).
- Limites : les threads binder ne sont détaillés que hors `ioctl` et `futex` ; pas de stack. Le binaire est sous GPL-2.0 (libelf).

## Licence
Apache-2.0 (voir `LICENSE`), sauf : `boite/boite.bpf.c` et le binaire de la blackbox, GPL-2.0 ; `edl/qdl_zte.patch`, BSD-3 comme qdl ; `edl/firehose/`, propriétaire, hors licence.
