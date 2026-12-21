#!/usr/bin/python3
"""
raw_extract.py - copy files out of an exFAT volume by reading the raw device (O_RDONLY),
driven by a list produced by analyze_dualwalk.py (need_raw.tsv format).

  raw_extract.py DEVICE LIST.tsv DEST_ROOT LOGDIR --tag TAG
                 [--prefix P]...      only paths starting with P (repeatable)
                 [--exclude-prefix P]...
                 [--view T|M|B]...    only these views
                 [--strip-prefix P]   remove P from the start of each path before joining with DEST_ROOT
                 [--dry-run]

File data is always read from its TRUE on-disk location (cluster heap + (cluster-2)*cluster_size).
Nothing is ever written to DEVICE. Resumable: a destination that already has the right size and an
OK line in the manifest is skipped; files with unreadable spots, and files that failed, are read again (the copy that
has more of the file stays) - unless another file was put in the place of one with unreadable spots: that one stays
(REPLACED in the manifest).  A file that this tool did not write, or wrote from another version of the file, is never
overwritten: the new one is called NAME.RAWVIEW.EXT.

If the device stops answering (pulled out, switched off), it stops at once: what cannot be read for that reason is
never replaced by zeros.  Run it again when the disk is back.

Exit code: 0 everything was read; 1 some files could not be read completely (see the log); 2 the device or the
destination disk is gone, the destination is full, or nothing may be written there (it is on DEVICE itself, or on an
exFAT disk of more than 16 TiB).
"""
import os, sys, time, json, hashlib, argparse, struct, errno, fcntl, re, stat
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x

ap = argparse.ArgumentParser()
ap.add_argument("device"); ap.add_argument("list"); ap.add_argument("dest"); ap.add_argument("logdir")
ap.add_argument("--tag", required=True)
ap.add_argument("--prefix", action="append", default=[])
ap.add_argument("--exclude-prefix", action="append", default=[])
ap.add_argument("--view", action="append", default=[])
ap.add_argument("--strip-prefix", default="")
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()

dest_root = os.path.realpath(a.dest)
if not os.path.isdir(dest_root):
    sys.exit(f"destination root {dest_root} does not exist")
for p in (dest_root, a.logdir):
    if x.no_place(a.device, p):
        print("refusing:", x.no_place(a.device, p), flush=True); sys.exit(2)
os.makedirs(a.logdir, exist_ok=True)
man_path = os.path.join(a.logdir, a.tag + ".manifest.tsv")
log_path = os.path.join(a.logdir, a.tag + ".log")
t0 = time.time()
logf = open(log_path, "a", encoding="utf-8", errors="surrogateescape")


def log(m):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}"
    print(line, flush=True); logf.write(line + "\n"); logf.flush()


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



# macOS stores characters that exFAT forbids as "Services for Macintosh" private-use code points.
# Map them back to what the mounted volume shows through POSIX (where the Finder's "/" is ":").
_SFM = {0xF000 + i: i for i in range(1, 0x20)}
_SFM.update({0xF020: ord('"'), 0xF021: ord('*'), 0xF022: ord(':'), 0xF023: ord('<'), 0xF024: ord('>'),
             0xF025: ord('?'), 0xF026: ord('\\'), 0xF027: ord('|'), 0xF028: ord(' '), 0xF029: ord('.')})


def sfm(s):
    return s.translate(_SFM)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


