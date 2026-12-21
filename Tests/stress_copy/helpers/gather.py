# gather.py [do] : puts everything that only my tests left on Rescue into ONE folder that the user can delete in Finder; nothing is deleted.
# The way back is written down in "从哪里来.tsv" (old place, new place).
import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
import os, sys, glob
T = (_EXFAT_STRESS_OLD); G = (_EXFAT_WORK + '/可以删的测试文件_20261212'); do = sys.argv[1:] == ['do']
whole = '''audit audit2 bs1 cache_cost experiments images names_probe new outage_behaviour probe_swift py_stop_155026 scratch_moved snap1 snap2
real_apfs1 real_final_APFS real_final_HFS+ real_hfs1 real_old1 run_new1 run_new2 run_new3 run_new4 run_new5 run_old1 run_sw_1 run_sw_2 run_sw_3 rx_new1 rx_old1
fix2/extract/old_scratch fix2/extract/aside_apfs.sparseimage fix2/structure/mut fix2/structure/run fix2/structure/run_dc fix2/structure/run_rc fix2/structure/run_review
fix2/structure/perf_3000_100.vimg fix2/structure/perf_300_1000.vimg fix3/app/pages/runs fix3/app/check/pages/runs fix3/app/pages/try1
fix2/mine/outage/runs fix2/mine/pack_trial fix2/mine/ck fix2/mine/st fix2/mine/rv/t fix2/mine/rv/fuzz fix2/mine/rv/out fix2/mine/video/work fix2/mine/video/work264 fix2/mine/app/pages/runs
fix2/mine/out_rest4 fix2/mine/out_rest5 fix2/mine/out_rest_17r fix2/mine/machine/out fix2/mine/machine/out_try1 fix2/mine/machine/out_try2 fix2/mine/mac/t fix2/mine/t_cases/out fix2/python/runs'''.split()
whole += ['fix2/mine/merge/' + n for n in '''app1 app2 app3 aside dry1 dry2 dry2_aside dry3 dry3_aside dry4 dry5 dry6 dry7 mg_18_aside pre10 pre10_aside pre10_first pre10_first_aside pre9 pre9_aside
try1 try2 try3 try4 try5 try5a try6 try7 try8 try8_a try8_a_aside try8_aside try8_broken try8c try8d try8e try8f try9 try9_aside'''.split()]
tests = T + '/fix2/extract/tests'                       # scripts stay, the folders with runs go
whole += ['fix2/extract/tests/' + n for n in (os.listdir(tests) if os.path.isdir(tests) else []) if os.path.isdir(tests + '/' + n) and n not in ('scripts', 'own', 'review')]
back = ['audit2/cases/fault', 'audit2/review/tests']    # what the tests worth keeping need
rows = []
for r in whole:
    a, b = T + '/' + r, G + '/' + r
    if not os.path.lexists(a): print('not there:', r); continue
    rows.append((a, b))
    if do: os.makedirs(os.path.dirname(b), exist_ok=True); assert not os.path.lexists(b), b; os.rename(a, b)
for r in back:
    a, b = G + '/' + r, T + '/' + r
    if do and os.path.lexists(a): os.makedirs(os.path.dirname(b), exist_ok=True); os.rename(a, b)
if do:
    with open(G + '/从哪里来.tsv', 'a', encoding='utf-8') as f: f.writelines('%s\t%s\n' % r for r in rows)
print(len(rows), 'moved' if do else 'would be moved')
