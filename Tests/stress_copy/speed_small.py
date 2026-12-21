import os,subprocess,sys,time,random
base=sys.argv[1]; n=int(sys.argv[2]); bins=sys.argv[3:]
src=base+'/src'
if not os.path.isdir(src):
    R=random.Random(1)
    for i in range(n):
        d='%s/D%03d'%(src,i//50); os.makedirs(d,exist_ok=True)
        with open('%s/c%05d.txt'%(d,i),'wb') as f: f.write(R.randbytes(3000))
for rnd in range(2):
    for b in bins:
        name=os.path.basename(os.path.dirname(b)) if os.path.basename(b)=='exfat-doctor' else os.path.basename(b)
        k=0
        while os.path.exists('%s/%s_%d'%(base,name,k)): k+=1
        W='%s/%s_%d'%(base,name,k); os.makedirs(W)
        for what,args in (('copy',['copy',src,W+'/dst','--log',W+'/log']),('again',['copy',src,W+'/dst','--log',W+'/log']),('verify',['verify',W+'/dst','--log',W+'/log'])):
            t=time.time(); r=subprocess.run(['/usr/bin/time','-l',b]+args,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            e=r.stderr.decode(errors='replace'); rss=[l.split()[0] for l in e.split('\n') if 'maximum resident' in l]; cpu=[l for l in e.split('\n') if 'real' in l]
            print(name,k,what,'rc',r.returncode,'%.1f s'%(time.time()-t),cpu[0].strip() if cpu else '', 'rss %.0f MB'%(int(rss[0])/1e6) if rss else '',flush=True)
