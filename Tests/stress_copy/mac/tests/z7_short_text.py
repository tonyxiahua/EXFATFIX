# What a file that ends before its size says looks like in the copy, and what the report says about it (size faked by fault3)
import sys; sys.path.insert(0, "/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/mac")
from lib import *; LIB3 = "/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/mac/fault/libfault3.dylib"
W = newdir("z7_short"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/a.mov", b"a" * 1300, 1760000000); put(S + "/b damaged.mov", b"b" * 1300, 1760000000)
r = copy(S, D, LG, env={"DYLD_INSERT_LIBRARIES": LIB3, "SIZE_PATH": "src/b damaged", "SIZE": "5000000"}, timeout=60); print(brief(r)); s = os.stat(D + "/b damaged.mov"); print("size in the copy:", s.st_size, "| blocks:", s.st_blocks, "| zeros at the end:", open(D + "/b damaged.mov", "rb").read()[-20:]); print(problems(LG))
