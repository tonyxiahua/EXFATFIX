// the folder INSIDE_TOP/INSIDE_NAME shows INSIDE_TOP itself, as a folder beyond 16 TiB does whose place in the Mac view is the top folder of the disk
#include <dirent.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/attr.h>
#include <sys/mount.h>
#include <sys/param.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#define IP(mine, real) __attribute__((used)) static struct { const void *m, *r; } ip_##real __attribute__((section("__DATA,__interpose"))) = { (const void *)&mine, (const void *)&real }
// top/New folder/New folder/x -> top/x ; the last component is left alone unless `all`
static const char *real_(const char *p, char *b, int all) {
  const char *top = getenv("INSIDE_TOP"), *nm = getenv("INSIDE_NAME"); if (!p || !top || !nm) return p; size_t t = strlen(top), k = strlen(nm); if (strncmp(p, top, t)) return p;
  if (strlen(p) >= PATH_MAX) return p; strlcpy(b, p, PATH_MAX); char *q = b + t;
  while (q[0] == '/' && !strncmp(q + 1, nm, k) && (q[1 + k] == '/' || (all && !q[1 + k]))) memmove(q, q + 1 + k, strlen(q + 1 + k) + 1);
  if (b[0] == 0) strlcpy(b, "/", 2); return b; }
#define B char b[PATH_MAX]
static int a_lstat(const char *p, struct stat *s) { B; return lstat(real_(p, b, 0), s); } IP(a_lstat, lstat);
static int a_stat(const char *p, struct stat *s) { B; return stat(real_(p, b, 0), s); } IP(a_stat, stat);
static int a_open(const char *p, int f, ...) { B; mode_t m = 0; if (f & O_CREAT) { va_list a; va_start(a, f); m = va_arg(a, int); va_end(a); } return open(real_(p, b, 0), f, m); } IP(a_open, open);
static DIR *a_opendir(const char *p) { B; return opendir(real_(p, b, 1)); } IP(a_opendir, opendir);
static ssize_t a_listxattr(const char *p, char *v, size_t z, int f) { B; return listxattr(real_(p, b, 0), v, z, f); } IP(a_listxattr, listxattr);
static ssize_t a_getxattr(const char *p, const char *n, void *v, size_t z, u_int32_t o, int f) { B; return getxattr(real_(p, b, 0), n, v, z, o, f); } IP(a_getxattr, getxattr);
static int a_statfs(const char *p, struct statfs *s) { B; return statfs(real_(p, b, 0), s); } IP(a_statfs, statfs);
