#!/usr/bin/python3
"""
test_guards.py - fault injection for carve_free.py on the synthetic volume that test_carve_free.py leaves in WORKDIR.

  test_guards.py WORKDIR

Checks that an unattended run
  * survives an exception in a parser, in the handling of one named file / one chain / one swept piece,
  * goes on (with a warning and a list) when the volume changed after the snapshot,
  * stops at once, without marking anything done, when the source device stops answering.
Everything runs with --dry-run inside WORKDIR.
"""
import os, sys, json, shutil, subprocess, time

work = sys.argv[1]
tools = os.path.dirname(os.path.abspath(__file__))
tool = os.path.join(tools, "carve_free.py")
img = os.path.join(work, "volume.img"); dw = os.path.join(work, "dualwalk")
stamp = time.strftime("%H%M%S")
results = []

WRAP = r'''
import os, sys, runpy
sys.path.insert(0, {tools!r})
import carvelib as cl
MODE = {mode!r}; K = {k!r}
n = [0]
if MODE == "signature":
    orig = cl.signature
    def signature(d):
        n[0] += 1
        if n[0] in K:
            raise RuntimeError("injected failure in signature()")
        return orig(d)
    cl.signature = signature
elif MODE == "close":
    orig = cl.Carver._close
    def _close(self, cur, exact, complete, why):
        n[0] += 1
        if n[0] in K:
            raise RuntimeError("injected failure in _close()")
        return orig(self, cur, exact, complete, why)
    cl.Carver._close = _close
elif MODE == "walker":
    orig = cl.BoxWalker.__dict__["feed"]
    def feed(self, off, buf):
        n[0] += 1
        if n[0] in K:
            raise ValueError("injected failure in BoxWalker.feed()")
        return orig(self, off, buf)
    cl.BoxWalker.feed = feed
    cl._guard(cl.BoxWalker)                  # as carvelib does it for the real parsers
elif MODE == "device":
    orig = os.pread
    def pread(fd, size, off):
        n[0] += 1
        if n[0] >= min(K):
            raise OSError(6, "Device not configured")
        return orig(fd, size, off)
    os.pread = pread
sys.argv = {argv!r}
runpy.run_path({tool!r}, run_name="__main__")
'''


def run(name, mode="", k=(), dualwalk=dw):
    logs = os.path.join(work, f"guard_{stamp}_{name}")
    argv = [tool, img, dualwalk, os.path.join(work, "survey.tsv"), os.path.join(work, "deleted.tsv"), work, logs,
            "--tag", "g", "--cutpoints", os.path.join(work, "zero_groups.tsv"), "--min-free-gb", "1", "--dry-run"]
    if mode:
        code = WRAP.format(tools=tools, mode=mode, k=set(k), argv=argv, tool=tool)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    else:
        r = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    log = open(os.path.join(logs, "g.log")).read() if os.path.exists(os.path.join(logs, "g.log")) else ""
    last = log.strip().split("\n")[-1] if log.strip() else ""
    rows = []
    mp = os.path.join(logs, "g.manifest.tsv")
    if os.path.exists(mp):
        with open(mp) as f:
            f.readline()
            rows = [l.rstrip("\n").split("\t") for l in f]
    chains = []
    cp = os.path.join(logs, "g.chains.tsv")
    if os.path.exists(cp):
        with open(cp) as f:
            f.readline()
            chains = [l.rstrip("\n").split("\t") for l in f]
    return dict(name=name, rc=r.returncode, last=last, log=log, rows=rows, chains=chains, stderr=r.stderr[-1500:], logs=logs)


SWEEP = ("carved", "unk", "tail")


def ok_rows(res, rows=None):
    return sorted(set((r[1], r[3], r[4], r[6]) for r in (res["rows"] if rows is None else rows)
                      if r[0].replace("DRY_", "").startswith("OK") and r[1] != "RUN_DONE"))


def swept(rows):
    """clusters saved by the sweep"""
    return sum(int(r[2]) for r in rows if r[0] in SWEEP)


def check(label, cond, detail=""):
    results.append((label, bool(cond)))
    print(("PASS " if cond else "FAIL ") + label + (("  | " + detail) if detail and not cond else ""))


base = run("base")
check("baseline run ends with DONE and exit code 0", base["rc"] == 0 and " DONE " in base["last"], base["last"] + base["stderr"])
B = ok_rows(base)
print("baseline recovered items:", len(B), "chains:", len(base["chains"]))

