import os,glob
T='/Volumes/Rescue/_rescue_work/logs/copier_fix_1211'
A=T+'/audit2/cases'; B=T+'/fix2/mine/t_cases'
S='/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad'
def conv(t):
    t=t.replace('logs/copier_fix_1211/audit2/cases/fault','@FAULT@').replace('logs/copier_fix_1211/audit2/cases','logs/copier_fix_1211/fix2/mine/t_cases').replace('@FAULT@','logs/copier_fix_1211/audit2/cases/fault')
    t=t.replace('scratchpad/cases','scratchpad/me_cases')
    return t
c=conv(open(A+'/c.py').read()).replace("LIB = BASE + '/fault/libfx.dylib'","LIB = '%s/fault/libfx.dylib'"%A)
open(B+'/c.py','w').write(c)
n=0
for p in glob.glob(A+'/new/*.py'):
    open(B+'/new/'+os.path.basename(p),'w').write(conv(open(p).read())); n+=1
os.makedirs(S+'/me_cases/new',exist_ok=True)
print(n); print(open(B+'/c.py').read()[:900])
