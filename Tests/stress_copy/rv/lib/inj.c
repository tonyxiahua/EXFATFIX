// My own fault injection, written from scratch for the second opinion (not derived from the first reviewer's library).
// INJ = rules separated by ';' ; a rule is  call|key=value|key=value...
//   p=SUBSTRING  x=EXACT PATH  end=PATH ENDS WITH   a=,b= byte range [a,b)   err=N  ms=N (delay)  max=N (fires at most N times)  skip=N
//   t0=,t1= seconds since start   if=FILE  ifnot=FILE (fires only while FILE exists / does not)   mk=FILE (made when it fires)
//   eof=1 zero=1 size=N (stat) blocks=N addblocks=N fstype=S node=S (statfs)   frommk=SECONDS,tomk=SECONDS : time since MKTIME file `if`
// INJ_LOG = file that gets a line per firing.   CLOCKX = makes clock_gettime_nsec_np run so many times faster.  MEMOUT = peak memory at exit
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
#include <libproc.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/attr.h>
#include <sys/xattr.h>
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/resource.h>
#define IP(mine, real) __attribute__((used)) static struct { const void *m, *r; } ip_##real __attribute__((section("__DATA,__interpose"))) = { (const void *)&mine, (const void *)&real }
struct rule { char call[20], p[300], x[300], end[200], ifx[300], ifnot[300], mk[300], fstype[20], node[400]; long long a, b, size, blocks, addblocks; int hasrange, err, hassize, eof, zero; long ms, max, skip, seen, fired; double t0, t1, since0, since1; };
static struct rule rules[64]; static int n = 0, up = 0; static double begin_ = 0; static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER; static int logfd = -1;
static double now_(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static double age(const char *f) { struct stat s; if (stat(f, &s)) return -1; struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return (t.tv_sec + t.tv_nsec / 1e9) - (s.st_mtimespec.tv_sec + s.st_mtimespec.tv_nsec / 1e9); }
__attribute__((constructor)) static void start(void) {
  begin_ = now_(); const char *e = getenv("INJ"); if (getenv("INJ_LOG")) logfd = open(getenv("INJ_LOG"), O_WRONLY | O_CREAT | O_APPEND, 0644);
  if (e) { char *s = strdup(e), *k1; for (char *r = strtok_r(s, ";", &k1); r && n < 64; r = strtok_r(0, ";", &k1)) {
    struct rule *q = &rules[n]; memset(q, 0, sizeof *q); q->max = -1; q->t1 = 1e18; q->since1 = 1e18; q->blocks = -1; char *k2; char *c = strtok_r(r, "|", &k2); if (!c) continue; strlcpy(q->call, c, sizeof q->call);
    for (char *f = strtok_r(0, "|", &k2); f; f = strtok_r(0, "|", &k2)) { char *v = strchr(f, '='); if (!v) continue; *v++ = 0;
#define S(k) if (!strcmp(f, #k)) strlcpy(q->k, v, sizeof q->k)
#define L(k) if (!strcmp(f, #k)) q->k = atoll(v)
#define D(k) if (!strcmp(f, #k)) q->k = atof(v)
      S(p); S(x); S(end); S(ifnot); S(mk); S(fstype); S(node); if (!strcmp(f, "if")) strlcpy(q->ifx, v, sizeof q->ifx);
      if (!strcmp(f, "a")) { q->a = atoll(v); q->hasrange = 1; } if (!strcmp(f, "b")) { q->b = atoll(v); q->hasrange = 1; }
      if (!strcmp(f, "size")) { q->size = atoll(v); q->hassize = 1; } L(blocks); L(addblocks); L(err); L(ms); L(max); L(skip); L(eof); L(zero); D(t0); D(t1); if (!strcmp(f, "frommk")) q->since0 = atof(v); if (!strcmp(f, "tomk")) q->since1 = atof(v); }
    n++; } }
  up = 1; }
static struct rule *match(const char *call, const char *path, long long off, long long len) {
  if (!up || !n || !path) return 0; int se = errno; struct rule *res = 0; double t = now_() - begin_;
  pthread_mutex_lock(&mu);
  for (int i = 0; i < n && !res; i++) { struct rule *q = &rules[i]; if (strcmp(q->call, call)) continue;
    if (q->x[0] && strcmp(path, q->x)) continue; if (q->p[0] && !strstr(path, q->p)) continue;
    if (q->end[0]) { size_t lp = strlen(path), le = strlen(q->end); if (lp < le || strcmp(path + lp - le, q->end)) continue; }
    if (q->hasrange && !(off < q->b && off + len > q->a)) continue; if (t < q->t0 || t > q->t1) continue;
    if (q->ifx[0]) { double g = age(q->ifx); if (g < 0 || g < q->since0 || g > q->since1) continue; } if (q->ifnot[0] && age(q->ifnot) >= 0) continue;
    q->seen++; if (q->seen <= q->skip) continue; if (q->max >= 0 && q->fired >= q->max) continue; q->fired++; res = q; }
  pthread_mutex_unlock(&mu);
  if (res) { if (res->mk[0]) { int f = open(res->mk, O_CREAT | O_WRONLY, 0644); if (f >= 0) close(f); }
    if (logfd >= 0) { char b[1400]; int k = snprintf(b, sizeof b, "%.3f %s %s @%lld+%lld err=%d\n", t, call, path, off, len, res->err); write(logfd, b, k); }
    if (res->ms) { struct timespec w = { res->ms / 1000, (res->ms % 1000) * 1000000L }; nanosleep(&w, 0); } }
  errno = se; return res; }
static const char *path_(int fd, char *b) { int se = errno; int r = fcntl(fd, F_GETPATH, b); errno = se; return r ? 0 : b; }
#define FAIL(q, v) if (q && q->err) { errno = q->err; return v; }
static ssize_t m_pread(int fd, void *b, size_t k, off_t o) { if (n) { char z[MAXPATHLEN]; struct rule *q = match("pread", path_(fd, z), o, k); if (q) { if (q->eof) return 0; if (q->zero) { memset(b, 0, k); return k; } } FAIL(q, -1); } return pread(fd, b, k, o); } IP(m_pread, pread);
static ssize_t m_pwrite(int fd, const void *b, size_t k, off_t o) { if (n) { char z[MAXPATHLEN]; struct rule *q = match("pwrite", path_(fd, z), o, k); FAIL(q, -1); } return pwrite(fd, b, k, o); } IP(m_pwrite, pwrite);
static ssize_t m_write(int fd, const void *b, size_t k) { if (n && fd > 2 && fd != logfd) { char z[MAXPATHLEN]; struct rule *q = match("write", path_(fd, z), 0, k); FAIL(q, -1); } return write(fd, b, k); } IP(m_write, write);
static int m_open(const char *p, int f, ...) { mode_t m = 0; if (f & O_CREAT) { va_list a; va_start(a, f); m = va_arg(a, int); va_end(a); } struct rule *q = match((f & O_ACCMODE) == O_RDONLY ? "open" : "openw", p, 0, 0); FAIL(q, -1); if (q && q->node[0]) p = q->node; return open(p, f, m); } IP(m_open, open);
static int m_close(int fd) { if (n && fd > 2 && fd != logfd) { char z[MAXPATHLEN]; struct rule *q = match("close", path_(fd, z), 0, 0); if (q && q->err) { close(fd); errno = q->err; return -1; } } return close(fd); } IP(m_close, close);
static int m_fsync(int fd) { if (n) { char z[MAXPATHLEN]; struct rule *q = match("fsync", path_(fd, z), 0, 0); FAIL(q, -1); } return fsync(fd); } IP(m_fsync, fsync);
static int m_ftruncate(int fd, off_t l) { if (n) { char z[MAXPATHLEN]; struct rule *q = match("ftruncate", path_(fd, z), 0, 0); FAIL(q, -1); } return ftruncate(fd, l); } IP(m_ftruncate, ftruncate);
static int m_lstat(const char *p, struct stat *s) { struct rule *q = match("lstat", p, 0, 0); FAIL(q, -1); int r = lstat(p, s); if (!r && q && q->hassize) s->st_size = q->size; return r; } IP(m_lstat, lstat);
static int m_fstat(int fd, struct stat *s) { struct rule *q = 0; if (n) { char z[MAXPATHLEN]; q = match("fstat", path_(fd, z), 0, 0); FAIL(q, -1); } int r = fstat(fd, s); if (!r && q && q->hassize) s->st_size = q->size; return r; } IP(m_fstat, fstat);
static int m_stat(const char *p, struct stat *s) { struct rule *q = match("stat", p, 0, 0); FAIL(q, -1); return stat(p, s); } IP(m_stat, stat);
static void dress(struct statfs *s, struct rule *q) { if (!q) return; if (q->fstype[0]) strlcpy(s->f_fstypename, q->fstype, sizeof s->f_fstypename); if (q->node[0]) strlcpy(s->f_mntfromname, q->node, sizeof s->f_mntfromname); if (q->blocks >= 0) s->f_blocks = q->blocks; s->f_blocks += q->addblocks; }
static int m_statfs(const char *p, struct statfs *s) { struct rule *q = match("statfs", p, 0, 0); FAIL(q, -1); int r = statfs(p, s); if (!r) { dress(s, q); dress(s, match("mounted", s->f_mntonname, 0, 0)); } return r; } IP(m_statfs, statfs);
static int m_getmntinfo(struct statfs **p, int f) { int k = getmntinfo(p, f); for (int i = 0; i < k; i++) dress(*p + i, match("mounted", (*p)[i].f_mntonname, 0, 0)); return k; } IP(m_getmntinfo, getmntinfo);
static int m_getattrlist(const char *p, void *a, void *b, size_t k, unsigned int o) { struct rule *q = match("getattrlist", p, 0, 0); FAIL(q, -1); return getattrlist(p, a, b, k, o); } IP(m_getattrlist, getattrlist);
static int m_setattrlist(const char *p, void *a, void *b, size_t k, unsigned int o) { struct rule *q = match("setattrlist", p, 0, 0); FAIL(q, -1); return setattrlist(p, a, b, k, o); } IP(m_setattrlist, setattrlist);
static DIR *m_opendir(const char *p) { struct rule *q = match("opendir", p, 0, 0); FAIL(q, 0); return opendir(p); } IP(m_opendir, opendir);
static struct dirent *m_readdir(DIR *d) { if (n) { char z[MAXPATHLEN]; struct rule *q = match("readdir", path_(dirfd(d), z), 0, 0); if (q) { errno = q->err; if (q->eof || q->err) return 0; } } return readdir(d); } IP(m_readdir, readdir);
static ssize_t m_readlink(const char *p, char *b, size_t k) { struct rule *q = match("readlink", p, 0, 0); FAIL(q, -1); return readlink(p, b, k); } IP(m_readlink, readlink);
static int m_rename(const char *a, const char *b) { struct rule *q = match("rename", a, 0, 0); FAIL(q, -1); return rename(a, b); } IP(m_rename, rename);
static int m_mkdir(const char *a, mode_t m) { struct rule *q = match("mkdir", a, 0, 0); FAIL(q, -1); return mkdir(a, m); } IP(m_mkdir, mkdir);
static int m_unlink(const char *a) { struct rule *q = match("unlink", a, 0, 0); FAIL(q, -1); return unlink(a); } IP(m_unlink, unlink);
static ssize_t m_getxattr(const char *p, const char *nm, void *v, size_t z, u_int32_t o, int f) { struct rule *q = match("getxattr", p, 0, 0); FAIL(q, -1); return getxattr(p, nm, v, z, o, f); } IP(m_getxattr, getxattr);
static ssize_t m_listxattr(const char *p, char *v, size_t z, int f) { struct rule *q = match("listxattr", p, 0, 0); FAIL(q, -1); return listxattr(p, v, z, f); } IP(m_listxattr, listxattr);
static uint64_t m_clock(clockid_t c) { static uint64_t z0 = 0; static double X = 0; if (X == 0) { const char *e = getenv("CLOCKX"); X = e ? atof(e) : 1; } uint64_t t = clock_gettime_nsec_np(c); if (X == 1) return t; if (!z0) z0 = t; return z0 + (uint64_t)((double)(t - z0) * X); } IP(m_clock, clock_gettime_nsec_np);
__attribute__((destructor)) static void finish_(void) { const char *o = getenv("MEMOUT"); if (!o) return; struct rusage_info_v4 r; memset(&r, 0, sizeof r); if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&r)) return; FILE *f = fopen(o, "w"); if (f) { fprintf(f, "%llu %llu\n", r.ri_phys_footprint, r.ri_lifetime_max_phys_footprint); fclose(f); } }
