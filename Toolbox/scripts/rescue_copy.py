#!/usr/bin/python3
"""
rescue_copy.py - copy a (possibly damaged) disk or folder to another disk, with a checksum of everything that was read.

  rescue_copy.py SOURCE DESTINATION LOGDIR [--tag T] [--xattrs] [--verified FILE] [--skip-root NAME]... [--skip-path REL]...

  * Never writes to the source (opened for reading only).
  * Every file is hashed (SHA-256) from the bytes that were read off the source, so the copy can be checked later without
    the source (verify_copy.py).
  * If the source disk disappears the copier waits until that same disk is back (its volume UUID is compared).  While it
    is away nothing is zero-filled, skipped or written down as failed; then it goes on with the piece it was reading.
  * What cannot be read is tried again in smaller pieces; spots that stay unreadable become zeros in the copy, and the
    file is listed as DAMAGED.  Folders and files that cannot be read at all are listed, too; nothing stops the copy.
  * It can be stopped (SIGTERM / SIGINT) and started again: finished files are not read again, a half-copied large file is
    continued.  Every 8 MiB piece of it is compared with the SHA-256 taken when it was read off the source
    (LOGDIR/TAG.partial/); pieces that were unreadable, are missing or do not match are read again.
  * Having gone through the source once, it goes through it a second time: what failed is tried again, and a file that
    was missed or has changed in the meantime is copied.
  * A file in the destination counts as copied only if the list says that this copier finished it, and no check has found
    it wrong (--verified).  The source file must still be that one: its size, its dates and the number by which the disk
    knows it.  What was in the destination before, and a copy from before that is better, longer, newer, or of another file
    (pictures that were numbered anew), gets another name; it is never overwritten.  The same content stays where it is, with
    the tags and the lock that the person has given it.  An empty file never replaces one with content.
  * What the person has put in the place of an incomplete copy, or made of a link or a file that was copied and checked, is
    left alone and mentioned ("changed_in_copy") until the source changes.  (.DS_Store files, which the Finder rewrites
    whenever somebody looks at a folder, are copied once.)
  * Symbolic links, dates, locks, hidden marks and run permission are copied, with --xattrs also extended attributes
    (Finder tags, colour labels, resource forks).

LOGDIR/TAG.manifest.tsv   one row per copied file / failed item; the last row of a path counts.  Last column: what the copy
                          still lacks of its attributes and dates (ATTRIBUTES, dates, flags: the next run tries again;
                          xattr, date_limit: the destination does not take it), or SHRUNK
LOGDIR/TAG.problems.tsv   what is wrong at the end of the run (kinds in capitals), and things to know (small letters).
                          DAMAGED, SHORT: incomplete.  FAILED_..., DIR_...: not copied.  ATTRIBUTES: tags or resource fork not
                          copied.  HALF_COPIED: begun, and gone from the source.  MISSING: gone from the source and from the copy.
                          SHRUNK: was not copied completely before, and is empty now, or shorter with the same date
                          Damaged folders: DIR_UNREADABLE: cannot be listed, or shows nothing after that.  DIR_PARTLY: the list
                          of what is in it broke off.  DIR_LOOP: it shows what is in a folder above it.  NOT_SHOWN: one name is
                          there twice, and macOS gives only one of the two files
LOGDIR/TAG.errors.tsv     everything that went wrong, also what went well later
LOGDIR/TAG.source.json    which disk this copy is of; a copy of another disk needs another LOGDIR or --tag
LOGDIR/TAG.result.json    how it ended: {"finished": false, ...} from before the first file until everything is done; the number
                          of rows in the manifest; and which folder the copy is in (if the next copy goes to another one, a
                          row counts there only for a file with the content that it names)

Exit code: 0 everything is copied; 1 finished, but some items could not be copied, or only in part;
           2 stopped by an error (destination full or gone, ...); 3 stopped by the person.

More options:
  --skip-path REL   leave out this file or folder (path relative to the source, at any depth); --skip-root NAME only at the top.
                    Also takes something off the list of problems that could not be copied and is not on the source any more
  --verified FILE   result of verify_copy.py (TAG.verified.tsv): what it found wrong is copied again
  --xattrs          on exFAT/FAT only tried where the source folder holds a "._NAME" file, which is where these formats keep
                    the attributes; the "._NAME" file itself is still copied as it is
  --duty ON:OFF     pace the source: after ON seconds of reading, pause OFF seconds (macOS' user-space exFAT driver
                    otherwise starves Finder).  --idle-full S drops the pauses while nobody has touched keyboard or
                    mouse for S seconds.  --speed-file F: its first word, re-read every 15 s, sets the mode:
                    auto (default) | duty | full | pause.
  Files of 32 MiB and more are read and written with F_NOCACHE, so a copy of many TB does not push other programs'
  data out of memory.

What it does not do:
  * Tags, comments, locks and permissions that a source file gets after it was copied do not come along, unless the file
    itself changes.  A tag that the person has taken off the copy comes back with a newer version of the file.
  * Half of a file that is gone from the source stays HALF_COPIED, and a folder that could not be read and shows nothing
    now stays DIR_UNREADABLE, until --skip-path says that this is all right.
  * A copy to which somebody has given another date counts as changed by the person; a wrong byte in it is not noticed then.
  * On exFAT and FAT a source file that is replaced by one of the same size, with the same dates, is not noticed.
The app's own copier (exfat-doctor copy) does not have the first two limits, and more tests have been made with it.

Rewritten 2026-12-11.  In the version before, a disk that vanished in the middle of a file of 32 MiB or more could leave up
to 64 MB of zeros in the copy, which then counted as OK, and an unreadable spot was forgotten when the copy was stopped
before the end of that file.  If this version finds the log of such a copy, it copies the files in question again.
"""
import os, sys, time, json, errno, hashlib, threading, queue, signal, argparse, unicodedata, fcntl, re, struct, subprocess
import ctypes, uuid, collections, plistlib, itertools
import stat as _stat

CHUNK = 8 * 1024 * 1024
SMALL = 256 * 1024
TINY = 4096
PARTIAL = ".rescue_partial"
THREAD_MIN = 4 * CHUNK            # files smaller than this are copied inline, and from the start again after a stop
F_NOCACHE = getattr(fcntl, "F_NOCACHE", 48)
XATTR_NOFOLLOW = 0x0001
MAX_PASSES = 6
SETTLE = 3.0                      # a disk that was just pulled out looks mounted for up to 1.5 s more (measured)
BACK_FOR = 2.0                    # the disk must be there for this long before the copy goes on
POLL = 0.5
RETRY = 0.3                       # an unreadable 256 KiB are tried 3 times, after 1, 2 and 3 times this long
FOLDER_GONE = 30.0                # the disk is there, but the source folder is not: for this long that may be a moment
HANG = 12.0                       # a stop waits this long for a read or write that does not come back
LAST_READ = 120.0                 # when a file is given up, a read of it that is still under way gets this long to come back
PAGE = 16384
# errors that a vanishing disk gives
DISK_ERRORS = (errno.EIO, errno.ENXIO, errno.ENODEV, errno.ENOTCONN, errno.ESTALE, errno.ETIMEDOUT, errno.EBADF)
# errors on the destination that concern one item only; every other one ends the copy
ITEM_ERRORS = (errno.ENAMETOOLONG, errno.EILSEQ, errno.EINVAL, errno.EPERM, errno.EACCES, errno.EISDIR, errno.ENOTDIR,
               errno.EEXIST, errno.ENOTEMPTY, errno.ENOTSUP, errno.EFBIG)
REFUSED = ITEM_ERRORS + (errno.E2BIG, errno.ERANGE)         # an attribute that this destination does not take
KEEP_FLAGS = _stat.UF_HIDDEN | _stat.UF_IMMUTABLE          # hidden, locked
FORK = b"com.apple.ResourceFork"
# the files of the log folder: TAG + one of these
OWN = (".manifest.tsv", ".log", ".errors.tsv", ".problems.tsv", ".source.json", ".result.json", ".progress.json", ".partial")
# attributes that only macOS itself may set
FINDER_MARKS = (b"com.apple.metadata:_kMDItemUserTags", b"com.apple.metadata:kMDItemFinderComment")
SYSTEM_XATTRS = (b"com.apple.provenance", b"com.apple.macl", b"com.apple.rootless")
MACHO = (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xfe\xed\xfa\xcf", b"\xfe\xed\xfa\xce", b"\xca\xfe\xba\xbf")

# names that this copier has made itself, because the destination cannot store the right one beside the others
MADE = re.compile(r" \(exfat-dup-\d+\)|~[0-9a-f]{8}(?=\.|$)")
# names: what HFS+ ignores when it compares two of them (found by trying every code point)
HFS_IGNORED = re.compile("[\u200c-\u200f\u202a-\u202e\u206a-\u206f\ufeff]")
# dates (seconds since 1970) that a format can store; others have turned into something else once the disk was ejected
DATES = {"hfs": (0, 2212122495), "exfat": (315532800, 4354819199), "msdos": (315532800, 4354819199)}

stop_requested = False


def say(line):
    """print; but when nobody can read it any more (the window has been closed, the program that reads this has ended), go on without it."""
    try:
        print(line.encode("utf-8", "replace").decode(), flush=True)
    except OSError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)


def on_signal(signum, frame):
    global stop_requested
    stop_requested = True


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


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


def ename(e):
    return errno.errorcode.get(e.errno, str(e.errno)) if isinstance(e, OSError) else type(e).__name__


class Fatal(Exception):
    """The copy cannot go on."""


class Stopped(Exception):
    """The person stopped the copy (or the writer gave up and the reader has to end)."""


class Gone(Exception):
    """The source disk is not there any more, or another one is in its place."""


class Changed(Exception):
    """The source file is not the version whose copy was begun."""


class Unwritable(Exception):
    """This one item cannot be stored in the destination."""

    def __init__(self, what, e):
        super().__init__(f"{what}: {e}"); self.e = e


# ---------- system calls that Python's os module does not have on macOS ----------
_libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
_libc.listxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int]
_libc.listxattr.restype = ctypes.c_ssize_t
_libc.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
_libc.getxattr.restype = ctypes.c_ssize_t
_libc.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
_libc.setxattr.restype = ctypes.c_int
_libc.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
_libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_longlong]
_libc.mmap.restype = ctypes.c_void_p
_libc.msync.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
_libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]


class _Attrlist(ctypes.Structure):
    _fields_ = [("bitmapcount", ctypes.c_uint16), ("reserved", ctypes.c_uint16), ("commonattr", ctypes.c_uint32),
                ("volattr", ctypes.c_uint32), ("dirattr", ctypes.c_uint32), ("fileattr", ctypes.c_uint32),
                ("forkattr", ctypes.c_uint32)]


class _Timespecs(ctypes.Structure):
    _fields_ = [("csec", ctypes.c_long), ("cnsec", ctypes.c_long), ("msec", ctypes.c_long), ("mnsec", ctypes.c_long)]


class _Statfs(ctypes.Structure):
    _fields_ = [("bsize", ctypes.c_uint32), ("iosize", ctypes.c_int32), ("blocks", ctypes.c_uint64),
                ("bfree", ctypes.c_uint64), ("bavail", ctypes.c_uint64), ("files", ctypes.c_uint64),
                ("ffree", ctypes.c_uint64), ("fsid", ctypes.c_int32 * 2), ("owner", ctypes.c_uint32),
                ("type", ctypes.c_uint32), ("flags", ctypes.c_uint32), ("subtype", ctypes.c_uint32),
                ("fstypename", ctypes.c_char * 16), ("mntonname", ctypes.c_char * 1024),
                ("mntfromname", ctypes.c_char * 1024), ("flags_ext", ctypes.c_uint32), ("reserved", ctypes.c_uint32 * 7)]


try:
    _statfs = getattr(_libc, "statfs$INODE64")             # Intel
except AttributeError:
    _statfs = _libc.statfs
_statfs.argtypes = [ctypes.c_char_p, ctypes.c_void_p]


def _xerr(what, path):
    n = ctypes.get_errno()
    return OSError(n, f"{what}: {os.strerror(n)}", path)


def xattr_list(path):
    p = os.fsencode(path)
    n = _libc.listxattr(p, None, 0, XATTR_NOFOLLOW)
    if n < 0:
        raise _xerr("listxattr", path)
    if n == 0:
        return []
    buf = ctypes.create_string_buffer(n)
    n = _libc.listxattr(p, buf, n, XATTR_NOFOLLOW)
    if n < 0:
        raise _xerr("listxattr", path)
    return [x for x in buf.raw[:n].split(b"\0") if x]


def xattr_get(path, name):
    p = os.fsencode(path)
    n = _libc.getxattr(p, name, None, 0, 0, XATTR_NOFOLLOW)
    if n < 0:
        raise _xerr("getxattr", path)
    buf = ctypes.create_string_buffer(max(n, 1))
    m = _libc.getxattr(p, name, buf, n, 0, XATTR_NOFOLLOW)
    if m < 0:
        raise _xerr("getxattr", path)
    return buf.raw[:m]


def xattr_set(path, name, value):
    if _libc.setxattr(os.fsencode(path), name, value, len(value), 0, XATTR_NOFOLLOW) != 0:
        raise _xerr("setxattr", path)


class _Stat:
    """A result of lstat with another creation date."""
    def __init__(self, st, birth):
        self.st, self.st_birthtime = st, birth

    def __getattr__(self, name):
        return getattr(self.st, name)


def lstat(path):
    """os.lstat; but Python 3.9 makes a huge and rounded number of a creation date before 1970 (file servers have such dates)."""
    st = os.lstat(path)
    if getattr(st, "st_birthtime", 0) < 1 << 62:
        return st
    al = _Attrlist(5, 0, 0x00000200, 0, 0, 0, 0); buf = ctypes.create_string_buffer(32)          # ATTR_CMN_CRTIME
    if _libc.getattrlist(os.fsencode(path), ctypes.byref(al), buf, 32, 1) != 0:                  # NOFOLLOW
        raise _xerr("getattrlist", path)
    sec, nsec = struct.unpack_from("=qq", buf.raw, 4)
    return _Stat(st, sec + nsec / 1e9)


