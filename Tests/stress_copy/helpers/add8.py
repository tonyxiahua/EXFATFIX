import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
p = (_EXFAT_STRESS_HOME + '/patch/py3_points.py')
t = open(p, encoding='utf-8').read()
a = "open(p, 'w', encoding='utf-8').write(t)\nprint('py3 done')\n"; assert t.count(a) == 1
q3 = "'" * 3
t = t.replace(a, "# 8: an older copy to which the person has given a tag or a comment does not go when a newer version takes its place\n"
"sub(" + q3 + "            elif less or locked:\n" + q3 + ", " + q3 + "            elif less or locked or self.has_marks_of_its_own(dp, tmp):\n" + q3 + ")\n"
"sub(" + q3 + "    def complete(self, path, tmp, bad):\n" + q3 + ", " + q3 + '''    def has_marks_of_its_own(self, dp, tmp):
        """Has the older copy (dp) tags or a comment that the new one (tmp) does not get?  The list does not say what this copier gave it, so they can
        be the person's."""
        for n in FINDER_MARKS:
            try:
                v = xattr_get(dp, n)
            except OSError as e:
                if e.errno in (errno.ENOATTR, errno.ENOENT, errno.EPERM, errno.ENOTSUP):
                    continue
                return True                                # the disk does not say it: perhaps
            try:
                if xattr_get(tmp, n) != v:
                    return True
            except OSError:
                return True
        return False

    def complete(self, path, tmp, bad):
''' + q3 + ")\n"
"sub(" + q3 + 'SYSTEM_XATTRS = (' + q3 + ", " + q3 + 'FINDER_MARKS = (b"com.apple.metadata:_kMDItemUserTags", b"com.apple.metadata:kMDItemFinderComment")\nSYSTEM_XATTRS = (' + q3 + ")\n" + a)
d = '7. A list of the version before 2026-12-11 without the log beside it: all large files are copied again.'
assert t.count(d) == 1
t = t.replace(d, d + '\n8. An older copy with tags or a comment that the newer version does not have is kept under another name: they can be the person\'s.')
t = t.replace('gets seven rules', 'gets eight rules')
open(p, 'w', encoding='utf-8').write(t)
