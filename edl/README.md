# Mode EDL : le téléphone peut-il être secouru ?

Le mode EDL (« 9008 ») est le dernier recours d'un téléphone Qualcomm. Il fonctionne même quand le bootloader ne répond plus.
Il demande un **firehose** : un petit programme signé par le constructeur, chargé en mémoire vive, qui lit et écrit le stockage.
Mieux vaut savoir **avant** la panne si le sien est accepté. Cette partie le vérifie **sans rien écrire**.

```
python3 labo.py edl etat      # téléphone, accès USB, outils : tout est-il prêt ? Ne change rien.
python3 labo.py edl lire      # l'essai complet, environ une minute
python3 labo.py edl sortir    # redémarre un téléphone resté en EDL avec le firehose chargé
```

## Ce que fait `edl lire`
1. Relève sous Android, en root, la somme SHA-256 de trois petites partitions : `abl_a`, `dtbo_a`, `vbmeta_a`.
2. Redémarre en EDL. L'écran devient noir, c'est normal.
3. Charge le firehose en mémoire vive et lit les mêmes partitions.
4. Redémarre Android et compare. Identique au bit près : le firehose est bon **en lecture**.

`edl lire boot_a xbl_a` lit d'autres partitions du profil. Résultats et journal : dossier `edl_<date>` de `LABO_OUT`, sinon le dossier temporaire du système.
Le journal contient le numéro de série du téléphone : ne pas le publier.

## Résultat connu
| Téléphone | Date | Lecture | Écriture |
|---|---|---|---|
| RedMagic 10 Air (NX779J, SM8650) | 29/12/2026 | **bonne**, deux passages complets, 3 partitions sur 3 identiques | jamais essayée |

## Installation
| Pièce | Où | Comment |
|---|---|---|
| `qdl` modifié | `edl/prive/qdl` | `edl/construire.sh` (git, meson, ninja, compilateur C, libusb et libxml2) |
| Firehose du NX779J | `edl/firehose/prog_firehose_NX779J.elf` | fourni, voir « Origine du firehose » |
| Accès USB | `/etc/udev/rules.d/` | `sudo cp edl/60-edl.rules /etc/udev/rules.d/ && sudo udevadm control --reload` |
| Android | | débogage USB, root, `adb` |

### Origine du firehose
`prog_firehose_NX779J.elf` est un **fichier propriétaire de ZTE et Qualcomm**, fourni ici tel quel, sous forme compilée. Nous n'en avons ni le code source ni les droits.
Il circule publiquement : il vient de la « **ZTE Family Toolbox** » 1.2.8, fichier `bin/res/NX779J/devprg`, renommé sans autre changement.
**La licence de ce dépôt ne s'applique pas à lui.** Il est là pour l'interopérabilité et la réparation ; il sera retiré si son ayant droit le demande.
SHA-256 : `66bf38f45843afbd0185baedced44a4d85d6fbd41c683107d70390afc2a12984`. Tout fichier différent est refusé.

## Pourquoi `qdl` est modifié
Le `qdl` d'origine répète la commande `configure` toutes les 0,1 s jusqu'à la réponse. Le firehose ZTE ouvre le stockage à chaque fois et finit par
manquer de place : `NO free handles for xml write`. La boîte à outils ZTE envoie **une** commande, avec `Oem="ZTE"`, et attend.
`qdl_zte.patch` fait de même. qdl est publié par Qualcomm sous licence BSD-3 ; la version exacte est fixée dans `construire.sh`.

## Garanties
- Aucune commande d'écriture ou d'effacement n'existe dans `edl.py`. Après chaque essai, le journal est relu : un ordre d'écriture ferait échouer l'essai.
- Liste fermée de partitions, slot a seulement. Données, `persist`, modem et slot b sont refusés.
- Modèle sans profil ou firehose à la somme différente : refus avant tout redémarrage.
- `qdl`, lui, **sait écrire**. L'employer directement sort de ces garanties.

## En cas de problème
| Ce qu'on voit | Que faire |
|---|---|
| « le PC ne joint pas le téléphone en EDL » | Maintenir **Marche** 20 s, sinon **Marche et Volume +**. Changer de port USB, directement sur le PC. Vu une fois : rebrancher le câble n'a pas suffi. |
| Écran noir après un essai | `labo.py edl sortir`, puis les mêmes touches |
| « accès USB refusé » | Poser la règle udev, puis rebrancher |
| `failed to detect firehose programmer` | `qdl` non modifié, ou firehose d'un autre modèle |
| Retour involontaire en EDL | Ne pas maintenir Volume + et Volume - ensemble en branchant le câble |

## Ajouter un téléphone
Créer `edl/MODELE.json` (valeur de `ro.product.vendor.model`) sur le modèle de `NX779J.json`, avec la somme de **son** firehose.
Comparer d'abord ses certificats à ceux du `xbl` d'origine : un firehose d'un modèle proche peut avoir une autre signature.

## Réparer un téléphone bloqué
Ce n'est pas automatisé, exprès. Avoir d'abord les images d'origine **du même modèle et de la même version**, avec leurs sommes, et n'écrire que la partition fautive.
Ne jamais écrire `xbl`, `tz` ou les données sans être certain que ce sont elles, en panne. L'écriture n'a jamais été essayée ici.

## Essais
`python3 tests/essais.py` : 17 essais EDL, presque tous de refus, sans toucher au téléphone.
