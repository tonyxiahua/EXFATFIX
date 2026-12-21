import os, sys, struct, datetime
def boxes(f, start, end):
    off = start
    while off + 8 <= end:
        f.seek(off); h = f.read(16)
        if len(h) < 8: return
        sz, typ = struct.unpack(">I4s", h[:8]); hl = 8
        if sz == 1: sz = struct.unpack(">Q", h[8:16])[0]; hl = 16
        elif sz == 0: sz = end - off
        if sz < hl: return
        yield typ.decode("latin1"), off, sz, hl
        off += sz
def mvhd(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        for t, o, s, hl in boxes(f, 0, size):
            if t == "moov":
                for t2, o2, s2, hl2 in boxes(f, o + hl, o + s):
                    if t2 == "mvhd":
                        f.seek(o2 + hl2); d = f.read(40)
                        v = d[0]
                        if v == 1:
                            c, m, ts, dur = struct.unpack(">QQIQ", d[4:32])
                        else:
                            c, m, ts, dur = struct.unpack(">IIII", d[4:20])
                        epoch = datetime.datetime(1904, 1, 1)
                        return (epoch + datetime.timedelta(seconds=c)).strftime("%Y-%m-%d %H:%M:%S"), round(dur / ts, 2)
    return None
for p in sys.argv[1:]:
    st = os.stat(p)
    mt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    r = mvhd(p) if st.st_size else None
    print("%s\t%d\tmtime %s\tmvhd %s" % (os.path.basename(p), st.st_size, mt, r))
