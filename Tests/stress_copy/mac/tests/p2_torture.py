# The first reviewer's torture set (t8) with more names; HFS+ -> APFS, APFS -> HFS+, and back again; three runs each, everything compared
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
rnd = random.Random(11); names = ["Icon\r", "line\nbreak.txt", "tab\tname.txt", "tab\t́and an accent.txt", "back\\slash\\n.txt", "\\t", "trailing space ", "trailing dot.", " leading space", "...", "..hidden", "a:b.txt", "quote\"s'.txt", "percent%20%41.txt", "%ED%A0%BD.txt",
         "star*quest?.txt", "lt<gt>pipe|.txt", "vt\x0bff\x0cnel\x85ls ps .txt", "esc\x1b[31m.txt", "\x01ctl.txt", "del\x7f.txt", "privateuse.txt", "́starts with a mark.txt", "foldér/̈x/⃐y.txt",
         "é decomposed.txt", "é composed.txt", "。全角　空格.txt", "\U0001f469‍\U0001f469‍\U0001f467 family.mov", "❤️.jpg", "﻿bom.txt", "cr\r\nlf.txt", "x\r", "n" * 230, "中" * 80 + ".mov", "中" * 230 + ".mov", "\U0001f600" * 120 + ".mov", "각" * 84 + ".mov",
         "n" * 251 + ".mov", "m" * 255, "é" * 127, "-rf", "~", "~root.txt", "$HOME `id`.txt", "#hash;semi&.txt", "._orphan", "pair.mov", "._pair.mov", "zero.bin", "ḳ̇.txt", "Ḳ̇.txt", "한 jamo.txt", "한 syllable.txt", "Å angstrom.txt", "豈 compat.txt", "ͅiota.txt",
         "‮gnp.rtl.txt", "soft­hyphen.txt", "zwsp​name.txt", "nbsp name.txt", "İstanbul.txt", "ı dotless.txt", "Straße.mov", "Strasse.mov", "ﬁ ligature.mov", "fi ligature.mov", "Σσς.txt", "clip.mov", "clip‎.mov", " ", "　", "a" * 100 + "\U0001f468‍\U0001f469‍\U0001f467" * 8 + ".mov", "name (exfat-dup-2).mov", "name.mov", "x.exfatdoctor_partial", ".exfatdoctor_partial", ".DS_Store", ".localized", "New 17 \U0001faea.mov"]
def mk(S):
    no = []
    for i, n in enumerate(names):
        p = S + "/" + n
        try:
            put(p, b"" if n == "zero.bin" else b"content %d " % i + rnd.randbytes(50 + i)); os.utime(p, (1500000000 + i * 1000.25,) * 2)
        except OSError as e: no.append((ascii(n)[:40], errno.errorcode[e.errno]))
    os.makedirs(S + "/empty folder "); os.makedirs(S + "/deep/a/b/c"); xset(S + "/pair.mov", "com.example.tag", b"native attribute"); xset(S + "/Icon\r", "com.apple.ResourceFork", b"R" * 5000); xset(S + "/Icon\r", "com.apple.FinderInfo", b"iconMACS\x40\x00" + b"\0" * 22); xset(S + "/zero.bin", "com.apple.ResourceFork", b"font" * 3000)
    os.link(S + "/pair.mov", S + "/hardlink of pair.mov"); os.mkfifo(S + "/a pipe"); import socket; s = socket.socket(socket.AF_UNIX); cwd = os.getcwd(); os.chdir(S); s.bind("a socket"); os.chdir(cwd); s.close()
    with open(S + "/sparse.bin", "wb") as f: f.seek(3 << 20); f.write(b"end of a sparse file")
    for k, l in (("rel", "pair.mov"), ("broken", "nowhere/at all"), ("to itself", "to itself"), ("to the folder above", ".."), ("abs", S + "/pair.mov"), ("odd target", "line\nbreak\t́.txt"), ("long target", "x/" * 500)): os.symlink(l, S + "/link " + k)
    for d, ds, fs in os.walk(S, topdown=False): settimes(d, 1500000000, 1600000000)
    print("  not possible on this source:", no, "| files:", len(files(S)))
def compare(S, D, what=""):
    a, b = tree(S), tree(D); gone = [k for k in a if k not in b and a[k]["c"][0] != "special"]; bad = [(ascii(k)[:60], {f: (a[k][f], b[k][f]) for f in ("c", "m", "b", "fl", "x", "mode") if a[k][f] != b[k][f] and not (a[k]["c"][0] == "link" and f in ("mode", "x"))}) for k in a if k in b]; bad = [x for x in bad if x[1]]
    print(f"   {what} not under its own name: {[ascii(k)[:50] for k in gone]}\n      only there: {[ascii(k)[-70:] for k in b if k not in a]}\n      different: {bad}\n      contents lost: {[ascii(x)[:60] for x in lost(S, D)]}")
def chain(order):
    print("==", " -> ".join(order)); B = {"hfs": HT, "apfs": AT}; S = newdir("p2_src", B[order[0]]); mk(S); first = S
    for k in order[1:]:
        W = newdir("p2", B[k]); D, LG = W + "/dst", W + "/log"
        for i in (1, 2, 3): r = copy(S, D, LG); print("  to", k, "run", i, brief(r))
        print("     problems.tsv:", [(a, ascii(c)[:60], b[-90:] if a[0].isupper() or a in ("xattr", "dates", "flags") else "") for a, b, c in problems(LG)]); compare(S, D); r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r)); S = D
    if len(order) > 2: compare(first, S, "first source against the last copy:")
for o in (("apfs", "hfs", "apfs"), ("hfs", "apfs", "hfs")): chain(o)
