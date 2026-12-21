// Extended fault injection (copied from audit/swift-core/fault/fault.c, more calls; only used on my own runs).
// FAULTS = rules separated by ';', each "op=pread,path=SUBSTR,from=A,to=B,err=5,count=N,skip=K,delay=MS,since=S,until=S,short=N,gate=FILE,eof=1,zero=1,size=N"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <stdarg.h>
#include <time.h>
#include <pthread.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/attr.h>
#include <sys/xattr.h>
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/mman.h>

#define INTERPOSE(repl, orig) __attribute__((used)) static struct { const void *r; const void *o; } _ip_##orig \
  __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&repl, (const void *)(unsigned long)&orig };

typedef struct { char op[16]; char path[256]; long long from, to; int err; long count, skip; int delay; double since, until; long shortn; int fired_short; int trace; long seen; long fired; int exact; char gate[256]; char notgate[256]; int eof; int zero; long long size; int hassize; char touch[256]; } Rule;
static Rule R[32]; static int nR = 0; static int inited = 0; static int ready = 0; static double t0 = 0;   // ready: set by the constructor (libSystem is not up before)
static pthread_mutex_t mx = PTHREAD_MUTEX_INITIALIZER;

static double nowd(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }

static void init(void) {
  if (!ready || inited) return; inited = 1; t0 = nowd();
  const char *e = getenv("FAULTS"); if (!e) return;
  char *s = strdup(e), *sr = NULL;
  for (char *r = strtok_r(s, ";", &sr); r && nR < 32; r = strtok_r(NULL, ";", &sr)) {
    Rule x; memset(&x, 0, sizeof x); x.from = 0; x.to = -1; x.err = EIO; x.count = -1; x.until = -1; x.shortn = -1;
    char *fr = NULL;
    for (char *f = strtok_r(r, ",", &fr); f; f = strtok_r(NULL, ",", &fr)) {
      char *eq = strchr(f, '='); if (!eq) continue; *eq = 0; const char *k = f, *v = eq + 1;
      if (!strcmp(k, "op")) strlcpy(x.op, v, sizeof x.op);
      else if (!strcmp(k, "path")) strlcpy(x.path, v, sizeof x.path);
      else if (!strcmp(k, "gate")) strlcpy(x.gate, v, sizeof x.gate);      // fires only while this file exists
      else if (!strcmp(k, "notgate")) strlcpy(x.notgate, v, sizeof x.notgate);
      else if (!strcmp(k, "touch")) strlcpy(x.touch, v, sizeof x.touch);   // creates this file when it fires
      else if (!strcmp(k, "from")) x.from = atoll(v); else if (!strcmp(k, "to")) x.to = atoll(v);
      else if (!strcmp(k, "err")) x.err = atoi(v); else if (!strcmp(k, "count")) x.count = atol(v);
      else if (!strcmp(k, "skip")) x.skip = atol(v); else if (!strcmp(k, "delay")) x.delay = atoi(v);
      else if (!strcmp(k, "since")) x.since = atof(v); else if (!strcmp(k, "until")) x.until = atof(v);
      else if (!strcmp(k, "short")) x.shortn = atol(v); else if (!strcmp(k, "trace")) x.trace = atoi(v);
      else if (!strcmp(k, "exact")) x.exact = atoi(v); else if (!strcmp(k, "eof")) x.eof = atoi(v);
      else if (!strcmp(k, "zero")) x.zero = atoi(v); else if (!strcmp(k, "size")) { x.size = atoll(v); x.hassize = 1; }
    }
    R[nR++] = x;
  }
}

static Rule *hit(const char *op, const char *path, long long off, long long n) {
  init(); if (!nR || !path) return NULL;
  Rule *res = NULL; int se = errno;
  pthread_mutex_lock(&mx);
  for (int i = 0; i < nR && !res; i++) {
    Rule *x = &R[i];
    if (strcmp(x->op, op)) continue;
    if (x->exact ? strcmp(path, x->path) != 0 : (x->path[0] && !strstr(path, x->path))) continue;
    if (x->to >= 0 && !(off < x->to && off + n > x->from)) continue;
    double el = nowd() - t0;
    if (el < x->since) continue;
    if (x->until >= 0 && el > x->until) continue;
    if (x->gate[0] && access(x->gate, F_OK) != 0) continue;
    if (x->notgate[0] && access(x->notgate, F_OK) == 0) continue;
    x->seen++;
    if (x->seen <= x->skip) continue;
    if (x->count >= 0 && x->fired >= x->count) continue;
    x->fired++;
    if (x->touch[0]) { int f = open(x->touch, O_CREAT | O_WRONLY, 0644); if (f >= 0) close(f); }
    if (x->trace) { char b[900]; snprintf(b, sizeof b, "FAULT %.3f %s %s off=%lld n=%lld err=%d\n", nowd() - t0, op, path, off, n, x->err); fputs(b, stderr); }
    res = x;
  }
  pthread_mutex_unlock(&mx);
  if (res && res->delay) { struct timespec ts = { res->delay / 1000, (res->delay % 1000) * 1000000L }; nanosleep(&ts, NULL); }
  errno = se;
  return res;
}

