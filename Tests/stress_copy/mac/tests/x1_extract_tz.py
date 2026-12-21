# extract from the exFAT image of the tool's own self-test, with the Mac in another time zone on the second run; then verify
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
IMG = APFS + "/self/1_硬盘/测试盘_16TiB.img"; W = newdir("x1_tz"); D, LG = W + "/out", W + "/log"
def ex(tz, *extra):
    r = tool(["extract", IMG, D, "--log", LG, *extra], env={"TZ": tz}); m = [l for l in open(LG + "/extract.log", encoding="utf-8").read().splitlines() if "FINISHED" in l or "FATAL" in l][-1]; j = json.loads(m[m.index("{"):]); print(f"  extract, TZ={tz}: exit {r['rc']}", {k: j[k] for k in ("files", "alreadyThere", "damaged", "failed", "foldersUnread", "filesTotal")}, r["err"][-200:].strip() if r["rc"] == 2 else "")
def dates(): return {k: (int(os.lstat(p).st_mtime), int(os.lstat(p).st_birthtime)) for k, p in files(D).items()}
ex("Asia/Shanghai"); a = dates(); ex("Asia/Shanghai"); ex("America/New_York"); b = dates(); ex("America/New_York"); ex("Asia/Shanghai"); c = dates()
print("  files:", len(a), "dates moved after the run in New York:", sum(a[k] != b.get(k) for k in a), [(k, b[k][0] - a[k][0], b[k][1] - a[k][1]) for k in a if k in b and a[k] != b[k]][:6]); print("  and after the last run in Shanghai:", sum(a[k] != c.get(k) for k in a), "| files now:", len(c), [k for k in c if k not in a])
r = tool(["verify", D, "--log", LG, "--tag", "extract", "--progress-json"]); print("  verify:", brief(r)); print("  problems:", tsv(LG + "/extract.problems.tsv"))
