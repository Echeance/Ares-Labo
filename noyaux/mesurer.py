# mesurer.py <étiquette> [passages] : banc complet sur le noyau en marche -> resultats/<étiquette>.json
import subprocess,sys,json,re,statistics as st,os,time
H=os.path.dirname(os.path.abspath(__file__)); n=sys.argv[1]; k=sys.argv[2] if len(sys.argv)>2 else '3'
sh=lambda c:subprocess.run(['adb','shell',c],capture_output=True,text=True).stdout
subprocess.run(['adb','push',H+'/noyau',H+'/tel.sh','/data/local/tmp/'],capture_output=True)
d={}
for l in sh(f"su -c 'chmod 755 /data/local/tmp/noyau; sh /data/local/tmp/tel.sh {k}'").splitlines():
    p=l.split()
    if len(p)==2 and re.fullmatch(r'-?[\d.]+',p[1]): d.setdefault(p[0],[]).append(float(p[1]))
r={a:round(st.median(v),2) for a,v in d.items()}
f=subprocess.run([sys.executable,H+'/fluide.py'],capture_output=True,text=True).stdout
for l in f.splitlines():
    m=re.match(r"(.{22}) (\{.*\})",l)
    if m:
        x=eval(m[2],{}); r['fluide '+m[1].strip()]=[x['n'],x['jank'],x['p50'],x['p90'],x['p99']]
r['noyau']=sh('uname -r').strip(); os.makedirs(H+'/resultats',exist_ok=True); json.dump(dict(mediane=r,brut=d),open(f'{H}/resultats/{n}.json','w'),ensure_ascii=False,indent=1); print(json.dumps(r,ensure_ascii=False,indent=0))
