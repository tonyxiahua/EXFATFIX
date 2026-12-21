#!/usr/bin/python3
"""
apply_rebuild.py - make the surviving start of cut-off DJI and iPhone videos playable with rebuild_index.py.

For every file in LIST (paths relative to the mirror root) a reference is chosen automatically: an intact clip
(index present) of the same camera with the same settings, from the same folder if possible:
  DJI     the stream description in the first djmd record (resolution, frame rate, bit depth) must be identical
  ProRes  the ProRes frame header (size, header length) must be identical; the frame rate is read from the data
The mirror is only read.  Results go to OUT_ROOT/<same relative path> (new files), one JSON line per file in LOG;
files that already have a result are skipped (the command can be run again).

  apply_rebuild.py [--manifest COPY_MANIFEST] [--copies COPIES_TSV] MIRROR_ROOT LIST OUT_ROOT LOG

--manifest  when the folder and its neighbours hold no usable reference, search the whole drive (copy manifest)
--copies    output of find_copies.py: a file that has a complete copy elsewhere is not rebuilt, the copy is noted
"""
import os, sys, json, struct, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib, rebuild_index as RB

MANIFEST = COPIES = None
_a = sys.argv[1:]
while _a and _a[0].startswith("--"):
    if _a[0] == "--manifest":
        MANIFEST = _a[1]
    elif _a[0] == "--copies":
        COPIES = _a[1]
    else:
        sys.exit("unknown option " + _a[0])
    _a = _a[2:]
MIRROR, LIST, OUT_ROOT, LOG = _a[:4]
VIDEO_EXT = (".mp4", ".mov")


def mdat_start(path):
    for t, p, hs, s in mp4lib.top_level(path):
        if t == b"mdat":
            return p + hs
    return None


def has_moov(path):
    try:
        return any(t == b"moov" for t, p, hs, s in mp4lib.top_level(path))
    except Exception:
        return False


def dji_sig(path):
    """field 2 (stream description) of the first djmd record, which starts the media data of a DJI file"""
    p = mdat_start(path)
    if p is None:
        return None
    with open(path, "rb") as f:
        f.seek(p); b = f.read(8192)
    q = 0; fields = {}
    for _ in range(8):
        if q + 2 > len(b):
            break
        tag = b[q]; L, k = RB.varint(b, q + 1)
        if L is None or tag & 7 != 2:
            break
        fields.setdefault(tag >> 3, b[q + 1 + k:q + 1 + k + L]); q += 1 + k + L
        if tag == 0x1a:
            break
    return fields.get(2)


def prores_sig(path, intact):
    """(frame header length, width, height) of the first ProRes frame"""
    if intact:
        moov, _ = mp4lib.read_moov(path)
        v = [t for t in mp4lib.tracks(moov) if t.handler == "vide"][0]
        off = v.chunk_offsets[0]
    else:
        s = mdat_start(path)
        if s is None:
            return None
        off = None
        with open(path, "rb") as f:
            for cand in range(s + (-s % 4096), s + (1 << 20), 4096):
                f.seek(cand); h = f.read(24)
                if h[4:8] == b"icpf":
                    off = cand; break
        if off is None:
            return None
    with open(path, "rb") as f:
        f.seek(off); h = f.read(24)
    if h[4:8] != b"icpf":
        return None
    return struct.unpack_from(">H", h, 8)[0], struct.unpack_from(">HH", h, 16)


def stamp(n):
    """first number in a file name: the recording time of DJI_YYYYMMDDhhmmss_..., the clip number of IMG_nnnn"""
    import re
    m = re.findall(r"\d+", n)
    return int(m[0]) if m else 0


def candidates(rel):
    """intact clips of the same kind: same folder first (nearest recording first), then the sibling folders"""
    d = os.path.dirname(os.path.join(MIRROR, rel)); ext = os.path.splitext(rel)[1].lower()
    name = os.path.basename(rel)
    pref = "DJI_" if name.startswith("DJI_") else "IMG_" if name.startswith("IMG_") else ""
    parent = os.path.dirname(d)
    siblings = sorted(os.path.join(parent, x) for x in os.listdir(parent)
                      if os.path.isdir(os.path.join(parent, x)) and os.path.join(parent, x) != d)
    seen = []
    for folder in [d] + siblings:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        names = [n for n in names if n.startswith(pref) and n.lower().endswith(ext) and not n.startswith("._")]
        names.sort(key=lambda n: abs(stamp(n) - stamp(name)))
        for n in names:
            p = os.path.join(folder, n)
            if p != os.path.join(MIRROR, rel) and os.path.getsize(p) > (1 << 20):
                seen.append(p)
        if len(seen) > 40:
            break
    return seen


_manifest = None


