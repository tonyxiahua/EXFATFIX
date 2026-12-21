# The two earlier reviewers' scenarios, one by one, against 1.2.2 (names as in their folders)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]
def want(n): return not which or n in which
F = dict(DYLD_INSERT_LIBRARIES=LIBF)
def show(D, S=None):
    for k, p in files(D).items(): print("     ", ascii(k), os.path.getsize(p), open(p, "rb").read(14), time.strftime("%Y-%m-%d", time.localtime(os.stat(p).st_mtime)))
def rep(L): print("    problems.tsv:", problems(L)); print("    errors.tsv  :", errs(L))

if want("t2"):           # t2_samename/run.py + m1_same_name.py: a second disk of the same name / the same card used again, into the same folder
    W = newdir("t2_samename"); rnd = random.Random(3); clip = "PRIVATE/M4ROOT/CLIP/"; mon, fri = W + "/monday/Untitled", W + "/friday/Untitled"
    put(mon + "/" + clip + "C0001.MP4", b"MONDAY " + rnd.randbytes(5_000_000), 1764500000); put(mon + "/" + clip + "C0002.MP4", b"MONDAY " + rnd.randbytes(40_000_000), 1764500100); put(mon + "/" + clip + "C0003.MP4", b"MONDAY " + rnd.randbytes(3_000_000), 1764500200)
    put(mon + "/" + clip + "C0004.WAV", b"MONDAY same size, same date", 1764500300); put(fri + "/" + clip + "C0004.WAV", b"FRIDAY same size, same date", 1764500300)
    put(fri + "/" + clip + "C0001.MP4", b"FRIDAY " + rnd.randbytes(6_000_000), 1764900000); put(fri + "/" + clip + "C0002.MP4", b"FRIDAY " + rnd.randbytes(41_000_000), 1764900100)
    D, L = W + "/Backup/Untitled", W + "/Backup/Untitled_log"
    print("== t2/m1 a) the card was used again: same path, same log folder, other content"); print("  run 1", brief(copy(mon, D, L)))
    card = W + "/monday/Untitled_first_use"; os.rename(mon, card); os.rename(fri, mon)
    print("  run 2", brief(copy(mon, D, L))); show(D); rep(L); print("    Monday's contents nowhere in the copy:", lost(card, D), "| Friday's:", lost(mon, D))
    print("  run 3", brief(copy(mon, D, L)))
    W = newdir("t2b_other_folder"); a, b = W + "/a/Untitled", W + "/b/Untitled"; put(a + "/x.mov", b"disk A" * 1000, 1764500000); put(b + "/x.mov", b"disk B" * 2000, 1764600000); D, L = W + "/Backup/Untitled", W + "/Backup/Untitled_log"
    print("== t2/m1 b) another folder of the same name with the same log folder"); print("  run 1", brief(copy(a, D, L))); print("  run 2", brief(copy(b, D, L))); show(D)
    L2 = W + "/Backup/other_log"; print("  with a log folder of its own but the same DEST:", brief(copy(b, D, L2))); show(D); rep(L2)

if want("t2e"):          # edited_copy.py, m1b_edited.py: the person works in the copy, then the copy is run again
    W = newdir("t2e_edited"); S, D, L = W + "/src", W + "/dst", W + "/log"; put(S + "/film.drp", b"old edit " * 10000, 1764000000); put(S + "/clip.mov", b"clip " * 10000, 1764000000); put(S + "/photo.jpg", b"ORIGINAL PIXELS " * 100, 1764000000)
    print("== t2 edited_copy / m1b"); print("  run 1 (verified)", brief(copy(S, D, L))); put(D + "/film.drp", b"two weeks of new work " * 9000); put(D + "/photo.jpg", b"RETOUCHED PIXELS" * 100)
    print("  run 2", brief(copy(S, D, L))); show(D); rep(L); print("  verify on its own:", brief(verify(D, L)), "| --fresh:", brief(verify(D, L, "--fresh"))); print("  run 3 (after verify found them different)", brief(copy(S, D, L))); show(D); rep(L)
    W = newdir("t2e_edited_unverified"); S, D, L = W + "/src", W + "/dst", W + "/log"; put(S + "/film.drp", b"old edit " * 10000, 1764000000); put(S + "/photo.jpg", b"ORIGINAL PIXELS " * 100, 1764000000)
    print("  the same, but the first run was without --verify:"); print("  run 1", brief(copy(S, D, L, verify=False))); put(D + "/film.drp", b"two weeks of new work " * 9000); put(D + "/photo.jpg", b"RETOUCHED PIXELS" * 100)
    print("  run 2", brief(copy(S, D, L, verify=False))); show(D); rep(L)

