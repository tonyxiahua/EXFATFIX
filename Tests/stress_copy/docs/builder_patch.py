import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()
def put(a, b):
    global s
    n = s.count(a)
    if n != 1: sys.exit("found %d times: %s" % (n, a[:90]))
    s = s.replace(a, b)
put('''    "rescue_copy.py": [("Added 2026-12-08 (LaCie_18TB -> Expansion); all optional", "Added 2026-12-08 (to back up a second disk); all optional", 1)],
''', '''    "verify_copy.py": [("(The version before 2026-12-11 is kept as verify_copy.py.bak_v1.)\\n", "", 1)],
''')
put('''    "rescue_copy.py": ["rescue_copy.py SRC DST LOGDIR [--tag T] [--skip-root NAME]... [--skip-path REL]... [--xattrs]"],
''', "")
put('"一次读完、可续传、边读边算 SHA-256；应用里“安全拷贝”就是从它来的"', '"边读边算 SHA-256，整块盘走两遍；盘断开会等，停了能接着拷。应用里的“安全拷贝”更全，一般用它"')
put('"重新读一遍拷好的文件，和拷贝时算的 SHA-256 对比"', '"从好盘上重新读一遍拷好的文件，和拷贝时算的 SHA-256 对比"')
put('"绕过系统，按文件在盘上的真实位置读出来；应用里“读出”就是从它来的"', '"绕过系统，按文件在盘上的真实位置读出来。应用里的“读出”更全，一般用它"')
open(p, "w", encoding="utf-8").write(s); print("ok")
