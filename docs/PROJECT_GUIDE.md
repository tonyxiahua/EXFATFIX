# exFAT 硬盘医生（ExFAT Doctor）· 工具包说明

把这次大硬盘抢救用到的方法整理成可以重复使用的软件和流程。

- **普通用户**：用 `dist/exFAT硬盘医生-1.4.1.dmg`（或 `.zip`），照 `docs/SOP.md` 做。软件里“帮助 → 使用说明”是同一份内容。
- **技术人员**：下面是项目结构、编译、测试方法，以及抢救时写的各个脚本的索引。

## 1. 要解决的问题

大于 16 TiB 的 exFAT 分区（18 TB 及以上整块格式化成 exFAT 的硬盘），macOS 自带的 exFAT 驱动在 2^44 字节（16 TiB）之后读写**文件夹内容**时，实际用的位置是“正确位置 mod 2^44”。文件内容的读写是对的。后果、症状和处理办法见 `docs/SOP.md`，原理见其附录 A。

软件的原则：**绝不往有问题的盘上写任何东西**。“修复”是指：查清楚 → 拷到另一块盘并逐字节校验 → 把 Mac 看不到的文件从原始设备读出来 → 由用户自己重新格式化。不在原盘上修，因为 macOS 驱动没法改，原地修复风险太大。

## 2. 项目结构

