# kinds.py PKG : every kind that the copier / the read-out / the verifier write into a list of problems, and whether the app has words for it
import re, sys
P = sys.argv[1]
jobs = open(P + "/Sources/ExFATDoctorApp/Jobs.swift", encoding="utf-8").read()
fn = jobs[jobs.index("func problemTitle"):]; fn = fn[:fn.index("\n}\n")]
known = set(re.findall(r'"([A-Za-z_0-9]+)"(?=[,:])', fn))
found = {}
for f in ("Copier", "Extractor", "Verifier", "Destination", "JobFiles"):
    s = open(P + "/Sources/ExFATCore/%s.swift" % f, encoding="utf-8").read()
    for pat in (r'problem\("([A-Za-z_0-9]+)"', r'note\("([A-Za-z_0-9]+)"', r'kind: "([A-Za-z_0-9]+)"', r'failed\([^"\n]*"([A-Z_a-z0-9]+)"', r'fail\([^"\n]*"([A-Z_a-z0-9]+)"', r'"((?:FAILED|DIR|NOT|COPY|ENTRY|EMPTY|HALF|OVER)_[A-Z_]+)"'):
        for m in re.findall(pat, s): found.setdefault(m, set()).add(f)
print("without words in the app:", sorted((k, sorted(v)) for k, v in found.items() if k not in known))
print("words never used:", sorted(k for k in known if k not in found))