def set_times(path, st):
    """Creation and modification date of st on path (a link itself, not what it points to)."""
    al = _Attrlist(5, 0, 0x00000200 | 0x00000400, 0, 0, 0, 0)      # ATTR_CMN_CRTIME | ATTR_CMN_MODTIME
    c = round(getattr(st, "st_birthtime", st.st_mtime) * 1e6) * 1000; m = st.st_mtime_ns
    t = _Timespecs(c // 10**9, c % 10**9, m // 10**9, m % 10**9)
    if _libc.setattrlist(os.fsencode(path), ctypes.byref(al), ctypes.byref(t), ctypes.sizeof(t), 1) != 0:      # NOFOLLOW
        os.utime(path, ns=(m, m), follow_symlinks=False)


def rename_new(path, new):
    """Rename; False if something has the new name already (it is never replaced)."""
    if _libc.renamex_np(os.fsencode(path), os.fsencode(new), 4) == 0:              # RENAME_EXCL
        return True
    if ctypes.get_errno() == errno.EEXIST:
        return False
    try:                                                   # perhaps a format that does not know this way of renaming
        os.lstat(new); return False
    except (FileNotFoundError, NotADirectoryError):
        pass
    os.rename(path, new)
    return True


def shut(fd):
    """Closes a file that was only read from.  An error now (the disk it is on has gone) means nothing, and the number is free all the same."""
    try:
        os.close(fd)
    except OSError:
        pass


def real_path(path):
    """The path of something as the disk spells it: it may have been asked for in other upper/lower case."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | 0x200000)                     # O_SYMLINK: a link itself
    try:
        return os.fsdecode(fcntl.fcntl(fd, 50, bytes(1024)).split(b"\0")[0])       # F_GETPATH
    finally:
        shut(fd)


def forget_cached(fd, offset):
    """Throw away what macOS has in memory of this page of a file, so that the next read asks the disk.  False if it cannot."""
    a = _libc.mmap(None, PAGE, 1, 1, fd, offset)                                   # PROT_READ, MAP_SHARED
    if a in (None, ctypes.c_void_p(-1).value):
        return False
    ok = _libc.msync(a, PAGE, 0x10 | 0x02) == 0                                    # MS_SYNC | MS_INVALIDATE
    _libc.munmap(a, PAGE)
    return ok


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


Volume = collections.namedtuple("Volume", "mount fstype uuid size share", defaults=("",))


def statfs(path):
    s = _Statfs()
    if _statfs(os.fsencode(path), ctypes.byref(s)) != 0:
        raise _xerr("statfs", path)
    return s


def room_on(path):
    """How many bytes can still be written there."""
    s = statfs(path)                                       # (os.statvfs has only 32 bits for the number of blocks)
    return s.bavail * s.bsize


def volume_of(path):
    """(the volume that holds path, its device node).  OSError when path is not there."""
    s = statfs(path)
    al = _Attrlist(5, 0, 0, 0x80000000 | 0x00040000, 0, 0, 0)      # ATTR_VOL_INFO | ATTR_VOL_UUID
    buf = ctypes.create_string_buffer(64); uid = None
    if _libc.getattrlist(s.mntonname, ctypes.byref(al), buf, 64, 0) == 0:
        uid = str(uuid.UUID(bytes=buf.raw[4:20])).upper()
    node = os.fsdecode(s.mntfromname)
    share = "" if s.flags & 0x1000 else re.sub("^//[^/@]*@", "//", node)       # MNT_LOCAL; without the name that was used to log in
    return Volume(os.fsdecode(s.mntonname), s.fstypename.decode(), uid, s.blocks * s.bsize, share), node


def same_disk(a, b):
    """Is b the disk that a was?  Its id tells; if macOS does not give it (any more), the address of a network share, whose size
    can change, or format and size have to do."""
    if a.uuid and b.uuid:
        return a.uuid == b.uuid
    return a.fstype == b.fstype and (a.share == b.share if a.share and b.share else a.size == b.size)


def same_volume(a, b):
    """... and is it mounted in the same place?"""
    return a.mount == b.mount and same_disk(a, b)


def noted(v, folder):
    """What the files of the log folder say about a disk and a folder on it."""
    return {"uuid": v.uuid, "share": v.share, "format": v.fstype, "bytes": v.size, "folder": os.path.relpath(folder, v.mount)}


def is_noted(d, v):
    """Is v the disk of such a note?"""
    return same_disk(Volume("", d.get("format"), d.get("uuid"), d.get("bytes"), d.get("share") or ""), v)


def flush_volume(path):
    """Have everything that was written to the volume really written, and wait for it."""
    try:
        if _libc.sync_volume_np(ctypes.c_char_p(os.fsencode(path)), 3) != 0:       # FULLSYNC | WAIT
            e = _xerr("sync", path)
            if e.errno not in (errno.ENOTSUP, errno.EINVAL, errno.ENOTTY):
                raise e
            os.sync()
    except AttributeError:
        os.sync()


def pread_all(fd, offset, length):
    """length bytes from offset; fewer only at the end of the file."""
    b = os.pread(fd, length, offset)
    if len(b) == length or not b:
        return b
    out = bytearray(b)
    while len(out) < length:
        b = os.pread(fd, length - len(out), offset + len(out))
        if not b:
            break
        out += b
    return bytes(out)


def units(name):
    """Length of a name the way HFS+ counts it."""
    return len(unicodedata.normalize("NFD", name).encode("utf-16-le", "surrogatepass")) // 2


def with_room(name, extra, limit=255):
    """NAME(extra).EXT, with NAME cut where the whole would be too long for a file name."""
    root, ext = os.path.splitext(name)
    if units(ext) > 40:
        root, ext = name, ""
    while root and units(root + extra + ext) > limit:
        root = root[:-1]
    return root + extra + ext


def whole_disks(node):
    """The physical disks a volume lies on (for APFS: those of its container); empty if that cannot be told."""
    if not node.startswith("/dev/"):
        return set()
    try:
        d = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", node], capture_output=True, timeout=20).stdout)
    except Exception:
        return set()
    parts = [x.get("APFSPhysicalStore") for x in d.get("APFSPhysicalStores", [])] or [d.get("ParentWholeDisk")]
    return {m.group() for m in (re.match(r"disk\d+", p or "") for p in parts) if m}


def not_mounted(path):
    """The /Volumes/NAME of path, if that is only a folder (or nothing) and not a mounted disk."""
    p = path.split("/")
    if len(p) > 2 and p[1] == "Volumes" and p[2] and not os.path.ismount("/Volumes/" + p[2]):
        return "/Volumes/" + p[2]
    return None


def holds(folder, path):
    """Is path inside folder?  Compared by device and inode: upper/lower case and links do not matter."""
    try:
        f = os.stat(folder)
    except OSError:
        return False
    while True:
        try:
            s = os.stat(path)
            if (s.st_dev, s.st_ino) == (f.st_dev, f.st_ino):
                return True
        except OSError:
            pass
        up = os.path.dirname(path)
        if up == path:
            return False
        path = up


def name_key(name, hfs=True):
    """The same for all names that a disk which ignores upper/lower case (HFS+: also some invisible characters) takes for one."""
    return unicodedata.normalize("NFD", HFS_IGNORED.sub("", name) if hfs else name).casefold()


def in_the_way(src, dst, log, tag, left_out, remap):
    """The item of the source that has to go where the log folder (a folder inside the copy) or a file in it is, if there is one."""
    if log == dst or holds(log, dst) and holds(dst, log):
        own = {name_key(tag + x) for x in OWN}
        try:
            return next((n for n in os.listdir(src) if name_key(remap.get(n, n)) in own and not left_out(n)), None)
        except OSError:
            return None
    way = []; p = log; at = src; rel = ""
    while holds(dst, os.path.dirname(p)) or os.path.dirname(p).startswith(dst.rstrip("/") + "/") or os.path.dirname(p) == dst:
        way.insert(0, os.path.basename(p)); p = os.path.dirname(p)      # (the destination need not be there yet)
    for i, name in enumerate(way):
        try:
            here = [n for n in os.listdir(at) if name_key(n if i else remap.get(n, n)) == name_key(name) and not left_out(os.path.join(rel, n))]
        except OSError:
            return None
        for n in here:
            p = os.path.join(at, n)
            if i == len(way) - 1 or os.path.islink(p) or not os.path.isdir(p):
                return os.path.join(rel, n)
        if not here:
            return None
        at = os.path.join(at, here[0]); rel = os.path.join(rel, here[0])
    return None


# ---------- pacing of the source ----------
class Throttle:
    """Mode = first word of the speed file (re-read every 15 s); default auto.
         auto   ON s of reading, then OFF s pause - but full speed while nobody has used keyboard/mouse for IDLE s
         duty   always ON s reading / OFF s pause
         full   no pauses
         pause  no reading until the file says otherwise"""

    def __init__(self, on, off, idle_full, speed_file, log, nap):
        self.on = on; self.off = off; self.idle_full = idle_full; self.speed_file = speed_file; self.log = log; self.nap = nap
        self.win = time.monotonic(); self.next_check = 0.0
        self.mode = "auto"; self.paced = True; self.desc = ""; self.idle = 0.0

    @staticmethod
    def user_idle_s():
        try:
            out = subprocess.run(["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4", "-k", "HIDIdleTime"],
                                 capture_output=True, text=True, timeout=10).stdout
            m = re.search(r'"HIDIdleTime" = (\d+)', out)
            return int(m.group(1)) / 1e9 if m else 0.0
        except Exception:
            return 0.0

    def check(self):
        mode = "auto"
        if self.speed_file:
            try:
                with open(self.speed_file, encoding="utf-8", errors="replace") as f:
                    w = f.read().split()
                if w and w[0].lower() in ("auto", "duty", "full", "pause"):
                    mode = w[0].lower()
            except OSError:
                pass
        if mode == "auto":
            self.idle = self.user_idle_s() if self.idle_full else 0.0
            paced = not (self.idle_full and self.idle >= self.idle_full)
        else:
            paced = mode == "duty"
        desc = "pause" if mode == "pause" else f"{mode}: " + (f"paced {self.on:g}s/{self.off:g}s" if paced else "full speed")
        if desc != self.desc:
            extra = f" (no keyboard/mouse input for {int(self.idle)} s)" if mode == "auto" and not paced else ""
            self.log(f"speed -> {desc}{extra}")
        self.mode = mode; self.paced = paced; self.desc = desc

    def __call__(self):
        now = time.monotonic()
        if now >= self.next_check:
            self.next_check = now + 15
            self.check()
        while self.mode == "pause":
            self.nap(5)
            self.check()
            now = self.win = time.monotonic()
        if self.paced:
            if now - self.win >= self.on:
                self.nap(self.off)
                self.win = time.monotonic()
        else:
            self.win = now


# ---------- what is known about every item ----------
# what became of an item in this run
NEW, KEPT, FAILED, DAMAGED, LINK, DIRBAD, SPECIAL = range(1, 8)
COUNTER = {NEW: "files_copied", KEPT: "files_skipped", FAILED: "files_failed", DAMAGED: "files_damaged",
           LINK: "links", DIRBAD: "dirs_failed", SPECIAL: "special"}
BAD_KINDS = (FAILED, DAMAGED, DIRBAD)
STATUS = ["", "OK", "DAMAGED", "SHORT", "SYMLINK", "DIR_OK", "SPECIAL", "GONE", "DIR_UNREADABLE", "FAILED", "EMPTY_NOW",
          "REPLACED", "FAILED_CHANGED"]
_REC = struct.Struct("<BBBqqqdqI32sQ")
Item = collections.namedtuple("Item", "status kind seen size mtime btime dst_mtime bad line digest ino", defaults=(b"", 0))


def status_code(s):
    try:
        return STATUS.index(s)
    except ValueError:
        return STATUS.index("DIR_UNREADABLE" if s.startswith("DIR_") else "FAILED")


ST_OK, ST_DAMAGED, ST_SHORT, ST_SYMLINK, ST_DIR = 1, 2, 3, 4, 5
ST_DIRBAD, ST_FAILED = STATUS.index("DIR_UNREADABLE"), STATUS.index("FAILED")
ST_EMPTY = STATUS.index("EMPTY_NOW")                       # empty on the source; the copy has a file with content there
ST_REPLACED = STATUS.index("REPLACED")                     # the person has put something else in its place in the copy
ST_CHANGED = STATUS.index("FAILED_CHANGED")                # it changed or vanished while it was being copied
ST_PART = (ST_DAMAGED, ST_SHORT)                           # incomplete copies
ST_WRITTEN = (ST_OK,) + ST_PART
ST_THERE = ST_WRITTEN + (ST_SYMLINK, ST_EMPTY, ST_REPLACED)                        # the copy has something for it
ST_MISSING = (ST_DIRBAD, ST_FAILED, ST_CHANGED)
ST_BAD = ST_PART + ST_MISSING
# what a finished copy can lack and that is a problem; everything else is a note
LACKING = {"ATTRIBUTES": "attributes (Finder tags, resource fork) not copied",
           "SHRUNK": "it was not copied completely before; now it is empty, or shorter with the same date (cut off by a repair of the disk?)"}


class Index:
    """The last manifest row of every path, packed (a copy can have millions of files)."""

    def __init__(self):
        self.d = {}; self.other_name = {}                   # other_name: paths stored under another name
        self.wrote = {}                                     # path -> (row, path in the copy) of its copy, when later rows are no copy
        self.copied = set()                                 # the numbers on the source disk of all files that were copied
        self.keys = None                                    # see at

    def get(self, rel):
        b = self.d.get(rel)
        return None if b is None else Item(*_REC.unpack(b))

    def put(self, rel, dst_rel, item):
        if item.status in ST_WRITTEN:
            self.wrote.pop(rel, None)
            if item.ino:
                self.copied.add(item.ino)
        else:
            old = self.get(rel)
            if old and old.status in ST_WRITTEN:
                self.wrote[rel] = (old, self.dst_rel(rel))
        self.d[rel] = _REC.pack(*item)
        if dst_rel != rel:
            self.other_name[rel] = dst_rel
        else:
            self.other_name.pop(rel, None)
        if self.keys is not None:
            self.add_key(rel)

    def add_key(self, rel):
        k = hash(name_key(self.dst_rel(rel))); there = self.keys.get(k, ())
        if rel not in there:
            self.keys[k] = there + (rel,)

    def at(self, place):
        """The items whose copy is at this place, in whatever upper/lower case the list has it: what was renamed on the source in this way only
        still has its old name in the copy."""
        if self.keys is None:                               # (made when it is needed for the first time)
            self.keys = {}
            for rel in self.d:
                self.add_key(rel)
        k = name_key(place)
        return [r for r in self.keys.get(hash(k), ()) if r in self.d and name_key(self.dst_rel(r)) == k]

    def dst_rel(self, rel):
        return self.other_name.get(rel, rel)

    def written(self, rel):
        """(row, path in the copy) of the last copy of it that was finished"""
        return self.wrote.get(rel) or (self.get(rel), self.dst_rel(rel))

    def drop(self, rel):
        for d in (self.d, self.other_name, self.wrote):
            d.pop(rel, None)


class Record:
    """What has been copied of one large file: a line "piece number, SHA-256 of the source bytes" for every 8 MiB piece,
    added after the piece was written.  A piece that could not be read completely: "number, BAD, SHA-256 of what was written,
    [[offset, length, error], ...]"."""

    def __init__(self, path, head):
        self.path = path; self.head = json.dumps(head, sort_keys=True); self.have = {}; self.part = {}; self.f = None
        n = -(-head["size"] // head["piece"])
        try:
            with open(path, encoding="utf-8", errors="replace", newline="\n") as f:
                if f.readline().rstrip("\n") == self.head:
                    for line in f:
                        p = line.rstrip("\n").split("\t")
                        if not line.endswith("\n") or not re.fullmatch("[0-9]{1,9}", p[0]) or int(p[0]) >= n:
                            continue
                        i = int(p[0]); self.have.pop(i, None); self.part.pop(i, None)
                        if len(p) == 2 and re.fullmatch("[0-9a-f]{64}", p[1]):
                            self.have[i] = p[1]
                        elif len(p) == 4:
                            self.part[i] = (p[2], p[3])
        except OSError:
            pass

    def begin(self):
        """Start writing: go on with the old record, or with a new one if there was nothing usable in it."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            go_on = self.have or self.part
            if go_on:
                cut_tail(self.path)
            self.f = open(self.path, "a" if go_on else "w", encoding="utf-8", newline="\n", buffering=1)
            if not go_on:
                self.f.write(self.head + "\n")
        except OSError as e:
            raise Fatal(f"cannot write {self.path}: {e}")

    def reset(self):
        self.have = {}; self.part = {}
        if self.f:
            self.f.close(); self.begin()

    def put(self, i, digest, bad):
        try:
            self.f.write(f"{i}\tBAD\t{digest}\t{json.dumps(bad)}\n" if bad else f"{i}\t{digest}\n")
        except OSError as e:
            raise Fatal(f"cannot write {self.path}: {e}")

    def fill(self, i, fd, offset, data, bad):
        """An earlier round may have read what this one could not: those parts are taken from the half-copied file."""
        try:
            digest, before = self.part[i][0], json.loads(self.part[i][1]); old = pread_all(fd, offset, len(data))
            if len(old) != len(data) or hashlib.sha256(old).hexdigest() != digest:
                return data, bad
            out = bytearray(data); left = []
            for o, n, why in bad:
                for p in range(o, o + n, TINY):
                    m = min(TINY, o + n - p)
                    if any(x < p + m and p < x + k for x, k, _ in before):
                        if left and left[-1][0] + left[-1][1] == p and left[-1][2] == why:
                            left[-1] = (left[-1][0], left[-1][1] + m, why)
                        else:
                            left.append((p, m, why))
                    else:
                        out[p - offset:p - offset + m] = old[p - offset:p - offset + m]
            return bytes(out), left
        except (KeyError, ValueError, TypeError, OSError):
            return data, bad

    def close(self, finished=False):
        if self.f:
            try:
                self.f.close()
            except OSError:
                pass
            self.f = None
        if finished:
            try:
                os.unlink(self.path)                      # this copier's own note about its own temporary file
            except OSError:
                pass


class SourceFile:
    """An open file of the source that can be opened again after the disk was away."""

    def __init__(self, path, rel, st, big):
        self.path = path; self.rel = rel; self.st = st; self.big = big; self.fd = -1
        self.reopen()

    def reopen(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            self.same(os.fstat(fd))
        except BaseException:
            shut(fd); raise
        if self.big:
            try:
                fcntl.fcntl(fd, F_NOCACHE, 1)
            except OSError:
                pass
        self.close(); self.fd = fd

    def same(self, s=None):
        s = s or os.fstat(self.fd)
        if s.st_size != self.st.st_size or abs(s.st_mtime_ns - self.st.st_mtime_ns) > 20_000_000:
            raise Changed(f"size {self.st.st_size} -> {s.st_size}, modified {self.st.st_mtime:.2f} -> {s.st_mtime:.2f}")

    def close(self):
        fd, self.fd = self.fd, -1                          # (first: the next file that is opened may get this number)
        if fd >= 0:
            shut(fd)


class Copier:
    def __init__(self, a):
        self.src = a.src.rstrip("/") or "/"
        self.dst = a.dst.rstrip("/") or "/"
        self.logdir = a.logdir; self.tag = a.tag
        self.skip_root = set(a.skip_root or [])
        self.skip_paths = set(p.strip("/") for p in (a.skip_path or []))
        self.xattrs = bool(a.xattrs)
        self.last_root = list(a.last_root or [])
        self.first_root = list(a.first_root or [])
        self.only_root = set(a.only_root or [])
        self.remap = dict(x.split("=", 1) for x in (a.remap_root or []))
        self.dry = a.dry_run
        self.lock = threading.Lock()
        self.halt = threading.Event()                      # the reading thread has to end
        self.st = dict(files_copied=0, files_skipped=0, files_failed=0, files_damaged=0, links=0, special=0, dirs=0,
                       dirs_failed=0, bytes_copied=0, bytes_skipped=0, bytes_bad=0, collisions=0, kept_aside=0,
                       changed_in_copy=0, skipped_by_config=0, xattr_items=0, xattr_set=0, xattr_fail=0, outages=0)
        self.t0 = time.time(); self.last_progress = 0.0
        self.current = ""; self.waiting = False; self.npass = 0
        self.detail = {}                                   # rel -> (status, why) of what is wrong now
        self.notes = {}                                    # (kind, rel) -> detail: things to know, nothing is lost
        self.lacks = {}                                    # rel -> {word: why}: attributes or dates that the copy still lacks
        self.shifts = set()                                # see same_version
        self.same_number = self.other_number = 0           # files with the number they had, and with another one, but the same content
        self.numbers = self.seen = None; self.came = {}    # see was_renamed, has_new_name; number -> path of what was copied again
        self.seen_at = -1e9; self.in_vain = 0              # in_vain: items in a row for which trying again did not help
        self.spot = None; self.unproven = 0                # (path, offset) of something on the source that could be read; see settle
        self.content = (None, None, None)                  # (path, stat, SHA-256) of the last file in the copy that was read
        os.makedirs(self.logdir, exist_ok=True)
        man = self._path(".manifest.tsv")
        self.f_manifest = self._append(".manifest.tsv", "status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime"
                                                        "\tbad_bytes\tlacks\n", True)
        self.had_log = os.path.exists(self._path(".log"))  # see load_manifest
        self.f_log = self._append(".log"); self.f_err = self._append(".errors.tsv", "time\tkind\terrno\tdetail\trelpath\n")
        self.src_vol, self.src_node = volume_of(self.src); self.src_dev = os.stat(self.src).st_dev
        self.xattr_native = self.src_vol.fstype not in ("exfat", "msdos")
        self.all_runnable = self.src_vol.fstype in ("exfat", "msdos", "ntfs", "smbfs")     # no permissions of their own
        self.index = Index(); self.nrows = self.torn = 0   # lines of the list, and those of them that are not complete
        self.load_manifest(man)
        self.unknown = self.check_source_record()          # rows up to this number may be about another disk
        self.bad_copy = set(); self.verified_path = a.verified; self._verified_ok = None
        if a.verified:
            self.bad_copy = self.read_verified(False)
        self.throttle = None
        if a.duty:
            on, off = (float(x) for x in a.duty.split(":"))
            self.throttle = Throttle(on, off, a.idle_full, a.speed_file, self.log, self.nap)
        self.dst_vol = None; self.dst_dev = None; self.dst_fd = -1; self.begun = False
        self.where = None; self.foreign = 0; self.cut_short = False        # see check_place
        self.twins = {}; self.inner = {}; self.half = {}   # see without_twins, inner_disks, halves
        self.met = set()                                    # folders that have got their dates in this run (the last one may have been cut off)

    # ---------- files of this copy ----------
    def _path(self, ext):
        return os.path.join(self.logdir, self.tag + ext)

    def _append(self, ext, header="", lock=False):
        p = self._path(ext)
        f = open(p, "a", encoding="utf-8", errors="surrogateescape", newline="\n", buffering=1)
        if lock:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Fatal(f"another copy with the same log folder is running: {self.logdir}")
            except OSError:
                pass
        cut_tail(p)
        if os.path.getsize(p) == 0 and header:
            f.write(header)
        return f

    def check_source_record(self):
        """One log folder belongs to one source: the files of two disks with the same name must not be mixed.  Returns how many
        rows were there before it was noted which disk they are about."""
        p = self._path(".source.json")
        now = dict(noted(self.src_vol, self.src), volume=os.path.basename(self.src_vol.mount), rows_before=self.nrows)
        try:
            with open(p, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
        if old and isinstance(old, dict):
            if old.get("folder") != now["folder"] or not is_noted(old, self.src_vol):
                raise Fatal(f"{self.logdir} belongs to a copy of another disk or folder ({old.get('volume')}: {old.get('folder')}); "
                            "use another log folder and another destination folder")
            return old["rows_before"] if isinstance(old.get("rows_before"), int) else 0
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False)
        os.replace(p + ".tmp", p)
        return self.nrows

    def check_place(self):
        """Which folder the copy is in.  If the copy before this one went to another folder, the rows until now (`foreign` is
        their number) say nothing about what is here: those files count only if their content is the one in the list."""
        self.where = dict(noted(self.dst_vol, os.path.realpath(self.dst)), node=os.stat(self.dst).st_ino, foreign=0)
        self.cut_short = self.nrows > 0                     # the run before this one did not come to its end, or nobody has noted it
        try:
            with open(self._path(".result.json"), encoding="utf-8") as f:
                old = json.load(f)
            self.cut_short = old["finished"] is not True; old = old["destination"]
            # (a folder that only got another name still has the same number)
            if is_noted(old, self.dst_vol) and (old["folder"] == self.where["folder"] or old["node"] == self.where["node"]):
                self.where["foreign"] = min(int(old["foreign"]), self.nrows)
            else:
                self.where["foreign"] = self.nrows
                self.log("the copy before this one went to another folder: the content of what is here already is compared with the list")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                            # nobody has noted it
        self.foreign = self.where["foreign"]

    def state(self, finished=False, code=-1, problems=0):
        """TAG.result.json: how the copy ended, for the check and for other programs.  "Not finished" is on the disk before
        anything is copied: after a crash the good end of an earlier run must not be found there."""
        p = self._path(".result.json")
        d = {"finished": finished, "code": code, "problems": problems, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": self.nrows,
             "torn": self.torn, "destination": self.where}
        try:
            os.fsync(self.f_manifest.fileno())
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(p + ".tmp", p)
            fd = os.open(p, os.O_RDONLY)
            try:
                fcntl.fcntl(fd, 51)                        # F_FULLFSYNC
            except OSError:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as e:
            raise Fatal(f"cannot write {p}: {e}")
        self.begun = True

    def resumed_by_old_version(self):
        out = set()
        try:
            with open(self._path(".log"), encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                for line in f:
                    m = re.match(r"\S+ \S+ resuming (.*) at \d+ of \d+$", line)
                    if m:
                        out.add(m.group(1))
        except OSError:
            pass
        return out

    def load_manifest(self, path):
        doubtful = self.resumed_by_old_version(); again = set(); nonsense = 0
        with open(path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            f.readline()
            for line in f:
                self.nrows += 1
                p = line.rstrip("\n").split("\t")
                if len(p) < 8:
                    self.torn += 1; continue
                rel = unesc(p[6]); status = status_code(p[0])
                if p[0] == "GONE":
                    self.index.drop(rel); self.lacks.pop(rel, None); again.discard(rel); continue
                if len(p) == 8 and status in ST_WRITTEN and (rel in doubtful or not self.had_log and p[1].isdecimal() and int(p[1]) >= THREAD_MIN):
                    status = ST_DAMAGED; again.add(rel)
                else:
                    again.discard(rel)
                try:
                    size, mtime, btime = int(p[1]), int(p[2]), int(p[3])
                    dst_mtime = float(p[8]) if len(p) > 8 and p[8] not in ("", "-") else float(mtime)
                    bad = int(p[9]) if len(p) > 9 and p[9] not in ("", "-") else -1
                    digest = b"" if p[5] in ("", "-") else bytes.fromhex(p[5]); ino = int(p[4])
                    if not (-1 <= bad <= max(size, 0) and -1e12 < dst_mtime < 1e12 and max(size, abs(mtime), abs(btime)) < 1 << 62
                            and size >= (0 if status in ST_WRITTEN else -1) and len(digest) in (0, 32) and 0 <= ino < 1 << 64):
                        raise ValueError
                except ValueError:
                    self.index.drop(rel); self.lacks.pop(rel, None); nonsense += 1      # nothing is known about it: copied again
                    continue
                self.index.put(rel, unesc(p[7]), Item(status, 0, 0, size, mtime, btime, dst_mtime, bad, self.nrows, digest, ino))
                if len(p) > 10 and p[10] not in ("", "-"):
                    self.lacks[rel] = dict.fromkeys(p[10].split(","), "from an earlier run")
                elif self.lacks and status not in ST_MISSING:
                    self.lacks.pop(rel, None)
        self.doubtful = again
        if again:
            self.log(f"{len(again)} large files were copied in two parts by the version before 2026-12-11, which could leave zeros in them: copied again"
                     if self.had_log else "the log of the version before 2026-12-11 is missing: which large files it copied in two parts (that could "
                     f"leave zeros in them) is not known - all {len(again)} are copied again")
        if nonsense or self.torn:
            self.log(f"{nonsense + self.torn} rows of the list make no sense (cut off, or impossible numbers) and are not used")

    def read_verified(self, ok):
        """Paths in the copy whose last check was OK (ok=True), or found something wrong, as {hash of the path: manifest row}."""
        out = {}
        try:
            with open(self.verified_path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                f.readline()
                for line in f:
                    p = line.rstrip("\n").split("\t")
                    if len(p) < 4 or not line.endswith("\n"):
                        continue
                    k = hash(unesc(p[3])); good = p[0] in ("OK", "REPLACED", "DAMAGED")
                    if p[0] == "MISSING" and not ok:
                        continue                           # says nothing about the content; what is there, the copier sees itself
                    if good == ok:
                        out[k] = int(p[4]) if len(p) > 4 and p[4].isdecimal() else 0
                    else:
                        out.pop(k, None)
        except OSError:
            pass
        return out

    # ---------- logging ----------
    def log(self, msg):
        line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
        try:
            self.f_log.write(line + "\n")
        except (OSError, ValueError):
            pass
        say(line)

    def err(self, kind, e, rel, detail=""):
        en = ename(e) if e is not None else "-"
        try:
            self.f_err.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{kind}\t{en}\t{esc(detail)}\t{esc(rel)}\n")
        except OSError as x:
            raise Fatal(f"cannot write the log {self._path('.errors.tsv')}: {x}")

    def row(self, status, size, mtime, btime, ino, digest, rel, dst_rel, dst_mtime="-", bad=0, left=()):
        """left: what the copy still lacks of its attributes and dates, {word: why}"""
        try:
            self.f_manifest.write(f"{status}\t{size}\t{mtime}\t{btime}\t{ino}\t{digest}\t{esc(rel)}\t{esc(dst_rel)}\t{dst_mtime}\t{bad}"
                                  f"\t{','.join(sorted(left)) or '-'}\n")
        except OSError as x:
            raise Fatal(f"cannot write the list of copied files {self._path('.manifest.tsv')}: {x}")
        self.nrows += 1
        if left:
            self.lacks[rel] = dict(left)
        elif status_code(status) not in ST_MISSING:
            self.lacks.pop(rel, None)

    def relist(self, rel, dst_rel, it, left=()):
        """One more row for a copy that stays as it is.  Returns the item with its new line number."""
        self.row(STATUS[it.status], it.size, it.mtime, it.btime, it.ino, it.digest.hex() if any(it.digest) else "-", rel, dst_rel,
                 f"{it.dst_mtime:.3f}", it.bad if it.bad >= 0 else "-", left)
        return it._replace(line=self.nrows)

    def progress(self, force=False):
        now = time.time()
        if not force and now - self.last_progress < 5 or not self.lock.acquire(blocking=force):
            return
        try:
            self.last_progress = now
            el = now - self.t0
            d = dict(self.st)
            d.update(elapsed_s=round(el), current=self.current, updated=time.strftime("%Y-%m-%d %H:%M:%S"),
                     avg_MBps=round(self.st["bytes_copied"] / 1e6 / el, 1) if el > 0 else 0,
                     speed=self.throttle.desc if self.throttle else "full", waiting_for_source=self.waiting, run=self.npass)
            tmp = self._path(".progress.json.tmp")
            with open(tmp, "w", encoding="utf-8", errors="replace") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, self._path(".progress.json"))
        except OSError:
            pass
        finally:
            self.lock.release()

    # ---------- the state of every item ----------
    def forget(self, rel):
        """Take back what the counters say about an item, before it is tried (again)."""
        it = self.index.get(rel)
        if it and it.kind:
            self.st[COUNTER[it.kind]] -= 1
            if it.kind in (NEW, DAMAGED):
                self.st["bytes_copied"] -= max(it.size, 0)
            elif it.kind == KEPT:
                self.st["bytes_skipped"] -= max(it.size, 0)
            if it.kind == DAMAGED:
                self.st["bytes_bad"] -= max(it.bad, 0)
            self.index.put(rel, self.index.dst_rel(rel), it._replace(kind=0))
        return it

    def mark(self, rel, dst_rel, kind, item):
        self.forget(rel)
        self.index.put(rel, dst_rel, item._replace(kind=kind, seen=self.npass))
        self.st[COUNTER[kind]] += 1
        if kind in (NEW, DAMAGED):
            self.st["bytes_copied"] += max(item.size, 0)
        elif kind == KEPT:
            self.st["bytes_skipped"] += max(item.size, 0)
        if kind == DAMAGED:
            self.st["bytes_bad"] += max(item.bad, 0)
        if kind not in BAD_KINDS:
            self.detail.pop(rel, None)

    def fail(self, rel, dst_rel, status, kind, e, detail="", st=None, what=FAILED):
        """An item that could not be copied (this time)."""
        size = st.st_size if st else -1; mt = st.st_mtime_ns // 10**9 if st else 0
        bt = int(getattr(st, "st_birthtime", 0)) if st else 0
        self.err(kind, e, rel, detail); cut = self.cut_off(rel, st) if st else {}
        self.row(status, size, mt, bt, st.st_ino if st else 0, "-", rel, dst_rel, left=cut and dict(self.lacks.get(rel, {}), **cut))
        self.mark(rel, dst_rel, what, Item(status_code(status), 0, 0, size, mt, bt, 0.0, 0, self.nrows, b"", st.st_ino if st else 0))
        why = " ".join(x for x in (ename(e) if e is not None else "", detail) if x)
        self.detail[rel] = (status, why)

    def cut_off(self, rel, st):
        """{"SHRUNK": why} for a file that could not be copied completely, and is empty now, or shorter than it was then with the same date."""
        last = self.index.get(rel); was = self.lacks.get(rel, {}).get("SHRUNK")
        if (last and last.status in ST_PART + (ST_FAILED,) and st.st_size < last.size
                and (st.st_size == 0 or self.zone_step(st.st_mtime_ns // 10**9 - last.mtime))):
            return {"SHRUNK": f"it had {last.size} bytes, now {st.st_size}"}
        return {"SHRUNK": was} if was and last and self.same_version(last, st) else {}

    def note(self, kind, rel, detail):
        if self.notes.get((kind, rel)) != detail:
            self.err(kind, None, rel, detail)
        self.notes[(kind, rel)] = detail

    # ---------- the source disk ----------
    def nap(self, seconds):
        end = time.monotonic() + seconds
        while True:
            if stop_requested or self.halt.is_set():
                raise Stopped()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.25))

    def source_here(self, path=None):
        """Is the disk that the copy began with mounted in its place?"""
        try:
            vol, node = volume_of(path or self.src)
        except OSError:
            return False
        return same_volume(self.src_vol, vol) and (not node.startswith("/dev/") or os.path.exists(node))

    def need_source(self):
        if not self.source_here():
            raise Gone()

    def alive(self):
        """Does the source disk really answer?  Only reading something that could be read before proves that: names and dates
        macOS still has in memory for a while after a disk was pulled out."""
        if not self.spot:
            return False
        try:
            fd = os.open(self.spot[0], os.O_RDONLY)
            try:
                return forget_cached(fd, self.spot[1]) and len(os.pread(fd, PAGE, self.spot[1])) > 0
            finally:
                shut(fd)
        except OSError:
            return False

    def settle(self):
        """Before a read error is taken for a bad spot: unless the disk proves that it is there, give it the time to disappear."""
        t = time.monotonic()
        while True:
            self.need_source()
            if self.in_vain >= 20:
                return
            if self.alive():
                self.unproven = 0; return
            left = SETTLE - (time.monotonic() - t) if self.unproven < 20 else 0      # without a proof it gets that time 20 times in a row
            if left <= 0:
                self.unproven += 1; return
            self.nap(min(left, 0.25))

    def gate(self):
        """Before every piece of work on the source: stop, pause and pacing, and once a second whether the disk is there."""
        if stop_requested or self.halt.is_set():
            raise Stopped()
        if self.throttle is not None:
            self.throttle()
        now = time.monotonic()
        if now - self.seen_at > 1.0:
            if not self.source_here():
                self.wait_for_source(self.current)
            self.seen_at = now

    def wait_for_source(self, why):
        self.st["outages"] += 1
        self.log(f"SOURCE DISK GONE ({why}) - waiting for {self.src_vol.mount} to come back; the copy then goes on by itself")
        t = time.monotonic(); said = t; since = None; other = False; no_folder = None
        self.waiting = True
        try:
            while True:
                self.nap(POLL)
                now = time.monotonic()
                ok = self.source_here()
                if ok:
                    try:
                        os.listdir(self.src)               # it must really answer
                    except OSError:
                        ok = False
                if ok:
                    since = since or now
                    if now - since >= BACK_FOR:
                        break
                else:
                    since = None
                    where = None if other else self.elsewhere()
                    if where:
                        other = True; self.log(where)
                    if self.source_here(self.src_vol.mount) and not os.path.isdir(self.src):
                        no_folder = no_folder or now
                        if now - no_folder > FOLDER_GONE:
                            raise Fatal(f"the disk {self.src_vol.mount} is there, but the folder {self.src} is not on it any more")
                    else:
                        no_folder = None
                self.progress()
                if now - said >= 600:
                    said = now; self.log(f"still waiting for the source disk ({now - t:.0f} s)")
        finally:
            self.waiting = False
        self.seen_at = time.monotonic(); self.unproven = 0
        self.log(f"the source disk is back after {time.monotonic() - t:.0f} s - going on")

    def elsewhere(self):
        """Something worth telling while waiting: another disk is in the place, or the disk is back in another place."""
        try:
            vol, _ = volume_of(self.src)
            if vol.mount == self.src_vol.mount and not same_volume(self.src_vol, vol):
                return f"another disk is at {self.src_vol.mount}; still waiting for the one this copy began with"
        except OSError:
            pass
        try:
            for n in os.listdir("/Volumes"):
                vol, _ = volume_of(os.path.join("/Volumes", n))
                if self.src_vol.uuid and vol.uuid == self.src_vol.uuid and vol.mount != self.src_vol.mount:
                    return (f"the source disk is {vol.mount} now instead of {self.src_vol.mount}: give it its old name back if it was renamed, "
                            "or eject it and plug it in again")
        except OSError:
            pass
        return None

    def on_source(self, why, fn):
        """fn() reads something of the source.  If it fails because the disk is gone: wait for the disk, then again.  Another
        error of the disk is believed only when it comes again; from the second round on, after which nobody may try it any
        more, only after three more tries."""
        tries = 0
        while True:
            self.gate()
            try:
                r = fn(); self.in_vain = 0
                return r
            except OSError as e:
                try:
                    if e.errno in DISK_ERRORS:
                        self.settle()
                    else:
                        self.need_source()
                except Gone:
                    self.wait_for_source(why); tries = 0; continue
                tries += 1
                if e.errno not in DISK_ERRORS or tries > (3 if self.npass > 1 and self.in_vain < 20 else 1):
                    self.in_vain += e.errno in DISK_ERRORS
                    raise
            self.nap(RETRY * (tries - 1))

    def vanished(self, path, e):
        """Files of a disk in use come and go: what is not there is no failure if it is not listed any more either."""
        if not isinstance(e, FileNotFoundError) or path == self.src:
            return False
        d, name = os.path.split(path)
        try:
            return name not in os.listdir(d) and self.source_here()
        except OSError as x:
            return self.vanished(d, x)

    # ---------- robust read ----------
    def read_block(self, f, offset, length):
        """Return (data, bad_ranges) of the source file f; data is shorter than length only at the end of the file.
        While the disk is away this waits: what cannot be read for that reason is never replaced by zeros."""
        while True:
            self.gate()
            try:
                data, bad = self._read_once(f, offset, length)
                if data and not bad:
                    self.spot = (f.path, offset - offset % PAGE)
                return data, bad
            except Gone:
                self.wait_for_source(f"while reading {f.rel} at {offset}")
                self.on_source(f"while opening {f.rel} again", f.reopen)

    def _read_once(self, f, offset, length):
        try:
            return pread_all(f.fd, offset, length), []
        except OSError:
            pass
        self.settle()
        try:
            f.reopen()                                     # a descriptor from before a short absence fails for ever
            return pread_all(f.fd, offset, length), []
        except OSError:
            self.need_source()
        out = bytearray(); bad = []; dead = 0
        pos = offset; end = offset + length

        def lost(p, n, e):
            out.extend(bytes(n))
            if bad and bad[-1][0] + bad[-1][1] == p and bad[-1][2] == ename(e):
                bad[-1] = (bad[-1][0], bad[-1][1] + n, bad[-1][2])
            else:
                bad.append((p, n, ename(e)))
        while pos < end:
            n = min(SMALL, end - pos); piece = None
            quick = dead >= 20                             # 5 MiB unreadable in a row: one try for each further block
            for attempt in range(1 if quick else 3):
                try:
                    piece = pread_all(f.fd, pos, n); break
                except OSError as e:
                    error = e
                    self.nap(0 if quick else RETRY * (attempt + 1)); self.need_source()
            if piece is not None:
                out += piece; dead = 0
                if len(piece) < n:
                    break
            elif quick:
                lost(pos, n, error)
            else:
                dead += 1; eof = False
                for p2 in range(pos, pos + n, TINY):       # finer: salvage what we can inside this 256K
                    m = min(TINY, pos + n - p2); self.nap(0)   # a failing disk may need seconds for each of these
                    try:
                        t = pread_all(f.fd, p2, m)
                    except OSError as e:
                        lost(p2, m, e); continue
                    out += t
                    if len(t) < m:
                        eof = True; break
                self.need_source()
                if eof:
                    break
            pos += n
        if bad:
            self.settle()                                  # and not because the disk was pulled out in the meantime
            try:
                os.fstat(f.fd)
            except OSError:
                raise Gone()                               # it was, and is back already: this descriptor is dead
        return bytes(out), bad

    # ---------- the destination ----------
    def dst_here(self):
        try:
            return self.dst_vol is None or same_volume(self.dst_vol, volume_of(self.dst)[0])
        except OSError:
            return False

    def dst_error(self, what, e):
        if not self.dst_here():
            raise Fatal(f"the destination disk is gone ({what}: {e})")
        if e.errno in ITEM_ERRORS:
            raise Unwritable(what, e)
        if e.errno == errno.ENOSPC:
            raise Fatal(f"the destination disk is full ({what})")
        raise Fatal(f"DESTINATION WRITE ERROR: {what}: {e}")

    def look(self, p, read=None):
        """lstat (or readlink) of something in the destination; None only if there is nothing.  Any other error does not prove that."""
        for k in (1, 2, 3, 0):
            try:
                return (read or os.lstat)(p)
            except (FileNotFoundError, NotADirectoryError):
                return None
            except OSError as e:
                if k == 0 or e.errno in ITEM_ERRORS:
                    if self.dst_here():
                        raise Unwritable(f"cannot look at {os.fsdecode(p)}", e)
                    self.dst_error(f"cannot look at {os.fsdecode(p)}", e)
            self.nap(RETRY * k)

    def to_dst(self, what, fn, *paths):
        """fn() writes to the destination.  A lock on one of paths (set by this copier on an earlier run) is lifted."""
        try:
            return fn()
        except PermissionError as e:
            if not self.unlock(paths):
                self.dst_error(what, e)
        except OSError as e:
            self.dst_error(what, e)
        try:
            return fn()
        except OSError as e:
            self.dst_error(what, e)

    @staticmethod
    def unlock(paths):
        done = False
        for p in paths:
            try:
                fl = os.lstat(p).st_flags
                if fl & _stat.UF_IMMUTABLE:
                    os.chflags(p, fl & ~_stat.UF_IMMUTABLE, follow_symlinks=False); done = True
            except OSError:
                pass
        return done

    def make_dir(self, ddir, rel):
        """True if the folder had to be made."""
        ds = self.look(ddir)
        if ds and _stat.S_ISDIR(ds.st_mode):
            return False
        if ds:                                              # a file with the folder's name
            self.set_apart(rel, ds, self.place(ddir), self.keep_aside(ddir))
        self.to_dst(f"cannot make the folder {ddir}", lambda: os.mkdir(ddir, 0o755), os.path.dirname(ddir))
        ds = self.look(ddir)
        if not ds or ds.st_dev != self.dst_dev:
            raise Fatal(f"the destination disk is gone ({ddir} would be on another disk)")
        return True

    def has_content(self, path, digest, ds):
        """Is the content of a file in the destination the one with this SHA-256?  None if nobody can tell."""
        if not any(digest):
            return None
        now = (ds.st_ino, ds.st_size, ds.st_mtime_ns, ds.st_ctime_ns)
        if self.content[:2] != (path, now):
            h = hashlib.sha256()
            try:
                with open(path, "rb", buffering=0) as f:
                    fcntl.fcntl(f, F_NOCACHE, 1)
                    for b in iter(lambda: f.read(CHUNK), b""):
                        h.update(b); self.nap(0); self.progress()
            except OSError:
                return None
            self.content = (path, now, h.digest())
        return self.content[2] == digest

    def in_log(self, dp):
        """Does this path in the copy belong to the log folder (which may lie in the destination, or be the same folder)?"""
        d, name = os.path.split(dp)
        if holds(self.logdir, self.dst):                   # the same folder, or one above it
            return holds(d, self.logdir) and name_key(name) in {name_key(self.tag + x) for x in OWN}
        return holds(dp, self.logdir) or holds(self.logdir, d)

    def keep_aside(self, dp, rel="", label="原来就在这里的", what="what was there before", path=""):
        """Something is in the way that this copy did not write, or that is better: it gets another name, one that is free.  (path: it is
        not at dp, but there.)"""
        if self.in_log(dp):
            raise Fatal(f"the log folder {self.logdir} is where {rel or dp} has to go: use another log folder")
        d, name = os.path.split(dp); path = path or dp; was = self.place(path); new = ""; ds = self.look(path)

        def away():
            nonlocal new
            for k in itertools.count(1):
                new = os.path.join(d, with_room(name, f" ({label} {k})"))
                if self.look(new) is None and rename_new(path, new):
                    return
        self.to_dst(f"cannot rename {path}", away, path, d)
        if ds and ds.st_flags & _stat.UF_IMMUTABLE:
            self.set_marks(new, ds, rel)
        self.st["kept_aside"] += 1
        self.note("kept_aside", rel or os.path.relpath(dp, self.dst), f"{what} is now called {os.path.basename(new)}")
        now = os.path.relpath(new, self.dst); self.moved(was, now, rel, bool(ds) and _stat.S_ISDIR(ds.st_mode))
        return now

    def place(self, dp):
        """The path of something in the copy (relative to it), spelled as it is on the disk."""
        try:
            return os.path.relpath(real_path(dp), real_path(self.dst))
        except OSError:
            return os.path.relpath(dp, self.dst)

    def listed_at(self, place):
        """The items of the list whose copy is at this place."""
        x = self.index; names = {place, unicodedata.normalize("NFC", place), unicodedata.normalize("NFD", place)}

        def who(p):
            ds = self.look(os.path.join(self.dst, p)); return ds and (ds.st_dev, ds.st_ino)
        items = [n for n in names if n in x.d and n not in x.other_name and x.get(n).status in ST_THERE]
        if not items:                                       # under another name?  (Where upper and lower case count, two files can be there)
            here = who(place); items = [r for r in x.at(place) if x.get(r).status in ST_THERE and who(x.dst_rel(r)) == here]
        return items

    def moved(self, was, now, rel, folder=False):
        """What was called `was` in the copy is called `now`, or (None) it is listed as rel from now on.  If it, or what is in
        it, is in the list, the list has to follow, or every check would miss it or compare the wrong file."""
        x = self.index
        try:
            hits = self.listed_at(was)
        except Unwritable:
            if not now:
                raise
            hits = [r for r in x.at(was) if x.get(r).status in ST_THERE]       # (renamed already: an error must not keep the list from following)
        if folder:
            k = name_key(was) + "/"; same = tuple(unicodedata.normalize(f, was) + "/" for f in ("NFC", "NFD"))
            hits += [r for r in x.d if name_key(x.dst_rel(r)).startswith(k)
                     and (x.dst_rel(r).startswith(same) or not os.path.lexists(os.path.join(self.dst, x.dst_rel(r))))]
        for r in hits:
            it = x.get(r); d = x.dst_rel(r)
            if r == rel or it is None or it.status not in ST_THERE:
                continue
            if now:
                to = "/".join([now] + d.split("/")[was.count("/") + 1:])
                x.put(r, to, self.relist(r, to, it, self.lacks.get(r, ())))
            else:
                self.forget(r); self.row("GONE", -1, 0, 0, 0, "-", r, d); x.drop(r)

    def set_apart(self, rel, ds, was, now):
        """The source has a folder now where it had a file that was copied.  Rows about the folder can follow, and the last row of a path
        counts: so the copy of the file goes by its new name in the list, too, like that of a file that is not on the source any more."""
        x = self.index; last = x.get(rel); name = os.path.join(os.path.dirname(rel), os.path.basename(now))
        failed = last and last.status in ST_MISSING; it, d = x.written(rel) if failed else (last, x.dst_rel(rel))
        if (it and it.status in ST_THERE and (it.status == ST_REPLACED or _stat.S_ISLNK(ds.st_mode) == (it.status == ST_SYMLINK))
                and name_key(d) in (name_key(was), name_key(now)) and name not in x.d):
            left = self.lacks.get(rel, ()); said = (rel, x.dst_rel(rel), last)
            if not failed:
                self.forget(rel)
            self.row("GONE", -1, 0, 0, 0, "-", rel, d); x.drop(rel)
            if failed:
                x.put(*said[:2], self.relist(*said))        # what has been found out about the folder since
            x.put(name, now, self.relist(name, now, it._replace(kind=0), left))

    def can_store(self, ddir, dname):
        p = os.path.join(ddir, dname)
        if len(dname) > 60 or len(p) > 300:
            try:
                os.lstat(p); return True
            except OSError as e:
                if e.errno in (errno.ENAMETOOLONG, errno.EILSEQ, errno.EINVAL):
                    return False
        if self.plain(dname) == dname:
            return True
        q = self.partial_path(p)                            # characters that may not be allowed: only a try can tell
        try:
            os.close(os.open(q, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
        except OSError as e:
            return e.errno not in (errno.ENAMETOOLONG, errno.EILSEQ, errno.EINVAL)
        os.unlink(q)
        return True

    def plain(self, name):
        """name with "_" for every character that the destination may refuse."""
        if self.dst_vol.fstype in ("exfat", "msdos", "ntfs", "smbfs"):
            name = re.sub(r'[\x00-\x1f"*:<>?\\|]|[. ]$', "_", name)
        return name if name.isascii() else "".join("_" if unicodedata.category(c) in ("Cn", "Cs") else c for c in name)

    def fitting(self, ddir, name, dname):
        """dname, or a name made from it if the destination cannot store this one."""
        if self.dry or self.can_store(ddir, dname):
            return dname
        for limit in (240, 120, 60, 30):
            d = with_room(self.plain(dname), "~" + hashlib.sha256(os.fsencode(name)).hexdigest()[:8], limit)
            if self.can_store(ddir, d):
                return d
        return dname                                        # the folders above it are too long already: listed as not copied

    def partial_path(self, dp):
        d, name = os.path.split(dp)
        if units(name) + len(PARTIAL) > 255:
            name = "." + hashlib.sha256(os.fsencode(name)).hexdigest()[:24]
        return os.path.join(d, name + PARTIAL)

    def open_dst(self, path, flags):
        def go():
            try:
                return os.open(path, flags | os.O_CREAT | os.O_NOFOLLOW, 0o644)
            except PermissionError:
                if not os.path.isfile(path):
                    raise
                self.unlock((path,)); os.chmod(path, 0o644)        # written on an earlier run, and read-only already, like its original
                return os.open(path, flags | os.O_CREAT | os.O_NOFOLLOW, 0o644)
        fd = self.to_dst(f"cannot create {path}", go, path, os.path.dirname(path))
        if os.fstat(fd).st_dev != self.dst_dev:
            os.close(fd); raise Fatal(f"the destination disk is gone ({path} would be on another disk)")
        return fd

    def write_at(self, fd, data, offset, path):
        try:
            mv = memoryview(data); w = 0
            while w < len(mv):
                w += os.pwrite(fd, mv[w:], offset + w)
        except OSError as e:
            self.dst_error(f"writing {path}", e)

    # ---------- extended attributes, dates, marks ----------
    def copy_xattrs(self, src, dst, rel, again=False):
        """Read the attributes the source shows for src (on exFAT they come from its ._ file) and set them on dst; `again`: only
        those that dst does not have yet.  Returns what is missing: {"ATTRIBUTES": why} if something could not be read, or the
        resource fork not be stored, {"xattr": why} if the destination does not take something."""
        left = {}

        def trouble(kind, e, label=""):
            if kind == "xattr_set":
                if e.errno == errno.ENOSPC or not self.dst_here():
                    self.dst_error(f"writing the attributes of {dst}", e)
                lost = e.errno not in REFUSED or label == FORK.decode()
            else:                                          # (exFAT/FAT: the ._ file with the attributes is in the copy as well)
                lost = e.errno in DISK_ERRORS or self.xattr_native
            self.st["xattr_fail"] += 1; self.err(kind, e, rel, label)
            left["ATTRIBUTES" if lost else "xattr"] = f"{label} {ename(e)}".strip()
        self.st["xattr_items"] += 1
        try:
            names = self.on_source(f"while reading the attributes of {rel}", lambda: xattr_list(src))
        except OSError as e:
            # (ENOTSUP: a disk without attributes.  EPERM for a "._" file: where attributes lie in such files, it can have none itself)
            none = e.errno == errno.ENOTSUP or (e.errno == errno.EPERM and os.path.basename(src).startswith("._"))
            if not none and not self.vanished(src, e):
                trouble("xattr_list", e)
            return left
        try:
            have = set(xattr_list(dst)) if again and names else ()
        except OSError as e:
            trouble("xattr_set", e); return left
        for nm in names:
            if nm in SYSTEM_XATTRS or nm in have:
                continue
            label = nm.decode("utf-8", "replace")
            try:
                v = self.on_source(f"while reading the attributes of {rel}", lambda: xattr_get(src, nm))
            except OSError as e:
                if e.errno != errno.ENOATTR and not self.vanished(src, e):     # (ENOATTR: taken away since)
                    trouble("xattr_get", e, label)
                continue
            try:
                xattr_set(dst, nm, v)
                self.st["xattr_set"] += 1
            except OSError as e:
                trouble("xattr_set", e, label)
        return left

    def set_marks(self, dst, st, rel):
        """Locked and hidden, as on the source; last of all, because a locked file cannot be changed any more."""
        want = getattr(st, "st_flags", 0) & KEEP_FLAGS
        if want:
            try:
                os.chflags(dst, os.lstat(dst).st_flags | want, follow_symlinks=False)
            except OSError as e:
                if e.errno not in (errno.ENOTSUP, errno.EINVAL):
                    self.err("flags", e, rel)
                    return {"flags": ename(e)}
        return {}

    def dress(self, sp, path, rel, st, head, has_ad, again=False):
        """Give a file in the copy its attributes, permissions and dates.  Returns what it still lacks: {word: why}."""
        left = self.copy_xattrs(sp, path, rel, again) if self.wants_xattrs(has_ad) else {}
        mode = self.mode_for(st, head, os.path.basename(sp))
        try:
            if mode != 0o644:
                os.chmod(path, mode)
        except OSError as e:
            self.err("mode", e, rel); self.note("mode", ".", f"this disk does not take the permissions of files ({ename(e)})")
        try:
            set_times(path, st)
        except OSError as e:
            self.err("dates", e, rel); left["dates"] = ename(e)
        if not self.date_fits(st.st_mtime):
            left["date_limit"] = f"its date {time.strftime('%Y-%m-%d %H:%M', time.gmtime(st.st_mtime))} cannot be stored on this disk"
        return left

    def add_to(self, sp, dp, rel, st, ds, head, has_ad):
        """Give a file that is in the copy already (ds: its lstat) what it lacks of attributes and dates.  What the person has given it stays:
        tags, a comment, a lock.  Returns what it still lacks."""
        self.unlock((dp,))
        try:
            if not ds.st_mode & 0o200:                     # no attributes can be given to a file that is read-only
                self.to_dst(f"cannot change {dp}", lambda: os.chmod(dp, ds.st_mode & 0o777 | 0o200))
            left = self.dress(sp, dp, rel, st, head, has_ad, True)
        finally:
            self.set_marks(dp, ds, rel)
        left.update(self.set_marks(dp, st, rel))
        return left

    def mend(self, sp, dp, rel, dst_rel, st, has_ad):
        """A finished copy still lacks something of its attributes or dates: try that once more."""
        it = self.index.get(rel)
        try:
            ds = self.look(dp)
            if it.status != ST_OK or not self.ours(dp, it, ds):
                return
            with open(dp, "rb") as f:
                head = f.read(4)
            left = {w: x for w, x in self.lacks[rel].items() if w == "SHRUNK" or w in ("ATTRIBUTES", "xattr") and not self.wants_xattrs(has_ad)}
            left.update(self.add_to(sp, dp, rel, st, ds, head, has_ad))
            dmt = round(os.lstat(dp).st_mtime, 3)
        except (OSError, Unwritable) as e:
            self.err("mend", getattr(e, "e", e), rel); return
        if left.keys() != self.lacks[rel].keys() or dmt != it.dst_mtime or it.line <= self.foreign:
            self.index.put(rel, dst_rel, self.relist(rel, dst_rel, it._replace(dst_mtime=dmt), left))
        else:
            self.lacks[rel] = left

    def mode_for(self, st, head, name):
        """Permissions for the copy.  exFAT has none (the Mac shows every file as runnable): programs and scripts only."""
        if self.all_runnable:
            run = head[:2] == b"#!" or head[:4] in MACHO or name.lower().endswith((".command", ".tool"))
            return 0o755 if run else 0o644
        return (st.st_mode & 0o777) | 0o400

    # ---------- one file ----------
    def same_version(self, it, st):
        """Is the source file still the one that the row is about?"""
        if it.size != st.st_size or self.another_file(it, st):
            return False
        dm = st.st_mtime_ns // 10**9 - it.mtime; db = int(getattr(st, "st_birthtime", it.btime)) - it.btime
        if dm:
            # exFAT dates written without a time zone move when the Mac's time zone changes: both dates by the same step.  That is
            # believed only after the content of one file whose dates moved by this much was compared (see finish)
            return dm in self.shifts and abs(db - dm) <= 1
        # The same date, but made at another time: another file.  (On exFAT one of the two dates can be without a time zone, and moves with the
        # Mac's; but the file can also have been saved again exactly that much later: it is read once and compared.)
        return abs(db) <= 2

    def zone_step(self, dm):
        """Is that no difference between two dates, or one that another time zone of the Mac makes on an exFAT or FAT disk?"""
        return not dm or not self.xattr_native and abs(dm) <= 14 * 3600 and dm % 900 == 0

    def another_file(self, it, st):
        """Does the disk know this file by another number than the one that was copied?  Pictures of a sequence that were numbered anew
        have the same size, and often the same date."""
        return 0 != it.ino != st.st_ino and st.st_size > 0 and self.keeps_numbers()

    def keeps_numbers(self):
        """Servers, and disks on which nearly all files turn out to have other numbers and the same content, do not."""
        return not self.src_vol.share and not 20 <= self.other_number > 10 * self.same_number

    def was_renamed(self, st):
        """Does the list know this file of the source (its number, size and date) by another name?  Then it is not a new version of what had
        its name before."""
        if self.numbers is None:                           # (made when it is needed for the first time: the list still has the names from before)
            items = itertools.chain((Item(*_REC.unpack(b)) for b in self.index.d.values()), (i for i, _ in self.index.wrote.values()))
            self.numbers = {hash((i.ino, i.size, i.mtime)) for i in items if i.ino and i.status in ST_WRITTEN}
        return hash((st.st_ino, st.st_size, st.st_mtime_ns // 10**9)) in self.numbers

    def same_file(self, it, st):
        """Is this still the file that was copied, worked on since?  Or another one that has got its name: a camera counts anew when its clips
        were deleted, and then the copy may be all there is of the first one.  The creation date tells; with pictures that were made one right
        after the other, the number."""
        db = int(getattr(st, "st_birthtime", it.btime)) - it.btime
        if self.another_file(it, st) and (st.st_ino in self.index.copied or st.st_mtime_ns // 10**9 - self.date_now(it, st) < 60):
            return False                                    # (the first: it was copied under another name before)
        return any(abs(db - s) <= 2 for s in (0, *self.shifts))

    def date_now(self, it, st):
        """The date of this row, or the one that it has now because the Mac is in another time zone (the creation date shows that): the later of
        the two.  What may be older is not taken for newer."""
        db = int(getattr(st, "st_birthtime", it.btime)) - it.btime
        return it.mtime + max((s for s in self.shifts if s > 0 and abs(db - s) <= 2), default=0)

    def has_new_name(self, it):
        """Is this file there on the source under another name now?  (At the end of the run.)"""
        if self.seen is None:
            items = (Item(*_REC.unpack(b)) for b in self.index.d.values())
            self.seen = {(i.ino, i.size, i.mtime): i.status for i in items
                         if i.ino and i.size > 0 and i.kind and (i.seen == self.npass or i.status not in ST_BAD)}
        return self.keeps_numbers() and (it.ino, it.size, it.mtime) in self.seen

    def is_elsewhere(self, rel, old):
        """Has the file that this old copy is of come up under another name in this run?  (Pictures that were numbered anew.)"""
        r = self.came.get(old.ino); it = self.index.get(r) if r and r != rel else None
        if it is None or it.kind != NEW or it.digest != old.digest:
            return False
        there = os.path.join(self.dst, self.index.dst_rel(r)); ds = self.look(there)
        return ds is not None and self.has_content(there, old.digest, ds) is True      # (read back: whole, before the old one goes)

    def covers(self, new, old, both=False):
        """Is everything that the incomplete copy `old` has (but its zeros) in the file `new` as well?  both: `new` has such zeros, too."""
        try:
            with open(new, "rb") as a, open(old, "rb") as b:
                while True:
                    x = a.read(SMALL); y = b.read(SMALL); self.nap(0)
                    if not y:
                        return True
                    for i in range(0, len(y), TINY) if x != y else ():
                        n, o = x[i:i + TINY], y[i:i + TINY]
                        if n != o and o.strip(b"\0") and not (both and not n.strip(b"\0")):
                            return False
        except OSError:
            return False

    def holes_left(self, rel, dp, ds, it):
        """Are the zeros of an incomplete copy still in a file that is not exactly that copy any more?  A program may have written a rating
        into it.  Where they are was noted when it was made; what was put in front of them has moved them all."""
        holes = set()
        try:
            with open(self._path(".errors.tsv"), encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                for line in f:
                    p = line.rstrip("\n").split("\t")
                    m = len(p) == 5 and p[1] == "bad_range" and p[4] == esc(rel) and re.match(r"offset=(\d{1,18}) length=(\d{1,8}) ", p[3])
                    if m:
                        holes.add((int(m.group(1)), int(m.group(2))))
            with open(dp, "rb") as f:
                for shift in {0, ds.st_size - it.size}:
                    zeros = 0
                    for o, n in holes:
                        f.seek(max(o + shift, 0)); b = f.read(n)
                        zeros += n if len(b) == n and not b.strip(b"\0") else 0
                    if zeros and 2 * zeros >= it.bad:
                        return True
        except OSError:
            pass
        return False

    def found_wrong(self, dst_rel, it):
        """Has the last check found something else there than this row says?"""
        return bool(self.bad_copy) and self.bad_copy.get(hash(dst_rel), -1) in (0, it.line)

    def is_done(self, rel, dst_rel, dp, st):
        it = self.index.get(rel); place = self.index.dst_rel(rel)
        if it and it.status in ST_MISSING:                 # the last try failed, but the copy from before may be whole and of this version
            it, place = self.index.written(rel)
            if it.status != ST_OK:
                return False
        if it is None or it.status not in ST_THERE or it.status == ST_SYMLINK or place != dst_rel:
            return False
        same = self.same_version(it, st); finders = it.status == ST_OK and it.line > self.foreign and dp.endswith("/.DS_Store")
        if not same and not finders or self.found_wrong(dst_rel, it) or it.line <= self.foreign and it.status != ST_OK:
            return False                                   # a check found the copy wrong; or the list is about another folder
        try:
            ds = self.look(dp)
        except Unwritable:
            return False                                   # copying it will tell
        if ds is None or not _stat.S_ISREG(ds.st_mode):
            return False
        if finders and ds.st_size > 0 and not self.ours(dp, it, ds):
            return True                                    # the Finder has been there
        if not same:
            return False
        if it.status in (ST_EMPTY, ST_REPLACED):
            return ds.st_size > 0
        if it.status in ST_PART:
            # an incomplete copy is made again, unless the person has put something else there that may be the whole file
            if (rel in self.doubtful or ds.st_size < it.size or self.has_content(dp, it.digest, ds) is not False
                    or self.holes_left(rel, dp, ds, it)):
                return False
            return self.left_alone(rel, dst_rel, st, ds, it.digest)
        if it.line <= self.foreign:
            if ds.st_size != it.size or not self.has_content(dp, it.digest, ds):
                return False
            self.lacks[rel] = dict(self.lacks.get(rel, {}), dates="compared with the list only")     # mend gives it dates and a row
            return True
        if ds.st_size == it.size and self.same_date(ds.st_mtime, it.dst_mtime):
            return True
        if self.worked_on(dst_rel, it, ds):
            if ds.st_size < it.size:
                return False                               # or was it cut off by an accident?  The whole file will tell (see finish)
            same = ds.st_size == it.size and self.has_content(dp, it.digest, ds)
            if same is None:
                return False                               # it cannot be read: the file is copied again, and this one stays beside it
            if not same:
                return self.left_alone(rel, dst_rel, st, ds, it.digest)
            if not self.dry:                               # only the date is another one
                self.index.put(rel, dst_rel, self.relist(rel, dst_rel, it._replace(dst_mtime=ds.st_mtime), self.lacks.get(rel, ())))
            return True
        return False

    def worked_on(self, dst_rel, it, ds):
        """Has the person worked on a finished copy?  It was right when it was checked, and it has another date now."""
        if it.status != ST_OK or it.kind == NEW or not self.verified_path or ds.st_size == 0 or self.same_date(ds.st_mtime, it.dst_mtime):
            return False
        if self._verified_ok is None:
            self._verified_ok = self.read_verified(True)
        return self._verified_ok.get(hash(dst_rel), -1) in (0, it.line)

    def begins(self, whole, path, sure=False):
        """Is the file at path only the beginning of the whole one (or cannot be read)?  Then it was cut off, and is nobody's work."""
        try:
            with open(whole, "rb") as a, open(path, "rb") as b:
                for x in iter(lambda: b.read(CHUNK), b""):
                    self.nap(0)
                    if a.read(len(x)) != x:
                        return False
        except OSError:
            return not sure
        return True

    def left_alone(self, rel, dst_rel, st, ds, digest, kind=KEPT, why=""):
        """In the copy there is not what this copier wrote, but something of the person's: it stays until the source changes."""
        mt = st.st_mtime_ns // 10**9; bt = int(getattr(st, "st_birthtime", mt))
        if not self.dry:
            self.row("REPLACED", st.st_size, mt, bt, st.st_ino, digest.hex(), rel, dst_rel, f"{ds.st_mtime:.3f}")
        self.mark(rel, dst_rel, kind, Item(ST_REPLACED, 0, 0, st.st_size, mt, bt, ds.st_mtime, 0, self.nrows, digest, st.st_ino))
        self.persons(rel, why); self.bad_copy and self.bad_copy.pop(hash(dst_rel), None)
        return True

    def persons(self, rel, why=""):
        if os.path.basename(rel) != ".DS_Store":           # (that was the Finder)
            self.st["changed_in_copy"] += 1
            self.note("changed_in_copy", rel, why or "not what was copied any more: the person changed or replaced it in the copy; left as it is")

    def empty_now(self, rel):
        self.note("empty_now", rel, "empty on the source now; the copy keeps its file with content")

    def copy_file(self, sp, dp, rel, dst_rel, st, has_ad=False):
        """True if something changed in the destination folder."""
        size = st.st_size; self.current = rel
        if self.is_done(rel, dst_rel, dp, st):
            it = self.index.get(rel)
            if it.status in ST_MISSING and not self.dry:    # only the last try had failed: the row of the copy from before counts again
                self.forget(rel); it = self.relist(rel, dst_rel, self.index.written(rel)[0], self.lacks.get(rel, ()))
                self.index.put(rel, dst_rel, it)
            if not it.kind:
                self.mark(rel, dst_rel, KEPT, it); self.same_number += it.ino == st.st_ino
                if it.status == ST_REPLACED:
                    self.persons(rel)
                elif it.status == ST_EMPTY:
                    self.empty_now(rel)
            if rel in self.lacks and not self.dry and not self.lacks[rel].keys().isdisjoint(("ATTRIBUTES", "dates", "flags")):
                self.mend(sp, dp, rel, dst_rel, st, has_ad)
            return False
        self.forget(rel)
        if size < 0:
            self.fail(rel, dst_rel, "FAILED_STAT", "size", None, f"impossible size {size}"); return False
        if self.dry:
            self.st["files_copied"] += 1; self.st["bytes_copied"] += size
            return False
        tmp = self.partial_path(dp); old, place = self.index.written(rel)
        if old and old.status in ST_PART and place == dst_rel and self.same_version(old, st) and self.no_room(tmp, dp, size, old):
            # another try needs as much room as the file; without it the rest can still be copied
            self.keep_older(rel, dst_rel, DAMAGED, old)
            self.detail[rel] = (STATUS[old.status], ("may hold zeros left by the version before 2026-12-11" if rel in self.doubtful else
                                                     f"{max(old.bad, 0)} of {size} bytes unreadable") + "; not enough room to try it again")
            return False
        base = self.st["bytes_copied"]; big = keep = size >= THREAD_MIN; complete = False; f = None; rec = None
        try:
            n, date = self.half.pop(rel, (0, 0))[:2]
            if size < n and st.st_mtime_ns == date:
                # it was longer when half of it was copied, and has the same date: cut off since, and that half may be all there is of the rest
                if self.look(tmp):
                    self.keep_aside(dp, rel, "拷了一半的", "the half that was copied when it was longer", tmp)
                mt = date // 10**9; bt = int(getattr(st, "st_birthtime", mt)); self.row("FAILED_READ", n, mt, bt, st.st_ino, "-", rel, dst_rel)
                self.index.put(rel, dst_rel, Item(ST_FAILED, 0, 0, n, mt, bt, 0.0, 0, self.nrows))       # (finish makes SHRUNK of that)
            if big:
                rec = Record(os.path.join(self._path(".partial"), hashlib.sha256(os.fsencode(dst_rel)).hexdigest()[:24] + ".tsv"),
                             {"v": 1, "path": rel.encode("utf-8", "backslashreplace").decode(), "size": size, "mtime_ns": st.st_mtime_ns,
                              "number": 0 if self.src_vol.share else st.st_ino, "volume": self.src_vol.uuid, "piece": CHUNK})
            f = self.on_source(f"while opening {rel}", lambda: SourceFile(sp, rel, st, big))
            digest, got, bad, head = self.copy_big(f, tmp, rel, size, rec) if big else self.copy_small(f, tmp, size)
            try:
                f.same()                                   # was it written to while it was being read?
                if size and self.xattr_native and not self.src_vol.share and self.number_at(sp, st) != st.st_ino:
                    raise Changed("another file is in its place now")
            except OSError:
                self.on_source(f"while checking {rel}", f.reopen)
            if bad and big and self.npass < 2:
                # the good pieces are kept; the unreadable ones are tried again when everything else is done
                n = sum(b[1] for b in bad)
                self.st["bytes_copied"] = base
                self.fail(rel, dst_rel, "FAILED_READ", "bad_pieces", None, f"{n} of {size} bytes unreadable so far; tried again at the end", st)
                return False
            self.st["bytes_copied"] = base; complete = big
            self.finish(sp, tmp, dp, rel, dst_rel, st, digest, got, bad, head, has_ad)
            keep = False
        except Changed as e:
            keep = False; self.st["bytes_copied"] = base
            self.fail(rel, dst_rel, "FAILED_CHANGED", "changed", None, f"changed while it was being copied: {e}", st)
        except Unwritable as e:
            keep = complete; self.st["bytes_copied"] = base
            self.fail(rel, dst_rel, "FAILED_WRITE", "write", e.e, str(e), st)
        except OSError as e:
            self.st["bytes_copied"] = base
            if not self.vanished(sp, e):
                self.fail(rel, dst_rel, "FAILED_READ" if f else "FAILED_OPEN", "read" if f else "open", e, "", st)
        except BaseException:
            self.st["bytes_copied"] = base
            raise
        finally:
            if f:
                f.close()
            if rec:
                rec.close(finished=not keep)
            if not keep:
                try:
                    os.unlink(tmp)                         # this copier's own temporary file, when it is of no further use
                except OSError:
                    pass
        return True                                         # (the temporary file has given the folder another date in any case)

    @staticmethod
    def number_at(sp, st):
        try:
            return os.lstat(sp).st_ino
        except OSError:
            return st.st_ino                                # (what is not there any more, the next look will show)

    def no_room(self, tmp, dp, size, old):
        """Is there too little room for another try of a file whose incomplete copy is there?"""
        try:
            ts = self.look(tmp)
            return size > room_on(self.dst) + (ts.st_size if ts else 0) and self.ours(dp, old, self.look(dp))
        except (OSError, Unwritable):
            return False                                    # copying it will tell

    def close_dst(self, fd, path):
        try:
            os.close(fd)
        except OSError as e:                                # a network disk may tell only now that it could not store everything
            self.dst_error(f"writing {path}", e)

    def copy_small(self, f, tmp, size):
        h = hashlib.sha256(); bad = []; pos = 0; head = b""
        fd = self.open_dst(tmp, os.O_WRONLY | os.O_TRUNC)
        try:
            while pos < size:
                want = min(CHUNK, size - pos)
                data, b = self.read_block(f, pos, want)
                head = head or data[:4]
                h.update(data); self.write_at(fd, data, pos, tmp)
                bad += b; pos += len(data); self.st["bytes_copied"] += len(data)
                if len(data) < want:
                    break
        finally:
            self.close_dst(fd, tmp)
        return h.hexdigest(), pos, bad, head

    def copy_big(self, f, tmp, rel, size, rec):
        """Copy a large file piece by piece.  Pieces of an earlier, interrupted copy are used if they still are what was
        read off the source then."""
        n = (size + CHUNK - 1) // CHUNK
        if (rec.have or rec.part) and not os.path.isfile(tmp):
            rec.have = {}; rec.part = {}
        rec.begin()
        fd = self.open_dst(tmp, os.O_RDWR)
        for x in (fd,):
            try:
                fcntl.fcntl(x, F_NOCACHE, 1)
            except OSError:
                pass
        h = hashlib.sha256(); bad_all = []; pos = 0; head = b""
        q = queue.Queue(maxsize=6); END = object()
        self.halt = halt = threading.Event()

        def reader():
            dead = 0
            try:
                if rec.have:
                    # is the source file still the one the pieces came from?  compare the last of them
                    i = max(rec.have); data, b = self.read_block(f, i * CHUNK, min(CHUNK, size - i * CHUNK))
                    if not b and hashlib.sha256(data).hexdigest() != rec.have[i]:
                        self.log(f"{rel}: the half-copied file does not belong to this file - starting it again")
                        rec.reset()
                    else:
                        self.log(f"resuming {rel}: {len(rec.have)} of {n} pieces are there")
                for i in range(n):
                    off = i * CHUNK; want = min(CHUNK, size - off)
                    if i in rec.have:
                        try:
                            data = pread_all(fd, off, want)
                        except OSError:
                            data = b""
                        if len(data) == want and hashlib.sha256(data).hexdigest() == rec.have[i]:
                            q.put((i, data, [], None)); dead = 0
                            continue
                        self.log(f"{rel}: piece {i} of the half-copied file is not as it was read - reading it again")
                    data, b = self.read_block(f, off, want)
                    if b and i in rec.part:
                        data, b = rec.fill(i, fd, off, data, b)
                    q.put((i, data, b, hashlib.sha256(data).hexdigest()))
                    if len(data) < want:
                        break
                    dead = dead + 1 if b and sum(x[1] for x in b) >= want else 0
                    if dead >= 8:
                        raise OSError(errno.EIO, "8 unreadable pieces (64 MB) in a row")
                q.put(END)
            except BaseException as e:                     # never let the thread die silently
                q.put(e)

        t = threading.Thread(target=reader, daemon=True); t.start()
        try:
            while True:
                x = q.get()
                if x is END:
                    break
                if isinstance(x, BaseException):
                    raise x
                i, data, b, digest = x
                if i == 0:
                    head = data[:4]
                h.update(data)
                if digest:                                 # read off the source just now (not a kept piece)
                    self.write_at(fd, data, i * CHUNK, tmp)
                    rec.put(i, digest, b)
                bad_all += b; pos += len(data); self.st["bytes_copied"] += len(data)
                self.progress()
            if os.fstat(fd).st_size != pos:
                os.ftruncate(fd, pos)
            os.fsync(fd)
        except OSError as e:
            if e is not x:
                self.dst_error(f"writing {tmp}", e)
            raise
        finally:
            halt.set()                                     # the reader must be gone before the files are closed
            t1 = time.monotonic()
            while t.is_alive() and time.monotonic() - t1 < LAST_READ:
                try:
                    q.get(timeout=0.1)
                except queue.Empty:
                    pass
            if t.is_alive():
                f.fd = -1                                  # still in use by the hanging read: do not close it
                if not isinstance(sys.exc_info()[1], Fatal):       # (the destination is full or gone: that is what has to be told)
                    raise Fatal(f"the source disk has not answered for 2 minutes (reading {rel})")
            self.halt = threading.Event()
            self.close_dst(fd, tmp)
        return h.hexdigest(), pos, bad_all, head

    def finish(self, sp, tmp, dp, rel, dst_rel, st, digest, got, bad, head, has_ad):
        """The temporary file is written: give it attributes and dates and put it in its place.  What is there already is
        replaced only by something at least as good; anything else that is there is renamed.  The same content stays where it is."""
        size = st.st_size; mt = st.st_mtime_ns // 10**9; bt = int(getattr(st, "st_birthtime", mt))
        nbad = sum(b[1] for b in bad) + (size - got); new = bytes.fromhex(digest)
        status = "DAMAGED" if bad else "OK" if got == size else "SHORT"
        old, place = self.index.written(rel); last = self.index.get(rel); ds = self.look(dp); ts = self.look(tmp)
        if ts is None or ts.st_size != got:
            e = OSError(errno.EIO, f"only {ts.st_size if ts else 0} of {got} bytes were stored")
            if not self.dst_here():
                self.dst_error(f"writing {tmp}", e)
            raise Unwritable(f"writing {tmp}", e)
        mine = old is not None and place == dst_rel and self.ours(dp, old, ds)             # what is there now was written by this copier
        number = old is not None and self.another_file(old, st); renamed = number and self.was_renamed(st)
        if old and old.status == ST_OK and status == "OK" and old.digest == new and size and not self.xattr_native:
            dm = mt - old.mtime
            if dm and self.zone_step(dm) and abs(bt - old.btime - dm) <= 1:
                self.shifts.add(dm)                        # the same file, only its dates moved: the time zone (see same_version)
        if old and old.status == ST_OK and old.digest == new and mt == old.mtime and self.another_file(old, st):
            self.other_number += 1
            if self.other_number == max(20, 10 * self.same_number + 1):
                self.log(f"{self.other_number} files have another number on this disk than before, but the same content: not looked at any more")
        if bad and mine and old.status in ST_PART and old.digest != new and self.same_version(old, st):
            bad, digest = self.fill(tmp, dp, bad, digest)
            nbad = sum(b[1] for b in bad) + (size - got); new = bytes.fromhex(digest); status = "DAMAGED" if bad else "OK" if got == size else "SHORT"
        if status != "OK":
            for (o, n, en) in bad:
                self.err("bad_range", None, rel, f"offset={o} length={n} errno={en} (zero-filled)")
            if got != size:
                self.err("short_read", None, rel, f"expected {size} got {got}")
            if mine and old.status in ST_PART and self.same_version(old, st) and 0 <= old.bad < nbad:
                # an earlier try could read more of it: its copy stays
                self.keep_older(rel, dst_rel, DAMAGED, old)
                self.detail[rel] = (STATUS[old.status], f"{old.bad} of {size} bytes unreadable")
                return
            if mine and old.status == ST_OK and self.same_version(old, st) and self.has_content(dp, old.digest, ds):
                self.keep_older(rel, dst_rel, KEPT, old)   # a check was wrong about this good copy
                self.bad_copy and self.bad_copy.pop(hash(dst_rel), None)
                return
            if ds and not mine and _stat.S_ISREG(ds.st_mode) and ds.st_size == size and self.complete(dp, tmp, bad + [(got, size - got, 0)]):
                self.left_alone(rel, dst_rel, st, ds, new, why="not all of it can be read on the source; the one in the copy is the same "
                                                               "wherever it can, and has no gap there: it stays")
                return
        if size == 0 and ds is not None and _stat.S_ISREG(ds.st_mode) and ds.st_size > 0:
            # emptied on the source since it was copied, or restored in the copy: an empty file does not replace that
            self.empty_now(rel)
            if mine:
                wrong = self.found_wrong(dst_rel, old) and not self.has_content(dp, old.digest, ds)
                self.keep_older(rel, dst_rel, DAMAGED if wrong or old.status != ST_OK else KEPT, old)
                if wrong or old.status != ST_OK:           # and that one is not complete
                    why = "a check found that the copy is not what was copied" if wrong else f"{old.bad} of {old.size} bytes unreadable"
                    self.detail[rel] = ("DAMAGED" if wrong else STATUS[old.status], why + ", and the file is empty on the source now")
            else:
                self.row("EMPTY_NOW", 0, mt, bt, st.st_ino, "-", rel, dst_rel, f"{ds.st_mtime:.3f}")
                self.mark(rel, dst_rel, KEPT, Item(ST_EMPTY, 0, 0, 0, mt, bt, ds.st_mtime, 0, self.nrows))
            return
        file = ds is not None and _stat.S_ISREG(ds.st_mode); same = file and ds.st_size == got and self.has_content(dp, new, ds)
        if (file and not mine and not same and last and last.digest == new and last.line > self.foreign and self.index.dst_rel(rel) == dst_rel
                and (last.status == ST_REPLACED and ds.st_size > 0 or self.worked_on(dst_rel, last, ds)) and not self.begins(tmp, dp)):
            self.left_alone(rel, dst_rel, st, ds, new)     # the person's version stays: the source still has what it had before
            return
        stays = same and ds.st_nlink < 2 and os.geteuid() in (0, ds.st_uid)    # (dates given to one of two hard links would change the other)
        left = self.add_to(sp, dp, rel, st, ds, head, has_ad) if stays else self.dress(sp, tmp, rel, st, head, has_ad)
        left.update(self.cut_off(rel, st))
        if same:
            if not mine:
                self.moved(self.place(dp), None, rel); mine = True             # listed under another name until now, or not at all
        elif mine and not self.has_content(dp, old.digest, ds):
            # size and date are right, the content is not: gone bad since - or another file that the person has put there
            self.keep_aside(dp, rel, "校验没通过的", "what a check found there, not what was copied,"); mine = False
        elif mine:
            # (rows from before it was noted which disk they are about can be about another one with files of the same names)
            other = old.line <= self.unknown and (old.status == ST_OK or (old.size, old.mtime) != (size, mt))
            # another file that has this name now: one that the list knows by another name, one with the same date, or one made at another time
            new_one = not self.same_file(old, st)
            if old.status == ST_OK:
                other = other or renamed or new_one or mt == old.mtime
            else:
                other = other or renamed or (new_one or number and mt == old.mtime) and not self.covers(tmp, dp)
            less = (size < old.size or mt < self.date_now(old, st) or nbad > max(old.bad, 0) or other) and not self.is_elsewhere(rel, old)
            locked = ds.st_flags & ~getattr(st, "st_flags", 0) & _stat.UF_IMMUTABLE       # by the person
            if less and old.status == ST_OK:
                self.keep_aside(dp, rel, "旧的完整版本", "the complete older copy"); mine = False
            elif less or locked or self.has_marks_of_its_own(dp, tmp):
                self.keep_aside(dp, rel, "旧的版本", "the older copy"); mine = False
        elif ds is not None:
            self.keep_aside(dp, rel)
        if not stays:
            self.put_in_place(tmp, dp, mine); left.update(self.set_marks(dp, st, rel))
        if old:
            self.came[st.st_ino] = rel
        ds = self.look(dp); dmt = ds.st_mtime if ds else 0.0
        self.row(status, size, mt, bt, st.st_ino, digest, rel, dst_rel, f"{dmt:.3f}", nbad, left)
        self.mark(rel, dst_rel, NEW if status == "OK" else DAMAGED,
                  Item(status_code(status), 0, 0, size, mt, bt, round(dmt, 3), nbad, self.nrows, new, st.st_ino))
        self.bad_copy and self.bad_copy.pop(hash(dst_rel), None)
        if status != "OK":
            self.detail[rel] = (status, f"{nbad} of {size} bytes unreadable")

    def has_marks_of_its_own(self, dp, tmp):
        """Has the older copy (dp) tags or a comment that the new one (tmp) does not get?  The list does not say what this copier gave it, so they can
        be the person's."""
        for n in FINDER_MARKS:
            try:
                v = xattr_get(dp, n)
            except OSError as e:
                if e.errno in (errno.ENOATTR, errno.ENOENT, errno.EPERM, errno.ENOTSUP):
                    continue
                return True                                # the disk does not say it: perhaps
            try:
                if xattr_get(tmp, n) != v:
                    return True
            except OSError:
                return True
        return False

    def complete(self, path, tmp, bad):
        """Is the file at path the same as this one (tmp; at least half of it could be read), but with something in it wherever this one has
        only zeros (bad)?"""
        pos = 0
        try:
            with open(path, "rb") as a, open(tmp, "rb") as b:
                for o, n, _ in bad:
                    while pos < o + n:
                        good = pos < o; x = a.read(min(SMALL, (o if good else o + n) - pos)); self.nap(0)
                        if not x or (x != b.read(len(x)) if good else any(not x[i:i + TINY].strip(b"\0") for i in range(0, len(x), TINY))):
                            return False
                        pos += len(x)
                    b.seek(pos)
        except OSError:
            return False
        return 2 * sum(n for _, n, _ in bad) <= pos

    def fill(self, tmp, dp, bad, digest):
        """An earlier try could read some of what this one could not: those parts are taken from its copy, if all that both could read is
        the same.  Returns what is still missing (like bad) and the SHA-256 of the whole."""
        left = []; more = False
        try:
            with open(dp, "rb") as old, open(tmp, "r+b") as f:
                for o, n, why in bad:
                    for p in range(o, o + n, TINY):
                        m = min(TINY, o + n - p); old.seek(p); x = old.read(m); self.nap(0)
                        if len(x) == m and x.strip(b"\0"):
                            if not more and not self.covers(tmp, dp, True):
                                return bad, digest         # two different files with the same size and date
                            f.seek(p); f.write(x); more = True
                        elif left and left[-1][0] + left[-1][1] == p and left[-1][2] == why:
                            left[-1] = (left[-1][0], left[-1][1] + m, why)
                        else:
                            left.append((p, m, why))
                if not more:
                    return bad, digest
                f.seek(0); h = hashlib.sha256()
                for b in iter(lambda: f.read(CHUNK), b""):
                    h.update(b); self.nap(0); self.progress()
                os.fsync(f.fileno())
        except OSError as e:
            if e.errno in DISK_ERRORS and self.dst_here():  # a bad spot on this disk concerns only this file
                raise Unwritable(f"reading {tmp} again", e)
            self.dst_error(f"writing {tmp}", e)
        return left, h.hexdigest()

    def put_in_place(self, tmp, dp, over):
        """Give a finished file its name.  Nothing is replaced by that, unless it was found to be this copier's own (over)."""
        def go():
            if over:
                os.rename(tmp, dp)
            return over or rename_new(tmp, dp)
        if not self.to_dst(f"cannot finish {dp}", go, dp, os.path.dirname(dp)):
            raise Unwritable(f"cannot finish {dp}", FileExistsError(errno.EEXIST, "something else has appeared there", dp))

    def wants_xattrs(self, has_ad):
        if not self.xattrs:
            return False
        if self.dst_vol and self.dst_vol.fstype in ("exfat", "msdos"):
            return not has_ad and self.xattr_native        # there the ._ file, which is copied too, holds them
        return has_ad or self.xattr_native

    def keep_older(self, rel, dst_rel, kind, old):
        """The copy from an earlier try stays: its manifest row has to be the last one of the path again."""
        if self.index.get(rel).line != old.line or old.line <= self.foreign:
            old = self.relist(rel, dst_rel, old, self.lacks.get(rel, ()))
        self.mark(rel, dst_rel, kind, old)

    def date_fits(self, t):
        lo, hi = DATES.get(self.dst_vol.fstype, (t, t)) if self.dst_vol else (t, t)
        return lo <= t <= hi

    def same_date(self, have, want):
        return abs(have - want) < 2.5 or not self.date_fits(want)

    def ours(self, dp, it, ds):
        """Is the file at dp (ds: its lstat) still exactly what this copier wrote there?  Size and date tell, but not where an
        incomplete copy may have been replaced by a good file of the same size and date, where the destination cannot store the
        date, or where the list is about another folder: there the content does."""
        if ds is None or it.status not in ST_WRITTEN or not _stat.S_ISREG(ds.st_mode):
            return False
        if it.status == ST_OK:
            here = it.line > self.foreign
            if ds.st_size != it.size or here and not self.same_date(ds.st_mtime, it.dst_mtime):
                return False
            if here and self.date_fits(it.dst_mtime):
                return True
        return bool(self.has_content(dp, it.digest, ds))

    # ---------- links ----------
    def copy_link(self, sp, dp, rel, dst_rel, st):
        it = self.index.get(rel); mt = st.st_mtime_ns // 10**9; bt = int(getattr(st, "st_birthtime", mt))
        try:
            target = self.on_source(f"while reading the link {rel}", lambda: os.readlink(os.fsencode(sp)))
        except OSError as e:
            if not self.vanished(sp, e):
                self.forget(rel); self.fail(rel, dst_rel, "FAILED_LINK", "readlink", e, "", st)
            return False
        digest = hashlib.sha256(target).digest(); tmp = self.partial_path(dp)
        item = Item(ST_SYMLINK, 0, 0, len(target), mt, bt, float(mt), 0, it.line if it else 0, digest)
        try:
            ds = self.look(dp); there = self.look(os.fsencode(dp), os.readlink) if ds and _stat.S_ISLNK(ds.st_mode) else None
            before = it.status if it and self.index.dst_rel(rel) == dst_rel and it.line > self.foreign else 0
            if before == ST_SYMLINK and there == target or before == ST_REPLACED and ds and it.digest == digest:
                if not it.kind:
                    self.mark(rel, dst_rel, LINK, item if before == ST_SYMLINK else it)
                    if before == ST_REPLACED:
                        self.persons(rel)
                return False
            if self.dry:
                self.st["links"] += 1; return False
            if before == ST_SYMLINK and ds and it.digest == digest:
                self.left_alone(rel, dst_rel, st, ds, digest, LINK); return False          # the person has changed it in the copy
            mine = there is not None and (there == target or before == ST_SYMLINK and hashlib.sha256(there).digest() == it.digest)
            if ds and not mine:
                self.keep_aside(dp, rel)
            elif ds and not before:
                self.moved(self.place(dp), None, rel)      # listed under another name until now, or not at all
            if self.look(tmp):
                self.to_dst(f"cannot replace {tmp}", lambda: os.unlink(tmp), tmp, os.path.dirname(tmp))
            self.to_dst(f"cannot make the link {dp}", lambda: os.symlink(target, os.fsencode(tmp)), os.path.dirname(dp))
            try:
                set_times(tmp, st)
            except OSError as e:
                self.err("dates", e, rel)
            self.put_in_place(tmp, dp, mine)
        except Unwritable as e:
            self.forget(rel); self.fail(rel, dst_rel, "FAILED_LINK", "symlink", e.e, str(e), st); return True
        self.row("SYMLINK", len(target), mt, bt, st.st_ino, digest.hex(), rel, dst_rel)
        self.mark(rel, dst_rel, LINK, item._replace(line=self.nrows))
        return True

    # ---------- directories ----------
    def scan(self, sdir, seen):
        """[(name, is a folder)]; seen: where those go that came before the list broke off with an error"""
        out = []
        try:
            with os.scandir(sdir) as it:
                for e in it:
                    try:
                        out.append((e.name, e.is_dir(follow_symlinks=False)))
                    except OSError:
                        out.append((e.name, None))
        except OSError:
            if len(out) > len(seen) and self.source_here():
                seen[:] = out
            raise
        if not self.source_here():
            # what was listed may be an empty folder that stood in the place of the disk for a moment
            raise OSError(errno.ENXIO, "the source disk went away")
        return out

    def hides_something(self, sdir, rel, failed):
        """A folder shows nothing.  If it could not be read a moment ago (failed) or the last time, there may be, or have been, something in it
        all the same.  HFS+ and APFS count what is in a folder: that tells, as long as no repair of the disk can have been in between."""
        it = self.index.get(rel); kind = error = ""
        if not failed:
            if not it or it.status != ST_DIRBAD:
                return False
            try:
                with open(self._path(".errors.tsv"), encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                    for line in f:
                        p = line.rstrip("\n").split("\t")
                        if len(p) == 5 and p[4] == esc(rel) and p[1] in ("listdir", "dir_lstat", "loop", "mkdir", "inner_disk"):
                            kind, error = p[1:3]
            except OSError:
                pass
            if kind == "mkdir" or error in ("EACCES", "EPERM"):
                return False                               # only permissions or the destination had been in the way
            if not it.seen or error == "-":
                return True
        try:
            return volume_of(sdir)[0].fstype not in ("hfs", "apfs") or os.lstat(sdir).st_nlink > 2
        except OSError:
            return True

    def leads_back(self, sdir, entries, above):
        """Is there a folder in this one that this one lies in?  A damaged disk (exFAT beyond 16 TiB) can show in a folder what is in
        one above it, with all that is in that: the copy would never end."""
        names = {n for n, _ in above}
        for name, isdir in entries:
            if isdir and name in names:
                try:
                    s = os.lstat(os.path.join(sdir, name))
                except OSError:
                    continue
                if s.st_ino and (name, (s.st_dev, s.st_ino)) in above:
                    return True
        return False

    def without_twins(self, rel, entries, keys, listed):
        """The entries, each file once: a damaged folder can hold two files of one name (or, where upper and lower case are the same,
        nearly one), and whoever asks for them by name gets the one that is listed first both times.  The other one is a problem."""
        sdir = os.path.join(self.src, rel); kept = {}; first = {}; again = None; place = {}
        for i, (name, _) in enumerate(listed):
            place.setdefault(name, i)

        def one_file(a, b):
            try:
                a, b = (os.lstat(os.path.join(sdir, n)) for n in (a, b))
            except OSError:
                return False
            return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino) and a.st_ino != 0 and (a.st_nlink < 2 or _stat.S_ISDIR(a.st_mode))
        for e, k in sorted(zip(entries, keys), key=lambda x: place[x[0][0]]):
            name = e[0]; before = first.setdefault(k, [])
            if name in before:
                try:                                        # (a folder that was being changed while it was listed is not damaged)
                    again = again or os.listdir(sdir); twice = again.count(name) > 1
                except OSError:
                    twice = True
            elif any(one_file(n, name) for n in before):
                twice = True
            else:
                before.append(name); kept[name] = e; continue
            if twice:
                self.twins[os.path.join(rel, name)] = ("this (damaged) folder has two files of this name, and macOS gives only one of them "
                                                       "(on exFAT raw_extract.py can read the other one)")
        return [kept.pop(e[0]) for e in entries if e[0] in kept]

    def names_in_copy(self, ddir, rel, dst_rel, entries, depth, listed):
        """[(name, is a folder, name in the copy)] for the entries of a folder, without those that are left out.  listed: all of them,
        in the order in which the disk has them."""
        hfs = self.dst_vol is not None and self.dst_vol.fstype == "hfs"; other = self.index.other_name
        stored = lambda s: self.remap.get(s, s) if depth == 0 else s
        keys = [name_key(stored(e[0]), hfs) for e in entries]
        if len(set(keys)) < len(keys):
            entries = self.without_twins(rel, entries, keys, listed); keys = [name_key(stored(e[0]), hfs) for e in entries]
        taken = set(keys); known = {}; first = {}; out = []; used = set()
        if other:                                           # a name that was made here on an earlier run stays
            for name, _ in entries:
                d, n = os.path.split(other.get(os.path.join(rel, name), ""))
                if n and d == dst_rel and MADE.search(n) and stored(name) == name:
                    known[name] = n; taken.add(name_key(n, hfs))
        if len(set(keys)) < len(keys):                      # names that the destination cannot tell apart: who has the plain one already?
            try:
                there = {unicodedata.normalize("NFC", n) for n in os.listdir(ddir)}
            except OSError:
                there = ()
            for (name, _), k in zip(entries, keys):
                if name not in known and unicodedata.normalize("NFC", stored(name)) in there:
                    first.setdefault(k, name)
        for (name, isdir), k in zip(entries, keys):
            r = f"{rel}/{name}" if rel else name
            if depth == 0 and name in self.skip_root or r in self.skip_paths:
                self.st["skipped_by_config"] += 1
                if self.npass == 1:
                    self.err("skipped_by_config", None, r)
                continue
            if name in known and name_key(known[name], hfs) not in used:
                dname = known[name]; k = name_key(dname, hfs)
            else:
                dname = stored(name)
                if k in used or first.get(k, name) != name:
                    n = 2
                    while name_key(with_room(dname, f" (exfat-dup-{n})"), hfs) in used | taken:
                        n += 1
                    dname = with_room(dname, f" (exfat-dup-{n})"); k = name_key(dname, hfs)
                fits = self.fitting(ddir, name, dname)
                if fits != dname:
                    used.add(k); dname = fits; k = name_key(dname, hfs)
            used.add(k)
            if dname != stored(name):
                again = " (exfat-dup-" in dname; self.st["collisions"] += again
                self.note("name_collision" if again else "name_changed", r, f"stored as {dname}")
            out.append((name, isdir, dname))
        return out

    def copy_dir(self, sdir, ddir, rel, dst_rel, depth=0, above=()):
        """True if something directly in ddir changed.  above: (name, id) of this folder and of those it lies in."""
        self.st["dirs"] += 1
        self.current = rel + "/"; seen = []; whole = True; tries = []

        def names():
            tries.append(self.st["outages"]); return self.scan(sdir, seen)
        try:
            entries = self.on_source(f"while listing {rel or '/'}", names)
        except OSError as e:
            if depth == 0 and not seen:
                raise Fatal(f"cannot read the source {sdir}: {e}")
            if self.vanished(sdir, e):
                return False
            entries = seen; whole = False; why = f"only {len(seen)} names came before the list broke off: those are copied" if seen else ""
            if depth == 0:
                self.err("listdir", e, ".", why); self.detail["."] = ("DIR_PARTLY", f"{ename(e)} {why}")
            else:
                self.forget(rel); self.fail(rel, dst_rel, "DIR_PARTLY" if seen else "DIR_UNREADABLE", "listdir", e, why, None, DIRBAD)
            if not seen:
                return False
        if depth and whole and not entries and self.hides_something(sdir, rel, tries.count(tries[-1]) > 1):
            self.forget(rel)
            self.fail(rel, dst_rel, "DIR_UNREADABLE", "listdir", None, "it could not be read before, and shows nothing now: what was in it "
                                                                       "cannot be seen (--skip-path takes it off this list)", None, DIRBAD)
            return False
        if self.leads_back(sdir, entries, above):
            self.forget(rel)
            self.fail(rel, dst_rel, "DIR_LOOP", "loop", None, "this damaged folder shows what is in a folder above it; what is really in it "
                                                              "cannot be seen", None, DIRBAD)
            return False
        touched = False
        if depth == 0 and whole and entries:
            self.detail.pop(".", None)
        if not self.dry:
            touched = self.make_dir(ddir, rel)
            it = self.index.get(rel); new_name = os.path.basename(rel) != os.path.basename(dst_rel); was_bad = it and it.status in ST_MISSING
            if whole and (was_bad or new_name and not (it and it.status == ST_DIR and self.index.dst_rel(rel) == dst_rel)):
                self.list_dir(rel, dst_rel)                # it, or a file of its name, had failed; or it has a name to be known next time
                touched = True
        listed = entries; entries = sorted(listed, key=lambda e: e[0])
        names = {e[0] for e in entries}      # before --only-root filters, so a ._NAME companion is always seen
        if depth == 0:
            if self.only_root:
                entries = [e for e in entries if e[0] in self.only_root]
            head = [e for e in entries if e[0] in self.first_root]
            head.sort(key=lambda e: self.first_root.index(e[0]))
            mid = [e for e in entries if e[0] not in self.last_root and e[0] not in self.first_root]
            last = [e for e in entries if e[0] in self.last_root and e[0] not in self.first_root]
            last.sort(key=lambda e: self.last_root.index(e[0]))
            entries = head + mid + last
        files = []; dirs = []
        for name, isdir, dname in self.names_in_copy(ddir, rel, dst_rel, entries, depth, listed):
            (dirs if isdir else files).append((name, dname, ("._" + name) in names))
        s0 = sdir.rstrip("/") + "/"; r0 = rel and rel + "/"; dr0 = dst_rel and dst_rel + "/"; d0 = ddir.rstrip("/") + "/"
        for name, dname, has_ad in files:                   # (four times os.path.join would show with a million unchanged files)
            sp = s0 + name; r = r0 + name; dr = dr0 + dname; dp = d0 + dname
            try:
                st = self.on_source(f"while looking at {r}", lambda: lstat(sp))
            except OSError as e:
                if not self.vanished(sp, e):
                    self.forget(r); self.fail(r, dr, "FAILED_STAT", "lstat", e)
                continue
            if _stat.S_ISREG(st.st_mode):
                touched |= self.copy_file(sp, dp, r, dr, st, has_ad)
            elif _stat.S_ISLNK(st.st_mode):
                touched |= self.copy_link(sp, dp, r, dr, st)
            elif _stat.S_ISDIR(st.st_mode):
                dirs.append((name, dname, has_ad))
            else:                                           # a socket, a pipe: nothing in it that could be copied
                self.st["special"] += 1
                self.note("not_regular_file", r, oct(st.st_mode))
            self.progress()
        for name, dname, has_ad in dirs:
            sp = os.path.join(sdir, name); r = os.path.join(rel, name) if rel else name
            dr = os.path.join(dst_rel, dname) if dst_rel else dname
            dd = os.path.join(ddir, dname)
            try:
                st = self.on_source(f"while looking at {r}", lambda: lstat(sp))
            except OSError as e:
                if not self.vanished(sp, e):
                    self.forget(r); self.fail(r, dr, "DIR_UNREADABLE", "dir_lstat", e, "", None, DIRBAD)
                continue
            if st.st_dev != self.src_dev and os.path.ismount(sp):     # (the number changes when the source itself was away)
                self.inner[r] = (sp, dr, st.st_dev, st.st_ino)
            try:
                before = self.look(dd)
                if before and not _stat.S_ISDIR(before.st_mode):
                    before = None                           # something else with its name, that will make room for it
                inside = self.copy_dir(sp, dd, r, dr, depth + 1, above + ((name, (st.st_dev, st.st_ino)),))
                after = self.look(dd); it = self.index.get(r)
                if self.dry or not after or not _stat.S_ISDIR(after.st_mode) or it and it.status == ST_DIRBAD:
                    continue
                touched |= not before
                if r not in self.met or inside or not before or r in self.lacks:
                    self.met.add(r); self.dress_dir(sp, dd, r, dr, st, after, has_ad)
                if before and before.st_flags & ~after.st_flags & _stat.UF_IMMUTABLE:
                    self.set_marks(dd, before, r)           # locked by the person, and unlocked to put something in it
            except Unwritable as e:
                self.forget(r); self.fail(r, dr, "DIR_UNWRITABLE", "mkdir", e.e, str(e), None, DIRBAD)
        return touched

    def list_dir(self, rel, dst_rel, left=()):
        """A row for a folder: most have none, because there is nothing to remember about them."""
        self.forget(rel); self.detail.pop(rel, None)
        self.row("DIR_OK", -1, 0, 0, 0, "-", rel, dst_rel, left=left)
        self.index.put(rel, dst_rel, Item(ST_DIR, 0, 0, -1, 0, 0, 0.0, 0, self.nrows))

    def dress_dir(self, sp, dd, rel, dst_rel, st, ds, has_ad):
        """Attributes, dates and marks of a folder, when everything is in it."""
        if ds.st_flags & _stat.UF_IMMUTABLE:
            if not getattr(st, "st_flags", 0) & _stat.UF_IMMUTABLE:
                return                                      # locked by the person in the copy
            self.unlock((dd,))
        left = {w: x for w, x in self.lacks.get(rel, {}).items() if w in ("ATTRIBUTES", "xattr")}
        if self.wants_xattrs(has_ad):
            left = self.copy_xattrs(sp, dd, rel, True)
        try:
            set_times(dd, st)
        except OSError as e:
            self.err("dates", e, rel); left["dates"] = ename(e)
        left.update(self.set_marks(dd, st, rel))
        if left.keys() != self.lacks.get(rel, {}).keys():
            self.list_dir(rel, dst_rel, left)
        elif left:
            self.lacks[rel] = left

    def run(self):
        self.log(f"START src={self.src} dst={self.dst} dry={self.dry} skip_root={sorted(self.skip_root)} "
                 f"skip_path={sorted(self.skip_paths)} last_root={self.last_root} only_root={sorted(self.only_root)} "
                 f"xattrs={self.xattrs} duty={'%g:%g idle_full=%g speed_file=%s' % (self.throttle.on, self.throttle.off, self.throttle.idle_full, self.throttle.speed_file) if self.throttle else 'off'} "
                 f"source={self.src_vol.fstype} {self.src_vol.uuid} known={len(self.index.d)} found_wrong={len(self.bad_copy)}")
        rc = 0
        try:
            if not self.dry:
                try:
                    os.makedirs(self.dst, exist_ok=True)
                except OSError as e:
                    raise Fatal(f"cannot create the destination folder {self.dst}: {e}")
                self.dst_vol, dst_node = volume_of(self.dst); self.dst_dev = os.stat(self.dst).st_dev
                self.dst_fd = os.open(self.dst, os.O_RDONLY)
                try:
                    fcntl.flock(self.dst_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise Fatal(f"another copy into this folder is running: {self.dst}")
                except OSError:
                    pass                                    # a disk that cannot do that
                if whole_disks(self.src_node) & whole_disks(dst_node):
                    self.log("WARNING: the copy goes to the same physical disk as the source: if that disk fails or is erased, both are gone")
                    self.note("same_disk", ".", f"{self.src_node} and {dst_node} are on one physical disk")
                self.check_place(); self.state(); self.half = self.halves()
            if self.src_vol.fstype == "exfat" and self.src_vol.size > 16 << 40:
                self.log("WARNING: exFAT disk of more than 16 TiB: the Mac may not show everything that is on it; check the disk as well")
                self.note("exfat_over_16tib", ".", "the Mac may not show everything that is on this disk")
            while True:
                self.npass += 1
                for k in ("dirs", "special", "collisions", "skipped_by_config"):
                    self.st[k] = 0
                self.twins = {}
                away = self.st["outages"]
                if self.npass == 2:
                    bad = self.st["files_failed"] + self.st["files_damaged"] + self.st["dirs_failed"]
                    self.log(f"going through the source once more: {bad} items to try again, and whether anything was missed or has changed")
                self.copy_dir(self.src, self.dst, "", "")
                if self.dry or self.npass >= MAX_PASSES or (self.npass >= 2 and self.st["outages"] == away):
                    break
            whole = "." not in self.detail                  # else what is not listed may be there all the same
            if whole and self.st["dirs"] < 2 and not any(self.st[k] for k in ("files_copied", "files_skipped", "files_failed",
                                                                             "files_damaged", "links", "special")):
                self.detail["."] = ("EMPTY_SOURCE", "there is nothing on the source")
            if not self.dry:
                self.inner_disks()
                if whole:
                    self.drop_gone(); self.half_copied()
                try:
                    flush_volume(self.dst)
                except OSError as e:
                    raise Fatal(f"the destination disk could not write everything out: {e}")
        except Stopped:
            rc = 3
        except (Fatal, Unwritable) as e:
            self.log(f"FATAL: {e}"); rc = 2
        except Exception as e:
            import traceback
            traceback.print_exc(); self.log(f"FATAL: unexpected error: {type(e).__name__}: {e}"); rc = 2
        problems = -1
        try:
            problems = self.write_problems()
            if rc == 0 and problems:
                rc = 1
            if self.begun:
                self.state(rc in (0, 1), rc, problems)
        except Fatal as e:
            self.log(f"FATAL: {e}"); rc = 2
        self.progress(force=True)
        el = time.time() - self.t0
        self.log(("STOPPED " if rc == 3 else "FAILED " if rc == 2 else "FINISHED ") + json.dumps(dict(self.st, problems=problems)) + f" elapsed_s={round(el)}")
        return rc

    def left_out(self, rel):
        """Does the person not want it (--skip-root, --skip-path, --only-root)?"""
        top = rel.split("/")[0]
        if top in self.skip_root or self.only_root and top not in self.only_root:
            return True
        while rel and rel not in self.skip_paths:
            rel = os.path.dirname(rel)
        return bool(rel)

    def hidden(self, rel):
        """Is it in a folder that cannot be read?"""
        while True:
            rel = os.path.dirname(rel); it = self.index.get(rel) if rel else None
            if not rel or it and it.status == ST_DIRBAD:
                return bool(rel)

    def inner_disks(self):
        """Other disks that are mounted inside the source.  One that went away in the meantime looks as if its files were deleted."""
        for rel, (sp, dst_rel, dev, ino) in self.inner.items():
            try:
                s = os.lstat(sp)
            except OSError:
                s = None
            if s is None or (s.st_dev, s.st_ino) != (dev, ino):
                self.forget(rel)
                self.fail(rel, dst_rel, "DIR_UNREADABLE", "inner_disk", None, "another disk is mounted here, and it went away during the copy",
                          None, DIRBAD)

    def drop_gone(self):
        """What is in the list, but not on the source any more, or left out from now on.  Its copy stays as it is.  What could not be copied,
        or only in part, stays a problem: it must not disappear from the list only because it has disappeared from the source as well."""
        lost = {}                                           # path -> SHA-256 of what is not in the copy any more either
        for rel, b in list(self.index.d.items()):
            it = Item(*_REC.unpack(b)); missing = it.status in ST_MISSING
            if (it.seen == self.npass if missing else it.kind) or not missing and it.status not in ST_THERE or self.hidden(rel):
                continue
            out = self.left_out(rel)
            if out and self.only_root:
                continue                                    # this run is not about it
            if missing:
                if it.status == ST_CHANGED or out or self.has_new_name(it):
                    self.forget(rel); self.detail.pop(rel, None)
                    old, place = self.index.wrote.get(rel, (None, ""))
                    if old:                                 # an earlier version of it is in the copy
                        self.index.put(rel, place, self.relist(rel, place, old, self.lacks.get(rel, ())))
                    else:
                        self.row("GONE", -1, 0, 0, 0, "-", rel, self.index.dst_rel(rel)); self.index.drop(rel)
                else:
                    self.detail[rel] = (STATUS[it.status], "not copied, and not on the source any more (--skip-path takes it off this list)")
            else:
                dst_rel = self.index.dst_rel(rel); dp = os.path.join(self.dst, dst_rel)
                try:
                    ds = self.look(dp); there = ds is not None and self.its_copy(rel, dst_rel, dp, it, ds)
                    changed = there and self.changed_there(rel, dp, it, ds)
                except Unwritable as e:
                    self.detail[rel] = ("MISSING", str(e)); continue
                if not there:
                    if not self.dst_here():
                        raise Fatal(f"the destination disk is gone ({self.dst})")
                    # told once; after that nobody misses it.  (What macOS itself makes and deletes beside the files: never.)
                    if it.line > self.foreign and not (out or os.path.basename(rel).startswith((".DS_Store", "._")) or self.has_new_name(it)):
                        self.detail[rel] = ("MISSING", "not in the copy any more, and not on the source either"); lost[rel] = it.digest
                    self.row("GONE", -1, 0, 0, 0, "-", rel, dst_rel); self.index.drop(rel)
                elif changed:
                    self.index.put(rel, dst_rel, self.relist(rel, dst_rel, it._replace(status=ST_REPLACED, dst_mtime=ds.st_mtime, bad=0)))
                    self.persons(rel)
                elif it.status == ST_OK and self.found_wrong(dst_rel, it) and not self.has_content(dp, it.digest, ds):
                    self.detail[rel] = ("DAMAGED", "a check found that the copy is not what was copied, and it is "
                                                   + ("left out now" if out else "not on the source any more"))
                elif it.status == ST_OK and ds.st_size == it.size and (it.line <= self.foreign or not self.same_date(ds.st_mtime, it.dst_mtime)):
                    if self.has_content(dp, it.digest, ds):    # only the date is another one: it need not be read again next time
                        self.index.put(rel, dst_rel, self.relist(rel, dst_rel, it._replace(dst_mtime=ds.st_mtime), self.lacks.get(rel, ())))
        if lost:                                            # renamed or moved in the same way on both sides?  Then nothing is missing
            items = (Item(*_REC.unpack(b)) for b in self.index.d.values()); want = {d for d in lost.values() if any(d)}
            here = {i.digest for i in items if i.digest in want and i.kind and i.status in ST_WRITTEN + (ST_SYMLINK,)}
            for rel, d in lost.items():
                if d in here:
                    self.detail.pop(rel); self.err("moved", None, rel, "gone on both sides; what was in it is in the copy under another name")

    def its_copy(self, rel, dst_rel, dp, it, ds):
        """Is what is at dp still the copy of this item?  A folder may be there by now, or something whose name differs only in
        upper/lower case and that is listed as another item."""
        if it.line <= self.foreign:                         # (None: it cannot be read now, and a check will say so)
            return (it.status in ST_WRITTEN and _stat.S_ISREG(ds.st_mode) and (it.status != ST_OK or ds.st_size == it.size)
                    and self.has_content(dp, it.digest, ds) is not False)
        if it.status != ST_REPLACED and not (_stat.S_ISLNK if it.status == ST_SYMLINK else _stat.S_ISREG)(ds.st_mode):
            return False
        place = self.place(dp)
        return (unicodedata.normalize("NFC", place) == unicodedata.normalize("NFC", dst_rel)
                or all(r == rel or self.index.get(r).digest == it.digest for r in self.listed_at(place)))

    def changed_there(self, rel, dp, it, ds):
        """Has the person put something else in the place of this copy, whose original is not there any more to copy it again?"""
        if it.status == ST_SYMLINK:
            return any(it.digest) and hashlib.sha256(self.look(os.fsencode(dp), os.readlink) or b"").digest() != it.digest
        if it.status not in ST_WRITTEN or it.status == ST_OK and (not ds.st_size or self.same_date(ds.st_mtime, it.dst_mtime)):
            return False
        if ds.st_size == it.size and self.has_content(dp, it.digest, ds) is not False:
            return False
        return it.status == ST_OK or ds.st_size >= it.size and not self.holes_left(rel, dp, ds, it)

    def halves(self):
        """{path: (size, date, number on the source disk, record)} of the large files that are half copied, from the records about them."""
        out = {}
        try:
            for n in os.listdir(self._path(".partial")):
                try:
                    with open(os.path.join(self._path(".partial"), n), encoding="utf-8", errors="replace") as f:
                        d = json.loads(f.readline())
                    out[str(d["path"])] = (int(d["size"]), int(d["mtime_ns"]), int(d.get("number", 0)), f.name)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
        except OSError:
            pass
        return out

    def drop_half(self, p):
        """Delete a temporary file of this copier that is of no use any more.  False if it is still there."""
        d = os.path.dirname(p); was = self.look(d)
        try:
            os.unlink(p); set_times(d, was)                 # (the dates of the folders are set already)
        except OSError:
            pass
        return self.look(p) is None

    def half_copied(self):
        """Files that were begun on an earlier run, and are not on the source any more."""
        known = set()
        for rel, (size, date, number, record) in self.halves().items():
            it = self.index.get(rel); tmp = self.partial_path(os.path.join(self.dst, self.index.dst_rel(rel))); known.add(name_key(tmp))
            if self.left_out(rel) or self.hidden(rel) or not self.look(tmp):
                continue
            h = Item(ST_FAILED, 0, 0, size, date // 10**9, 0, 0.0, 0, 0, ino=number)
            if not (it and it.kind) and number and self.has_new_name(h):
                if self.seen[h.ino, h.size, h.mtime] == ST_OK and self.drop_half(tmp):
                    os.unlink(record)                       # all of it is in the copy under that name
                else:
                    self.note("half_left", rel, f"{os.path.basename(tmp)} is half of a file that has another name now")
            elif not (it and it.kind):
                self.detail[rel] = ("HALF_COPIED", f"only a part of it was copied ({os.path.basename(tmp)}), and it is not on the source "
                                                   "any more (--skip-path takes it off this list)")
            elif it.kind in (NEW, KEPT):
                self.note("half_left", rel, f"{os.path.basename(tmp)} is half of another version, which is not on the source any more")
        for d, _, names in os.walk(self.dst) if self.cut_short else ():        # a small file has no record: a crash leaves its half behind
            self.nap(0)
            for n in names:
                if n.endswith(PARTIAL):
                    p = os.path.join(d, n); place = os.path.relpath(p, self.dst); rel = place[:-len(PARTIAL)]; it = self.index.get(rel)
                    if (name_key(p) in known or self.listed_at(place) or self.left_out(rel) or self.hidden(rel)
                            or it and it.status in ST_MISSING and it.seen == self.npass):
                        continue
                    ts = self.look(p)
                    if (it and it.kind and ts and _stat.S_ISREG(ts.st_mode)
                            and self.begins(os.path.join(self.dst, self.index.dst_rel(rel)), p, True) and self.drop_half(p)):
                        continue
                    self.note("half_left", rel, f"{n} is half of a file that was being copied when a run was cut off; that file, "
                                                "or that version of it, is not on the source any more")

    def write_problems(self):
        """TAG.problems.tsv: what is wrong now.  Returns the number of items that are not completely copied."""
        rows = [(s, why, rel) for rel, (s, why) in self.detail.items()]; notes = dict(self.notes)
        rows += [("NOT_SHOWN", why, rel) for rel, why in self.twins.items() if not self.left_out(rel)]
        for rel, b in self.index.d.items():                # known from an earlier run, not reached in this one
            it = Item(*_REC.unpack(b))
            if it.status in ST_BAD and not it.kind and rel not in self.detail:
                rows.append((STATUS[it.status], "from an earlier run", rel))
        for rel, left in self.lacks.items():                # copied, but something is missing
            for w, why in left.items():
                if w not in LACKING:
                    notes[("dates" if w == "date_limit" else w, rel)] = why
                elif rel not in self.detail and not self.left_out(rel):
                    rows.append((w, f"{LACKING[w]}: {why}", rel))
        rows.sort(key=lambda r: r[2])
        try:
            tmp = self._path(".problems.tsv.tmp")
            with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                f.write("kind\tdetail\trelpath\n")
                for k, d, r in rows + [(k, notes[(k, r)], r) for k, r in sorted(notes)]:
                    f.write(f"{k}\t{esc(d)}\t{esc(r)}\n")
            os.replace(tmp, self._path(".problems.tsv"))
        except OSError as e:
            raise Fatal(f"cannot write {self._path('.problems.tsv')}: {e}")
        return len(rows)


STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


def watch(over, running):
    """Waits for the signal to stop, in a thread of its own: a read from a dying disk can keep the main thread in the kernel,
    where no signal reaches it.  If such a read has not come back after HANG seconds, the process ends without it."""
    on_signal(signal.sigwait(STOP_SIGNALS), None)
    if over.wait(HANG):
        return

    def last_words():
        try:
            if not running:
                say("STOPPED without waiting any longer: a disk has not answered")
            for c in running:
                c.log(f"STOPPED without waiting any longer: a read or write has not come back ({c.current})")
                n = c.write_problems()
                if c.begun:
                    c.state(False, 3, n)
        except Exception:
            pass                                            # "not finished" is in the list of results since the beginning
    t = threading.Thread(target=last_words, daemon=True); t.start(); t.join(3)
    os._exit(3)


def refusal(a):
    """Why this copy must not be made, or None."""
    src = os.path.realpath(a.src); dst = os.path.realpath(a.dst); log = os.path.realpath(a.logdir)
    for what, path in (("source", src), ("destination", dst), ("log folder", log)):
        v = not_mounted(path)
        if v:
            return (f"refusing: the {what} is in {v}, but no disk is mounted there"
                    + (" (only a folder of that name is there; the disk itself may be mounted under another name)" if os.path.isdir(v) else ""))
        while not os.path.isdir(path):                      # (nothing may be made there before this is known)
            path = os.path.dirname(path)
        try:
            v = volume_of(path)[0]
        except OSError as e:
            return f"cannot look at the disk of the {what}: {e}"
        if what != "source" and v.fstype == "exfat" and v.size > 16 << 40:
            return f"refusing: the {what} is on an exFAT disk of more than 16 TiB ({v.mount}): macOS damages such disks when it writes to them"
    if not os.path.isdir(src):
        return f"there is no folder {src}"
    if holds(src, dst):
        return "refusing: destination is inside the source"
    if holds(dst, src):
        return "refusing: the source is inside the destination"
    if holds(src, log):
        return "refusing: log dir is inside the source"
    skip = {p.strip("/") for p in (a.skip_root or []) + (a.skip_path or [])}
    way = in_the_way(src, dst, log, a.tag, lambda r: r in skip or a.only_root and r.split("/")[0] not in a.only_root,
                     dict(x.split("=", 1) for x in (a.remap_root or [])))
    if way:
        return f"refusing: {way} of the source has to go where the log folder is ({log}); use another log folder"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("logdir")
    ap.add_argument("--tag", default="copy")
    ap.add_argument("--skip-root", action="append")
    ap.add_argument("--skip-path", action="append", help="path relative to the source root (any depth) to leave out")
    ap.add_argument("--last-root", action="append")
    ap.add_argument("--first-root", action="append")
    ap.add_argument("--caffeinate", action="store_true", help="keep the Mac awake while this process lives")
    ap.add_argument("--only-root", action="append")
    ap.add_argument("--remap-root", action="append", help="NAME=NEWNAME for a top-level entry")
    ap.add_argument("--xattrs", action="store_true", help="copy extended attributes (Finder tags and the like)")
    ap.add_argument("--verified", default="", help="result file of verify_copy.py: copies it found wrong are made again")
    ap.add_argument("--duty", default="", help="ON:OFF seconds of reading / pausing on the source")
    ap.add_argument("--idle-full", type=float, default=0, help="with --duty: full speed after this many seconds without user input")
    ap.add_argument("--speed-file", default="", help="with --duty: file whose first word sets auto|duty|full|pause")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, on_signal); signal.signal(signal.SIGINT, on_signal)
    try:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    except Exception:
        pass
    if a.caffeinate:
        try:
            subprocess.Popen(["/usr/bin/caffeinate", "-ims", "-w", str(os.getpid())],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            say(f"caffeinate failed: {e}")
    running = []; over = threading.Event(); rc = 2
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    watcher = threading.Thread(target=watch, args=(over, running), daemon=True); watcher.start()         # (the first look at a disk can hang)
    try:
        why = refusal(a)
        if why:
            say(why)
        else:
            running.append(Copier(a)); rc = running[0].run()
    except Fatal as e:
        say(f"FATAL: {e}"); rc = 2
    except Exception:
        import traceback
        traceback.print_exc(); rc = 2                      # 1 would mean "finished, with problems"
    finally:
        over.set()
        try:
            if watcher.is_alive():
                signal.pthread_kill(watcher.ident, signal.SIGTERM)
        except OSError:
            pass
        watcher.join(1); signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        for c in running:
            for f in (c.f_log, c.f_err, c.f_manifest):
                try:
                    f.close()
                except OSError as e:                       # (what could not be written before is tried again here)
                    say(f"FATAL: cannot write {f.name}: {e}"); rc = max(rc, 2)
            if c.dst_fd >= 0:
                shut(c.dst_fd)
    if sys.stdout:
        sys.stdout.flush()
    os._exit(rc) if any(t.is_alive() and t is not threading.main_thread() for t in threading.enumerate()) else sys.exit(rc)


if __name__ == "__main__":
    main()