| 路径 | 内容 |
|---|---|
| `Sources/ExFATCore/` | 核心库，全部只读访问被检查的盘 |
| ├ `RawDevice.swift` | 以 `O_RDONLY` 打开 `/dev/rdiskN` 或映像文件，按扇区对齐读取；坏点按 4 KiB 一小块一小块地试，分得清“这里坏了”和“盘断开了” |
| ├ `ExFATVolume.swift` | 引导扇区、FAT、分配位图、大写表 |
| ├ `Directory.swift` | 目录项集合（0x85 / 0xC0 / 0xC1）、校验和、名字哈希 |
| ├ `DiskMap.swift` | 盘分成 48 列，每一列存着多少东西、坏在哪一列（给软件画盘用，体检报告里带着） |
| ├ `Walker.swift` | 同时走两遍目录树：真实视角（= Windows 看到的）和 Mac 视角（目录地址按 2^44 回绕） |
| ├ `Analyzer.swift` | 每个 16 TiB 之后的目录簇在回绕位置上压着什么（文件被写坏 / 未动 / 系统区 / 空闲区…）；只在 Mac 上存在的文件现在的状态 |
| ├ `Checker.swift`、`Report.swift` | 体检：上面两步加占用表核对，输出 JSON 和中文 Markdown 报告 |
| ├ `Copier.swift` | 拷贝：整块盘走两遍，边拷边算 SHA-256，保留修改/创建时间、扩展属性（含 `._` 文件里的）、替身。源盘或目标盘断开就停下来等，接回来先认盘、再接着拷；续传前把已拷的部分和记下的校验值比一遍。速度可在运行中调整 |
| ├ `Destination.swift`、`FileCalls.swift` | 往目标盘写的每一步：先写成 `….exfatdoctor_partial`，全对了才改成正式名字；原来就有的东西改名留着，从不覆盖 |
| ├ `JobFiles.swift`、`ListSample.swift` | 在选的文件夹里找到这块盘以前的拷贝（按盘的编号认，不看名字）；旧版没记编号的，抽一些文件比对；读问题清单 |
| ├ `FinderMarks.swift` | 标签、颜色、注释、隐藏、锁定怎么比、怎么带过去 |
| ├ `Verifier.swift` | 校验：从目标盘重新读一遍拷贝（不用内存里的），与拷贝清单逐个比对 |
| ├ `Extractor.swift` | 读出：按真实视角从原始设备读出 Mac 看不到的文件（含碎片文件、只写了一部分的文件）。`--hidden-only`：不看拷贝的清单，只读 Mac 看不到的（软件在拷贝之前先跑这一段） |
| ├ `UntruncSays.swift` | 听懂 untrunc 的输出：读不了、写不了、停在哪里、哪里是空白 |
| ├ `IndexRebuild.swift`、`IndexRebuildRun.swift` | 重建索引：给截断的 DJI、iPhone 视频找回画面和声音，写一份新索引（untrunc 修不了它们）。三种找法写在第一个文件开头：自带的备用索引、DJI 每一帧前面的记录、ProRes 的 16 KB 边界。画面和声音原样拷过去，不重新编码。只放这段录像自己的画面和声音：后面接着的另一段录像、被清空的地方、认不出来的声音都不放进新文件，而是数出来写进结果（`RebuildReport`）。算不算“修好了”只有一条规则（`hasLoss`、`onlyTail`），页面、命令行和退出代码都用它 |
| ├ `MovieIndex.swift`、`AACFrames.swift` | 读写 MP4 / MOV 的索引（`moov`，以及 iPhone 录制时留在文件里的 `hoov`、`moof`）；在一串字节里切出一段段 AAC 声音 |
| ├ `ClipLook.swift` | 看一眼坏视频：是不是 DJI 或 iPhone 的、画面多大、每秒多少帧（DJI 和 iPhone 的 ProRes 才看得出来；iPhone 的普通视频只看得出有没有备用索引）、有没有备用索引（开头坏了也找）；在它旁边找一段设置一样的参照视频（先找有声音、拿法一样的） |
| ├ `MediaCheck.swift` | 检查文件是否完好：按格式核对视频、照片、录音、文档；“彻底”时逐字节找被抹成 0 的段落和写进文件里的 exFAT 目录项 |
| ├ `TestScene.swift`、`SelfTest.swift`、`SelfTestCopy.swift`、`SelfTestRebuild.swift`、`SampleRecordings.swift` | 自检：自己写出一个 16 TiB 以上的 exFAT 测试盘（APFS 上的稀疏文件，直接读，不装载）和各种坏法的测试文件，跑一遍体检、读出、拷贝（含断开、坏点、写坏、写满、中途停止）、核对、文件检查和修视频，逐项打分。`SampleRecordings.swift` 用现录的几秒画面和声音，排成 DJI 和 iPhone 的文件那样，所以不需要真素材 |
| └ `Pacer.swift`、`Hash.swift`、`Volumes.swift` | 速度控制、SHA-256、列出已装载的盘并判断风险 |
| `Sources/exfat-doctor/` | 命令行工具：`list`、`check`、`copy`、`verify`、`extract`、`media-check`、`clip-info`、`rebuild-index`、`selftest`（用法见 SOP 第 6 节，或直接运行不带参数） |
| `Sources/ExFATDoctorApp/` | SwiftUI 应用，把命令行工具当子进程运行；需要读原始设备时用 macOS 自己的管理员密码框（`osascript … with administrator privileges`）。1.4 照「硬盘医生 新设计」重做：一块盘从头看到尾，一页说一件事，右下角一个蓝按钮。颜色和尺寸见 `design/设计与动效规范.md` 的第一章 |
| ├ `App.swift`、`Shell.swift` | 窗口和菜单（工具、帮助、显示）；侧栏（硬盘，下面三步；两个工具）、右边的“技术细节”、完整的报告、使用说明的窗口 |
| ├ `BigDisk.swift` | 那块盘：48 × 6 格，画出体检、拷贝、核对走到哪，坏在哪，分成几个区；“看看是怎么错的”那段演示。每种画面都有旁白念得出的一句话 |
| ├ `DiskPage.swift`、`DiskWords.swift` | 硬盘的每一页（从状态挑出该显示哪一页、哪些行、哪些按钮）；三步和它们的记号、标题、体检结果里的每一行 |
| ├ `SaveParts.swift`、`JobWords.swift`、`JobViews.swift` | “拷出来”用的：选盘的列表、速度菜单、拷完的通知；拷贝和读出的结果怎么说；问题清单 |
| ├ `Page.swift`、`Palette.swift`、`Design.swift` | 一页的格局（标题、图、行、右下角的按钮）；浅色和深色的颜色、按钮；工具箱那几页用的零件 |
| ├ `Steps.swift`、`Model.swift`、`Kept.swift` | 规则里仍是四步：走到哪里、还差什么、能不能换格式（`Steps.swift` 只算，不存）；每块盘知道的一切；写在 `硬盘记录/` 里、下次打开接着用的部分。为什么这样定，见 `docs/DESIGN_app_steps.md` |
| ├ `VideoPage.swift`、`VideoRepair.swift` | “修视频”：DJI 和 iPhone 的用 `exfat-doctor rebuild-index` 修，别的用 `untrunc`；一种没认出画面、或者修出来的比估计的短得多，就先试一小段，另一种行才给出“换一种修法再试”。修完用 `framecheck` 逐帧检查；只读原视频，修好的另存；视频在 exFAT 盘上时读 5 秒歇 2 秒 |
| ├ `ToolPictures.swift` | 两个工具用的图：胶片（画面 + 目录：正常 / 断掉 / 修好）、一排文件 |
| ├ `MediaCheckPage.swift` | “检查文件”：选文件夹 → 快速 / 彻底 → 结果（分类、表格） |
| ├ `SelfTestPage.swift`、`ToolboxPage.swift` | 菜单“工具”里的两个窗口：自检（考四样，显示每一项的结果）；专家工具箱（读 `Toolbox/tools.json`，按组列出脚本和安全标签，拷贝运行命令，软件不替你运行） |
| ├ `DevHarness.swift` | 给做软件的人：不用点，就能让某一页出现并拍下来（见第 4 节“软件界面”） |
| `VideoTools/` | 软件带的两个视频小程序：`bin/`（untrunc、framecheck，通用版、静态链接 FFmpeg，不依赖别的东西）、`framecheck.c`（逐帧检查的源代码）、`untrunc-exfatdoctor.patch`（对 untrunc 的改动）、`source/`（编译用的源代码包，untrunc 是改过的）、`licenses/`（许可全文和编译记录）、`开源组件说明.txt`（随软件发出的中文说明） |
| `scripts/build_video_tools.sh` | 从 FFmpeg 官方源代码包和 untrunc 的 git 仓库（先打上上面的补丁）编译两个小程序（Apple 芯片 + Intel，macOS 13 起） |
| `Tests/fixtures/make_test_image.py` | 在 16 TiB+ 的稀疏映像里造出各种受损情况，并给体检报告、读出结果打分 |
| `Tests/fixtures/copy_test.py` | 拷贝、中断续传、扩展属性、跳过清单、故意改坏后校验能否发现 |
| `Tests/fixtures/video_tools_test.py` | 用真实视频的截短副本测试 untrunc、重建索引和 framecheck |
| `Toolbox/` | 专家工具箱：抢救时写的 112 个脚本（`scripts/`）、中文目录 `工具索引.md`、给软件读的 `tools.json`、例子 `examples/`。打包时和 `Tests/fixtures/` 的测试脚本一起放进软件的 `Contents/Resources/Toolbox/` |
| `docs/SOP.md` | 中文修复 SOP |
| `docs/DESIGN_app_steps.md` | 硬盘页四步的规则和理由（英文）：最后一眼、拷贝是哪个状态的盘、哪些要人看过才算 |
| `docs/DESIGN_copy_verify.md` | 拷贝、校验、体检、读出的规则和理由（英文）：什么算“拷好了”，断开、坏点、同名、续传各怎么处理。改这几部分的代码之前先读它 |
| `scripts/build_app.sh` | 编译通用版（Apple 芯片 + Intel）、组装 .app（带上视频小程序和专家工具箱）、签名、做 .zip 和 .dmg |
| `scripts/make_icon.swift`、`scripts/md2html.py` | 画图标；把 SOP 转成软件里显示的网页 |
| `dist/` | 打包好的软件；`dist/older/` 是以前的版本（重新打包时旧的移到这里，不删除） |

