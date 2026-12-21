# 新界面（1.4）的页面测试（未整理）

不开窗口，直接拿 `Steps.swift` 的规则和页面的状态机跑：260 多个场景、随机走动、一块假盘（`vdisk.py`、`vm.c`）。
改 `Steps.swift` 或“什么时候说可以换格式”之后要跑。

路径已经换成环境变量，见 [`../README.md`](../README.md)。用法：`scripts/all.sh /Volumes/某块盘/输出文件夹 [场景…]`；`scripts/walks.sh` 跑随机走动。`vm.dylib` 由 `build.sh` 从 `vm.c` 编出来。
