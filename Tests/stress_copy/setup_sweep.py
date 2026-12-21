import os,glob,re
T='/Volumes/Rescue/_rescue_work/logs/copier_fix_1211'
A=T+'/audit2/cases/sweep'; B=T+'/fix2/mine/t_cases/sweep'
os.makedirs(B,exist_ok=True)
def conv(t):
    return t.replace('logs/copier_fix_1211/audit2/cases','logs/copier_fix_1211/fix2/mine/t_cases').replace('scratchpad/cases','scratchpad/me_cases')
for p in glob.glob(A+'/*.py'):
    open(B+'/'+os.path.basename(p),'w').write(conv(open(p).read()))
print(sorted(os.listdir(B)))