## 3. 编译和打包

需要 Xcode（或命令行工具）里的 Swift 5.10 以上，macOS 13 以上。

```
cd ExFATDoctor
swift build                      # 开发版
scripts/build_app.sh             # 正式版 → dist/
```

正式版要用到 `VideoTools/bin/` 里的两个视频小程序。它们已经编好放在那里；要重新编（换 FFmpeg 或 untrunc 的版本）时：

```
scripts/build_video_tools.sh ffmpeg-8.1.4.tar.xz untrunc的git仓库
```

FFmpeg 只编译解码、解析和读取文件的部分（LGPL，不含 GPL 部分，不用外部库，Intel 版没有汇编优化），静态链接进两个小程序。`build_app.sh` 会把它们放进软件的 `Contents/MacOS/`，并把许可全文、源代码（untrunc 连同我们的改动）和编译脚本放进 `Contents/Resources/开源组件/`：untrunc 是 GPL-2.0，发出软件时必须附上实际用的源代码，并写明改了什么。软件因此大了约 65 MB。

打包出来的软件是“临时签名”（没有付费的 Apple 开发者账号）：别的 Mac 第一次打开时，要在“系统设置 → 隐私与安全性”里点“仍要打开”。有 Developer ID 的话，改用它签名并公证（`xcrun notarytool`）就不需要这一步。