if want("t3"):           # t3_changes/run.py, m3_changes.py: the source changes while it is copied
    W = newdir("t3_changes"); S, D, L = W + "/src", W + "/dst", W + "/log"; MB = 1 << 20
    put(S + "/a_project/edit.drp", b"FIRST VERSION", 1760000000); put(S + "/b_media/library.db", b"OLD!" * (16 * MB), 1760000000); put(S + "/b_media/recording.mov", b"first" * (2 * MB), 1760000000); put(S + "/b_media/vanishes.mov", b"v" * 1000, 1760000000)
    ch = put(W + "/other.py", b'''import sys, os
S = sys.argv[1]; MB = 1 << 20
with open(S + "/b_media/library.db", "r+b") as f:
    for i in range(64): f.write(b"NEW!" * (MB // 4))
with open(S + "/b_media/recording.mov", "ab") as f: f.write(b"later" * MB)
t = S + "/a_project/.tmp"; open(t, "wb").write(b"SECOND VERSION, saved during the copy"); os.rename(t, S + "/a_project/edit.drp")
open(S + "/a_project/export.mov", "wb").write(b"a new export"); os.makedirs(S + "/a_project/new folder"); open(S + "/a_project/new folder/x.wav", "wb").write(b"new sound"); os.rename(S + "/b_media/vanishes.mov", S + "/../vanished.mov")
''')
    r = copy(S, D, L, env=dict(F, HOOK_PATH="/src/b_media/library.db", HOOK_N="5", HOOK_CMD=f"/usr/bin/python3 -I -B '{ch}' '{S}'")); print("== t3/m3", brief(r)); rep(L)
    print("    source == copy:", {k: v["c"] for k, v in tree(S).items()} == {k: v["c"] for k, v in tree(D).items()}); print("    manifest:", [m[0] + " " + m[6] for m in manifest(L)])

if want("t5"):           # collide.py, m7*.py: names that differ in an invisible character only; real APFS source -> HFS+
    W = newdir("t5_collide"); S = newdir("t5_collide_src", APFS); M = "‎"; t = 1760000000; D, L = W + "/dst", W + "/log"
    put(S + "/1/clip.mov", b"first take " * 1000, t); put(S + f"/1/clip{M}.mov", b"second, longer take " * 2000, t + 500); put(S + "/2/clip.mov", b"AAAA" * 1000, t); put(S + f"/2/clip{M}.mov", b"BBBB" * 1000, t + 500)
    put(S + "/3/clip.mov", b"CCCC" * 1000, t); put(S + f"/3/clip{M}.mov", b"DDDD" * 1000, t + 1); put(S + "/4/Card/C0001.MP4", b"card one " * 1000, t); put(S + f"/4/Card{M}/C0001.MP4", b"card two " * 1500, t + 500); put(S + "/4/Card/only_one.txt", b"1", t); put(S + f"/4/Card{M}/only_two.txt", b"2", t)
    put(S + "/5/list.xml", b"version A 111", t); put(S + "/5/list‍.xml", b"version B 222", t + 1); put(S + "/5/﻿list.xml", b"version C 333", t + 1); put(S + "/5/‪list‬.xml", b"version D 444", t + 1)
    print("== t5 collide / m7, m7b, m7c: source APFS", len(files(S)), "files")
    for n in (1, 2, 3):
        print("  run", n, brief(copy(S, D, L)), "| lost:", [ascii(x) for x in lost(S, D)], "| files in the copy:", len(files(D)))
    for p in problems(L): print("     ", ascii(p))

