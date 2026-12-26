// Partagé entre le programme du noyau et le lecteur.
#pragma once
#define N_FILS 32768   // puissance de 2 : un fil = une case, choisie par son numéro
#define N_FAITS 32768  // puissance de 2 : les plus anciens sont remplacés
enum { ATTENTE = 1, COEUR = 2, CALCUL = 3 };
struct fait { unsigned long long quand, duree; int genre, appel, fil, proc, r_fil, r_proc, coeur, prio; char nom[16], groupe[16], r_nom[16]; };
struct cle { unsigned proc; int appel; };
struct somme { unsigned long long fois, total, max; char groupe[16]; };
struct reglage { unsigned long long attente, coeur, calcul; };
