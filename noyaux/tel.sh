# tel.sh <passages> : mesures côté téléphone, lignes « nom valeur »
cd /data/local/tmp
for i in $(seq $1); do ./noyau | awk '{print $1,$2}'; done
for a in com.android.settings/.Settings com.google.android.apps.messaging/.ui.ConversationListActivity com.android.vending/.AssetBrowserActivity; do for i in 1 2 3 4; do echo "lancement_${a%%/*} $(am start -W -S -n $a | awk '/TotalTime/{print $2}')"; input keyevent HOME; sleep .7; done; done
for i in 1 2 3; do sync; echo 3 > /proc/sys/vm/drop_caches; dd if=/dev/zero of=io.bin bs=1M count=384 conv=fsync 2>&1 | awk '/copied/{for(i=1;i<=NF;i++)if($i=="s,"||$i=="s")print "ecriture_Mo_s",384*1.048576/$(i-1)}' ; echo 3 > /proc/sys/vm/drop_caches; dd if=io.bin of=/dev/null bs=1M 2>&1 | awk '/copied/{for(i=1;i<=NF;i++)if($i=="s,"||$i=="s")print "lecture_Mo_s",384*1.048576/$(i-1)}'; done; rm -f io.bin
echo "temp $(cat /sys/class/power_supply/battery/temp)"
echo "erreurs_noyau $(dmesg | grep -v 'Unprivileged eBPF\|fsck.f2fs' | grep -cE 'WARNING:|BUG:|Oops|Unable to handle|Internal error|rcu.*stall')"