static const char *fdpath(int fd, char *b) { int se = errno; int r = fcntl(fd, F_GETPATH, b); errno = se; return r != 0 ? NULL : b; }

static ssize_t my_pread(int fd, void *buf, size_t n, off_t off) {
  init(); if (nR) { char b[MAXPATHLEN]; Rule *x = hit("pread", fdpath(fd, b), off, (long long)n);
    if (x) { if (x->eof) return 0; if (x->zero) { memset(buf, 0, n); return (ssize_t)n; } if (x->err) { errno = x->err; return -1; } } }
  return pread(fd, buf, n, off);
}
INTERPOSE(my_pread, pread)

static ssize_t my_pwrite(int fd, const void *buf, size_t n, off_t off) {
  init(); if (nR) { char b[MAXPATHLEN]; Rule *x = hit("pwrite", fdpath(fd, b), off, (long long)n);
    if (x && x->err) { if (x->shortn >= 0 && !x->fired_short) { x->fired_short = 1; size_t k = (size_t)x->shortn < n ? (size_t)x->shortn : n; return pwrite(fd, buf, k, off); }
      errno = x->err; return -1; } }
  return pwrite(fd, buf, n, off);
}
INTERPOSE(my_pwrite, pwrite)

static ssize_t my_write(int fd, const void *buf, size_t n) {
  init();
  if (nR) { char b[MAXPATHLEN]; const char *p = fd > 2 ? fdpath(fd, b) : NULL;
    Rule *x = p ? hit("write", p, 0, (long long)n) : NULL;
    if (x && x->err) {
      if (x->shortn >= 0 && !x->fired_short) { x->fired_short = 1; size_t k = (size_t)x->shortn < n ? (size_t)x->shortn : n; return write(fd, buf, k); }
      errno = x->err; return -1; } }
  return write(fd, buf, n);
}
INTERPOSE(my_write, write)

