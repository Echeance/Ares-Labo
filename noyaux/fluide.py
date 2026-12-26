# fluide.py : geste identique par scène, images en retard d'après gfxinfo framestats (ms au-delà de l'échéance)
import subprocess,sys,time,re
def sh(c): return subprocess.run(['adb','shell',c],capture_output=True,text=True).stdout
def stats(p):
    o=sh(f'dumpsys gfxinfo {p}'); g=lambda k:(re.search(k+r': (\d+)',o) or [0,'?'])[1]
    j=re.search(r'Janky frames: (\d+) \(([\d.]+)%\)',o); return dict(n=g('Total frames rendered'),jank=j and j[2],p50=g('50th percentile'),p90=g('90th percentile'),p95=g('95th percentile'),p99=g('99th percentile'),vsync=g('Number Missed Vsync'),ui=g('Number Slow UI thread'),draw=g('Number Slow issue draw commands'),late=g('Number Frame deadline missed'),gpu90=g('90th gpu percentile'))
def scene(nom,p,avant,geste,n=6):
    sh(avant); time.sleep(1.5); sh(f'dumpsys gfxinfo {p} reset >/dev/null'); sh(';'.join([geste]*n)); time.sleep(.4); print(f'{nom:22}',stats(p),flush=True)
UP='input swipe 600 1900 600 700 160; sleep 0.45; input swipe 600 700 600 1900 160; sleep 0.45'
H='input keyevent HOME; sleep 0.6'
S='com.android.settings'; L='com.android.launcher3'
scene('Réglages, défiler',S,f'{H}; am start -a android.settings.SETTINGS >/dev/null',UP,4)
scene('Volet','com.android.systemui',H,'cmd statusbar expand-notifications; sleep 0.55; cmd statusbar collapse; sleep 0.55',5)
scene('Accueil vers appli',L,H,'am start -a android.settings.SETTINGS >/dev/null; sleep 0.7; input keyevent HOME; sleep 0.7',4)
scene('Récentes',L,H,'input keyevent APP_SWITCH; sleep 0.7; input keyevent HOME; sleep 0.7',4)
