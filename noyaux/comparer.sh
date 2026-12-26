#!/bin/bash
# comparer.sh : démarre chaque noyau deux fois (ordre inversé au 2e tour), mesure, puis remet le choix de départ.
# Aucune partition écrite : seul le fichier « choice » du sélecteur change. Un noyau qui échoue est désélectionné par le sélecteur.
cd "$(dirname "$0")"; K=/run/media/echeance/HDD/Developpement-HDD/RM10Air/NX779J_crDroid_kitchen; A=/mnt/ares_kernels/ares
V73=7.3.6-4k-g503324c970ce-v3; V618=6.18.70-4k-g0293d2c2dcd4
s() { adb shell "su -c '$1'" | tr -d '\r'; }
choisir() { if [ -z "$1" ]; then s "rm -f $A/choice; sync"; else s "echo $1 > $A/.c && chown system:system $A/.c && chmod 600 $A/.c && mv $A/.c $A/choice; sync"; fi; }
demarrer() { # id, début attendu de uname
    choisir "$1"; adb reboot; sleep 15; timeout 200 adb wait-for-device || return 1
    for i in $(seq 90); do [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && break; sleep 2; done
    sleep 12; bash $K/scripts/deverrouiller.sh || return 1
    case "$(adb shell uname -r)" in $2*) ;; *) echo "noyau inattendu : $(adb shell uname -r)"; return 1;; esac
    sleep 75; adb shell 'input keyevent KEYCODE_WAKEUP; input keyevent HOME'; }
fin() { choisir $V73; echo "choix remis : $(s "cat $A/choice")"; }
trap fin EXIT
for t in "73a $V73 7.3" "618a $V618 6.18" "61a - 6.1" "61b - 6.1" "618b $V618 6.18" "73b $V73 7.3"; do
    set -- $t; id=$2; [ $id = - ] && id=
    echo "$(date +%T) $1"; demarrer "$id" $3 || { echo "ARRÊT à $1"; exit 1; }
    python3 mesurer.py $1 3 > /dev/null; echo "$(date +%T) $1 fini : $(adb shell uname -r)"
done
