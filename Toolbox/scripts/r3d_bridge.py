#!/usr/bin/python3
"""
r3d_bridge.py - bridge lost segments inside a classic RED clip ('RED2' .R3D), so the clip plays from its first
segment to its last one again.  Never touches the source volume: reads the mirror, writes NEW files under OUT_ROOT.

  r3d_bridge.py MIRROR_ROOT OUT_ROOT LOG.jsonl CLIP_REL A N [--apply]

CLIP_REL/NAME_A.R3D is a cut segment (its surviving part is the mirror file), NAME_(A+1) .. NAME_(N-1) are 0-byte
placeholders (their data is not on the disk), NAME_N is intact.  Like r3d_finish.py "fill", over several segments:
  * segment A keeps every complete record of its surviving part byte for byte; the rest of it is filled;
  * segments A+1 .. N-1 are made new: the header of A with the segment's own file name (key 1056), the timecodes of
    its first frame (10ad, 10ae) and the sensor values of the still frame (4057) - the only header items that differ
    between the segments of a clip;
  * every frame between the last surviving frame and N's first frame is a copy of the last surviving frame with the
    frame number, time, timecodes and segment name counted on; sound = silence; metadata records = copies.  Frames,
    audio blocks and metadata records are spread over A .. N-1 as evenly as possible;
  * index and end records (REOF) by r3d_finish.py's code.
Self-tests first, nothing is written if one fails:
  (1) r3d_finish.py's rebuild of an intact segment's index and end records;
  (2) the header of an intact segment k+1, made from the header of k and k+1's first frame, equals the real one (two
      pairs of the clip);
  (3) the first frame of an intact segment k+1, made from the last frame of k, equals the real one in every byte before
      the picture except the sensor values (two pairs).
The frame times of the filled frames are spread evenly between the last surviving frame and N's first frame, and the
timecodes counted on from the last surviving frame must arrive exactly at N's first frame.
With --apply: written to OUT_ROOT/CLIP_REL/ (.partial first, walked again and checked, then renamed); one JSON line
per written segment in LOG (rel, src, kept_end, kept_prefix_sha256, out, out_bytes) for place_finished_r3d.py.
"""
import os, sys, json, time, struct, argparse, hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r3d_finish as F

RDI, RDA, RDX1, RDX2 = b"RDI\x01", b"RDA\x01", b"RDX\x01", b"RDX\x02"
NAME_KEY = 0x1056


def tlv_pos(b, start, length):
    return {k: (o, v) for k, v, o in F.tlv_list(b, start, length)}


def header_meta(head):
    o = 68
    while bytes(head[o:o + 4]) in F.HDR_BLOCK:
        o += F.HDR_BLOCK[bytes(head[o:o + 4])]
    return o + 2, F.u16(head, o)


def set_tlv(b, pos, key, val):
    o, v = pos[key]
    if len(val) != len(v):
        raise ValueError("item %04x would change length (%d -> %d)" % (key, len(v), len(val)))
    b[o + 4:o + 4 + len(v)] = val


def make_header(H, name, tcs, sensor):
    b = bytearray(H)
    ms, ml = header_meta(b)
    pos = tlv_pos(b, ms, ml)
    set_tlv(b, pos, NAME_KEY, name)
    for k, v in tcs.items():
        set_tlv(b, pos, k, v)
    if sensor is not None:
        set_tlv(b, pos, F.SENSOR_KEY, sensor)
    return bytes(b)


def frame_pos(T):
    ml = F.u16(T, 94)
    return tlv_pos(T, 96, ml), 96 + ml


def tc_items(pos):
    return {k: v for k, (o, v) in pos.items() if k in F.TC_KEYS and F.TCRE.match(v)}


def make_frame(T, pos, frame, ts, tcs, name):
    b = bytearray(T)
    b[64:72] = struct.pack(">Q", ts)
    b[76:80] = struct.pack(">I", frame)
    for k, v in tcs.items():
        set_tlv(b, pos, k, v)
    if name is not None:
        set_tlv(b, pos, NAME_KEY, name)
    return bytes(b)


