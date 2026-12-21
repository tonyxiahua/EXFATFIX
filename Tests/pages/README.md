# 新界面（1.4）的页面测试（未整理）

不开窗口，直接拿 `Steps.swift` 的规则和页面的状态机跑：260 多个场景、随机走动、一块假盘（`vdisk.py`、`vm.c`）。
改 `Steps.swift` 或“什么时候说可以换格式”之后要跑。

**原样搬来，没有整理。** 路径写死在原作者的工作盘上（`/Volumes/Rescue/_rescue_work/logs/newui_v14/pages`）。`scripts/build.sh` 编译，`scripts/all.sh` 跑场景，`scripts/walks.sh` 跑随机走动。`vm.dylib` 没放，由 `vm.c` 编出来。