# ---- the volume changed after the snapshot
dw2 = os.path.join(work, f"guard_{stamp}_dualwalk_mod")
shutil.copytree(dw, dw2)
bm = bytearray(open(os.path.join(dw2, "bitmap.bin"), "rb").read())
bm[len(bm) // 2] ^= 0x18
open(os.path.join(dw2, "bitmap.bin"), "wb").write(bm)
r = run("bitmap", dualwalk=dw2)
ch = os.path.join(r["logs"], "g.changed_clusters.tsv")
check("changed bitmap: run goes on and ends with DONE", r["rc"] == 0 and " DONE " in r["last"], r["last"] + r["stderr"])
check("changed bitmap: warning in the log and list of changed clusters", "WARNING: the allocation bitmap" in r["log"] and os.path.exists(ch)
      and len(open(ch).read().strip().split("\n")) >= 2)

# ---- a parser raises
r = run("walker", "walker", [2, 5, 9])
check("parser exception: run ends with DONE", r["rc"] == 0 and " DONE " in r["last"], r["last"] + r["stderr"])
check("parser exception: noted on the damaged files", any("parser error" in x[15] for x in r["rows"] if len(x) > 15)
      or any("parser error" in c[-1] for c in r["chains"]), str([x[15] for x in r["rows"] if len(x) > 15][:5]))

# ---- one item fails (named file, chain, swept piece): everything else must still be there
total_sig = 0
for name, mode, ks in (("sig1", "signature", [1]), ("sig3", "signature", [3]), ("sig6", "signature", [6]), ("sig10", "signature", [10]),
                       ("sig15", "signature", [15]), ("sig22", "signature", [22]), ("sig30", "signature", [30]), ("sig45", "signature", [45]),
                       ("close2", "close", [2]), ("close5", "close", [5]), ("close9", "close", [9])):
    r = run(name, mode, ks)
    R = ok_rows(r)
    lost = [x for x in B if x not in R]
    check(f"{name}: the sweep saved at least as many clusters as without the fault", swept(R) >= swept(B), f"{swept(R)} < {swept(B)}")
    injected = "injected failure" in r["log"]
    total_sig += injected
    check(f"{name}: run ends with DONE", r["rc"] == 0 and " DONE " in r["last"], r["last"] + r["stderr"])
    if injected:
        st = json.loads(r["last"].split(" DONE ", 1)[1].split(" carver=")[0]) if " DONE " in r["last"] else {}
        check(f"{name}: error counted, at most 2 baseline items affected", st.get("item_errors", 0) >= 1 and len(lost) <= 2,
              f"item_errors={st.get('item_errors')} lost={lost}")
        # a second run with the same log directory must pick the failed item up again
        argv = [sys.executable, tool, img, dw, os.path.join(work, "survey.tsv"), os.path.join(work, "deleted.tsv"), work, r["logs"],
                "--tag", "g", "--cutpoints", os.path.join(work, "zero_groups.tsv"), "--min-free-gb", "1", "--dry-run"]
        r2 = subprocess.run(argv, capture_output=True, text=True)
        rows2 = []
        with open(os.path.join(r["logs"], "g.manifest.tsv")) as f:
            f.readline()
            rows2 = [l.rstrip("\n").split("\t") for l in f]
        R2 = ok_rows(None, rows2)
        still = [x for x in B if x not in R2 and x[0] not in SWEEP]
        check(f"{name}: second run completes what failed", r2.returncode == 0 and not still, f"still missing {still} {r2.stderr[-300:]}")
check("fault injection actually hit something", total_sig >= 6, str(total_sig))

# ---- the source device disappears
for name, k in (("dev40", 40), ("dev70", 70), ("dev90", 90), ("dev110", 110)):
    r = run(name, "device", [k])
    gone = "stopped answering" in r["last"]
    if not gone and " DONE " in r["last"]:
        print(f"note {name}: the run needs fewer reads than that - nothing injected"); continue
    check(f"{name}: run stops (exit code 3) with 'stopped answering'", r["rc"] == 3 and gone and "STOPPED" in r["last"], r["last"] + r["stderr"][-600:])
    bad = [x for x in r["rows"] if x[1] == "RUN_DONE"]
    check(f"{name}: no free run marked done, no zero-filled pieces", not bad and not os.path.exists(os.path.join(r["logs"], "g.badreads.tsv")),
          str(bad[:2]))

npass = sum(1 for _, c in results if c)
print(f"\nguards: passed {npass}, failed {len(results) - npass}")
sys.exit(0 if npass == len(results) else 1)
