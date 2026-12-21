#!/usr/bin/python3
"""slow_copier.py COPIER.py ARGS... - the copier itself, only with a short pause before every read and every folder, so that a test can pull the disk out in the middle."""
import sys, time, importlib.util, os
p = sys.argv[1]; spec = importlib.util.spec_from_file_location("rc", p); rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc); sys.argv = sys.argv[1:]
real = os.pread; scan = os.scandir
def slow(fd, n, off): time.sleep(0.15 if n > 1 << 20 else 0.006); return real(fd, n, off)
def slowscan(p): time.sleep(0.01); return scan(p)
rc.os.pread = slow; rc.os.scandir = slowscan
rc.main()
