#!/usr/bin/python3 -I
"""report_patch.py REPORT NEW : the report about LaCie, after both copying tools were repaired (1.2.2)"""
import sys
t = open(sys.argv[1], encoding='utf-8').read()
def r(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a); t = t.replace(a, b)
r('''- 拷回去大约要一天半到两天，核对再要大约一天。

- 拷回去之前，先修好拷贝工具（见下面）。
''', '''- 拷回去大约要一天半到两天，核对再要大约一天。
- 用修好的拷贝工具拷（12-12 修好，见下面）。抹好以后告诉我，我来拷、来核对。
''')
i = t.index('## 顺便发现：拷贝工具有一个漏洞'); j = t.index('## 记录位置')
t = t[:i] + '''## 顺便发现：拷贝工具有一个漏洞（12-12 已修好）

拷大文件时，如果源盘中途断开、接上后再接着拷，拷出来的文件中间会有一段是空的，工具却报「OK」，核对也发现不了。读到坏块以后按「停止」再继续，也会这样。

- **这次的备份没有受影响。** 整个过程没有断开过，也没有续拷过。12 月 2 日到 3 日把 Expansion 拷到 Rescue 的那一次也一样。两次的坏块都是 0。
- 两个工具都修好了：「exFAT 硬盘医生」1.2.2 和脚本 `rescue_copy.py`。顺着它还找出并修好了同一类的其他毛病：说「好了」，其实没好。
- **以前用旧版拷过、中途断开过的**：用新版对着原来的目标文件夹再拷一次。它会找出可能有空洞的大文件，重新拷、重新核对；没问题的跳过。

''' + t[j:]
r('''- 拷贝漏洞的试验：`_rescue_work/logs/copier_resume_test_1211/`
''', '''- 拷贝漏洞的试验：`_rescue_work/logs/copier_resume_test_1211/`；修复和测试：`_rescue_work/logs/copier_fix_1211/`
''')
open(sys.argv[2], 'w', encoding='utf-8').write(t)
print('written')