man = open(man_path, "a", encoding="utf-8", errors="surrogateescape", newline="\n")
try:
    fcntl.flock(man, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    log(f"STOPPED: another run is using {man_path}"); sys.exit(2)
except OSError:
    pass                                  # a disk without locks
with open(man_path, "r+b") as f:           # a last line that a crash cut short must not become a complete one
    end = f.seek(0, 2); f.seek(max(0, end - 65536)); tail = f.read()
    if tail and not tail.endswith(b"\n"):
        f.truncate(end - len(tail) + tail.rfind(b"\n") + 1)
if os.path.getsize(man_path) == 0:
    man.write("status\tsize\tmtime\tfirst_cluster\tsha256\tview\tnote\tpath\n"); man.flush()
wrote = {}                                # (path, size, mtime, first cluster) -> (status, sha256, note) of the last time it was written
with open(man_path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) >= 8 and p[0] not in ("status", "FAILED"):
            try:
                wrote[(unesc(p[7]), int(p[1]), int(p[2]), int(p[3]))] = (p[0], p[4], p[6])
            except ValueError:
                pass                      # nonsense: as if the line was not there


def as_written(p, sha, note):
    """Is this file still what an earlier run wrote there?"""
    part = re.search(r"; have (\d+) of \d+", note)      # (the zeros for the missing end of a broken chain are not in the checksum)
    return x.sha_of(p, int(part[1]) if part else None) == sha


def lost(note):
    """How many unreadable bytes a note tells of."""
    return sum(int(n) for n in re.findall(r"read error: (\d+) unreadable", note))


dest_dev = os.stat(dest_root).st_dev
try:
    fs = x.ExFAT(a.device)
    # FAT fully in memory (read once, sequentially)
    FAT = bytearray(); pos = 0; fat_bytes = fs.fat_len * fs.bps
    while pos < fat_bytes:
        n = min(16 << 20, fat_bytes - pos); FAT += fs.pread(fs.fat_byte + pos, n); pos += n
    fs.fat = lambda c: struct.unpack_from("<I", FAT, 4 * c)[0]
    fs.load_bitmap()
except OSError as e:
    log(f"STOPPED: cannot read {a.device}: {e}"); sys.exit(2)

items = []
with open(a.list, encoding="utf-8", errors="surrogateescape") as f:
    hdr = f.readline().rstrip("\n").split("\t")
    ix = {h: i for i, h in enumerate(hdr)}
    for line in f:
        p = line.rstrip("\n").split("\t")
        if "kind" in ix and p[ix["kind"]] != "f":
            continue
        path = unesc(p[ix["path"]])
        if a.prefix and not any(path.startswith(q) for q in a.prefix):
            continue
        if any(path.startswith(q) for q in a.exclude_prefix):
            continue
        if a.view and p[ix["view"]] not in a.view:
            continue
        items.append((int(p[ix["first_cluster"]]), int(p[ix["size"]]), int(p[ix["valid"]]), int(p[ix["mtime"]]),
                      p[ix["chain"]], p[ix["view"]], path))
items.sort()            # ascending first cluster: one sweep across the disk
total = sum(i[1] for i in items)
log(f"START device={a.device} list={a.list} dest={dest_root} files={len(items)} bytes={total} ({total / 1e9:.2f} GB) dry={a.dry_run}")

st = dict(ok=0, skipped=0, damaged=0, failed=0, bytes=0)
CH = 8 << 20
last = time.time(); stopped = ""
for first, size, valid, mtime, chain, view, path in items:
    rel = path[len(a.strip_prefix):] if a.strip_prefix and path.startswith(a.strip_prefix) else path
    rel = rel.lstrip("/")
    parts = [sfm(q) for q in rel.split("/") if q not in ("", ".", "..")]
    dst = os.path.join(dest_root, *parts)
    if not (os.path.realpath(os.path.dirname(dst)) + "/").startswith(dest_root.rstrip("/") + "/"):
        log(f"REFUSED path escapes destination: {path!r}"); st["failed"] += 1; continue
    base, ext = os.path.splitext(dst); note = []; tmp = None
    before, sha, old_note = wrote.get((path, size, mtime, first), ("", "", "")); beside = re.search(r"written as (\.RAWVIEW\d*)", old_note)
    if beside:
        dst = base + beside[1] + ext; note.append(beside.string[:beside.end()])
    finished = before in ("OK", "OK_EXISTING", "REPLACED")
    if finished:
        try:
            was = x.there(dst)
        except OSError:
            was = None                    # comes again below
        if was is not None and (was.st_size == size or before == "REPLACED" and was.st_size):
            st["skipped"] += 1; continue
    if a.dry_run:
        st["ok"] += 1; st["bytes"] += size; continue
    try:
        if os.stat(dest_root).st_dev != dest_dev:
            raise OSError(errno.ENODEV, "the destination disk is gone")
        os.makedirs(os.path.dirname(dst), exist_ok=True)

        was = x.there(dst); over = False
        if before and not finished and was is not None and stat.S_ISREG(was.st_mode) and was.st_size >= size:
            over = as_written(dst, sha, old_note)
            if not over:
                log(f"REPLACED {path}: another file is in the place of the one with unreadable spots, it stays")
                man.write(f"REPLACED\t{size}\t{mtime}\t{first}\t{sha}\t{view}\t{old_note}\t{esc(path)}\n"); man.flush()
                st["skipped"] += 1; continue
        k = 1
        while not over and x.there(dst) is not None:
            # something else is already there (e.g. written by the main copy): never overwrite it
            name = ".RAWVIEW" if k == 1 else f".RAWVIEW{k}"; k += 1
            dst = base + name + ext; note = ["destination existed; written as " + name]
        h = hashlib.sha256()
        status = "OK"
        tmp = dst + x.PARTIAL
        with open(tmp, "wb") as out:
            if size > 0:
                runs, prob = fs.chain(first, size, chain == "C")
                have = sum(n for _, n in runs) * fs.csize
                if prob or have < size:
                    status = "TRUNCATED_CHAIN"; note.append(f"{prob}; have {have} of {size}")
                left = min(size, have); vleft = min(valid, left) if valid <= size else left
                unalloc = 0
                for s, n in runs:
                    for c in (s, s + n - 1):
                        if not fs.allocated(c):
                            unalloc += 1
                    off = fs.coff(s); rb = n * fs.csize
                    while rb > 0 and left > 0:
                        k = min(rb, left, CH)
                        b, bad = fs.read_or_zeros(off, k)
                        if bad:
                            status = "DAMAGED"; note.append(f"read error: {bad} unreadable bytes within {k} at byte {off}")
                        if vleft < k:
                            keep = max(vleft, 0); b = b[:keep] + b"\0" * (k - keep)
                        h.update(b); out.write(b)
                        off += k; rb -= k; left -= k; vleft -= k
                        st["bytes"] += k
                        if time.time() - last > 30:
                            last = time.time()
                            log(f"progress files_ok={st['ok']} bytes={st['bytes'] / 1e9:.2f}/{total / 1e9:.2f} GB  {st['bytes'] / 1e6 / (time.time() - t0):.0f} MB/s  current={path}")
                if size > have:
                    out.truncate(size)          # keep the logical size; missing tail reads as zeros
                if unalloc:
                    note.append(f"{unalloc} run boundary cluster(s) not marked allocated in bitmap")
            out.flush(); os.fsync(out.fileno())
        if over and lost("; ".join(note)) > lost(old_note):
            os.unlink(tmp); st["damaged"] += 1
            log(f"{status} {path}: more of it is unreadable than the last time, the better copy from then stays"); continue
        if not over and x.there(dst) is not None:
            raise FileExistsError(errno.EEXIST, "something else has appeared there", dst)
        os.replace(tmp, dst)
        try:
            if mtime:
                os.utime(dst, (mtime, mtime))
        except OSError:
            pass
        man.write(f"{status}\t{size}\t{mtime}\t{first}\t{h.hexdigest()}\t{view}\t{esc('; '.join(note))}\t{esc(path)}\n"); man.flush()
        if status == "OK":
            st["ok"] += 1
        else:
            st["damaged"] += 1; log(f"{status} {path}: {'; '.join(note)}")
    except (OSError, x.DeviceGone) as e:
        if tmp and os.path.lexists(tmp):
            try:
                os.unlink(tmp)             # this tool's own unfinished file
            except OSError:
                pass
        gone = isinstance(e, x.DeviceGone)
        if not gone:
            try:
                gone = os.stat(dest_root).st_dev != dest_dev or e.errno in (errno.ENOSPC, errno.EROFS, errno.EDQUOT)
            except OSError:
                gone = True
        if gone:
            stopped = str(e); break
        st["failed"] += 1
        log(f"FAILED {path}: {e}")
        man.write(f"FAILED\t{size}\t{mtime}\t{first}\t-\t{view}\t{esc(str(e))}\t{esc(path)}\n"); man.flush()

st["elapsed_s"] = round(time.time() - t0)
if stopped:
    log(f"STOPPED: {stopped} - run this again when the disk is back " + json.dumps(st)); sys.exit(2)
log("DONE " + json.dumps(st))
sys.exit(1 if st["failed"] or st["damaged"] else 0)
