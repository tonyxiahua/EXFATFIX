"""readme_patch.py OLD.md NEW.md CHECKS : brings the project's README up to version 1.2.2 (every piece must be found exactly once)
CHECKS: how many checks the self-test has"""
import sys
old, new, checks = sys.argv[1:4]
s = open(old, encoding="utf-8").read()


def put(a, b):
    global s
    n = s.count(a)
    if n != 1: sys.exit("found %d times: %s" % (n, a[:80]))
    s = s.replace(a, b)


put("用 `dist/exFAT硬盘医生-1.1.dmg`（或 `.zip`）", "用 `dist/exFAT硬盘医生-1.2.2.dmg`（或 `.zip`）")
put("| ├ `RawDevice.swift` | 以 `O_RDONLY` 打开 `/dev/rdiskN` 或映像文件，按扇区对齐读取 |",
    "| ├ `RawDevice.swift` | 以 `O_RDONLY` 打开 `/dev/rdiskN` 或映像文件，按扇区对齐读取；坏点按 4 KiB 一小块一小块地试，分得清“这里坏了”和“盘断开了” |")
put("| ├ `Copier.swift` | 拷贝：可续传，边拷边算 SHA-256，保留修改/创建时间、扩展属性（含 `._` 文件里的）、替身；速度可在运行中调整 |\n"
    "| ├ `Verifier.swift` | 校验：重新读一遍拷贝，与拷贝清单逐个比对 |",
    "| ├ `Copier.swift` | 拷贝：整块盘走两遍，边拷边算 SHA-256，保留修改/创建时间、扩展属性（含 `._` 文件里的）、替身。源盘或目标盘断开就停下来等，接回来先认盘、再接着拷；续传前把已拷的部分和记下的校验值比一遍。速度可在运行中调整 |\n"
    "| ├ `Destination.swift`、`FileCalls.swift` | 往目标盘写的每一步：先写成 `….rescue_partial`，全对了才改成正式名字；原来就有的东西改名留着，从不覆盖 |\n"
    "| ├ `JobFiles.swift` | 一次拷贝的记录文件：清单、问题、结果、哪块盘、放在哪里、没拷完的大文件 |\n"
    "| ├ `Verifier.swift` | 校验：从目标盘重新读一遍拷贝（不用内存里的），与拷贝清单逐个比对 |")
put("| ├ `TestScene.swift`、`SelfTest.swift` | 自检：", "| ├ `TestScene.swift`、`SelfTest.swift`、`SelfTestCopy.swift` | 自检：")
put("跑一遍体检、读出、拷贝、核对、文件检查和修视频，逐项打分 |", "跑一遍体检、读出、拷贝（含断开、坏点、写坏、写满、中途停止）、核对、文件检查和修视频，逐项打分 |")
put("| `docs/SOP.md` | 中文修复 SOP |",
    "| `docs/SOP.md` | 中文修复 SOP |\n| `docs/DESIGN_copy_verify.md` | 拷贝、校验、体检、读出的规则和理由（英文）：什么算“拷好了”，断开、坏点、同名、续传各怎么处理。改这几部分的代码之前先读它 |")
put("，124 项应全部通过；", "，%s 项应全部通过；" % checks)
put("""**还没做的**：用真实的 macOS exFAT 驱动在测试映像上复现（`--mode live`：装载映像，让 Mac 自己在 16 TiB 之后建文件夹，再体检）。要等正在进行的 LaCie 备份结束后再做，因为装载 exFAT 映像会用到同一个系统 exFAT 进程。""",
    """**还没做的**：用真实的 macOS exFAT 驱动在测试映像上复现（`--mode live`：装载映像，让 Mac 自己在 16 TiB 之后建文件夹，再体检）。做的时候不要接着别的大 exFAT 盘：所有 exFAT 盘用的是同一个系统进程。""")
put("3. 拷贝要能续传、要记录每个文件的 SHA-256，拷完要重新读一遍校验，不能只看“拷贝完成”。",
    "3. 拷贝要能续传、要记录每个文件的 SHA-256，拷完要重新读一遍校验，不能只看“拷贝完成”。校验值只能来自**真正从源盘读到的字节**：1.2.1 以前，源盘在大文件中间断开时，续传从目标盘补算校验值，把一段空白也算了进去，结果写着“好”。\n"
    "4. 测试要把“最不巧的时候”试遍：在每一步上断开、报错、杀掉程序、断电，再看结果有没有说假话。上面那个毛病，普通的测试跑多少遍都碰不到。")
put("4. 抢救的每一步都只读原盘", "5. 抢救的每一步都只读原盘")
open(new, "w", encoding="utf-8").write(s)
print("written", new, len(s))
