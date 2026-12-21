#!/usr/bin/python3 -I
"""readme2_patch.py README_draft.md NEW CHECKS : the second round of changes to the project's README."""
import re, sys
src, dst, N = sys.argv[1:4]
t = open(src, encoding='utf-8').read()


def r(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a)
    t = t.replace(a, b)


r('先写成 `….rescue_partial`，全对了才改成正式名字；', '先写成 `….exfatdoctor_partial`，全对了才改成正式名字；')
r('''| ├ `JobFiles.swift` | 一次拷贝的记录文件：清单、问题、结果、哪块盘、放在哪里、没拷完的大文件 |
''', '''| ├ `JobFiles.swift`、`ListSample.swift` | 在选的文件夹里找到这块盘以前的拷贝（按盘的编号认，不看名字）；旧版没记编号的，抽一些文件比对；读问题清单 |
| ├ `FinderMarks.swift` | 标签、颜色、注释、隐藏、锁定怎么比、怎么带过去 |
''')
r('''| ├ `MediaCheck.swift` |''', '''| ├ `UntruncSays.swift` | 听懂 untrunc 的输出：读不了、写不了、停在哪里、哪里是空白 |
| ├ `MediaCheck.swift` |''')
r('''| ├ `VideoRepair.swift`、`VideoRepairView.swift` |''', '''| ├ `Steps.swift`、`Model.swift`、`Kept.swift` | 硬盘页的四步走到哪里、还差什么、能不能格式化（`Steps.swift` 只算，不存）；每块盘知道的一切；写在 `硬盘记录/` 里、下次打开接着用的部分。为什么这样定，见 `docs/DESIGN_app_steps.md` |
| ├ `VideoRepair.swift`、`VideoRepairView.swift` |''')
r('''`framecheck.c`（逐帧检查的源代码）、`source/`（编译用的原样源代码包）、`licenses/`（许可全文和编译记录）、`开源组件说明.txt`（随软件发出的中文说明） |''',
  '''`framecheck.c`（逐帧检查的源代码）、`untrunc-exfatdoctor.patch`（对 untrunc 的改动）、`source/`（编译用的源代码包，untrunc 是改过的）、`licenses/`（许可全文和编译记录）、`开源组件说明.txt`（随软件发出的中文说明） |''')
r('''| `scripts/build_video_tools.sh` | 从 FFmpeg 官方源代码包和 untrunc 的 git 仓库编译上面两个小程序（Apple 芯片 + Intel，macOS 13 起） |
''', '''| `scripts/build_video_tools.sh` | 从 FFmpeg 官方源代码包和 untrunc 的 git 仓库（先打上上面的补丁）编译两个小程序（Apple 芯片 + Intel，macOS 13 起） |
''')
r('''| `docs/DESIGN_copy_verify.md` |''', '''| `docs/DESIGN_app_steps.md` | 硬盘页四步的规则和理由（英文）：最后一眼、拷贝是哪个状态的盘、哪些要人看过才算 |
| `docs/DESIGN_copy_verify.md` |''')
r('并把许可全文、原样源代码和编译脚本放进 `Contents/Resources/开源组件/`：untrunc 是 GPL-2.0，发出软件时必须附上它的源代码。',
  '并把许可全文、源代码（untrunc 连同我们的改动）和编译脚本放进 `Contents/Resources/开源组件/`：untrunc 是 GPL-2.0，发出软件时必须附上实际用的源代码，并写明改了什么。')
t, n = re.subn(r'`，\d+ 项应全部通过；工作文件夹要在 APFS 上。', '`，%s 项应全部通过；工作文件夹要在 APFS 上。' % N, t)
assert n == 1, n
open(dst, 'w', encoding='utf-8').write(t)
print('written', dst, len(t))
