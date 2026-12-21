#!/usr/bin/python3
"""
spotlight_unpack.py - unpack every LZ4 block ("bv41" ... "bv4$", Apple's framing) of a Spotlight store.db copy into one
file, so the text inside (file names, paths, camera models...) can be searched.  Uses macOS libcompression.  Read-only
on the input.

  spotlight_unpack.py STORE.db OUT.bin
"""
import sys, ctypes, struct
SRC, OUT = sys.argv[1:3]
lib = ctypes.CDLL("/usr/lib/libcompression.dylib")
lib.compression_decode_buffer.restype = ctypes.c_size_t
lib.compression_decode_buffer.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
                                          ctypes.c_void_p, ctypes.c_int]
LZ4 = 0x100
d = open(SRC, "rb").read()
pos = 0; frames = 0; bad = 0; total = 0
with open(OUT, "wb") as o:
    while True:
        i = d.find(b"bv41", pos)
        if i < 0:
            break
        # walk the blocks of this frame to its end marker
        j = i; raw = 0; ok = True
        while d[j:j + 4] == b"bv41":
            rs, cs = struct.unpack_from("<II", d, j + 4); raw += rs; j += 12 + cs
            if j > len(d):
                ok = False; break
        if ok and d[j:j + 4] == b"bv4$":
            j += 4
            src = d[i:j]; dst = ctypes.create_string_buffer(raw + 64)
            n = lib.compression_decode_buffer(dst, raw + 64, src, len(src), None, LZ4)
            if n:
                o.write(struct.pack("<II", i, n)); o.write(dst.raw[:n]); frames += 1; total += n
            else:
                bad += 1
            pos = j
        else:
            bad += 1; pos = i + 4
print("frames", frames, "undecodable", bad, "unpacked bytes", total)