## 4. 测试

**自检**（最快，不装载任何东西、不用 sudo）：`exfat-doctor selftest --work 一个空文件夹 --json 结果.json`，386 项应全部通过；工作文件夹要在 APFS 上。软件里的“自检”页运行的就是它。下面是更完整的测试。

**体检和读出**（不用装载任何东西）：

```
python3 -c "open('t.img','wb').truncate((1<<44)+(64<<30))"        # 稀疏文件，APFS 上实际只占几百 MB
hdiutil attach -nomount -noautofsck -imagekey diskimage-class=CRawDiskImage t.img     # → /dev/diskN
diskutil info /dev/diskN          # 先确认 diskN 真的是这个映像（Disk Image、大小一致）再往下做
newfs_exfat -R -b 262144 -v T16 /dev/rdiskN
hdiutil detach /dev/diskN
python3 Tests/fixtures/make_test_image.py build t.img --mode sim --expected expected.json
hdiutil attach -nomount -noautofsck -imagekey diskimage-class=CRawDiskImage t.img
exfat-doctor check /dev/rdiskN --json r.json --md r.md
python3 Tests/fixtures/make_test_image.py score-report r.json expected.json         # 39/39
exfat-doctor extract /dev/rdiskN out --log out_log
python3 Tests/fixtures/make_test_image.py score-extract out expected.json           # 15/15
```

**拷贝和校验**：`python3 Tests/fixtures/copy_test.py <exfat-doctor 的路径> <一个空的工作文件夹>`，结果应为 0 failed。

**修视频**：`EXFATDOCTOR_CLI=编好的exfat-doctor python3 -I Tests/fixtures/video_tools_test.py VideoTools/bin 测试清单.json 一个空的工作文件夹`（用软件里的小程序测时不用设 `EXFATDOCTOR_CLI`，第一个参数写 `exFAT硬盘医生.app/Contents/MacOS`）。测试清单写明用哪些真实视频（格式见脚本开头），它放在素材旁边、不放进项目；脚本只读这些视频，所有副本和结果都写到工作文件夹。结果应为 `ALL EXPECTATIONS MET`。

**软件界面**：设置环境变量 `EXFATDOCTOR_SNAPSHOT=文件夹` 运行软件，它会自动截图后退出，不用人点（其它变量见 `Sources/ExFATDoctorApp/DevHarness.swift` 开头）。没设这个变量时这段代码不起作用。`design/new_ui_screens/tools/shoot_pages.sh 软件 文件夹` 把硬盘的 45 种画面各拍一遍，`shoot_tools.sh` 拍修视频、检查文件、自检和工具箱干活时的样子，都是浅色深色各一张；盘是编出来的，不读任何真的盘。拍的时候屏幕不能锁着。`contrast.sh` 量每一对颜色的对比。1.4 的图在 `design/new_ui_screens/` 里。

**专家工具箱**：在项目文件夹里运行 `python3 -I -B Toolbox/scripts/rescue_paths.py`，列出当前设置、有风险的盘和找到的小程序；测试脚本见 `Toolbox/工具索引.md` 的“测试”一组。

