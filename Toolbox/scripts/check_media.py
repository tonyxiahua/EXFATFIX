#!/usr/bin/python3
"""check_media.py DIR... - structural sanity check of ISO-BMFF files (MP4/MOV/CR3/HEIC), JPEG, XML. Reads only."""
import os, sys, struct, json, collections

def bmff(path, size):
    boxes = []; pos = 0
    with open(path, "rb") as f:
        while pos < size:
            f.seek(pos); h = f.read(16)
            if len(h) < 8:
                return boxes, f"truncated header at {pos}"
            n, t = struct.unpack(">I4s", h[:8])
            if n == 1:
                if len(h) < 16: return boxes, f"truncated largesize at {pos}"
                n = struct.unpack(">Q", h[8:16])[0]
            elif n == 0:
                n = size - pos
            if n < 8 or not all(32 <= c < 127 for c in t):
                return boxes, f"bad box at {pos}: size {n} type {t!r}"
            boxes.append((t.decode("latin-1"), n)); pos += n
    if pos != size:
        return boxes, f"boxes end at {pos}, file size {size}"
    return boxes, None

res = collections.Counter(); bad = []
for root in sys.argv[1:]:
    for d, dn, fn in os.walk(root):
        for name in sorted(fn):
            p = os.path.join(d, name); size = os.path.getsize(p); ext = name.rsplit(".", 1)[-1].upper() if "." in name else ""
            if name.startswith("._"):
                with open(p, "rb") as f: ok = f.read(4) == b"\x00\x05\x16\x07"
                res["appledouble ok" if ok else "appledouble BAD"] += 1
                if not ok: bad.append((p, "not AppleDouble"))
                continue
            if ext in ("MP4", "MOV", "CR3", "HEIC", "M4V", "M4A", "NEV"):
                boxes, err = bmff(p, size)
                types = [b[0] for b in boxes]
                if err is None and types and types[0] == "ftyp" and "moov" in types and "mdat" in types:
                    res[ext + " ok"] += 1
                else:
                    res[ext + " BAD"] += 1; bad.append((p, err or f"boxes {types[:8]}"))
            elif ext in ("JPG", "JPEG"):
                with open(p, "rb") as f:
                    h = f.read(3); f.seek(max(0, size - 2)); t = f.read(2)
                ok = h == b"\xff\xd8\xff"
                res["JPEG ok" if ok and t == b"\xff\xd9" else ("JPEG header ok, no EOI at end" if ok else "JPEG BAD")] += 1
                if not ok: bad.append((p, f"header {h!r}"))
            elif ext == "XML":
                with open(p, "rb") as f: b = f.read()
                s = b.lstrip(b"\xef\xbb\xbf").strip()
                ok = s.startswith(b"<?xml") and s.endswith(b">")
                res["XML ok" if ok else "XML BAD"] += 1
                if not ok: bad.append((p, "xml"))
            else:
                res["other:" + ext] += 1
print(json.dumps(dict(res), ensure_ascii=False, indent=1))
for p, e in bad[:40]:
    print("BAD", p, "->", e)
print("bad total:", len(bad))
