# 测试

| 位置 | 是什么 | 怎么跑 |
|---|---|---|
| `ExFATCoreTests/` | 单元测试 | `swift test` |
| `fixtures/` | 造测试盘映像、拷贝测试、视频小程序测试 | 见 `docs/PROJECT_GUIDE.md` 第 4 节 |
| `stress_copy/` | 拷贝的破坏性测试 | 先设下面的环境变量 |
| `pages/` | 1.4 新界面的页面测试 | `scripts/all.sh 输出文件夹` |

软件自带的自检（`exfat-doctor selftest`）不在这里，在 `Sources/ExFATCore/SelfTest*.swift`。

## 环境变量

`stress_copy/` 和 `pages/` 里原来写死的路径都换成了环境变量。脚本用到哪个、哪个没设，就停下并说出名字。

| 变量 | 意思 | 建议 |
|---|---|---|
| `EXFAT_STRESS_HOME` | 破坏性测试的家：脚本从这里互相调用，测试数据（几十 GB）也写在这里 | 把 `Tests/stress_copy` 整个拷到一块有空位的盘上，指向那份拷贝。不要指向仓库里的这一份，否则数据会写进仓库 |
| `EXFAT_REPO` | 这个仓库的位置 | 仓库根目录。`pages/` 的脚本不设也行，会自己找 |
| `EXFAT_TEST_SCRATCH` | 放临时东西的文件夹 | 任意空文件夹，最好在 APFS 上 |
| `EXFAT_WORK`、`EXFAT_WORK_VOLUME` | 工作文件夹和它所在的盘 | 任意；少数脚本用 |
| `EXFAT_STRESS_OLD` | 更早几轮检查留下的东西（旧版程序、别的检查者的脚本） | **仓库里没有。** 用到它的脚本（54 个）是拿新版和旧版对比的，没有旧材料就跑不了 |
| `EXFAT_OLD_121` | 1.2.1 版 `exfat-doctor` 的路径 | `pages/` 里两个“旧版会出错”的场景用；不设，这两个场景失败 |
| `EXFAT_REAL_SOURCE`、`EXFAT_REAL_BACKUP` | 真的源盘和备份盘 | 只有 `outage/` 里对着真盘的演练用。**指向真盘之前先读脚本** |
| `EXFAT_PAGES_HOME` | 页面测试原来的位置 | 只在说明文字里出现 |

例子：

```
cp -R Tests/stress_copy /Volumes/某块盘/stress && export EXFAT_STRESS_HOME=/Volumes/某块盘/stress
export EXFAT_REPO=$PWD EXFAT_TEST_SCRATCH=/tmp/exfat_scratch
```

## 要知道的

- 改路径是用程序做的（596 个文件）。Python 脚本逐个核对过：变量设成原来的值时，每个字符串和改之前一模一样；改完全部能解析。
- **实跑过的只有一部分**（2026-12-21，对着从仓库打包的 1.4）：`pages/` 的 3 个场景，58 项全对；`stress_copy/t_cases/new/` 的 77 个脚本，58 个跑到底，19 个没有：9 个要带参数才能跑，6 个超过了我给的 4 分钟，3 个因为我没设 `EXFAT_WORK_VOLUME`，1 个找不到它要的文件。这 19 个没有再查。其余的（`sweeps.sh`、`machine/`、`rv/`、`rv2/`、`mac/`、`pytests/`、页面测试其余 260 个场景和随机走动）改完之后没有跑过。
- `pages/scripts/vm.dylib`（扮演硬盘的库）不在仓库里，`build.sh` 会在它缺少时从 `vm.c` 编出来。
- `machine/fy.c` 和 `rv2/**/fx2.c` 里留着三个盘名：那是一道保险，写明“这几个盘下面的路径一律不碰”。换成你自己不许碰的盘名。
- `stress_copy/r_args.sh` 第 9 行本来就有语法错误（搬来之前就是），用 `r_args2.sh`。
- `EXFAT_STRESS_HOME/bin`、`pyexe` 等是当时编出来的程序，仓库里没有，要先按 `helpers/` 里的 `b*.sh` 编。
- 有些文件因为含个案的文件夹名、文件名，没有放进仓库。
