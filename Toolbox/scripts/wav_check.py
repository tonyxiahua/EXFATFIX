#!/usr/bin/python3
"""
wav_check.py - check recovered Zoom M3 recordings (read-only).

  wav_check.py pair LR.wav MSRAW.wav       the processed (L/R) and the MS-RAW file of one recording: at the start of
                                           every 256 KB of the file, L/R must be the same fixed mix of M/S as at the
                                           start (fitted there); prints the blocks where it is not
  wav_check.py joins FILE.wav CLUSTER...   a file put together from pieces: at each join (a file cluster number) the
                                           sound must run on smoothly (the jump across the join compared with the
                                           sample-to-sample changes around it)
"""
import sys, struct, array, math, json

CS = 262144


def info(path):
    with open(path, "rb") as f:
        h = f.read(12)
        if h[:4] != b"RIFF" or h[8:12] != b"WAVE":
            raise SystemExit("not a WAV: " + path)
        p = 12; fmt = None
        for _ in range(64):
            f.seek(p); ck = f.read(8 + 40)
            if len(ck) < 8:
                break
            cid = ck[:4]; sz = struct.unpack_from("<I", ck, 4)[0]
            if cid == b"fmt ":
                tag, ch, rate, _, align, bits = struct.unpack_from("<HHIIHH", ck, 8)
                if tag == 0xFFFE:
                    tag = struct.unpack_from("<H", ck, 8 + 24)[0]
                fmt = (tag, ch, rate, align, bits)
            if cid == b"data":
                return fmt, p + 8, sz
            p += 8 + sz + (sz & 1)
    raise SystemExit("no data chunk near the start: " + path)


def frames(f, fmt, data_off, idx, n):
    tag, ch, rate, align, bits = fmt
    f.seek(data_off + idx * align)
    a = array.array("f" if tag == 3 else "i")
    raw = f.read(n * align)
    a.frombytes(raw[:len(raw) // 4 * 4])
    if tag != 3:
        a = array.array("d", (x / 2147483648.0 for x in a))
    return [a[i::ch] for i in range(ch)]


def pair(lr, ms):
    fa, oa, na = info(lr); fb, ob, nb = info(ms)
    nfr = min(na // fa[3], nb // fb[3]); step = CS // fa[3]; N = 256
    with open(lr, "rb") as A, open(ms, "rb") as B:
        def block(i):
            L, R = frames(A, fa, oa, i, N); M, S = frames(B, fb, ob, i, N)
            return L, R, M, S
        # fit L = a*M + b*S and R = c*M + d*S on the loudest of the first 64 blocks
        best = max(range(0, min(nfr - N, 64 * step), step), key=lambda i: sum(x * x for x in block(i)[0]))
        L, R, M, S = block(best)
        mm = sum(x * x for x in M); ss = sum(x * x for x in S); msx = sum(x * y for x, y in zip(M, S))
        det = mm * ss - msx * msx or 1e-30

        def solve(Y):
            ym = sum(x * y for x, y in zip(Y, M)); ys = sum(x * y for x, y in zip(Y, S))
            return (ym * ss - ys * msx) / det, (ys * mm - ym * msx) / det
        a, b = solve(L); c, d = solve(R)
        bad = []; quiet = 0; n = 0
        for i in range(0, nfr - N, step):
            L, R, M, S = block(i); n += 1
            e = sum(x * x for x in L) + sum(x * x for x in R)
            if e < 1e-12:
                quiet += 1; continue
            r = sum((l - a * m - b * s) ** 2 + (rr - c * m - d * s) ** 2 for l, rr, m, s in zip(L, R, M, S))
            if r / e > 1e-3:
                bad.append(dict(block=i // step, second=round(i / fa[2], 1), residual=round(r / e, 4)))
        print(json.dumps(dict(check="pair", lr=lr, ms=ms, mix=[round(a, 4), round(b, 4), round(c, 4), round(d, 4)],
                              blocks=n, quiet=quiet, bad=len(bad), first_bad=bad[:5])))


def joins(path, clusters):
    fmt, off, n = info(path); align = fmt[3]; out = []
    with open(path, "rb") as f:
        for c in clusters:
            j = (c * CS - off) // align                     # first frame starting at or after the join
            ch = frames(f, fmt, off, j - 2048, 4096)
            worst = 0
            for x in ch:
                d = [abs(x[i + 1] - x[i]) for i in range(len(x) - 1)]
                jump = max(d[2046], d[2047])
                around = sorted(d[:2040] + d[2056:])
                p99 = around[int(len(around) * 0.99)] or 1e-12
                worst = max(worst, jump / p99)
            out.append(dict(cluster=c, second=round(j / fmt[2], 2), jump_vs_p99=round(worst, 2)))
    print(json.dumps(dict(check="joins", file=path, joins=out)))


if sys.argv[1] == "pair":
    pair(sys.argv[2], sys.argv[3])
else:
    joins(sys.argv[2], [int(x) for x in sys.argv[3:]])
