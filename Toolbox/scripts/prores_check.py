#!/usr/bin/python3
"""
prores_check.py - structural check of a whole Apple ProRes frame, down to every slice (read-only).
Used by the completion tools: because slices are a few KB and spread over the whole frame, every 256 KB cluster of a
frame holds slice headers that must be right, so a wrong cluster anywhere in a frame is caught.

  prores_check.py FILE [MAX_FRAMES]   check the frames of a MOV/MP4 (self-test on intact files)

frame_bad(b, size) -> None when the frame checks out, else the offset (inside the frame) of the first wrong field.
"""
import struct


def frame_bad(b, size):
    n = len(b)
    if n < 28 or n < size:
        return min(n, 0)
    fsz = int.from_bytes(b[0:4], "big")
    if b[4:8] != b"icpf" or fsz > size or fsz < 28:
        return 0
    fhs = int.from_bytes(b[8:10], "big")
    if fhs < 20 or 8 + fhs > fsz:
        return 8
    w = int.from_bytes(b[16:18], "big"); h = int.from_bytes(b[18:20], "big")
    if not (16 <= w <= 16384 and 16 <= h <= 16384):
        return 16
    interlace = (b[20] >> 2) & 3
    alpha = b[25] & 15
    pos = 8 + fhs
    for field in range(2 if interlace else 1):
        if pos + 8 > fsz:
            return pos
        phs = b[pos] >> 3
        if phs < 8 or b[pos] & 7:
            return pos
        psz = int.from_bytes(b[pos + 1:pos + 5], "big")
        log2s = (b[pos + 7] >> 4) & 3
        if psz < phs or pos + psz > fsz:
            return pos
        wmb = (w + 15) >> 4
        hmb = ((h + 15) >> 4) if not interlace else ((h + 31) >> 5)
        per_row = (wmb >> log2s) + bin(wmb & ((1 << log2s) - 1)).count("1")
        ns = per_row * hmb
        tab = pos + phs
        if tab + 2 * ns > pos + psz:
            return pos
        sizes = struct.unpack_from(">%dH" % ns, b, tab)
        if phs + 2 * ns + sum(sizes) != psz:
            return pos
        s = tab + 2 * ns
        for ss in sizes:
            hb = b[s]; shs = hb >> 3
            if hb & 7 or shs < 6 or shs > ss:
                return s
            q = b[s + 1]
            if not 1 <= q <= 224:
                return s
            y = int.from_bytes(b[s + 2:s + 4], "big"); cb = int.from_bytes(b[s + 4:s + 6], "big")
            cr = int.from_bytes(b[s + 6:s + 8], "big") if alpha and shs >= 8 else 0
            if shs + y + cb + cr > ss:
                return s
            s += ss
        pos += psz
    return None


if __name__ == "__main__":
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mp4lib
    path = sys.argv[1]; mx = int(sys.argv[2]) if len(sys.argv) > 2 else 10 ** 9
    moov, _ = mp4lib.read_moov(path)
    trs = mp4lib.tracks(moov)
    good = bad = 0; first_bad = None
    with open(path, "rb") as f:
        for off, ti, si, cnt, nb in mp4lib.file_chunks(trs):
            t = trs[ti]
            if t.fourcc not in ("apch", "apcn", "apcs", "apco", "ap4h", "ap4x"):
                continue
            p = off
            for k in range(cnt):
                ss = t.sample_size(si + k)
                f.seek(p); r = frame_bad(f.read(ss), ss)
                if r is None:
                    good += 1
                else:
                    bad += 1
                    if first_bad is None:
                        first_bad = (si + k, p, r)
                p += ss
                if good + bad >= mx:
                    break
            if good + bad >= mx:
                break
    print(path, "good", good, "bad", bad, "first bad (sample, offset, at)", first_bad)
