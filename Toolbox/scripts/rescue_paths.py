"""
rescue_paths.py - which disks the toolbox works on.  No tool has a disk name written into it: they all ask this file,
and this file asks the environment.  Before running a tool, type in Terminal:

  export EXFAT_SOURCE=/Volumes/坏盘名        the damaged exFAT disk as mounted - only ever read
  export EXFAT_DEVICE=/dev/rdisk9s2          its raw device ("diskutil list" shows it); reading it needs sudo
  export RESCUE_DEST=/Volumes/好盘名         the healthy disk the rescue copy goes to (the "mirror")

and only if you want them somewhere else than the defaults:

  export RESCUE_WORK=/Volumes/好盘名/_rescue_work                     logs, lists, reports
  export RESCUE_RECOVERED=/Volumes/好盘名/_Recovered_from_FreeSpace    what the free-space recovery finds
  export RESCUE_EXTRA=/Volumes/第三块盘/某个文件夹                     where results went when the healthy disk was full

A tool that needs one of these and finds it unset stops and says which one; nothing guesses a disk.
sudo drops exported variables, so a tool that reads the raw device gets them handed over by env:

  cd / && sudo /usr/bin/env EXFAT_SOURCE="$EXFAT_SOURCE" EXFAT_DEVICE="$EXFAT_DEVICE" RESCUE_DEST="$RESCUE_DEST" \
      /usr/bin/python3 -I -B /full/path/scripts/TOOL.py ARGS...

(the app's "拷贝运行命令" button copies the command in that form, with all six settings).
    python3 rescue_paths.py        shows the current settings

Writing is refused (on_source) on the damaged disk and on every mounted exFAT volume larger than 16 TiB: that is
where macOS puts folder data in the wrong place, so nothing new may be written there.

Helper programs: tool("ffmpeg") is $FFMPEG if that is set, else the copy inside the app (untrunc, framecheck), else
the one in PATH, else Homebrew's (/opt/homebrew/bin, /usr/local/bin).
"""
import functools, os, re, shutil, subprocess, sys

_VARS = {          # attribute -> (environment variable, what it is, default)
    "SOURCE": ("EXFAT_SOURCE", "出问题的 exFAT 盘（挂载点，例如 /Volumes/坏盘名）", None),
    "DEVICE": ("EXFAT_DEVICE", "出问题的盘的原始设备（例如 /dev/rdisk9s2，用 diskutil list 查）", None),
    "DEST": ("RESCUE_DEST", "拷到的那块好盘（例如 /Volumes/好盘名）", None),
    "WORK": ("RESCUE_WORK", "工作文件夹（记录、清单、报告）", lambda: _need("DEST") + "/_rescue_work"),
    "RECOVERED": ("RESCUE_RECOVERED", "空闲区找回的东西放在哪里", lambda: _need("DEST") + "/_Recovered_from_FreeSpace"),
    "EXTRA": ("RESCUE_EXTRA", "好盘放不下时，结果放在哪块盘的哪个文件夹", None),
}


def optional(key):
    """the setting, or "" when it is not set and has no default"""
    env, _, default = _VARS[key]
    v = os.environ.get(env, "").strip()
    if v:
        return v.rstrip("/") or "/"
    return default() if default else ""


def _need(key):
    v = optional(key)
    if not v:
        env, what, _ = _VARS[key]
        hint = ""
        if os.environ.get("SUDO_USER"):     # export-ed settings do not survive sudo
            hint = ("\n用 sudo 运行时，export 的设置会被丢掉：写成  sudo /usr/bin/env %s=\"$%s\" … /usr/bin/python3 …，"
                    "或者用应用里“拷贝运行命令”给的命令。" % (env, env))
        sys.exit("先设置 %s：%s。在终端里输入  export %s=…  再运行。%s\n(%s is not set - see rescue_paths.py)"
                 % (env, what, env, hint, env))
    return v


def __getattr__(name):      # rescue_paths.SOURCE, .DEST, ... are looked up when a tool first uses them
    if name in _VARS:
        return _need(name)
    raise AttributeError(name)


@functools.lru_cache(maxsize=None)
def risky_volumes():
    """mount points of the exFAT volumes larger than 16 TiB - where macOS writes folder data to the wrong place"""
    try:
        lines = subprocess.run(["/sbin/mount"], capture_output=True, text=True, timeout=20).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return ()
    out = []
    for line in lines:
        m = re.match(r"^\S+ on (.+) \((\w+)[,)]", line)
        if m and m.group(2) == "exfat":
            try:
                st = os.statvfs(m.group(1))
            except OSError:
                continue
            if st.f_blocks * st.f_frsize > 1 << 44:
                out.append(m.group(1))
    return tuple(out)


def forbidden_roots():
    """where no tool may write: the damaged disk (if set) and every exFAT volume larger than 16 TiB"""
    src = optional("SOURCE")
    roots = [src] if src else []
    return roots + [m for m in risky_volumes() if m not in roots]


def on_source(path):
    """True if PATH lies on the damaged disk or on any exFAT volume larger than 16 TiB (so: never write there)"""
    rp = os.path.realpath(path)
    for r in forbidden_roots():
        r = os.path.realpath(r)
        if rp == r or rp.startswith(r.rstrip("/") + "/"):
            return True
    return False


def tool(name):
    """path of a helper program (ffmpeg, ffprobe, exiftool, untrunc, framecheck)"""
    v = os.environ.get(name.upper(), "").strip()
    if v:
        return v
    here = os.path.dirname(os.path.abspath(__file__))
    in_app = os.path.normpath(os.path.join(here, "..", "..", "..", "MacOS", name))   # exFAT 硬盘医生.app/Contents/MacOS
    if os.access(in_app, os.X_OK):
        return in_app
    found = shutil.which(name)
    if found:
        return found
    for d in ("/opt/homebrew/bin", "/usr/local/bin"):
        if os.access(os.path.join(d, name), os.X_OK):
            return os.path.join(d, name)
    return name


if __name__ == "__main__":
    print("现在的设置：")
    for key, (env, what, default) in _VARS.items():
        v = os.environ.get(env, "").strip()
        if not v and default and os.environ.get("RESCUE_DEST", "").strip():
            v = default() + "（默认）"
        print("  %-17s %s\n  %-17s   %s" % (env, v or "（没设）", "", what))
    rv = risky_volumes()
    print("不许写入的 exFAT 大盘（大于 16 TiB）：" + ("、".join(rv) if rv else "现在没有接着"))
    for t in ("ffmpeg", "ffprobe", "exiftool", "untrunc", "framecheck"):
        p = tool(t)
        print("  %-10s %s" % (t, p if os.path.isabs(p) else "（没找到）"))
