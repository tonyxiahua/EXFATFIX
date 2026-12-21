#!/usr/bin/python3
"""Read-only inventory walk of the damaged exFAT volume (readdir + lstat only, no file reads, no writes to source)."""
import os, sys, errno, time, json

SRC = sys.argv[1]
OUT = sys.argv[2]
SKIP_ROOT = set(sys.argv[3].split("|")) if len(sys.argv) > 3 and sys.argv[3] else set()
B26 = 1 << 26
MAX_PER_DIR = 400000

def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")

stats = dict(dirs_ok=0, dirs_bad=0, files_ok=0, files_bad=0, other=0, bytes_ok=0,
             dirs_ok_hi=0, dirs_bad_hi=0, dirs_bad_lo=0, files_ok_hi=0, bytes_ok_hi=0,
             listdir_fail=0, loops=0, capped=0, skipped_root=sorted(SKIP_ROOT))
bad_dirs = []
seen_dir_inodes = {}
t0 = time.time()
with open(OUT + ".tsv", "w", encoding="utf-8", errors="surrogateescape") as out:
    out.write("kind\tino\tsize\tmtime\tstatus\tpath\n")
    stack = [SRC]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError as x:
            stats["listdir_fail"] += 1
            out.write(f"LISTFAIL\t-\t-\t-\t{errno.errorcode.get(x.errno, x.errno)}\t{esc(os.path.relpath(d, SRC))}\n")
            continue
        n = 0
        subdirs = []
        try:
            for ent in it:
                n += 1
                if n > MAX_PER_DIR:
                    stats["capped"] += 1
                    out.write(f"CAPPED\t-\t-\t-\t-\t{esc(os.path.relpath(d, SRC))}\n")
                    break
                p = os.path.join(d, ent.name)
                rel = os.path.relpath(p, SRC)
                if d == SRC and ent.name in SKIP_ROOT:
                    out.write(f"SKIPPED\t{ent.inode()}\t-\t-\t-\t{esc(rel)}\n")
                    continue
                ino = ent.inode()
                try:
                    isdir = ent.is_dir(follow_symlinks=False)
                except OSError:
                    isdir = None
                try:
                    st = os.lstat(p)
                    status = "ok"; size = st.st_size; mtime = int(st.st_mtime)
                except OSError as x:
                    status = errno.errorcode.get(x.errno, str(x.errno)); size = -1; mtime = 0
                if isdir:
                    if status == "ok":
                        stats["dirs_ok"] += 1
                        if ino >= B26: stats["dirs_ok_hi"] += 1
                        if ino in seen_dir_inodes:
                            stats["loops"] += 1
                            out.write(f"LOOP\t{ino}\t-\t-\tdup_of:{esc(seen_dir_inodes[ino])}\t{esc(rel)}\n")
                        else:
                            seen_dir_inodes[ino] = rel
                            subdirs.append(p)
                    else:
                        stats["dirs_bad"] += 1
                        if ino >= B26: stats["dirs_bad_hi"] += 1
                        else: stats["dirs_bad_lo"] += 1
                        bad_dirs.append((rel, ino, status))
                    out.write(f"d\t{ino}\t{size}\t{mtime}\t{status}\t{esc(rel)}\n")
                elif isdir is False:
                    if status == "ok":
                        stats["files_ok"] += 1; stats["bytes_ok"] += size
                        if ino >= B26:
                            stats["files_ok_hi"] += 1; stats["bytes_ok_hi"] += size
                    else:
                        stats["files_bad"] += 1
                    out.write(f"f\t{ino}\t{size}\t{mtime}\t{status}\t{esc(rel)}\n")
                else:
                    stats["other"] += 1
                    out.write(f"?\t{ino}\t{size}\t{mtime}\t{status}\t{esc(rel)}\n")
        except OSError as x:
            stats["listdir_fail"] += 1
            out.write(f"READDIRFAIL\t-\t-\t-\t{errno.errorcode.get(x.errno, x.errno)}\t{esc(os.path.relpath(d, SRC))}\n")
        finally:
            it.close()
        stack.extend(subdirs)
        if (stats["dirs_ok"] % 500) == 0:
            out.flush()
            with open(OUT + ".progress", "w") as pf:
                pf.write(json.dumps(dict(elapsed=round(time.time() - t0), current=d, **{k: v for k, v in stats.items() if k != "skipped_root"})) + "\n")
stats["elapsed_s"] = round(time.time() - t0)
stats["bad_dirs"] = bad_dirs
with open(OUT + ".summary.json", "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=1)
print("DONE", json.dumps({k: v for k, v in stats.items() if k != "bad_dirs"}, ensure_ascii=False))