def test_header(Sk, Sk1):
    """the header of k+1: its name, the timecodes of its first frame, and the sensor values of the LAST frame of k
    (the camera writes the header before the first frame of the new segment)"""
    f1 = Sk1.first(RDI)
    t = Sk1.frame_tlvs(f1)
    sensor = Sk.frame_tlvs(Sk.last(RDI)).get(F.SENSOR_KEY)
    made = make_header(Sk.head, t[NAME_KEY], {k: t[k] for k in F.TC_KEYS if k in t}, sensor)
    d = [i for i in range(min(len(made), len(Sk1.head))) if made[i] != Sk1.head[i]]
    return {"test": "header", "from": os.path.basename(Sk.path), "made": os.path.basename(Sk1.path),
            "ok": made == Sk1.head, "differences": d[:8]}


def test_frame(Sk, Sk1, base):
    L = Sk.last(RDI)
    T = Sk.rd(L.pos, min(L.ln, 1 << 16))
    pos, hend = frame_pos(T)
    f1 = Sk1.first(RDI)
    R = Sk1.rd(f1.pos, hend + 16)
    tcs = {k: F.tc_add(v, 1, base) for k, v in tc_items(pos).items()}
    made = make_frame(T[:hend], pos, L.frame + 1, f1.ts, tcs, Sk1.frame_tlvs(f1)[NAME_KEY])
    so, sv = pos[F.SENSOR_KEY]
    skip = set(range(so + 4, so + 4 + len(sv)))
    d = [i for i in range(4, hend) if i not in skip and made[i] != R[i]]
    ok = not d and F.u16(R, 94) == F.u16(T, 94)
    return {"test": "frame", "from": os.path.basename(Sk.path), "made": os.path.basename(Sk1.path), "ok": ok,
            "differences": d[:8]}


def split(total, n):
    q, r = divmod(total, n)
    return [q + (1 if i < r else 0) for i in range(n)]