def far_candidates(rel, limit=150):
    """clips of the same kind anywhere on the drive (copy manifest), nearest recording first"""
    global _manifest
    if not MANIFEST:
        return []
    if _manifest is None:
        _manifest = []
        with open(MANIFEST) as f:
            next(f)
            for line in f:
                x = line.rstrip("\n").split("\t")
                if x[0] == "OK" and x[6].lower().endswith(VIDEO_EXT) and int(x[1]) > (1 << 20) \
                        and not os.path.basename(x[6]).startswith("._"):
                    _manifest.append(x[6])
    name = os.path.basename(rel); ext = os.path.splitext(rel)[1].lower()
    pref = "DJI_" if name.startswith("DJI_") else "IMG_" if name.startswith("IMG_") else ""
    out = [p for p in _manifest if p != rel and os.path.basename(p).startswith(pref) and p.lower().endswith(ext)]
    out.sort(key=lambda p: abs(stamp(os.path.basename(p)) - stamp(name)))
    return [os.path.join(MIRROR, p) for p in out[:limit]]


def choose_ref(rel):
    path = os.path.join(MIRROR, rel); name = os.path.basename(rel)
    near = candidates(rel); seen = set(near)
    allc = near + [c for c in far_candidates(rel) if c not in seen]
    if name.startswith("DJI_"):
        sig = dji_sig(path)
        if sig is None:
            return None, "no DJI stream description at the start"
        for c in allc:
            if has_moov(c) and dji_sig(c) == sig:
                return c, "same stream description" + ("" if c in seen else " (found in another folder)")
        return None, "no intact clip with the same settings"
    sig = prores_sig(path, False)
    if sig is None:
        return None, "no ProRes frame at the start"
    for c in allc:
        if has_moov(c):
            try:
                if prores_sig(c, True) == sig:
                    return c, "same ProRes frame size"
            except Exception:
                continue
    return None, "no intact clip with the same frame size"


def typical_sound_offset(rel):
    """median (s) by which the sound starts before the picture in the intact ProRes clips of the same folder; used
    only when the damaged file holds no crash-recovery index of its own"""
    import statistics
    d = os.path.dirname(os.path.join(MIRROR, rel)); vals = []
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if n.startswith("._") or not n.lower().endswith(VIDEO_EXT) or not has_moov(p):
            continue
        try:
            moov, _ = mp4lib.read_moov(p); trs = mp4lib.tracks(moov)
            v = [i for i, t in enumerate(trs) if t.handler == "vide"]; a = [i for i, t in enumerate(trs) if t.handler == "soun"]
            if not v or not a or trs[v[0]].fourcc not in RB.PRORES:
                continue
            traks = [b for t, b in RB.tree(moov, 8, len(moov)) if t == b"trak"]
            vals.append(RB.ref_media_time(traks[a[0]]) / trs[a[0]].timescale)
        except Exception:
            continue
    return (statistics.median(vals) if vals else None), len(vals)


done = set()
if os.path.exists(LOG):
    for line in open(LOG):
        try:
            r = json.loads(line)
            if r.get("ok"):
                done.add(r["rel"])
        except ValueError:
            pass
rels = [l.rstrip("\n").split("\t")[0] for l in open(LIST) if l.strip()]
copies = {}
if COPIES:
    with open(COPIES) as f:
        next(f)
        for line in f:
            x = line.rstrip("\n").split("\t")
            if x[7] == "yes" and x[5] in ("certain", "very likely") and x[0] not in copies:
                copies[x[0]] = {"copy": x[3], "copy_size": int(x[4]), "copy_evidence": x[6]}
with open(LOG, "a") as log:
    for rel in rels:
        if rel in done:
            continue
        t0 = time.time(); row = {"rel": rel}
        if rel in copies:
            row.update(ok=True, status="complete_copy_elsewhere", **copies[rel])
            log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)
            continue
        try:
            ref, why = choose_ref(rel)
            row["ref"] = os.path.relpath(ref, MIRROR) if ref else None; row["ref_reason"] = why
            if ref:
                out = os.path.join(OUT_ROOT, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.exists(out):
                    os.rename(out, out + ".old_%d" % int(time.time()))
                soff = None
                if not os.path.basename(rel).startswith("DJI_"):
                    soff, nref = typical_sound_offset(rel)
                    row["typical_sound_offset_ms"] = round(soff * 1000, 2) if soff is not None else None
                    row["typical_from_clips"] = nref
                info = RB.rebuild(ref, os.path.join(MIRROR, rel), out, check=True, sound_offset=soff)
                row.update(info)
            else:
                row["ok"] = False; row["error"] = why
        except RB.Fail as e:
            row["ok"] = False; row["error"] = str(e)
        except Exception as e:
            row["ok"] = False; row["error"] = "%s: %s" % (type(e).__name__, e); row["trace"] = traceback.format_exc()[-800:]
        row["took_s"] = round(time.time() - t0, 1)
        log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
        print(json.dumps({k: row.get(k) for k in ("rel", "ok", "ref", "frames", "seconds", "decode_errors", "error")},
                         ensure_ascii=False), flush=True)
print("finished")
