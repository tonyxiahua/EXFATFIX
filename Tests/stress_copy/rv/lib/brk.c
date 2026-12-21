// a folder whose listing breaks off at the same place every time: BRK_DIR (end of its path), BRK_AFTER (entries that still come)
#include <dirent.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
static __thread DIR *cur; static __thread int n;
static DIR *my_opendir(const char *p) {
    DIR *d = opendir(p); const char *e = getenv("BRK_DIR"); size_t a = strlen(p), b = e ? strlen(e) : 0;
    if (d && e && a >= b && !strcmp(p + a - b, e)) { cur = d; n = 0; } else if (d == cur) cur = NULL;
    return d;
}
static struct dirent *my_readdir(DIR *d) {
    if (d == cur && ++n > atoi(getenv("BRK_AFTER"))) { errno = EIO; return NULL; }
    return readdir(d);
}
#define IP(n, o) __attribute__((used)) static struct { const void *a, *b; } _ip_##o __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&n, (const void *)(unsigned long)&o }
IP(my_opendir, opendir);
IP(my_readdir, readdir);
