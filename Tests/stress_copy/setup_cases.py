import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os,glob
T=(_EXFAT_STRESS_OLD)
A=T+'/audit2/cases'; B=T+'/fix2/mine/t_cases'
S=(_EXFAT_TEST_SCRATCH)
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
