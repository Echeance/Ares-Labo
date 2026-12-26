# options.py : A/B/A/B des options expérimentales sans redémarrage : images en retard et ouverture à froid. Remet tout.
import subprocess,json,statistics as st,sys,re
sh=lambda c:subprocess.run(['adb','shell',c],capture_output=True,text=True).stdout.strip()
su=lambda c:sh(f"su -c '{c}'")
A='com.android.settings'
def defile():
    sh(f'am force-stop {A}; am start -W -a android.settings.SETTINGS >/dev/null; sleep 0.8; dumpsys gfxinfo {A} reset >/dev/null')
    sh('for i in 1 2 3 4 5; do input swipe 550 1900 550 500 120; sleep .35; input swipe 550 700 550 2000 120; sleep .35; done')
    g=sh(f'dumpsys gfxinfo {A}'); f=lambda r:float(re.search(r,g)[1])
    return dict(images=f(r'Total frames rendered: (\d+)'),retard=f(r'Janky frames: \d+ \(([\d.]+)'),p90=f(r'90th percentile: (\d+)'),p99=f(r'99th percentile: (\d+)'))
def ouvrir():
    v=[]
    for _ in range(5):
        v.append(int(re.search(r'TotalTime: (\d+)',sh(f'am force-stop {A}; sleep .4; am start -W -a android.settings.SETTINGS'))[1])); sh('input keyevent HOME; sleep .5')
    return dict(ouverture_ms=st.median(v))
O=[('rt_input_scroll','1',defile),('rt_last_look','9',defile),('rt_last_look','13',defile),('snap_cold','1',ouvrir),('launcher_blur','30',None)]
for k,v,f in O:
    if not f: continue
    p='persist.sys.qvymir.'+k; o=sh('getprop '+p); r={'0':[],v:[]}
    try:
        for x in ('0',v,v,'0'): su(f'setprop {p} {x}'); r[x].append(f())
    finally: su(f'setprop {p} "{o}"')
    for x in r: print(k,x,{c:round(st.mean(d[c] for d in r[x]),2) for c in r[x][0]},flush=True)
