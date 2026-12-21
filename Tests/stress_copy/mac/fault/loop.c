// Test only.  FOLLOW=NAME: lstat() of a symlink with this last name answers as if it were the folder it points to.
// With a link to a folder further up this shows the copier what a damaged disk shows: a folder that lies within itself.
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#define INTERPOSE(repl, orig) __attribute__((used)) static struct { const void *r; const void *o; } _ip_##orig __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&repl, (const void *)(unsigned long)&orig };
static int my_lstat(const char *p, struct stat *s) {
  int r = lstat(p, s); const char *w = getenv("FOLLOW"), *l = p ? strrchr(p, '/') : 0;
  if (r == 0 && w && l && !strcmp(l + 1, w) && S_ISLNK(s->st_mode)) return stat(p, s);
  return r; }
INTERPOSE(my_lstat, lstat)