def spread(nf, want, order):
    """records in time order: nf frames, want[t] records of the other types spread evenly between them"""
    seq = []; cnt = {t: 0 for t in order}
    for i in range(1, nf + 1):
        seq.append((RDI, i))
        for t in order:
            while cnt[t] < (want[t] * i) // max(nf, 1):
                cnt[t] += 1; seq.append((t, cnt[t]))
    for t in order:
        while cnt[t] < want[t]:
            cnt[t] += 1; seq.append((t, cnt[t]))
    return seq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mirror"); ap.add_argument("out"); ap.add_argument("log"); ap.add_argument("clip")
    ap.add_argument("a", type=int); ap.add_argument("n", type=int)
    ap.add_argument("--apply", action="store_true")
    A = ap.parse_args()
    MIR, OUT = os.path.realpath(A.mirror), os.path.realpath(A.out)
    for p in (OUT, os.path.realpath(A.log)):
        if p == F.SOURCE or p.startswith(F.SOURCE + "/"):
            sys.exit("refusing: %s is on the source volume" % p)
    clipdir = os.path.join(MIR, A.clip)
    name = os.path.basename(A.clip)[:-4] if A.clip.endswith(".RDC") else sys.exit("CLIP_REL must end in .RDC")
    a, n = A.a, A.n
    if not (1 < a < n - 1):
        sys.exit("need 1 < A < N-1")
    rel = lambda k: os.path.join(A.clip, "%s_%03d.R3D" % (name, k))
    J = {"clip": A.clip, "cut": a, "empty": list(range(a + 1, n)), "next": n, "time": time.strftime("%Y-%m-%d %H:%M:%S")}

    S = F.Seg(F.seg_path(clipdir, name, a))
    if S.end is not None:
        sys.exit("segment %d has an end record" % a)
    P = F.intact_seg(F.seg_path(clipdir, name, a - 1))
    Nx = F.intact_seg(F.seg_path(clipdir, name, n))
    if P is None or Nx is None:
        sys.exit("segments %d and %d must be intact" % (a - 1, n))
    for k in range(a + 1, n):
        p = F.seg_path(clipdir, name, k)
        if not os.path.isfile(p) or os.path.getsize(p) != 0:
            sys.exit("%s is not a 0-byte placeholder" % p)
    if not (P.sig == S.sig == Nx.sig):
        sys.exit("clip signatures differ")
    if not (P.head[:P.hl] and len(P.head) == len(S.head) == len(Nx.head)):
        sys.exit("header lengths differ")
    base = S.hi["base"]
    pe, ne = P.end_parsed(), Nx.end_parsed()
    recs = list(S.recs)
    fr = [r for r in recs if r.t == RDI]; au = [r for r in recs if r.t == RDA]
    if not fr or fr[0].frame != pe["blocks"][b"rdi\x01"]["last"] + 1:
        sys.exit("the cut segment's first frame does not follow segment %d" % (a - 1))
    if au and au[0].aidx != pe["blocks"][b"rda\x01"]["last"] + 1:
        sys.exit("the cut segment's first audio block does not follow segment %d" % (a - 1))
    kept_end = recs[-1].pos + recs[-1].ln
    J.update(kept_frames=len(fr), kept_audio=len(au), kept_end=kept_end, walk_stop=S.stop)

    # ---- self-tests
    tests = [F.selftest(T, TP, Y) for T, TP, Y in F.find_tests(clipdir, name, a)]
    pairs = [(a - 2, a - 1), (n, n + 1)]
    for k0, k1 in pairs:
        s0, s1 = F.intact_seg(F.seg_path(clipdir, name, k0)), F.intact_seg(F.seg_path(clipdir, name, k1))
        if s0 is None or s1 is None:
            tests.append({"test": "pair %d/%d" % (k0, k1), "ok": False, "why": "not intact"}); continue
        tests.append(test_header(s0, s1)); tests.append(test_frame(s0, s1, base))
    J["selftest"] = tests
    if not tests or not all(t.get("ok") for t in tests):
        J["error"] = "self-test failed"
        return finish(A, J)

    # ---- plan: how many frames / audio blocks / metadata records each segment A .. N-1 gets
    lay = F.layout(Nx, S.hi["blocks"])
    order = [t for t in (RDA, RDX1, RDX2) if F.TAG[t] in S.hi["blocks"]]
    nseg = n - a
    nb, pb = ne["blocks"], pe["blocks"]
    tot = {RDI: Nx.first(RDI).frame - 1 - pb[b"rdi\x01"]["last"]}
    if RDA in order:
        tot[RDA] = Nx.first(RDA).aidx - 1 - pb[b"rda\x01"]["last"]
    for t in (RDX1, RDX2):
        if t in order:
            tg = F.TAG[t]
            tot[t] = (nb[tg]["last"] - nb[tg]["count"]) - pb[tg]["last"]
    per = {t: split(v, nseg) for t, v in tot.items()}
    kept = {RDI: len(fr), RDA: len(au), RDX1: sum(r.t == RDX1 for r in recs), RDX2: sum(r.t == RDX2 for r in recs)}
    for t in per:
        if per[t][0] < kept[t]:
            # the cut segment already holds more than its share: give it what it has, spread the rest over the others
            rest = split(tot[t] - kept[t], nseg - 1)
            per[t] = [kept[t]] + rest
        if any(x < 0 for x in per[t]):
            sys.exit("negative count for %s" % t)
    fill = {t: [per[t][0] - kept[t]] + per[t][1:] for t in per}
    J["per_segment"] = {"%03d" % (a + i): {t.decode("latin1"): per[t][i] for t in per} for i in range(nseg)}
    nF = sum(fill[RDI])
    ts0, ts1 = fr[-1].ts, Nx.first(RDI).ts
    T_rdi = S.record(fr[-1])
    tpos, hend = frame_pos(T_rdi)
    tc0 = tc_items(tpos)
    ntl = Nx.frame_tlvs(Nx.first(RDI))
    J["timecode_check"] = {"%04x" % k: {"last_kept": v.decode(), "computed_next": F.tc_add(v, nF + 1, base).decode(),
                                       "next_segment": ntl.get(k, b"").decode("latin1")} for k, v in tc0.items()}
    if any(x["computed_next"] != x["next_segment"] for x in J["timecode_check"].values()):
        J["error"] = "timecodes do not meet the next segment"
        return finish(A, J)
    step = (ts1 - ts0) / (nF + 1)
    J["frame_step_us"] = round(step, 1)
    if abs(step - 1e6 * S.hi["fps"][1] / S.hi["fps"][0]) > 50:
        J["error"] = "frame times do not fit the frame rate (%.1f us per frame)" % step
        return finish(A, J)
    if RDA in order:
        T_rda = S.record(au[-1]) if au else P.record(P.last(RDA))
        spb = F.u32(T_rda, 96)
        cum_have = pb[b"rda\x01"]["cum"] + sum(r.samples for r in au)
        cum_want = nb[b"rda\x01"]["cum"] - nb[b"rda\x01"]["seg_samples"]
        if cum_have + sum(fill[RDA]) * spb != cum_want:
            J["error"] = "audio samples would not meet the next segment"
            return finish(A, J)
    tx = {}
    for t in (RDX1, RDX2):
        if t in order and sum(fill[t]):
            src = [r for r in recs if r.t == t]
            tx[t] = S.record(src[-1]) if src else P.record(P.last(t))
    last_frame = fr[-1].frame
    last_a = au[-1].aidx if au else pb[b"rda\x01"]["last"]
    sensor = tpos[F.SENSOR_KEY][1]
    J["frames_filled"] = nF
    J["seconds_filled"] = round(nF * S.hi["fps"][1] / S.hi["fps"][0], 2)
    print(json.dumps({k: v for k, v in J.items() if k != "selftest"}, ensure_ascii=False))
    print("self-tests:", [(t.get("test", "tail"), t.get("made", os.path.basename(t.get("segment", ""))), t["ok"]) for t in tests])
    if not A.apply:
        return finish(A, J)

    # ---- write
    def maker(g0, a0, seg_name):
        def make(t, i):
            if t == RDI:
                g = g0 + i
                ts = ts0 + ((ts1 - ts0) * g + (nF + 1) // 2) // (nF + 1)
                return make_frame(T_rdi, tpos, last_frame + g, ts,
                                  {k: F.tc_add(v, g, base) for k, v in tc0.items()}, seg_name)
            if t == RDA:
                b = bytearray(len(T_rda)); b[:128] = T_rda[:128]
                b[76:80] = struct.pack(">I", last_a + a0 + i)
                return bytes(b)
            return tx[t]
        return make

    def last_tlvs(g, seg_name):
        d = {k: v for k, v, _ in F.tlv_list(T_rdi, 96, F.u16(T_rdi, 94))}
        for k, v in tc0.items():
            d[k] = F.tc_add(v, g, base)
        if seg_name is not None:
            d[NAME_KEY] = seg_name
        return d

    out_rows = []
    g0 = 0; a0 = 0
    prev_end = pe
    # segment A: kept part + fill (r3d_finish.write does the copy, the tail and the walk)
    seqA = spread(fill[RDI][0], {t: fill[t][0] for t in order}, order)
    WA = {"S": S, "recs": recs, "prev_end": prev_end, "lay": lay, "fill": (seqA, maker(0, 0, None)),
          "mpath": F.seg_path(clipdir, name, a), "last_tlvs": last_tlvs(fill[RDI][0], None)}
    JA = {"rel": rel(a), "end_type": "REOF", "mode": "fill", "next_first_frame": last_frame + fill[RDI][0] + 1}
    res = F.write(WA, OUT, JA)
    out_rows.append(dict(rel=rel(a), src=F.seg_path(clipdir, name, a), mode="fill", **res))
    g0 += fill[RDI][0]; a0 += fill.get(RDA, [0])[0]
    prev_end = F.Seg(res["out"]).end_parsed()
    hi = S.hi
    for i in range(1, nseg):
        k = a + i
        seg_name = ("%s_%03d.R3D" % (name, k)).encode()
        first_tcs = {kk: F.tc_add(v, g0 + 1, base) for kk, v in tc0.items()}
        head = make_header(S.head, seg_name, first_tcs, sensor)
        seq = spread(fill[RDI][i], {t: fill[t][i] for t in order}, order)
        make = maker(g0, a0, seg_name)
        dst = os.path.join(OUT, rel(k)); tmp = dst + ".partial"
        if os.path.lexists(dst) or os.path.lexists(tmp):
            raise SystemExit("output exists already: %s" % dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        allrecs = []
        with open(tmp, "xb") as o:
            o.write(head); pos = F.pad(len(head)); o.write(bytes(pos - len(head)))
            for t, j in seq:
                b = make(t, j)
                allrecs.append(F.Rec(pos, len(b), t, b[:128]))
                o.write(b); o.write(bytes(F.pad(len(b)) - len(b))); pos += F.pad(len(b))
            tail, fields = F.build_tail(allrecs, head, hi, S.sig, prev_end, lay, b"REOF",
                                        last_tlvs(g0 + fill[RDI][i], seg_name), pos)
            o.write(tail); o.flush(); os.fsync(o.fileno())
        Nn = F.Seg(tmp)
        if not Nn.intact():
            raise SystemExit("new segment %d does not walk clean: %s" % (k, Nn.stop))
        nf_ = [r for r in Nn.recs if r.t == RDI]
        if nf_[0].frame != last_frame + g0 + 1 or len(nf_) != fill[RDI][i]:
            raise SystemExit("new segment %d has the wrong frames" % k)
        st = os.stat(F.seg_path(clipdir, name, k))
        os.rename(tmp, dst)
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
        out_rows.append(dict(rel=rel(k), src="synthetic", mode="bridge", out=dst, out_bytes=Nn.size,
                             out_frames=len(nf_), out_frame_range="%d-%d" % (nf_[0].frame, nf_[-1].frame),
                             end_fields=fields, kept_prefix_sha256=hashlib.sha256(b"").hexdigest(), kept_end=0))
        prev_end = Nn.end_parsed()
        g0 += fill[RDI][i]; a0 += fill.get(RDA, [0] * nseg)[i]
    # the last bridged segment must lead into N exactly
    chk = {"frames": last_frame + g0 + 1 == Nx.first(RDI).frame}
    for t in order:
        tg = F.TAG[t]
        if t == RDA:
            chk["audio_blocks"] = prev_end["blocks"][tg]["last"] + 1 == Nx.first(RDA).aidx
            chk["audio_samples"] = prev_end["blocks"][tg]["cum"] == nb[tg]["cum"] - nb[tg]["seg_samples"]
        else:
            chk[t.decode("latin1")] = prev_end["blocks"][tg]["last"] == nb[tg]["last"] - nb[tg]["count"]
    J["joins_next_segment"] = chk
    if not all(chk.values()):
        J["error"] = "the bridged segments do not lead into segment %d" % n
    J["written"] = out_rows
    return finish(A, J, out_rows if all(chk.values()) else None)


def finish(A, J, rows=None):
    with open(A.log, "a", encoding="utf-8") as lg:
        if rows:
            for r in rows:
                lg.write(json.dumps(r, ensure_ascii=False) + "\n")
    side = A.log[:-6] + ".plan.jsonl" if A.log.endswith(".jsonl") else A.log + ".plan"
    with open(side, "a", encoding="utf-8") as sf:
        sf.write(json.dumps(J, ensure_ascii=False) + "\n")
    if "error" in J:
        print("ERROR:", J["error"])
        for t in J.get("selftest", []):
            if not t.get("ok"):
                print("  failed:", t)
        sys.exit(1)
    if rows:
        for r in rows:
            print("written", r["rel"], r["out_bytes"], r.get("out_frame_range"))


if __name__ == "__main__":
    main()