if want("m8"):           # toolong.py, unassigned.py, m8_names.py, m8b_folder.py: names the destination cannot store, between ordinary files
    t = 1760000000
    def others(S):
        for f in ("1 first/a.mov", "3 wedding/b.mov", "4 interview/c.mov"): put(S + "/" + f, f.encode() * 100, t)
    W = newdir("m8_toolong"); S = newdir("m8_toolong_src", APFS); others(S); put(S + "/2 korean/" + "각" * 100 + ".mov", b"korean file", t); put(S + "/2 korean/" + "각" * 100 + "/inside/k.mov", b"in a korean folder", t); put(S + "/2 korean/" + "각" * 99 + "나.mov", b"korean file 2", t)
    print("== m8 b) Korean names of 100 syllables, APFS -> HFS+")
    for n in (1, 2): print("  run", n, brief(copy(S, W + "/dst", W + "/log")), "| lost:", [ascii(x)[:40] for x in lost(S, W + "/dst")])
    show(W + "/dst"); print("   ", [ascii(p)[:200] for p in problems(W + "/log")])
    S = newdir("m8_unassigned_src"); others(S); put(S + "/2 new emoji/party\U0001faeb.mov", b"emoji file", t); put(S + "/2 garbage͸/x.mov", b"file in a garbage folder", t); put(S + "/2 garbage͸/͸԰⿠.mov", b"file with garbage name", t); put(S + "/2 new emoji/non￾char.mov", b"nonchar", t)
    for q in ("\U0001fae9", "\U0001faea", "\U0001fa8a", "\U0001facd"): put(S + f"/2 new emoji/n{q}.mov", q.encode(), t)
    W2 = newdir("m8_unassigned", APFS); print("== m8 c,d) characters APFS does not know, HFS+ -> APFS")
    for n in (1, 2): print("  run", n, brief(copy(S, W2 + "/dst", W2 + "/log")), "| lost:", [ascii(x)[:60] for x in lost(S, W2 + "/dst")])
    show(W2 + "/dst"); print("   ", [ascii(p)[:200] for p in problems(W2 + "/log")])
    W = newdir("m8_path"); S = W + "/Disk"; others(S); deep = S + "/2 deep"; i = 0
    while len(os.fsencode(deep)) < 950: i += 1; deep += f"/第{i:02}层项目素材文件夹"
    put(deep + "/" + "k" * (1000 - len(os.fsencode(deep)) - 5) + ".mov", b"deep file", t); D = W + "/a copy of the old disk on the new big disk"
    print("== m8 a) a path that fits on the source but not below the destination folder; longest source path", max(len(os.fsencode(p)) for p in files(S).values()))
    for n in (1, 2): print("  run", n, brief(copy(S, D, W + "/log")), "| in the copy", len(files(D)), "of", len(files(S)))
    print("   ", [ascii(p)[:60] + " ... " + ascii(p)[-40:] for p in problems(W + "/log")])

