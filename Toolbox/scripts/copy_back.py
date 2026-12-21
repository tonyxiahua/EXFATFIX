#!/usr/bin/python3
"""
copy_back.py - put a complete copy of a file that is cut short in the Rescue mirror back into its own folder.
Without --apply it only checks.  The cut-short file is moved to replaced_originals, never deleted.

  copy_back.py SRC REL [--apply] [--active SECS] [--pause SECS] [--margin GB] [--mirror DIR] [--work DIR]

  SRC   the complete file (e.g. on a third disk)
  REL   its path inside the mirror (relative to --mirror, default $RESCUE_DEST)

Checks first: SRC is bigger than the mirror's file, and the mirror's file is exactly SRC's beginning (both read
whole and hashed); replaced_originals/REL is free; the mirror disk has room for SRC + 20 GB.
Copy: SRC is read in 16 MiB pieces (F_NOCACHE) and hashed (BLAKE2b-256) while it is written to a hidden
".NAME.copying" next to the target; reading pauses PAUSE seconds after every ACTIVE seconds (default 5 / 2), because
SRC may sit on an exFAT disk run by macOS' user-space driver, which otherwise starves Finder.  Then the new file is
read back from the mirror and its hash must equal SRC's.  The new file gets the old file's modification time; the old
file goes to replaced_originals/REL and the new one takes its name.  Logged in logs/merge/merge_log.tsv (REPLACE_CUT)
and logs/merge/README_moves.txt; the result in logs/copy_back/<name>.json.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, hashlib, fcntl

MIB = 1 << 20
CHUNK = 16 * MIB
F_NOCACHE = 48
args = sys.argv[1:]


def opt(name, default, conv=str):
    if name in args:
        i = args.index(name); v = conv(args[i + 1]); del args[i:i + 2]; return v
    return default


active = opt("--active", 5.0, float); pause = opt("--pause", 2.0, float); margin = opt("--margin", 20.0, float) * 1e9
mirror = opt("--mirror", RP.DEST); work = opt("--work", RP.WORK)
apply_ = "--apply" in args
args = [a for a in args if a != "--apply"]
src, rel = args[0], args[1]
dst = os.path.join(mirror, rel)
tmp = os.path.join(os.path.dirname(dst), "." + os.path.basename(dst) + ".copying")
backup = os.path.join(work, "replaced_originals", rel)
os.makedirs(os.path.join(work, "logs", "copy_back"), exist_ok=True)
plog = open(os.path.join(work, "logs", "copy_back", os.path.basename(dst) + ".log"), "a", encoding="utf-8")


def log(*a):
    s = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(s, flush=True); plog.write(s + "\n"); plog.flush()


def nocache(fd):
    try:
        fcntl.fcntl(fd, F_NOCACHE, 1)
    except OSError:
        pass


def hash_file(path, n=None, throttle=False):
    fd = os.open(path, os.O_RDONLY); nocache(fd)
    try:
        size = os.fstat(fd).st_size if n is None else n
        h = hashlib.blake2b(digest_size=32); off = 0; t_act = time.time()
        while off < size:
            b = os.pread(fd, min(CHUNK, size - off), off)
            if not b:
                raise OSError("short read at %d of %d" % (off, size))
            h.update(b); off += len(b)
            if throttle and time.time() - t_act >= active:
                time.sleep(pause); t_act = time.time()
        return h.hexdigest()
    finally:
        os.close(fd)


# ---- checks
s_st = os.stat(src); d_st = os.lstat(dst)
problems = []
if not os.path.isfile(src):
    problems.append("SRC is not a file")
if d_st.st_size >= s_st.st_size:
    problems.append("the mirror's file is not smaller than SRC (%d >= %d)" % (d_st.st_size, s_st.st_size))
if os.path.lexists(backup):
    problems.append("replaced_originals already has %s" % rel)
if os.path.lexists(tmp):
    problems.append("a half-made copy is lying there: %s" % tmp)
fs = os.statvfs(mirror); free = fs.f_bavail * fs.f_frsize
if free < s_st.st_size + margin:
    problems.append("not enough room on the mirror disk: %.1f GB free, need %.1f GB" % (free / 1e9, (s_st.st_size + margin) / 1e9))
log("SRC %s: %d bytes; mirror file %d bytes; free %.1f GB" % (src, s_st.st_size, d_st.st_size, free / 1e9))
if not problems:
    t0 = time.time()
    a = hash_file(src, d_st.st_size, throttle=True); b = hash_file(dst)
    if a != b:
        problems.append("the mirror's file is NOT the beginning of SRC")
    else:
        log("the mirror's file (%d bytes) is exactly the beginning of SRC (%.0f s)" % (d_st.st_size, time.time() - t0))
if problems:
    log("PROBLEMS:", "; ".join(problems)); sys.exit(1)
if not apply_:
    log("checks passed; nothing copied (run with --apply)"); sys.exit(0)

# ---- copy
t0 = time.time(); h = hashlib.blake2b(digest_size=32)
fi = os.open(src, os.O_RDONLY); nocache(fi)
fo = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644); nocache(fo)
off = 0; size = s_st.st_size; t_act = time.time(); last = 0
try:
    while off < size:
        b = os.pread(fi, min(CHUNK, size - off), off)
        if not b:
            raise OSError("short read at %d of %d" % (off, size))
        h.update(b)
        mv = memoryview(b); w = 0
        while w < len(b):
            w += os.pwrite(fo, mv[w:], off + w)
        off += len(b)
        if time.time() - t_act >= active:
            time.sleep(pause); t_act = time.time()
        if off - last >= 10e9:
            last = off; el = time.time() - t0
            log("copied %.0f / %.0f GB, %.0f MB/s, about %.0f min left" % (
                off / 1e9, size / 1e9, off / el / 1e6, (size - off) / (off / el) / 60))
    os.fsync(fo)
finally:
    os.close(fi); os.close(fo)
src_hash = h.hexdigest(); t_copy = time.time() - t0
log("copy done: %.1f GB in %.0f min; reading it back from the mirror" % (size / 1e9, t_copy / 60))
t1 = time.time(); new_hash = hash_file(tmp)
if new_hash != src_hash or os.lstat(tmp).st_size != size:
    log("VERIFY FAILED: the copy differs from SRC; the old file stays, the copy is left at", tmp); sys.exit(2)
log("verified: the copy is identical to SRC (%.0f s)" % (time.time() - t1))

# ---- swap
os.utime(tmp, (d_st.st_atime, d_st.st_mtime))
os.makedirs(os.path.dirname(backup), exist_ok=True)
os.rename(dst, backup)
os.rename(tmp, dst)
now = time.strftime("%Y-%m-%d %H:%M:%S")
with open(os.path.join(work, "logs", "merge", "merge_log.tsv"), "a", encoding="utf-8") as f:
    f.write("\t".join([now, "REPLACE_CUT", rel, str(size), str(d_st.st_size), rel]) + "\n")
with open(os.path.join(work, "logs", "merge", "README_moves.txt"), "a", encoding="utf-8") as f:
    f.write("%s\tcopy_back.py: %s (%d bytes, BLAKE2b-256 %s) copied from %s and verified; the cut-short mirror file "
            "(%d bytes, exactly its beginning) -> replaced_originals/%s\n" % (now, rel, size, src_hash, src,
                                                                         d_st.st_size, rel))
json.dump({"src": src, "rel": rel, "bytes": size, "blake2b_256": src_hash, "old_bytes": d_st.st_size,
           "copy_secs": round(t_copy), "done": now},
          open(os.path.join(work, "logs", "copy_back", os.path.basename(dst) + ".json"), "w"), indent=1)
log("DONE: %s is now the complete file; the old one is in replaced_originals" % rel)
