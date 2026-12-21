#!/usr/bin/python3
"""
verify_copy.py - re-read the copies on the destination and compare them with the SHA-256 the copier computed while it
read the source.  Reads the destination only; never touches the source.

  verify_copy.py MANIFEST.tsv DST_ROOT OUT_DIR [--tag verify] [--limit-gb G] [--replaced merge_log.tsv]

--replaced: files that merge_restored.py has put a restored file in place of are no longer the copier's bytes; they are
            listed as REPLACED instead of being compared.

OUT_DIR/TAG.verified.tsv    one row per checked file:  status  size  sha256_found  dst_relpath  manifest_line
                            The last row of a path counts.  A check that was stopped goes on when it is started again: what
                            was found right is not read again, unless it was copied again since or its size or date is not
                            what the manifest says; what was found wrong is.  After a check that came to its end a new one
                            begins (a line NEW_CHECK): it reads everything.
OUT_DIR/TAG.place.json      which folder on which disk these results are about; a copy in another place is checked anew
OUT_DIR/TAG.progress.json   live counters
status: OK | MISMATCH | SIZE_DIFF | MISSING | READ_ERROR
        DAMAGED = the copy is what could be read, but parts of the original were unreadable (zeros in the copy)
        REPLACED = something else is there on purpose (the person's file, or a restored one): only looked whether it is there;
        or a .DS_Store that the Finder has rewritten, as it does whenever somebody looks at the folder
Items that the manifest says could not be copied are counted as not_copied.

What macOS still has in memory of a file is thrown out first, so that the check reads the disk and not the memory.

Exit code: 0 everything in the manifest is there and right; 2 not so (see the counters), or the copy itself is not complete
(it is still running, was stopped, or ended with problems: TAG.result.json beside the manifest), or the manifest has lost rows
since, or the destination disk went away; 3 stopped before the end.
"""
import os, sys, time, json, hashlib, argparse, signal, errno, ctypes, fcntl, struct, threading
import stat as _stat

ap = argparse.ArgumentParser()
ap.add_argument("manifest"); ap.add_argument("dst"); ap.add_argument("outdir")
ap.add_argument("--tag", default="verify")
ap.add_argument("--limit-gb", type=float, default=0)
ap.add_argument("--replaced", default="")
A = ap.parse_args()
os.makedirs(A.outdir, exist_ok=True)
out_path = os.path.join(A.outdir, A.tag + ".verified.tsv")
prog_path = os.path.join(A.outdir, A.tag + ".progress.json")
log_path = os.path.join(A.outdir, A.tag + ".log")
CHUNK = 8 << 20
STOP = {"flag": False}
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)
HANG = 12.0                                                     # a stop waits this long for a read that does not come back
WRITTEN = ("OK", "DAMAGED", "SHORT")
PERSONS = ("REPLACED", "EMPTY_NOW")                             # the copier has left something of the person's there


def _sig(signum, frame):
    STOP["flag"] = True


def watch():
    """Waits for the signal to stop, in a thread of its own: the main thread may hang in a read from a dying disk."""
    _sig(signal.sigwait(STOP_SIGNALS), None)
    time.sleep(HANG)

    def last_words():
        log("STOPPED without waiting any longer: a read has not come back")
        try:
            outf.flush()
        except (NameError, ValueError, OSError):                # not open yet, or closed already
            pass
    t = threading.Thread(target=last_words, daemon=True); t.start(); t.join(3)
    os._exit(3)


for _s in STOP_SIGNALS:
    signal.signal(_s, _sig)
signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS); threading.Thread(target=watch, daemon=True).start()
logf = open(log_path, "a", encoding="utf-8", errors="surrogateescape")


def log(m):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}"
    logf.write(line + "\n"); logf.flush()
    try:
        print(line.encode("utf-8", "replace").decode(), flush=True)
    except OSError:                                             # the program that reads this has ended: go on without it
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)


def unesc(s):
    if "\\" not in s:
        return s
    out = []; i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(s[i + 1], "\\" + s[i + 1])); i += 2
        else:
            out.append(c); i += 1
    return "".join(out)


def cut_tail(path):
    """Take away a last line that a crash cut short: with an end added it could look like a complete one."""
    with open(path, "r+b") as f:
        size = end = f.seek(0, 2)
        while end:
            start = max(0, end - 65536); f.seek(start); i = f.read(end - start).rfind(b"\n")
            if i >= 0:
                end = start + i + 1; break
            end = start
        if end < size:
            f.truncate(end)


_libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
_libc.mmap.restype = ctypes.c_void_p
_libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_longlong]
_libc.msync.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
_libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]


def forget_cached(fd, size):
    """Write out and throw away what macOS has of this file in memory."""
    if size <= 0:
        return
    os.fsync(fd)
    a = _libc.mmap(None, size, 1, 1, fd, 0)                     # PROT_READ, MAP_SHARED
    mapped = a not in (None, ctypes.c_void_p(-1).value)
    if not (mapped and _libc.msync(a, size, 0x10 | 0x02) == 0) and "told" not in STOP:         # MS_SYNC | MS_INVALIDATE
        STOP["told"] = True; log("NOTE: macOS does not forget what it has in memory of files on this disk: the check may have read that")
    if mapped:
        _libc.munmap(a, size)


# the last manifest row of an item is the one that counts (it can be copied again after a restart, or get another name)
rows = {}; times = {}; other_name = {}; line_no = torn = 0; list_size = os.path.getsize(A.manifest)
with open(A.manifest, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
    f.readline()
    for line in f:
        if not line.endswith("\n"):
            break                                               # cut off by a crash, or just being written
        line_no += 1
        p = line.rstrip("\n").split("\t")
        if len(p) < 8:
            torn += 1; continue
        rel, dst_rel = p[6:8]; before = other_name.pop(rel, rel)
        if before in rows and rows[before][4] == rel:
            del rows[before]
        if p[0] in ("DIR_OK", "GONE", "SPECIAL"):
            continue
        try:
            size = int(p[1]); mtime = float(p[8]) if len(p) > 8 and p[8] not in ("-", "") else None
            if p[0] in WRITTEN and not 0 <= size < 1 << 62:
                raise ValueError
        except ValueError:
            p[0] = "NONSENSE"; size = -1; mtime = None          # nobody can tell what has to be there: not copied
        if p[5] not in ("-", ""):
            times[dst_rel] = times.get(dst_rel, 0) + 1
        if rel == dst_rel:
            rel = dst_rel                                       # (one string in memory, not two)
        else:
            other_name[rel] = dst_rel
        rows[dst_rel] = (p[0], size, p[5], line_no, rel, mtime)
not_copied = {k for k, r in rows.items() if r[0] not in WRITTEN + PERSONS + ("SYMLINK",)}
for k in not_copied:
    del rows[k]


def copy_trouble():
    """Why the copy itself does not count as complete; "" if it does."""
    try:
        if os.path.getsize(A.manifest) != list_size:
            return "the list of copied files has changed since this check began: the copy is running"
        with open(A.manifest[:-len("manifest.tsv")] + "result.json", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("finished") is not True:
            return "the copy has not come to its end: it is still running, was stopped, or failed"
        if line_no < d.get("rows", 0):
            return f"the list of copied files has lost rows: it had {d['rows']}, now it has {line_no}; nobody can tell what is missing"
        if torn > d.get("torn", 0):
            return f"{torn} lines of the list of copied files cannot be read, nobody can tell which files they are about: start the copier once more"
        return "" if d.get("code") == 0 else f"the copy ended with {d.get('problems')} problems (problems.tsv beside the list)"
    except FileNotFoundError:                                   # a list by the copier before 2026-12-11: it does not say
        return "" if os.path.exists(A.manifest) else "the list of copied files is not there any more"
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return f"the note how the copy ended cannot be read: {e}"


def place():
    """The folder with the copy: which disk (its UUID) and which folder on it."""
    buf = ctypes.create_string_buffer(64); al = struct.pack("=HHIIIII", 5, 0, 0, 0x80000000 | 0x00040000, 0, 0, 0)     # ATTR_VOL_INFO | ATTR_VOL_UUID
    mount = os.path.realpath(A.dst)
    while not os.path.ismount(mount):
        mount = os.path.dirname(mount)
    uid = ""
    if _libc.getattrlist(os.fsencode(mount), al, buf, 64, 0) == 0:
        uid = buf.raw[4:20].hex()
    v = os.statvfs(mount)
    return {"disk": uid or f"{v.f_blocks * v.f_frsize} bytes", "folder": os.path.relpath(os.path.realpath(A.dst), mount)}


if not os.path.isdir(A.dst):
    log(f"there is no folder {A.dst}"); sys.exit(2)
place_path = os.path.join(A.outdir, A.tag + ".place.json"); now_place = place()
try:
    with open(place_path, encoding="utf-8") as f:
        old_place = json.load(f)
except (OSError, ValueError):
    old_place = None
if old_place and old_place != now_place and os.path.exists(out_path):
    k = 1
    while os.path.exists(f"{out_path}.other_place_{k}"):
        k += 1
    os.rename(out_path, f"{out_path}.other_place_{k}")
    log(f"the results so far are about a copy in another place - everything is checked again (they are kept as {A.tag}.verified.tsv.other_place_{k})")
if old_place != now_place:
    with open(place_path, "w", encoding="utf-8") as f:
        json.dump(now_place, f, ensure_ascii=False)
done = {}
if os.path.exists(out_path):
    cut_tail(out_path)
    with open(out_path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[0] == "NEW_CHECK":
                done = {}
            if len(p) < 4:
                continue
            r = rows.get(p[3])
            if len(p) > 4 and p[4].isdecimal():             # (the content as well: the manifest may have been begun anew)
                same = r is not None and int(p[4]) == r[3] and (p[2] == r[2] or p[0] == "REPLACED" or r[2] in ("-", ""))
            else:                                               # a row of the older version: valid if copied only once
                same = r is not None and times.get(p[3], 0) == 1 and p[2] == r[2]
            if same and p[0] in ("OK", "REPLACED", "DAMAGED"):
                done[p[3]] = p[0]
            else:
                done.pop(p[3], None)
replaced = set()
if A.replaced and os.path.exists(A.replaced):
    with open(A.replaced, encoding="utf-8", errors="surrogateescape") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and p[1].startswith("REPLACE"):
                replaced.add(p[2])
outf = open(out_path, "a", encoding="utf-8", errors="surrogateescape", newline="\n")
if os.path.getsize(out_path) == 0:
    outf.write("status\tsize\tsha256_found\tdst_relpath\tmanifest_line\n")
try:
    with open(prog_path, encoding="utf-8") as f:
        if json.load(f).get("finished") is True:                # the check before came to its end: this is a new one
            done = {}; outf.write(f"NEW_CHECK\t{time.strftime('%Y-%m-%d %H:%M:%S')}\n")
except (OSError, ValueError, AttributeError):
    pass
outf.flush()
with open(prog_path, "w", encoding="utf-8") as f:
    json.dump({"finished": False, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
ST = dict(ok=0, damaged=0, mismatch=0, size_diff=0, missing=0, read_error=0, replaced=0, not_copied=len(not_copied),
          already_verified=0, already_damaged=0, bytes=0)
t0 = time.time(); last = t0
limit = A.limit_gb * 1e9
root_dev = os.stat(A.dst).st_dev; root_ino = os.stat(A.dst).st_ino
gone = False


def dst_here():
    try:
        s = os.stat(A.dst)
        return s.st_dev == root_dev and s.st_ino == root_ino
    except OSError:
        return False


def progress(current):
    global last
    now = time.time()
    if now - last <= 30:
        return
    last = now
    try:
        with open(prog_path + ".tmp", "w", encoding="utf-8", errors="replace") as pf:
            json.dump(dict(ST, total_bytes=total_bytes, files_total=len(todo), current=current, elapsed_s=round(now - t0),
                           avg_MBps=round(ST["bytes"] / 1e6 / max(1, now - t0), 1), updated=time.strftime("%Y-%m-%d %H:%M:%S")),
                      pf, ensure_ascii=False)
        os.replace(prog_path + ".tmp", prog_path)
    except OSError:
        pass
    outf.flush()


def check(path, copy_status, size, digest, dst_rel):
    """(status, what was found); None when stopped."""
    try:
        st = os.lstat(path)
    except OSError as e:
        return ("MISSING", "-") if e.errno in (errno.ENOENT, errno.ENOTDIR) else ("READ_ERROR", str(e.errno))
    if copy_status in PERSONS or dst_rel in replaced:
        return ("REPLACED" if st.st_size > 0 or not _stat.S_ISREG(st.st_mode) else "SIZE_DIFF"), "-"
    if copy_status == "SYMLINK":
        if not _stat.S_ISLNK(st.st_mode):
            return "MISMATCH", "-"
        found = hashlib.sha256(os.readlink(os.fsencode(path))).hexdigest()
        return ("OK" if digest in ("-", "", found) else "MISMATCH"), found
    if not _stat.S_ISREG(st.st_mode):
        return "MISMATCH", "-"
    finders = os.path.basename(path) == ".DS_Store" and st.st_size > 0
    if st.st_size != size and copy_status != "SHORT":
        return ("REPLACED" if finders else "SIZE_DIFF"), "-"
    try:
        h = hashlib.sha256()
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            forget_cached(fd, st.st_size)
            fcntl.fcntl(fd, getattr(fcntl, "F_NOCACHE", 48), 1)
            while True:
                b = os.read(fd, CHUNK)
                if not b:
                    break
                h.update(b); ST["bytes"] += len(b)
                if STOP["flag"]:
                    return None
                progress(dst_rel)
        finally:
            os.close(fd)
    except OSError as e:
        return "READ_ERROR", str(e.errno)
    found = h.hexdigest()
    if found != digest:
        return ("REPLACED" if finders else "MISMATCH"), found
    return ("OK" if copy_status == "OK" else "DAMAGED"), found


def as_it_was(dst_rel):
    """Is a file that was found right before the stop still what it was, as far as one can see without reading it?"""
    copy_status, size, digest, _, _, mtime = rows[dst_rel]; path = os.path.join(A.dst, unesc(dst_rel))
    if copy_status not in WRITTEN or dst_rel in replaced:
        return check(path, copy_status, size, digest, dst_rel)[0] == done[dst_rel]         # nothing to read there
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return (_stat.S_ISREG(st.st_mode) and (st.st_size == size or copy_status == "SHORT")
            and (mtime is None or abs(st.st_mtime - mtime) < 2.5))


if done:
    log(f"going on with the check that was stopped: {len(done)} files were right then; looking whether they still have the same size and date")
for k in list(done):
    if STOP["flag"]:
        break
    if not as_it_was(k):
        del done[k]
todo = [(k, r) for k, r in rows.items() if k not in done]
total_bytes = sum(max(r[1], 0) for _, r in todo)
ST["already_verified"] = len(done); ST["already_damaged"] = sum(1 for v in done.values() if v == "DAMAGED")
log(f"START files={len(todo)} bytes={total_bytes} ({total_bytes / 1e12:.3f} TB) already_verified={len(done)} not_copied={len(not_copied)}")
if copy_trouble():
    log(f"NOTE: {copy_trouble()}")
in_vain = 0                                                     # read errors in a row
for dst_rel, (copy_status, size, digest, line, _, _) in todo:
    if STOP["flag"] or (limit and ST["bytes"] >= limit):
        STOP["flag"] = True
        break
    path = os.path.join(A.dst, unesc(dst_rel)); r = check(path, copy_status, size, digest, dst_rel)
    if r and r[0] == "READ_ERROR" and in_vain < 20:
        # a disk that was pulled out seems to be there for 1.5 s more: wait until that would show, then read it once more
        t1 = time.monotonic()
        while dst_here() and time.monotonic() - t1 < 3 and not STOP["flag"]:
            time.sleep(0.25)
        if dst_here():
            r = check(path, copy_status, size, digest, dst_rel)
    if r is None:
        break
    status, found = r; in_vain = in_vain + 1 if status == "READ_ERROR" else 0
    if status in ("MISSING", "READ_ERROR") and not dst_here():
        gone = True
        break
    ST[status.lower()] += 1
    outf.write(f"{status}\t{size}\t{found}\t{dst_rel}\t{line}\n")
    if status not in ("OK", "REPLACED"):
        outf.flush(); log(f"{status} {dst_rel} (copier status {copy_status})")
    progress(dst_rel)
outf.close()
el = time.time() - t0
finished = not STOP["flag"] and not gone; trouble = copy_trouble()
with open(prog_path, "w", encoding="utf-8") as pf:
    json.dump(dict(ST, total_bytes=total_bytes, files_total=len(todo), finished=finished, copy_trouble=trouble, elapsed_s=round(el),
                   updated=time.strftime("%Y-%m-%d %H:%M:%S")), pf, ensure_ascii=False)
if gone:
    log(f"the disk with the copy is not there any more ({A.dst}) - run this again when it is back")
log(("DONE " if finished else "STOPPED ") + json.dumps(ST) + f" elapsed_s={round(el)}")
if not rows and not not_copied:
    log("the list of copied files is empty: nothing was checked"); sys.exit(2)
if gone:
    sys.exit(2)
if STOP["flag"]:
    sys.exit(3)
if trouble:
    log(f"the copy does not count as complete: {trouble}"); sys.exit(2)
sys.exit(2 if any(ST[k] for k in ("mismatch", "size_diff", "missing", "read_error", "damaged", "already_damaged", "not_copied")) else 0)