if want("m4"):           # t7_replace, m4_replace.py, m4b_truncated.py, m4c_short.py: a good copy must not be replaced by a worse one
    W = newdir("m4_replace"); rnd = random.Random(44)
    for trig in ("source date changed", "copy date changed"):
        for verified in (True, False):
            V = W + "/" + trig.split()[0] + ("_v" if verified else "_nv"); S, D, L = V + "/OldDisk", V + "/Backup", V + "/log"; good = rnd.randbytes(1 << 20) * 34; put(S + "/wedding.mov", good, 1760000000); put(S + "/other.mov", b"x" * 1000, 1760000000)
            print("== m4", trig, "verified" if verified else "not verified"); print("  run 1", brief(copy(S, D, L, verify=verified))); os.utime((S if "source" in trig else D) + "/wedding.mov", (1770000000, 1770000000))
            r = copy(S, D, L, env=dict(F, FAULTS=f"op=pread,path=/OldDisk/wedding.mov,from={10 << 20},to={(10 << 20) + 8192},err=5")); print("  run 2, 8 KiB unreadable", brief(r)); print("    good content still in the copy:", any(open(p, "rb").read() == good for p in files(D).values()), [k for k in files(D)]); print("   ", problems(L))
    W = newdir("m4b_truncated"); S, D, L = W + "/CutDisk", W + "/dst", W + "/log"; put(S + "/a/photo.jpg", b"good photo " * 20000, 1760000000); put(S + "/a/clip.mov", b"good clip " * 30000, 1760000000); keep = {k: open(p, "rb").read() for k, p in files(S).items()}
    print("== m4b run 1", brief(copy(S, D, L)))
    for f, n in (("/a/photo.jpg", 0), ("/a/clip.mov", 100000)): os.truncate(S + f, n); os.utime(S + f, (1760000000, 1760000000))
    print("  run 2, source cut short with the same dates", brief(copy(S, D, L)), {k: os.path.getsize(p) for k, p in files(D).items()}); print("   ", problems(L)); print("    the good contents still there:", {k: any(open(p, "rb").read() == v for p in files(D).values()) for k, v in keep.items()})
    W = newdir("m4c_short"); S, D, L = W + "/Disk", W + "/dst", W + "/log"; t = 1760000000; put(S + "/clip.mov", os.urandom(40 << 20), t); put(S + "/other.mov", b"x" * 1000, t); g = sha(S + "/clip.mov"); print("== m4c run 1", brief(copy(S, D, L)))
    os.utime(S + "/clip.mov", (t + 9999, t + 9999)); cut = f"/bin/dd if=/dev/null of='{S}/clip.mov' bs=1048576 seek=16 count=0 2>/dev/null; /usr/bin/touch -t 202510090000 '{S}/clip.mov'"
    print("  run 2, file cut while it is read", brief(copy(S, D, L, env=dict(F, HOOK_PATH="/Disk/clip.mov", HOOK_N="1", HOOK_CMD=cut))), {k: os.path.getsize(p) for k, p in files(D).items()}, "good one still somewhere:", any(sha(p) == g for p in files(D).values())); print("   ", problems(L))

if want("m9"):           # m9_hidden.py: attributes, links, pipes and collisions that go wrong are said
    W = newdir("m9_hidden"); S, D, L = W + "/Disk", W + "/dst", W + "/log"; t = 1760000000; put(S + "/ok.mov", b"ok", t)
    for i in range(3): put(S + f"/tagged{i}.mov", b"tagged", t); xset(S + f"/tagged{i}.mov", "com.example.protected", b"x")
    put(S + "/cafe1.mov", b"composed name", t); put(S + "/cafe2.mov", b"decomposed name", t); os.symlink("ok.mov", S + "/shortcut to ok"); os.mkfifo(S + "/a pipe"); tab = put(W + "/table.tsv", "cafe1.mov\tcafé.mov\ncafe2.mov\tcafé.mov\n".encode())
    r = copy(S, D, L, env=dict(F, NAME_ROOT=S, NAME_TABLE=tab, FAULTS="op=setxattr,path=#com.example.protected,err=1;op=symlink,path=shortcut,err=45")); print("== m9", brief(r)); show(D); rep(L)

if want("m5"):           # t9_native, m5_native.py: a Mac-formatted source: tags, Finder info, resource forks
    W = newdir("m5_native"); S, D, L = W + "/MacDisk", W + "/dst", W + "/log"; put(S + "/footage/A001.mov", b"movie " * 1000, 1700000000); xset(S + "/footage/A001.mov", "com.apple.metadata:_kMDItemUserTags", b"bplist00\xa1\x01UGreen\x0a2\x08\x0a" + b"\0" * 20); xset(S + "/footage/A001.mov", "com.apple.FinderInfo", bytes(9) + b"\x0c" + bytes(22))
    put(S + "/fonts/Garamond", b"", 900000000); xset(S + "/fonts/Garamond", "com.apple.ResourceFork", b"the whole font lives in the resource fork " * 2500); xset(S + "/fonts/Garamond", "com.apple.FinderInfo", b"FFILDMOV" + bytes(24)); xset(S + "/footage", "com.apple.metadata:_kMDItemUserTags", b"bplist00tagged folder")
    print("== m5", brief(copy(S, D, L)), "| same as the source:", tree(S) == tree(D)); rep(L)
