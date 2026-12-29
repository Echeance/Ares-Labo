# Ares Labo

Suite d'analyse de performances pour Android : la ROM, le noyau et chaque appli, avec une seule commande.
Elle répond à trois questions : **où part le temps, qui fait attendre qui, et quel matériel reste inutilisé.**

| Commande | Ce qu'elle montre |
|---|---|
| `labo.py gestes [scènes]` | Pour chaque geste (volet, Fil, accueil, récentes, pages, Réglages) : calcul ou attente par image, qui réveille l'interface, travaux répétés, appels bloquants, pires images |
| `labo.py appels PROC [s]` | Appels au noyau par nom, par fil et par auteur |
| `labo.py memoire PROC` | Répartition de la mémoire, plus grosses zones, fils, fichiers ouverts |
| `labo.py piles PROC [n]` | Fils bloqués sur un verrou ou dans le noyau |
| `labo.py chaud PROC\|tout [s]` | Fonctions les plus coûteuses, noyau compris |
| `labo.py noyau [s]` | Attente des tâches, interruptions, pression, pages, caches, journal |
| `labo.py materiel [s]` | Fréquences, repos des cœurs, carte graphique, limites de température |
| `labo.py processeur PROC\|tout [s]` | Compteurs : instructions par cycle, attentes mémoire, caches, TLB, branches |
| `labo.py verrous [s]` | Verrous du noyau, par verrou et par tâche |
| `labo.py disque [s]` | Temps de réponse de chaque requête de stockage, par auteur |
| `labo.py veille` | Ce qui tient le téléphone éveillé |
| `labo.py tas PROC [s]` | Allocations natives par fonction |
| `labo.py appli PAQUET [n]` | Ouverture à froid et à chaud, compilation, erreurs, mémoire |
| `labo.py demarrage` | Étapes du dernier démarrage |
| `labo.py sources` | Ce que le noyau laisse mesurer, et les angles morts |
| `labo.py attente PROC [s]` | Hors processeur : où un processus attend, avec sa pile (méthode « off-CPU » de Brendan Gregg) |
| `labo.py ordonnanceur [s]` | Délai entre « prête » et « sur un cœur » : histogramme, pires tâches (idée de `runqlat`) |
| `labo.py interruptions [s]` | Durée de chaque interruption |
| `labo.py graphique [s]` | Carte graphique : travaux, attentes, fréquences, pannes |
| `labo.py bus [s]` | Mémoire vive, cache système, L3 |
| `labo.py energie [s]`, `labo.py puce [s]` | Puissance de la batterie ; sommeil de la puce et des sous-systèmes |
| `labo.py pilotes` | Pilotes en attente, erreurs mémoire (KFENCE), tampons, alertes du noyau |
| `labo.py doigt [n] [hz]` | Du geste à l'image affichée, et part des images en file. Doigt simulé à rythme fixe par la vraie dalle (`doigt/geste.c`, à compiler vers `~/.cache/ares-labo/geste`). Dispersion entre passages identiques : 27 à 34 ms ; comparer en alternance, 6 passages par réglage au moins |
| `labo.py java PROC` | Tas Java par classe (applis analysables seulement) |
| `labo.py boite …`, `labo.py signalements` | Boîte noire, voir plus bas |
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
- Lecture seule : aucun réglage n'est modifié durablement, sondes et fichiers sont retirés à la fin.
- Les relevés contiennent des noms d'applis et des données privées : ils ne sont ni commités ni envoyés.
- Une commande à la fois : deux mesures en même temps se faussent l'une l'autre.

## Noyaux
`noyaux/` compare plusieurs noyaux (deux tours en ordre inversé) : `comparer.sh`, `mesurer.py`, programme de mesure `noyau.c`.

## Essais
`python3 tests/essais.py` : refus compris, les premiers sans téléphone.

## Secours EDL
`edl/` vérifie que le firehose du téléphone est accepté, avant d'en avoir besoin : lecture en mode 9008, comparée aux sommes relevées sous Android.
Prouvé en lecture sur le RedMagic 10 Air le 29/12/2026. Le firehose fourni est un fichier propriétaire de ZTE et Qualcomm, public, tiré de la « ZTE Family Toolbox » 1.2.8 ; la licence du dépôt ne le couvre pas. Installation, garanties, pannes et ajout d'un téléphone : [edl/README.md](edl/README.md).

## Boîte noire
`boite/` : un programme eBPF que le noyau vérifie avant de l'accepter. Il compte **toutes** les attentes par processus et par appel système depuis l'allumage, et garde le détail des 32 768 dernières attentes anormales : quand, quel fil, dans quel appel, et **qui l'a débloqué**. Rien n'est écrit et aucun programme ne tourne.

- Coût mesuré (RedMagic 10 Air, noyau 7.3) : 0 ns par appel système, 0,2 µs par changement de tâche, soit 0,2 % d'un cœur en plein défilement. Images en retard : aucun écart (3 passages avec, 3 sans). Environ 7 Mo de mémoire.
- Pourquoi ne pas tout écrire : 78 000 appels système par seconde en défilant, soit environ 25 Go par heure.
- Fabrication : `boite/construire.sh VMLINUX.BTF SORTIE`. Épreuve : `EPREUVE=… boite/essai.py` (attente, calcul et repos de durées connues).
- Limites : les fils binder ne sont détaillés que hors `ioctl` et `futex` ; pas de pile d'appels. Le binaire est sous GPL-2.0 (libelf).

## Licence
Apache-2.0 (voir `LICENSE`), sauf : `boite/boite.bpf.c` et le binaire de la boîte noire, GPL-2.0 ; `edl/qdl_zte.patch`, BSD-3 comme qdl ; `edl/firehose/`, propriétaire, hors licence.