static int my_open(const char *path, int flags, ...) {
  mode_t mode = 0; if (flags & O_CREAT) { va_list ap; va_start(ap, flags); mode = (mode_t)va_arg(ap, int); va_end(ap); }
  Rule *x = hit((flags & O_ACCMODE) == O_RDONLY ? "open" : "openw", path, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return open(path, flags, mode);
}
INTERPOSE(my_open, open)

static int my_close(int fd) {
  init(); if (nR) { char b[MAXPATHLEN]; const char *p = fd > 2 ? fdpath(fd, b) : NULL; Rule *x = p ? hit("close", p, 0, 1) : NULL;
    if (x && x->err) { close(fd); errno = x->err; return -1; } }
  return close(fd);
}
INTERPOSE(my_close, close)

static int my_fsync(int fd) {
  init(); if (nR) { char b[MAXPATHLEN]; Rule *x = hit("fsync", fdpath(fd, b), 0, 1); if (x && x->err) { errno = x->err; return -1; } }
  return fsync(fd);
}
INTERPOSE(my_fsync, fsync)

static int my_ftruncate(int fd, off_t n) {
  init(); if (nR) { char b[MAXPATHLEN]; Rule *x = hit("ftruncate", fdpath(fd, b), 0, 1); if (x && x->err) { errno = x->err; return -1; } }
  return ftruncate(fd, n);
}
INTERPOSE(my_ftruncate, ftruncate)

static int my_lstat(const char *path, struct stat *st) {
  Rule *x = hit("lstat", path, 0, 1); if (x && x->hassize) { int r = lstat(path, st); if (r == 0) st->st_size = x->size; return r; }
  if (x && x->err) { errno = x->err; return -1; }
  return lstat(path, st);
}
INTERPOSE(my_lstat, lstat)

static int my_fstat(int fd, struct stat *st) {
  init(); if (nR) { char b[MAXPATHLEN]; Rule *x = hit("fstat", fdpath(fd, b), 0, 1);
    if (x && x->hassize) { int r = fstat(fd, st); if (r == 0) st->st_size = x->size; return r; }
    if (x && x->err) { errno = x->err; return -1; } }
  return fstat(fd, st);
}
INTERPOSE(my_fstat, fstat)

// env NETSHARE=PART: what lies below a path with PART is on a network share ("//me@Nas._smb._tcp.local/Share"; env NETFROM), without a UUID,
// and its size is another one at every look
static int as_share(const char *path, struct statfs *s) {
  const char *n = getenv("NETSHARE"); if (!n || !strstr(path, n)) return 0;
  static unsigned k = 0; const char *f = getenv("NETFROM");
  s->f_flags &= ~MNT_LOCAL; s->f_blocks += 1 + (k++ % 977); strlcpy(s->f_fstypename, "smbfs", sizeof s->f_fstypename);
  strlcpy(s->f_mntfromname, f ? f : "//me@Nas._smb._tcp.local/Share", sizeof s->f_mntfromname); return 1;
}
static int my_statfs(const char *path, struct statfs *s) {
  Rule *x = hit("statfs", path, 0, 1);
  if (x && x->hassize) { int r = statfs(path, s); if (r == 0) s->f_blocks += x->size; return r; }     // a network share whose size changes
  if (x && x->err) { errno = x->err; return -1; }
  int r = statfs(path, s); if (r == 0) as_share(path, s); return r;
}
INTERPOSE(my_statfs, statfs)

static DIR *my_opendir(const char *path) {
  Rule *x = hit("opendir", path, 0, 1); if (x && x->err) { errno = x->err; return NULL; }
  return opendir(path);
}
INTERPOSE(my_opendir, opendir)

static struct dirent *my_readdir(DIR *d) {
  if (nR) { char b[MAXPATHLEN]; Rule *x = hit("readdir", fdpath(dirfd(d), b), 0, 1);
    if (x) { errno = x->eof ? 0 : x->err; return NULL; } }
  return readdir(d);
}
INTERPOSE(my_readdir, readdir)

static int my_rename(const char *a, const char *b) {
  Rule *x = hit("rename", a, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return rename(a, b);
}
INTERPOSE(my_rename, rename)

static int my_mkdir(const char *a, mode_t m) {
  Rule *x = hit("mkdir", a, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return mkdir(a, m);
}
INTERPOSE(my_mkdir, mkdir)

static ssize_t my_getxattr(const char *path, const char *name, void *v, size_t sz, u_int32_t pos, int opt) {
  Rule *x = hit("getxattr", path, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return getxattr(path, name, v, sz, pos, opt);
}
INTERPOSE(my_getxattr, getxattr)

static ssize_t my_listxattr(const char *path, char *names, size_t sz, int opt) {
  Rule *x = hit("listxattr", path, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return listxattr(path, names, sz, opt);
}
INTERPOSE(my_listxattr, listxattr)

static int my_setxattr(const char *path, const char *name, const void *v, size_t sz, u_int32_t pos, int opt) {
  Rule *x = hit("setxattr", path, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return setxattr(path, name, v, sz, pos, opt);
}
INTERPOSE(my_setxattr, setxattr)

static int my_symlink(const char *a, const char *b) {
  Rule *x = hit("symlink", b, 0, 1); if (x && x->err) { errno = x->err; return -1; }
  return symlink(a, b);
}
INTERPOSE(my_symlink, symlink)

// ---- how much the process used, printed at exit (RUSAGE_OUT=file) ----
#include <libproc.h>
#include <sys/resource.h>
static void rusage_out(void) {
  const char *o = getenv("RUSAGE_OUT"); if (!o) return;
  struct rusage_info_v4 ri; memset(&ri, 0, sizeof ri);
  if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&ri) != 0) return;
  struct rusage ru; getrusage(RUSAGE_SELF, &ru);
  FILE *f = fopen(o, "w"); if (!f) return;
  fprintf(f, "{\"disk_read\": %llu, \"disk_written\": %llu, \"footprint\": %llu, \"max_footprint\": %llu, \"maxrss\": %ld, \"utime\": %.2f, \"stime\": %.2f, \"wall\": %.2f}\n",
          ri.ri_diskio_bytesread, ri.ri_diskio_byteswritten, ri.ri_phys_footprint, ri.ri_lifetime_max_phys_footprint, ru.ru_maxrss,
          ru.ru_utime.tv_sec + ru.ru_utime.tv_usec / 1e6, ru.ru_stime.tv_sec + ru.ru_stime.tv_usec / 1e6, nowd() - t0);
  fclose(f);
}
__attribute__((constructor)) static void ctor(void) { ready = 1; init(); if (getenv("RUSAGE_OUT")) atexit(rusage_out); }

// env NOUUID=1: volumes have no UUID (as on network shares)
static int my_getattrlist(const char *p, void *a, void *b, size_t n, unsigned int o) {
  if (getenv("NOUUID") && a && (((struct attrlist *)a)->volattr & ATTR_VOL_UUID)) { errno = ENOTSUP; return -1; }
  return getattrlist(p, a, b, n, o);
}
INTERPOSE(my_getattrlist, getattrlist)
