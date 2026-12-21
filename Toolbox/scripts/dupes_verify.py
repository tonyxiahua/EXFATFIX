#!/usr/bin/python3
"""
dupes_verify.py - read every copy in every duplicate group from start to end and compare the whole content.
Read-only: it never changes, moves or deletes anything on the disk it looks at.

  dupes_verify.py GROUPS.jsonl HASH_CACHE.jsonl OUT_DIR [--limit-groups K]

  GROUPS.jsonl      groups.jsonl from dupes_find.py (biggest first)
  HASH_CACHE.jsonl  hash_cache.jsonl from the same dupes_find.py run (its "sample" of a file up to 24 MiB is
                    already a hash of the whole file)
  OUT_DIR           gets full_cache.jsonl (one line per file read; a re-run reads nothing twice),
                    verified.jsonl (one line per group) and summary.json, progress.log

Per file: lstat first; a file that is gone or whose size or mtime changed since the index is left out ("gone").
Files up to 24 MiB: the whole-file hash from dupes_find is used.  Larger files: BLAKE2b-256 of the whole file,
read with F_NOCACHE in 16 MiB pieces by a reader thread while the main thread hashes.
A group is split by that whole-file hash: "same" = lists of 2+ files whose whole content is identical,
"odd" = files that looked like copies but are not.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, hashlib, fcntl, threading, queue, collections

ROOT = RP.DEST
MIB = 1 << 20
CHUNK = 16 * MIB
F_NOCACHE = 48

groups_p, hcache_p, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
limit = None
if "--limit-groups" in sys.argv:
    limit = int(sys.argv[sys.argv.index("--limit-groups") + 1])
os.makedirs(out_dir, exist_ok=True)
plog = open(os.path.join(out_dir, "progress.log"), "a", encoding="utf-8")


def log(*a):
    s = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(s, flush=True); plog.write(s + "\n"); plog.flush()


def full_hash(path, size):
    fd = os.open(os.path.join(ROOT, path), os.O_RDONLY)
    try:
        try:
            fcntl.fcntl(fd, F_NOCACHE, 1)
        except OSError:
            pass
        q = queue.Queue(maxsize=4); err = []

        def reader():
            off = 0
            try:
                while off < size:
                    b = os.pread(fd, min(CHUNK, size - off), off)
                    if not b:
                        break
                    q.put(b); off += len(b)
            except OSError as e:
                err.append(e)
            q.put(None)

        t = threading.Thread(target=reader, daemon=True); t.start()
        h = hashlib.blake2b(digest_size=32); n = 0
        while True:
            b = q.get()
            if b is None:
                break
            h.update(b); n += len(b)
        t.join()
        if err:
            raise err[0]
        if n != size:
            raise OSError("short read: %d of %d bytes" % (n, size))
        return h.hexdigest()
    finally:
        os.close(fd)


# whole-file hashes dupes_find already has (files up to 24 MiB)
whole = {}
for l in open(hcache_p, encoding="utf-8", errors="surrogateescape"):
    try:
        d = json.loads(l)
    except ValueError:
        continue
    s = d["h"].get("sample")
    if s and s[1] == "whole":
        whole[(d["path"], d["size"], d["mtime"])] = "b2-128:" + s[0]

# our own cache
cache_p = os.path.join(out_dir, "full_cache.jsonl")
cache = {}
if os.path.exists(cache_p):
    for l in open(cache_p, encoding="utf-8", errors="surrogateescape"):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        cache[(d["path"], d["size"], d["mtime"])] = d["full"]
cache_f = open(cache_p, "a", encoding="utf-8", errors="surrogateescape")

groups = [json.loads(l) for l in open(groups_p, encoding="utf-8", errors="surrogateescape")]
if limit is not None:
    groups = groups[:limit]
to_read = sum(f["size"] for g in groups for f in g["files"]
              if f["size"] > 24 * MIB and (f["path"], f["size"], f["mtime"]) not in cache)
log("groups", len(groups), "bytes still to read %.1f GB" % (to_read / 1e9))

t0 = time.time(); done_b = 0; last = 0
res_f = open(os.path.join(out_dir, "verified.jsonl.part"), "w", encoding="utf-8", errors="surrogateescape")
tot = collections.Counter()
for gi, g in enumerate(groups):
    by = collections.defaultdict(list); gone = []
    for f in g["files"]:
        key = (f["path"], f["size"], f["mtime"])
        try:
            st = os.lstat(os.path.join(ROOT, f["path"]))
        except OSError as e:
            gone.append(dict(f, why="gone: %s" % e.strerror)); continue
        if st.st_size != f["size"] or int(st.st_mtime) != f["mtime"]:
            gone.append(dict(f, why="changed since the index (size %d, mtime %d)" % (st.st_size, int(st.st_mtime))))
            continue
        f = dict(f, nlink=st.st_nlink)
        if key in cache:
            v = cache[key]
        elif f["size"] <= 24 * MIB and key in whole:
            v = whole[key]
        else:
            try:
                ts = time.time()
                v = "b2-256:" + full_hash(f["path"], f["size"])
            except OSError as e:
                gone.append(dict(f, why="read error: %s" % e)); log("read error", f["path"], e); continue
            cache[key] = v; done_b += f["size"]
            cache_f.write(json.dumps({"path": f["path"], "size": f["size"], "mtime": f["mtime"], "full": v,
                                      "secs": round(time.time() - ts, 1)}, ensure_ascii=False) + "\n")
            cache_f.flush()
        by[v].append(f)
    same = [v for v in by.values() if len(v) > 1]
    odd = [v[0] for v in by.values() if len(v) == 1]
    res_f.write(json.dumps({"size": g["size"], "method": g["method"], "same": same, "odd": odd, "gone": gone},
                           ensure_ascii=False) + "\n")
    res_f.flush()
    tot["groups"] += 1
    tot["confirmed_groups"] += len(same)
    tot["confirmed_files"] += sum(len(v) for v in same)
    tot["extra_bytes"] += sum(g["size"] * (len(v) - 1) for v in same)
    tot["odd_files"] += len(odd)
    tot["gone_files"] += len(gone)
    if done_b - last >= 20e9:
        last = done_b; el = time.time() - t0
        log("read %.0f / %.0f GB, %.0f MB/s, group %d / %d, about %.0f min left" % (
            done_b / 1e9, to_read / 1e9, done_b / el / 1e6, gi + 1, len(groups),
            (to_read - done_b) / max(done_b / el, 1) / 60))
res_f.close()
os.rename(os.path.join(out_dir, "verified.jsonl.part"), os.path.join(out_dir, "verified.jsonl"))
tot["extra_GB"] = round(tot["extra_bytes"] / 1e9, 2)
tot["read_GB"] = round(done_b / 1e9, 1); tot["secs"] = round(time.time() - t0)
json.dump(dict(tot), open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
log("RESULT", json.dumps(dict(tot)))
