// a folder (path ends with TWIN_DIR) lists one more entry called TWIN_NAME at its end, as a damaged exFAT folder with two entries of one name does
#include <dirent.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/param.h>
static int at_dir(DIR *d) { const char *w = getenv("TWIN_DIR"); char p[MAXPATHLEN]; if (!w || fcntl(dirfd(d), F_GETPATH, p)) return 0; size_t a = strlen(p), b = strlen(w); return a >= b && !strcmp(p + a - b, w); }
static _Thread_local DIR *given;
static struct dirent *t_readdir(DIR *d) {
  struct dirent *e = readdir(d); static _Thread_local struct dirent x;
  if (e) { if (given == d) given = 0; return e; }
  const char *n = getenv("TWIN_NAME"); if (!n || given == d || !at_dir(d)) return 0;
  given = d; memset(&x, 0, sizeof x); x.d_ino = 987654; x.d_type = DT_REG; x.d_namlen = strlen(n); strlcpy(x.d_name, n, sizeof x.d_name); x.d_reclen = sizeof x; return &x;
}
__attribute__((used)) static struct { const void *a, *b; } ip __attribute__((section("__DATA,__interpose"))) = { (const void *)&t_readdir, (const void *)&readdir };
