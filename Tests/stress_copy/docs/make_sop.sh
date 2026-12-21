#!/bin/zsh
# make_sop.sh OUT.md : the guide with the last words of the pages and the numbers of the final version
D=${0:A:h}
/usr/bin/python3 -I $D/sop3_patch.py $D/SOP_draft3.md $1 $D/tests_line.txt || exit 1
/usr/bin/python3 -I - $1 <<'PY'
import sys
p = sys.argv[1]; t = open(p, encoding='utf-8').read()
a = '一共一万三千多种出错的位置'
assert t.count(a) == 1
t = t.replace(a, '一共一万两千多种出错的位置')
open(p, 'w', encoding='utf-8').write(t)
PY
