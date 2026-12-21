import os
os.environ['EXES'] = 'x'; os.environ['SEED'] = '4'
src = open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv/tests/fuzz3.py').read().split('stat = {}; keep = []')[0]
exec(src)
for i in (16, 23, 37, 51, 57, 122, 47, 96, 134, 195, 213, 230, 14, 53, 78, 143, 179, 192): say(i, mutate(random.Random(4 * 1000003 + i))[1])
