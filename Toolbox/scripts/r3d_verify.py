#!/usr/bin/python3
"""
r3d_verify.py - check RED clips ('RED2' .R3D segments, classic RED cameras) frame by frame.  Read-only.

  r3d_verify.py OUT.jsonl CLIP_FOLDER.RDC ...

A clip is a folder of segments NAME_001.R3D, NAME_002.R3D, ...  Each segment is a chain of records on 4096-byte
boundaries: [length][type][the clip's 40-byte signature]...  RDI = a video frame (its frame number at byte 76), RDA =
audio, RDX = metadata, then the index records RII / RIA / RIX (offset/4096 and length of every RDI / RDA / RDX record)
and the end record: REOF (end of a segment), REOC (end of the clip), REOB (end of a one-segment clip).

Per segment, walked from the start: every record header where the one before it ends, a known type, a sane length,
the clip's signature, frame numbers without a gap, zero padding, the end record, and index records that list exactly
the records walked.  Per clip: no segment number missing, each segment's first frame follows the last frame of the one
before, and the last segment closes the clip (REOC / REOB).
Verdict per clip: COMPLETE, DAMAGED (a segment stops early: where, in frames and seconds) or INCOMPLETE (a segment is
missing).  One JSON line per clip in OUT.jsonl.
"""
import os, sys, re, json, struct, time

PAGE = 4096
MAXREC = 256 << 20
KNOWN = {b"RDI\x01", b"RDA\x01", b"RDX\x01", b"RDX\x02", b"RII\x01", b"RIA\x01", b"RIX\x01", b"RIX\x02",
         b"REOF", b"REOC", b"REOB"}
END_TYPES = (b"REOF", b"REOC", b"REOB")
IDX = {b"RII\x01": b"RDI\x01", b"RIA\x01": b"RDA\x01", b"RIX\x01": b"RDX\x01", b"RIX\x02": b"RDX\x02"}


def fps_of(head):
    """frames per second from the RED2 header's 'rdi' block: num / den (e.g. 24000 / 1000)"""
    i = head.find(b"rdi\x01")
    if i < 0 or i + 24 > len(head):
        return None
    den = struct.unpack(">H", head[i + 18:i + 20])[0]; num = struct.unpack(">I", head[i + 20:i + 24])[0]
    return num / den if den and num else None


def walk(path):
    size = os.path.getsize(path)
    out = dict(file=os.path.basename(path), size=size)
    with open(path, "rb") as f:
        def rd(off, n):
            f.seek(off); return f.read(n)
        head = rd(0, PAGE)
        if head[4:8] != b"RED2":
            out.update(ok=False, stop="no RED2 header", frames=0, good_bytes=0); return out
        out["fps"] = fps_of(head)
        hl = struct.unpack(">I", head[:4])[0]
        p = -(-hl // PAGE) * PAGE; sig = None; recs = []; frames = []; why = ""; end_type = None
        while True:
            if p >= size:
                why = "file ends before the end record"; break
            h = rd(p, 96)
            if len(h) < 96:
                why = "file ends before the end record"; break
            ln = struct.unpack(">I", h[:4])[0]; t = h[4:8]
            if t not in KNOWN:
                why = "not a RED record"; break
            if not (48 <= ln <= MAXREC):
                why = "bad record length"; break
            if sig is None:
                sig = h[8:48]
            elif h[8:48] != sig:
                why = "another clip's record"; break
            if t == b"RDI\x01":
                fn = struct.unpack(">I", h[76:80])[0]
                if frames and fn != frames[-1] + 1:
                    why = "frame number %d after %d" % (fn, frames[-1]); break
                frames.append(fn)
            recs.append((p, ln, t)); q = p + ln
            nxt = -(-q // PAGE) * PAGE
            pad = rd(q, nxt - q) if nxt > q else b""
            if any(pad):
                why = "non-zero padding"; break
            if t in END_TYPES:
                end_type = t.decode("latin1"); p = nxt; break
            p = nxt
        out.update(frames=len(frames), first_frame=frames[0] if frames else None,
                   last_frame=frames[-1] if frames else None, end_type=end_type, stop=why, good_bytes=p if not why else
                   (recs[-1][0] + recs[-1][1] if recs else 0))
        ok = not why
        if ok:
            idx = {}
            for (rp, rl, rt) in recs:
                if rt in IDX:
                    b = rd(rp, rl)
                    idx[rt] = [struct.unpack(">II", b[i:i + 8]) for i in range(68, rl - 7, 8)]
            for it, rt in IDX.items():
                have = [(rp // PAGE, rl) for (rp, rl, t) in recs if t == rt]
                got = idx.get(it)
                if (got is None and have) or (got is not None and got != have):
                    ok = False; out["stop"] = "the index does not list the records"; break
        out["ok"] = ok
    return out


O = sys.argv[1]
for folder in sys.argv[2:]:
    t0 = time.time(); folder = folder.rstrip("/")
    segs = sorted((f for f in os.listdir(folder) if re.search(r"_\d{3}\.R3D$", f, re.I) and not f.startswith("._")),
                  key=lambda f: int(f[-7:-4]))
    row = dict(clip=folder, checked_at=time.strftime("%Y-%m-%d %H:%M:%S"), segments=[])
    nums = [int(f[-7:-4]) for f in segs]
    missing = [n for n in range(1, (max(nums) if nums else 0) + 1) if n not in nums]
    problems = []
    prev_last = None; fps = None; first = None
    for f in segs:
        s = walk(os.path.join(folder, f)); row["segments"].append(s)
        fps = fps or s.get("fps")
        if first is None and s.get("first_frame") is not None:
            first = s["first_frame"]
        if prev_last is not None and s.get("first_frame") is not None and s["first_frame"] != prev_last + 1:
            problems.append("%s starts at frame %s, the segment before ends at %s" % (f, s["first_frame"], prev_last))
        if not s["ok"]:
            bad_at = (s["last_frame"] + 1) if s.get("last_frame") is not None else first
            sec = round((bad_at - first) / fps, 1) if fps and bad_at is not None and first is not None else None
            problems.append(dict(segment=f, stop=s["stop"], good_frames=s.get("frames"), first_bad_frame=bad_at,
                                 second=sec, good_bytes=s.get("good_bytes"), size=s["size"]))
        prev_last = s.get("last_frame") if s["ok"] else None
    last_end = row["segments"][-1].get("end_type") if row["segments"] else None
    total = sum(s.get("frames") or 0 for s in row["segments"])
    row.update(fps=fps, frames_ok=sum(s.get("frames") or 0 for s in row["segments"] if s["ok"]), frames_walked=total,
               seconds=round(total / fps, 1) if fps else None, missing_segments=missing, problems=problems,
               clip_end=last_end in ("REOC", "REOB"))
    if missing:
        row["verdict"] = "INCOMPLETE"
    elif problems or not row["clip_end"]:
        row["verdict"] = "DAMAGED"
    else:
        row["verdict"] = "COMPLETE"
    row["took_s"] = round(time.time() - t0, 1)
    with open(O, "a", encoding="utf-8") as o:
        o.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(row["verdict"], os.path.basename(folder), "segments", len(segs), "frames", total, "s", row["seconds"],
          "| missing", missing, "| problems", json.dumps(problems, ensure_ascii=False)[:300], flush=True)
