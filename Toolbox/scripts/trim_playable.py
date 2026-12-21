#!/usr/bin/python3
"""
trim_playable.py - make the surviving beginning of a cut-off MP4/MOV whose index (moov) is at the START playable on
its own: the frames that lie completely inside the surviving part are re-wrapped (no re-encoding) into a new file
with an index that ends there, then the new file is decoded whole to count errors.
Read-only on the input; writes only OUT_ROOT/<relative path> and one JSON line per file to LOG.

  trim_playable.py MIRROR_ROOT OUT_ROOT LOG RELATIVE_PATH...
"""
import os, sys, json, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

MIR, OUT, LOG = sys.argv[1:4]
for rel in sys.argv[4:]:
    src = os.path.join(MIR, rel); dst = os.path.join(OUT, rel); row = dict(path=rel)
    t0 = time.time()
    if os.path.lexists(dst):
        row["result"] = "a file exists there already"
    else:
        size = os.path.getsize(src)
        # per track: the samples in stored (decoding) order up to the first one not completely present, with the
        # sizes the file's own index declares (a reader shows the cut-off frame at its truncated size).
        # (Cutting by time is not enough: HEVC/H.264 with reordering store a frame before frames shown earlier.)
        moov, _ = mp4lib.read_moov(src)
        trs = mp4lib.tracks(moov)
        per = {}
        for off, ti, si, cnt_, nb in mp4lib.file_chunks(trs):
            per.setdefault(ti, []).append((si, off, cnt_))
        whole = {}
        for ti, chs in per.items():
            k = 0
            for si, off, cnt_ in sorted(chs):
                p = off; ok = True
                for q in range(cnt_):
                    ss = trs[ti].sample_size(si + q)
                    if p + ss > size:
                        ok = False; break
                    k += 1; p += ss
                if not ok:
                    break
            whole[ti] = k
        nv = sum(whole.get(ti, 0) for ti, t in enumerate(trs) if t.handler == "vide")
        na = sum(whole.get(ti, 0) for ti, t in enumerate(trs) if t.handler == "soun")
        row.update(video_tracks=sum(t.handler == "vide" for t in trs), audio_tracks=sum(t.handler == "soun" for t in trs))
        n = nv
        if not nv:
            row["result"] = "no complete frame"
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".partial2" + os.path.splitext(dst)[1]
            cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", src, "-map", "0:v", "-map", "0:a?", "-c", "copy",
                   "-map_metadata", "0", "-frames:v", str(nv)]
            if na:
                cmd += ["-frames:a", str(na)]
            r = subprocess.run(cmd + [tmp], capture_output=True, text=True)
            chk = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", tmp, "-f", "null", "-"],
                                 capture_output=True, text=True)
            errs = [l for l in chk.stderr.split("\n") if l.strip()]
            dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", tmp],
                                 capture_output=True, text=True).stdout.strip()
            if r.returncode == 0 and not errs:
                os.rename(tmp, dst)
                st = os.stat(src); os.utime(dst, (st.st_mtime, st.st_mtime))
                row.update(result="playable", frames=n, seconds=round(float(dur), 3), bytes=os.path.getsize(dst),
                           decode_errors=0, dest=dst)
            else:
                row.update(result="check failed", ffmpeg=r.stderr[-300:], decode_errors=len(errs), first=errs[:3],
                           left_at=tmp)
    row["took_s"] = round(time.time() - t0, 1)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False), flush=True)
