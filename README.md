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
| `labo.py tout` | Tour complet du système |
| `labo.py comparer A B` | Écarts de plus de 10 % entre deux relevés |

Chaque commande écrit un rapport `.md` à lire et un `.json` à comparer.

## Besoins
Téléphone en root (KernelSU), `adb`, Python 3, simpleperf du NDK et `trace_processor` de Perfetto. Chemins : `LABO_BASE`,
`LABO_SIMPLEPERF`, `LABO_TRACE_PROCESSOR`, `LABO_OUT` (dossier des résultats).

## Règles
- Lecture seule : aucun réglage n'est modifié durablement, sondes et fichiers sont retirés à la fin.
- Les relevés contiennent des noms d'applis et des données privées : ils ne sont ni commités ni envoyés.
- Une commande à la fois : deux mesures en même temps se faussent l'une l'autre.

## Noyaux
`noyaux/` compare plusieurs noyaux (deux tours en ordre inversé) : `comparer.sh`, `mesurer.py`, programme de mesure `noyau.c`.

## Essais
`python3 tests/essais.py` : refus compris, sans téléphone pour les quatre premiers.