**把每一步都弄坏的测试**（改过拷贝、校验、体检、读出的代码之后要跑）：不在项目里，在 `<工作盘>/_rescue_work/logs/copier_fix_1211/fix2/mine/`，每个脚本开头有说明。`sweeps.sh`：让每一次读、列、写轮流出错；`machine/`：随机地改、拔、杀掉程序，再由另一个独立写的程序核对；`t_cases/new/`：一个个写好的场景；`pytests/`：Python 版拷贝工具（`Toolbox/scripts/rescue_copy.py`）的 147 个场景；`outage/real_sw.py`：拷贝中途真的把磁盘映像拔掉；`outage/rehearse.py`：拿真实的文件夹拷一遍，和以前的校验值比；`app/pages/`：1.3 的硬盘页的场景。1.4 的在 `/Volumes/Rescue/_rescue_work/logs/newui_v14/pages/scripts/`：`all.sh 文件夹` 编好测试，把 200 多个场景各走一遍（拔盘、改名、退出再打开、拒绝输密码……都是假的盘），也对每一页查几条规矩：标题不能说得比知道的多，一页只有一个蓝按钮，拷完以后能再试、能换地方。`walks.sh 文件夹 1 400`：随机乱点 400 次（拔盘、改名、抹盘、写满、读坏、关掉软件……），每一步都拿页面上的话和盘上真有的文件对一遍。`story/`：在真的窗口里用鼠标从头点到尾：`build.sh 项目 文件夹` 编一份带测试代码的软件，`story.sh` 照剧本点（`whole.txt` 从体检点到换格式；`list.txt` 问题清单；`hollow.txt`、`closed.txt` 打不开的文件夹）。盘是编出来的，密码由替身回答；点的时候窗口会出现在屏幕上。

**还没做的**：请人用真的坏盘把软件从头点到尾（输密码的窗口也在内）。用真实的 macOS exFAT 驱动在测试映像上复现（`--mode live`：装载映像，让 Mac 自己在 16 TiB 之后建文件夹，再体检）。做的时候不要接着别的大 exFAT 盘：所有 exFAT 盘用的是同一个系统进程。

## 5. 抢救时写的脚本（`<工作盘>/_rescue_work/tools/`）

这些是这次抢救现场写的 Python 脚本，开头写死了这次的路径（`/Volumes/<工作盘>`、`/Volumes/<原盘>`、设备号、日志位置）。它们对原盘都是只读的；写东西的只写到另一块盘（镜像、日志、报告）。

**整理过、能用在别的盘上的副本在 `Toolbox/scripts/`**（软件里的“专家工具箱”）：路径换成了环境变量（`EXFAT_SOURCE`、`EXFAT_DEVICE`、`RESCUE_DEST` 等，见 `rescue_paths.py`）；坏盘和任何大于 16 TiB 的 exFAT 盘一律不写；会挪动文件的都要加 `--apply` 才真的动；`lacie_backup.sh` 换成了通用的 `backup_volume.sh`；只属于这次抢救的个案信息（盘名、文件名、文件夹）都拿掉了，需要时写进 `$RESCUE_WORK/case_notes.json` 等文件（格式见 `Toolbox/examples/`）。整理用的脚本不放在项目里，因为它要列出需要拿掉的个人信息。

exFAT 硬盘医生把其中通用的部分重写成了正式版本：

| 脚本 | 在软件里对应 |
|---|---|
| `exfat_raw.py`、`dualwalk.py`、`analyze_dualwalk2.py`、`wrap_check.py`、`vol_summary.py` | `check`（体检） |
| `rescue_copy.py`、`verify_copy.py` | `copy`、`verify` |
| `raw_extract.py`、`spotcheck.py` | `extract`（读出）及其校验 |
| `decode_check.py`、`test_untrunc.py` | “修视频”页（`framecheck`、`untrunc`，不再需要 Homebrew 的 ffmpeg） |
| `rebuild_index.py`、`apply_rebuild.py` 和 `mp4lib.py` 里用到的部分 | 同一页的另一种修法（`rebuild-index`）；批量修仍用脚本 |
| `check_media.py` | “检查文件”页（`media-check`） |

其余脚本处理的是“已经被修复工具破坏之后”的进阶恢复，软件里没有，按用途分组：

