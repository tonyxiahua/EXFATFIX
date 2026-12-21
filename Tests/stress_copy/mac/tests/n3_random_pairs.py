# Random pairs of names from awkward characters: does the file system take them for one name, and does the copier think the same?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac")); sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac/tests"))
from lib import *
from n2_key import probe
rnd = random.Random(int(sys.argv[1])); N = int(sys.argv[2])
base = list("aAbBsSiIkKzZ1 _.") + [chr(c) for c in (0xDF, 0x1E9E, 0x130, 0x131, 0x17F, 0x149, 0x1F0, 0x390, 0x3B0, 0x3C2, 0x3C3, 0x3A3, 0xFB00, 0xFB01, 0xFB03, 0xFB05, 0xFB06, 0x1E96, 0x1F52, 0x1FB3, 0x1FBC, 0x1FB4, 0x345, 0x37A, 0x3B9, 0x399, 0x1FBE, 0x2126, 0x3A9, 0x3C9, 0x212B, 0xC5, 0xE5, 0x212A, 0xE9, 0xC9, 0x1EAD, 0x1EA4,
        0x1100, 0x1161, 0x11A8, 0xAC00, 0xAC01, 0xAC1C, 0x13A0, 0xAB70, 0x13F0, 0x13F8, 0x10A0, 0x2D00, 0x1C90, 0x10D0, 0x10400, 0x10428, 0x1E900, 0x1E922, 0x16E40, 0x16E60, 0x104B0, 0x104D8, 0x118A0, 0x118C0, 0x2000, 0x2003, 0xA0, 0x3000, 0xFF21, 0xFF41, 0x2F800, 0x4E3D, 0xF900, 0x8C48, 0x1D15E, 0x1D157, 0x1D165, 0xF8FF, 0xE000, 0x1F468, 0x1F3FB, 0x2764, 0x110AB, 0x110A5, 0x110BA, 0x11131, 0x9CB, 0x9C7, 0x9BE, 0x9D7, 0xB94, 0xB92, 0xBD7, 0x1026, 0x1025, 0x102E, 0x3042, 0x304C, 0x304B, 0x3099, 0xFF76, 0xFF9E, 0x622, 0x627, 0x653, 0x654, 0x1E9B, 0x1C80, 0x432, 0x412, 0xA64A, 0x1C88, 0x2C2F, 0x2C5F, 0xA7AE, 0x26A, 0xA7B0, 0x29E)]
marks = [chr(c) for c in (0x300, 0x301, 0x302, 0x303, 0x304, 0x306, 0x307, 0x308, 0x30A, 0x30C, 0x31B, 0x323, 0x324, 0x327, 0x328, 0x32D, 0x331, 0x338, 0x340, 0x341, 0x343, 0x344, 0x345, 0x315, 0x321, 0x334, 0x5B0, 0x5B4, 0x5B7, 0x5BC, 0x5BF, 0x5C1, 0x64B, 0x651, 0x650, 0x653, 0x654, 0x655, 0x670, 0x93C, 0x94D, 0x9BC, 0x3099, 0x309A, 0x20D0, 0x20E3, 0xFE0F, 0xFE0E, 0x200D, 0x200B, 0x200C, 0x2060, 0xFEFF, 0xAD, 0x34F, 0x61C, 0x1AB0, 0x1DC0, 0x1DF5, 0x1E8D0, 0x1D16D, 0x35C, 0x360, 0x362, 0x1DFA, 0x8E1, 0x1ABF, 0x3099)]
def var(s):
    k = rnd.randrange(11)
    if k == 0: return s.upper()
    if k == 1: return s.lower()
    if k == 2: return s.casefold()
    if k == 3: return s.swapcase()
    if k == 4: return unicodedata.normalize("NFC", s)
    if k == 5: return unicodedata.normalize("NFD", s)
    if k == 6: return s.title()
    if k == 7: l = list(s); i = rnd.randrange(len(l)); j = rnd.randrange(len(l)); l[i], l[j] = l[j], l[i]; return "".join(l)
    if k == 8: l = list(s); l.pop(rnd.randrange(len(l))); return "".join(l) or s
    if k == 9: l = list(s); l.insert(rnd.randrange(len(l) + 1), rnd.choice(marks)); return "".join(l)
    return unicodedata.normalize("NFD", s.casefold())
def one():
    s = ""
    for _ in range(rnd.randrange(1, 3)):
        s += rnd.choice(base)
        for _ in range(rnd.choice((0, 0, 1, 2, 2, 3))): s += rnd.choice(marks)
    return s
for fs in ("hfs", "apfs"):
    d = newdir("n3", f"{APFS}/mnt/{fs}"); pairs = []; same = 0; refused = 0
    for i in range(N):
        a = one(); b = a
        for _ in range(rnd.choice((1, 1, 2, 3))): b = var(b)
        if a == b or a in (".", "..") or b in (".", "..") or "/" in a + b: continue
        sub = f"{d}/{i // 2000}"; os.makedirs(sub, exist_ok=True); A, B = f"{sub}/{i:06d}{a}z", f"{sub}/{i:06d}{b}z"
        try: open(A, "w").close()
        except OSError: refused += 1; continue
        try: eq = os.path.samefile(A, B)
        except OSError: eq = False
        if not eq:
            try: open(B, "x").close()
            except FileExistsError: eq = "exists"
            except OSError: refused += 1; continue
        pairs.append((a, b, eq)); same += bool(eq)
    out = probe(d, [f"{(a + 'z').encode().hex()}\t{(b + 'z').encode().hex()}" for a, b, e in pairs])
    c = {}
    for (a, b, e), (_, _, r) in zip(pairs, out): c.setdefault((bool(e), r), []).append((a, b))
    print(fs, "pairs", len(pairs), "refused", refused, "| one name for the file system:", same, "| of these two names for the copier:", len(c.get((True, "DIFFERENT"), [])), "| two names for the file system, one for the copier:", len(c.get((False, "SAME"), [])))
    for a, b in c.get((True, "DIFFERENT"), [])[:25]: print("     ", " ".join("%04X" % ord(x) for x in a), " = ", " ".join("%04X" % ord(x) for x in b))
