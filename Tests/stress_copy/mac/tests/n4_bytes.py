# Which names that are not proper UTF-8 can exist, and what becomes of them
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
cand = {"lone high surrogate": b"a\xed\xa0\xbd.mov", "lone low surrogate": b"b\xed\xb8\x80.mov", "pair as two surrogates": b"c\xed\xa0\xbd\xed\xb8\x80.mov", "byte FF": b"d\xff.mov", "byte 80": b"e\x80.mov", "cut 3-byte": b"f\xe4\xb8.mov", "cut 4-byte": b"g\xf0\x9f\x98.mov", "overlong slash": b"h\xc0\xaf.mov", "latin-1 e acute": b"i\xe9.mov", "above 10FFFF": b"j\xf4\x90\x80\x80.mov", "U+FFFE": "k￾.mov".encode(), "U+FFFF": "l￿.mov".encode(), "U+FFFD": "m�.mov".encode(), "U+0000 as C080": b"n\xc0\x80.mov", "colon": b"o:.mov", "U+2024": "p․.mov".encode(), "NUL-like U+2400": "q␀.mov".encode(), "percent": b"r%FF.mov", "private F8FF": "s.mov".encode(), "private F001 (SFM)": "t.mov".encode()}
for fs in ("hfs", "apfs", "apfscs", "hfsx"):
    d = os.fsencode(newdir("n4", f"{APFS}/mnt/{fs}/t")); print("==", fs)
    for k, n in cand.items():
        before = set(os.listdir(d))
        try: os.close(os.open(d + b"/" + n, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); r = [x for x in os.listdir(d) if x not in before]; print(f"   {k}: created, listed as", r[0] if r != [n] else "the same")
        except OSError as e: print(f"   {k}:", errno.errorcode.get(e.errno, e.errno))