| 用途 | 脚本 |
|---|---|
| 只读诊断 | `inventory.py`（readdir + lstat 清点）、`probe_bad.py`（Mac 打不开的文件夹在盘上实际是什么）、`neighbors.py`、`clustermap.py`、`headscan.py`、`free_survey.py`、`deleted_scan.py`（被删除的目录项）、`zero_groups.py`、`analyze_dualwalk.py` |
| 拷贝辅助 | `after_copy.sh`（拷完接着跑校验）、`check_media.py`（MP4/MOV/CR3/HEIC/JPEG 结构检查）、`lacie_backup.sh`（这次整盘备份专用；工具箱里换成通用的 `backup_volume.sh`） |
| 空闲区恢复 | `carvelib.py`、`carve_free.py`（按文件特征从空闲区切出文件）、`restore_names.py`、`restore2.py`、`restore_counter.py`、`counter_check.py`、`counter_fix.py`（用相机计数器对回 0 字节照片）、`recon_from_raw.py`、`tar_scan.py`、`photo_heads.py`、`photo_tail.py`、`zero_pieces_survey.py`、`zero_pieces_back.py`、`end_time_match.py`、`assemble.py`、`ghost_match.py`、`ghost_neighbors.py`、`organize_unnamed.py`、`place_unnamed.py`、`place_identified.py`、`unnamed_restore.py`、`carved_retire.py`、`rr_cleanup.py` |
| 被截断的视频 | `mp4lib.py`、`cut_candidates.py`、`cut_check.py`、`complete_cut.py`、`cut_status.py`、`tail_probe.py`、`tail_search.py`、`tail_complete.py`、`tail_complete2.py`、`tail_partial.py`、`shared_complete.py`、`moov_match.py`、`gap_fill.py`、`end_complete.py`、`rebuild_index.py`、`apply_rebuild.py`（DJI / iPhone ProRes 重建索引）、`atomos_rebuild.py`、`avc_rebuild.py`、`trim_at.py`、`trim_index.py`、`trim_playable.py`、`place_playable.py`、`freeze_frames.py`、`aacsplit`（C 源码在 `csrc/`） |
| RED 素材 | `r3d_stitch.py`、`r3d_bridge.py`、`r3d_finish.py`、`r3d_verify.py`、`place_finished_r3d.py`、`r3dne_complete.py`、`r3dne_verify.py`（Nikon R3D NE） |
| 逐帧 / 逐样本检查 | `decode_check.py`（ffmpeg 从头解到尾）、`sample_check.py`、`sample_check_batch.py`、`prores_check.py`、`wav_check.py`、`unchecked_videos.py` |
| Spotlight 索引取证 | `spotlight_unpack.py`、`psid_tree.py`（从 Spotlight 索引副本里找回原来的路径和文件名） |
| 放回镜像、出报告 | `merge_restored.py`、`merge_skiplist.py`、`merge_snapshot.py`、`mergelog.py`、`find_copies.py`、`check_copies.py`、`use_copies.py`、`copy_back.py`、`mirror_index.py`、`report_rebuild.py`、`zero_status.py`、`write_unrecoverable_notes.py`、`prewipe_check.py` |
| 重复文件 | `dupes_find.py`、`dupes_verify.py`、`dupes_safe.py`、`dupes_safe_check.py`、`dupes_safe_report.py`、`dupes_stage.py`、`dupes_report.py` |
| 自测 | `test_carve_free.py`、`test_guards.py`、`test_carvelib.py`、`test_rebuild.py`、`test_untrunc.py` |

每个脚本开头都有说明（做什么、读什么、写到哪里），中文的分组和说明见 `Toolbox/工具索引.md`。原始文件夹里的 `*.bak_vN` 是修改前的旧版本（没有放进工具箱）。

## 6. 教训（简要）

1. 大于 16 TiB 的分区不要在 Mac 上用 exFAT。只在 Mac 上用就格式化成 APFS 或 Mac OS 扩展；需要和 Windows 共用时，分成两个都小于 16 TiB 的 exFAT 分区。
2. 出问题后第一件事是停止写入，第二件事是整盘只读拷贝。不要先跑任何“修复”：修复工具看不到只存在于 Mac 上的文件，会把它们占的空间当垃圾释放。
3. 拷贝要能续传、要记录每个文件的 SHA-256，拷完要重新读一遍校验，不能只看“拷贝完成”。校验值只能来自**真正从源盘读到的字节**：1.2.1 和更早的版本里，源盘在大文件中间断开时，续传从目标盘补算校验值，把一段空白也算了进去，结果写着“好”。
4. 测试要把“最不巧的时候”试遍：在每一步上断开、报错、杀掉程序、断电，再看结果有没有说假话。上面那个毛病，普通的测试跑多少遍都碰不到。
5. 抢救的每一步都只读原盘、写到另一块盘，并且留下记录，这样任何一步都能重来或者核对。
