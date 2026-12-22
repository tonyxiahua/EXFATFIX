# EXFATFIX · exFAT 硬盘医生

**大于 16 TiB（17.59 TB）的 exFAT 硬盘，在 Mac 上会悄悄丢文件夹、压坏文件。** 这个项目查清了原因，并把一次真实抢救（22 TB 和 18 TB 两块盘）用到的方法做成了可以重复使用的软件。

> 你有一块 18 TB 或更大、整块格式化成 exFAT 的硬盘，并且在 Mac 上用？
> **先别再往里存东西。** 打开看、往外拷都可以；不要改名、移动、删除，不要运行“急救”，不要清它的废纸篓。然后读 [`docs/SOP.md`](docs/SOP.md)。

## 问题是什么

macOS 自带的 exFAT 驱动读写**文件夹内容**时，位置一旦超过 2^44 字节（16 TiB），实际用的是“正确位置 − 16 TiB”。文件内容的读写是对的。

所以盘写到 16 TiB 之后：

- 新建的文件夹其实没写到该写的地方，之后打不开（“访达”报错 −50）；
- 它的目录数据写到了盘的前部，把那里的文件压坏一小块；
- exFAT 没有日志，系统的修复工具会照着错的视角去“修”，越修越坏。

## 这里有什么

| | |
|---|---|
| **exFAT 硬盘医生**（Mac 应用） | 三步：体检 → 拷出来 → 换格式。另有两个工具：修截断的视频、检查文件是否完好 |
| **`exfat-doctor`**（命令行） | `list` `check` `copy` `verify` `extract` `media-check` `clip-info` `rebuild-index` `selftest` |
| **专家工具箱** `Toolbox/` | 抢救现场用过的 112 个脚本，整理成能用在别的盘上的版本，目录见 `Toolbox/工具索引.md` |
| **SOP** `docs/SOP.md` | 给普通用户的中文流程，附原理 |

原则只有一条：**绝不往有问题的盘上写任何东西。**

## 现在的状态

| 分支 | 版本 | 说明 |
|---|---|---|
| `main` | 1.4.1 | 体检、拷贝、读出、检查文件、视频修复可以用。自检 386 项全过。视频修复的 81 条已知问题在 1.4.1 里改了，还剩的限制见 `HANDOFF.md` 4.1 |
| `wip/1.4.1-video-fixes` | 旧快照 | 12-20 没做完的版本，已经被 `main` 取代，**不要用** |

还没做的最要紧的两件事：独立检查 1.4 判断“可以换格式”的规则；用真的坏盘把软件从头点到尾。

**完整的已做 / 进行中 / 待办，以及每个决定的理由，在 [`HANDOFF.md`](HANDOFF.md)。**

## 编译和自检

需要 macOS 13 以上、Swift 5.10 以上（Xcode 或命令行工具）。

```
swift build -c release --product exfat-doctor
.build/release/exfat-doctor selftest --work 一个APFS上的空文件夹 --json 结果.json
```

自检不装载任何东西，不碰任何真的盘，不用管理员密码。它自己造一个 16 TiB 以上的测试盘（稀疏文件，实际只占几百 MB）和各种坏法的测试文件，把体检、读出、拷贝、核对、文件检查、修视频各跑一遍，逐项打分。

加上 `--helpers VideoTools/bin` 才会跑全“修视频”部分。打包成应用：`scripts/build_app.sh`（结果在 `dist/`）。打包好的在 [Releases](https://github.com/tonyxiahua/EXFATFIX/releases)。细节见 [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md)。

## 文档

- [`docs/SOP.md`](docs/SOP.md)：怎么用，原理（附录 A）
- [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md)：项目结构、编译、测试
- [`docs/DESIGN_copy_verify.md`](docs/DESIGN_copy_verify.md)：什么才算“拷好了”
- [`docs/DESIGN_app_steps.md`](docs/DESIGN_app_steps.md)：什么时候才说“可以换格式”
- [`docs/review_1.3_video/`](docs/review_1.3_video/)：视频修复的 81 条独立检查结论和改法
- [`design/设计与动效规范.md`](design/设计与动效规范.md)：界面规范

## 开源组件

打包的应用里带两个小程序：[untrunc](https://github.com/anthwlock/untrunc)（GPL-2.0，有三处改动，见 `VideoTools/untrunc-exfatdoctor.patch`）和用 FFmpeg（LGPL-2.1）静态链接的 `framecheck`。许可全文在 `VideoTools/licenses/`。本仓库自己的代码还没有选定许可证。
