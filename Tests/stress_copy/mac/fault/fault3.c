// Test only (DYLD_INSERT_LIBRARIES).  Extended from audit/swift-core/fault/fault.c, audit/macos_verify/tests/{hook,name_map,src_fake}.c
// FAULTS = rules separated by ';', each "op=...,path=SUBSTR,from=A,to=B,err=N,count=N,skip=K,delay=MS,trace=1,exact=1,ends=SUFFIX"
//   op: pread pwrite write open lstat fstat opendir readdir rename unlink mkdir getxattr listxattr setxattr symlink readlink setattrlist
//       getattrlist statfs mmap msync fsync ftruncate lchflags chmod sync_volume
// HOOK_OP (default pread) HOOK_PATH (suffix of the path) HOOK_N HOOK_CMD : run a command just before the N-th such call
// NAME_ROOT, NAME_TABLE : a folder whose names are shown through a table ("really there <TAB> shown", one per line, bytes)
// REFUSE=BYTES : creating a name with these bytes outside NAME_ROOT fails with EILSEQ
// FSTYPE_PATH, FSTYPE_NAME : statfs() of a path that starts with FSTYPE_PATH says this file system
// SHIFT_PATH, SHIFT_M, SHIFT_B : lstat/fstat of paths that contain SHIFT_PATH: modification / creation date moved by that many seconds
// DATE_PATH, DATE_SEC, BDATE_SEC : lstat/fstat of paths that contain DATE_PATH show this modification (and creation) date
// CALLS_OUT=file : one line "op path" per call (for paths containing CALLS_PATH)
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
#include <stdatomic.h>
#include <spawn.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/attr.h>
#include <sys/xattr.h>
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/mman.h>
#define INTERPOSE(repl, orig) __attribute__((used)) static struct { const void *r; const void *o; } _ip_##orig __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&repl, (const void *)(unsigned long)&orig };
typedef struct { char op[16]; char path[512]; char ends[512]; long long from, to; int err; long count, skip; int delay; int trace; long seen; long fired; int exact; char gate[512]; } Rule;
static Rule R[64]; static int nR = 0; static int inited = 0;
static pthread_mutex_t mx = PTHREAD_MUTEX_INITIALIZER;
static FILE *calls; static const char *callsPath;
static void init(void) {
  if (inited) return; inited = 1;
  const char *co = getenv("CALLS_OUT"); callsPath = getenv("CALLS_PATH"); if (co) calls = fopen(co, "a");
  const char *e = getenv("FAULTS"); if (!e) return;
  char *s = strdup(e), *sr = NULL;
  for (char *r = strtok_r(s, ";", &sr); r && nR < 64; r = strtok_r(NULL, ";", &sr)) {
    Rule x; memset(&x, 0, sizeof x); x.to = -1; x.err = EIO; x.count = -1; char *fr = NULL;
    for (char *f = strtok_r(r, ",", &fr); f; f = strtok_r(NULL, ",", &fr)) {
      char *eq = strchr(f, '='); if (!eq) continue; *eq = 0; const char *k = f, *v = eq + 1;
      if (!strcmp(k, "op")) strlcpy(x.op, v, sizeof x.op); else if (!strcmp(k, "path")) strlcpy(x.path, v, sizeof x.path);
      else if (!strcmp(k, "ends")) strlcpy(x.ends, v, sizeof x.ends); else if (!strcmp(k, "gate")) strlcpy(x.gate, v, sizeof x.gate);
      else if (!strcmp(k, "from")) x.from = atoll(v); else if (!strcmp(k, "to")) x.to = atoll(v); else if (!strcmp(k, "err")) x.err = atoi(v);
      else if (!strcmp(k, "count")) x.count = atol(v); else if (!strcmp(k, "skip")) x.skip = atol(v); else if (!strcmp(k, "delay")) x.delay = atoi(v);
      else if (!strcmp(k, "trace")) x.trace = atoi(v); else if (!strcmp(k, "exact")) x.exact = atoi(v);
    }
    R[nR++] = x;
  }
}
__attribute__((constructor)) static void ctor(void) { init(); }
static atomic_int hookSeen;
static void hook(const char *op, const char *path) {
  const char *want = getenv("HOOK_PATH"), *hop = getenv("HOOK_OP"); if (!want || !path) return; if (!hop) hop = "pread";
  if (strcmp(op, hop)) return; size_t a = strlen(path), b = strlen(want); if (a < b || strcmp(path + a - b, want)) return;
  if (atomic_fetch_add(&hookSeen, 1) + 1 != atoi(getenv("HOOK_N") ?: "1")) return;
  char *argv[] = {"/bin/sh", "-c", getenv("HOOK_CMD"), NULL}, *envp[] = {"PATH=/usr/bin:/bin:/usr/sbin:/sbin", NULL}; pid_t c; int st;
  if (posix_spawn(&c, "/bin/sh", NULL, NULL, argv, envp) == 0) waitpid(c, &st, 0);
}
static int hit(const char *op, const char *path, long long off, long long n) {       // the error to give, or 0
  init(); if (!path) return 0;
  if (calls && (!callsPath || strstr(path, callsPath))) { pthread_mutex_lock(&mx); fprintf(calls, "%s\t%lld\t%lld\t%s\n", op, off, n, path); fflush(calls); pthread_mutex_unlock(&mx); }
  hook(op, path); if (!nR) return 0;
  Rule *res = NULL; pthread_mutex_lock(&mx);
  for (int i = 0; i < nR && !res; i++) {
    Rule *x = &R[i]; if (strcmp(x->op, op)) continue;
    if (x->exact ? strcmp(path, x->path) != 0 : (x->path[0] && !strstr(path, x->path))) continue;
    if (x->ends[0]) { size_t a = strlen(path), b = strlen(x->ends); if (a < b || strcmp(path + a - b, x->ends)) continue; }
    if (x->to >= 0 && !(off < x->to && off + n > x->from)) continue;
    if (x->gate[0] && access(x->gate, F_OK) != 0) continue;
    x->seen++; if (x->seen <= x->skip) continue; if (x->count >= 0 && x->fired >= x->count) continue; x->fired++;
    if (x->trace) fprintf(stderr, "FAULT %s %s off=%lld n=%lld err=%d\n", op, path, off, n, x->err);
    res = x;
  }
  pthread_mutex_unlock(&mx);
  if (res && res->delay) { struct timespec ts = { res->delay / 1000, (res->delay % 1000) * 1000000L }; nanosleep(&ts, NULL); }
  return res ? res->err : 0;
}
static const char *fdpath(int fd, char *b) { int e = errno; const char *r = fcntl(fd, F_GETPATH, b) != 0 ? NULL : b; errno = e; return r; }
// ---- names
static char real_[2048][1024], shown[2048][1024]; static int nt; static const char *root;
static __attribute__((constructor)) void load(void) {
  root = getenv("NAME_ROOT"); const char *t = getenv("NAME_TABLE"); if (!root || !t) return;
  FILE *f = fopen(t, "r"); char l[3000];
  while (f && nt < 2048 && fgets(l, sizeof l, f)) { l[strcspn(l, "\n")] = 0; char *k = strchr(l, '\t'); if (!k) continue; *k = 0; strlcpy(real_[nt], l, 1024); strlcpy(shown[nt++], k + 1, 1024); }
  if (f) fclose(f);
}
static int under(const char *p) { return root && p && !strncmp(p, root, strlen(root)) && (p[strlen(root)] == '/' || !p[strlen(root)]); }
static const char *back(const char *p, char *out) {
  if (!under(p) || !nt) return p;
  size_t r = strlen(root); memcpy(out, p, r); size_t o = r; const char *s = p + r;
  while (*s == '/') {
    out[o++] = '/'; s++; size_t n = strcspn(s, "/"); int h = -1;
    for (int i = 0; i < nt; i++) if (strlen(shown[i]) == n && !memcmp(shown[i], s, n)) h = i;
    if (h >= 0) { strcpy(out + o, real_[h]); o += strlen(real_[h]); } else { memcpy(out + o, s, n); o += n; }
    s += n;
  }
  out[o] = 0; return out;
}
#define B char b_[16384]; const char *q = back(p, b_); (void)q
static int refused(const char *p) { const char *w = getenv("REFUSE"); if (w && p && !under(p) && strstr(p, w)) { errno = EILSEQ; return 1; } return 0; }
static DIR *dirs[256];
static DIR *my_opendir(const char *p) {
  B; int e = hit("opendir", p, 0, 1); if (e) { errno = e; return NULL; }
  DIR *d = opendir(q); if (d && under(p)) { pthread_mutex_lock(&mx); for (int i = 0; i < 256; i++) if (!dirs[i]) { dirs[i] = d; break; } pthread_mutex_unlock(&mx); } return d; }
INTERPOSE(my_opendir, opendir)
static int my_closedir(DIR *d) { pthread_mutex_lock(&mx); for (int i = 0; i < 256; i++) if (dirs[i] == d) dirs[i] = NULL; pthread_mutex_unlock(&mx); return closedir(d); }
INTERPOSE(my_closedir, closedir)
static struct dirent *my_readdir(DIR *d) {
  if (nR || calls) { char b[MAXPATHLEN]; int e = hit("readdir", fdpath(dirfd(d), b), 0, 1); if (e) { errno = e; return NULL; } }
  struct dirent *e = readdir(d); int mine = 0; if (nt) for (int i = 0; i < 256; i++) mine |= d && dirs[i] == d;
  if (e && mine) for (int i = 0; i < nt; i++) if (!strcmp(e->d_name, real_[i])) { static __thread struct dirent x; x = *e; strlcpy(x.d_name, shown[i], sizeof x.d_name); x.d_namlen = strlen(x.d_name); return &x; }
  return e; }
INTERPOSE(my_readdir, readdir)
static void dates(const char *p, struct stat *s) {
  const char *z = getenv("SIZE_PATH"); if (z && p && strstr(p, z) && !strstr(p, "exfatdoctor_partial") && !strstr(p, getenv("SIZE_NOT") ?: "//")) s->st_size = atoll(getenv("SIZE") ?: "0");
  const char *w = getenv("SHIFT_PATH"); if (w && p && strstr(p, w)) { s->st_mtimespec.tv_sec += atoll(getenv("SHIFT_M") ?: "0"); s->st_birthtimespec.tv_sec += atoll(getenv("SHIFT_B") ?: "0"); }
  w = getenv("DATE_PATH"); if (w && p && strstr(p, w)) { if (getenv("DATE_SEC")) { s->st_mtimespec.tv_sec = atoll(getenv("DATE_SEC")); s->st_mtimespec.tv_nsec = 0; } if (getenv("BDATE_SEC")) { s->st_birthtimespec.tv_sec = atoll(getenv("BDATE_SEC")); s->st_birthtimespec.tv_nsec = 0; } }
}
static int my_lstat(const char *p, struct stat *s) { B; int e = hit("lstat", p, 0, 1); if (e) { errno = e; return -1; } int r = lstat(q, s); if (r == 0) { int k = errno; dates(p, s); errno = k; } return r; }
INTERPOSE(my_lstat, lstat)
static int my_stat(const char *p, struct stat *s) { B; return stat(q, s); }
INTERPOSE(my_stat, stat)
static int my_fstat(int fd, struct stat *s) {
  char b[MAXPATHLEN]; const char *p = (nR || calls || getenv("SHIFT_PATH") || getenv("DATE_PATH") || getenv("SIZE_PATH") || getenv("HOOK_PATH")) ? fdpath(fd, b) : NULL;
  if (p) { int e = hit("fstat", p, 0, 1); if (e) { errno = e; return -1; } } int r = fstat(fd, s); if (r == 0 && p) dates(p, s); return r; }
INTERPOSE(my_fstat, fstat)
static int my_open(const char *p, int fl, ...) {
  mode_t mode = 0; if (fl & O_CREAT) { va_list a; va_start(a, fl); mode = (mode_t)va_arg(a, int); va_end(a); if (refused(p)) return -1; }
  B; int e = hit(fl & O_CREAT ? "create" : "open", p, 0, 1); if (e) { errno = e; return -1; } return open(q, fl, mode); }
INTERPOSE(my_open, open)
static int my_mkdir(const char *p, mode_t mo) { if (refused(p)) return -1; int e = hit("mkdir", p, 0, 1); if (e) { errno = e; return -1; } return mkdir(p, mo); }
INTERPOSE(my_mkdir, mkdir)
static ssize_t my_pread(int fd, void *buf, size_t n, off_t off) { char b[MAXPATHLEN]; int se = errno; int e = hit("pread", fdpath(fd, b), off, (long long)n); errno = se; if (e) { errno = e; return -1; } return pread(fd, buf, n, off); }
INTERPOSE(my_pread, pread)
static ssize_t my_pwrite(int fd, const void *buf, size_t n, off_t off) { char b[MAXPATHLEN]; int se = errno; int e = hit("pwrite", fdpath(fd, b), off, (long long)n); errno = se; if (e) { errno = e; return -1; } return pwrite(fd, buf, n, off); }
INTERPOSE(my_pwrite, pwrite)
static ssize_t my_write(int fd, const void *buf, size_t n) { if (fd > 2 && (nR || calls)) { char b[MAXPATHLEN]; int se = errno; int e = hit("write", fdpath(fd, b), 0, (long long)n); errno = se; if (e) { errno = e; return -1; } } return write(fd, buf, n); }
INTERPOSE(my_write, write)
static int my_rename(const char *a, const char *b) { int e = hit("rename", a, 0, 1); if (e) { errno = e; return -1; } return rename(a, b); }
INTERPOSE(my_rename, rename)
static int my_unlink(const char *a) { int e = hit("unlink", a, 0, 1); if (e) { errno = e; return -1; } return unlink(a); }
INTERPOSE(my_unlink, unlink)
static ssize_t my_getxattr(const char *p, const char *name, void *v, size_t sz, u_int32_t pos, int opt) { B; char t[2048]; snprintf(t, sizeof t, "%s#%s", p, name); int e = hit("getxattr", t, 0, 1); if (e) { errno = e; return -1; } return getxattr(q, name, v, sz, pos, opt); }
INTERPOSE(my_getxattr, getxattr)
static ssize_t my_listxattr(const char *p, char *names, size_t sz, int opt) { B; int e = hit("listxattr", p, 0, 1); if (e) { errno = e; return -1; } return listxattr(q, names, sz, opt); }
INTERPOSE(my_listxattr, listxattr)
static int my_setxattr(const char *p, const char *name, const void *v, size_t sz, u_int32_t pos, int opt) { char t[2048]; snprintf(t, sizeof t, "%s#%s", p, name); int e = hit("setxattr", t, 0, 1); if (e) { errno = e; return -1; } return setxattr(p, name, v, sz, pos, opt); }
INTERPOSE(my_setxattr, setxattr)
static int my_symlink(const char *a, const char *b) { int e = hit("symlink", b, 0, 1); if (e) { errno = e; return -1; } return symlink(a, b); }
INTERPOSE(my_symlink, symlink)
static ssize_t my_readlink(const char *p, char *o, size_t n) { B; int e = hit("readlink", p, 0, 1); if (e) { errno = e; return -1; } return readlink(q, o, n); }
INTERPOSE(my_readlink, readlink)
static int my_setattrlist(const char *p, void *a, void *b, size_t n, uint32_t o) { int e = hit("setattrlist", p, 0, 1); if (e) { errno = e; return -1; } return setattrlist(p, a, b, n, o); }
INTERPOSE(my_setattrlist, setattrlist)
static int my_getattrlist(const char *p, void *a, void *b, size_t n, uint32_t o) { int e = hit("getattrlist", p, 0, 1); if (e) { errno = e; return -1; } return getattrlist(p, a, b, n, o); }
INTERPOSE(my_getattrlist, getattrlist)
static int my_statfs(const char *p, struct statfs *s) { B; int e = hit("statfs", p, 0, 1); if (e) { errno = e; return -1; } int r = statfs(q, s);
  const char *w = getenv("FSTYPE_PATH"); if (r == 0 && w && !strncmp(p, w, strlen(w))) strlcpy(s->f_fstypename, getenv("FSTYPE_NAME"), sizeof s->f_fstypename); return r; }
INTERPOSE(my_statfs, statfs)
static void *my_mmap(void *a, size_t n, int pr, int fl, int fd, off_t off) { if (fd >= 0 && (nR || calls)) { char b[MAXPATHLEN]; int e = hit("mmap", fdpath(fd, b), off, (long long)n); if (e) { errno = e; return MAP_FAILED; } } return mmap(a, n, pr, fl, fd, off); }
INTERPOSE(my_mmap, mmap)
static int my_fsync(int fd) { char b[MAXPATHLEN]; int e = hit("fsync", fdpath(fd, b), 0, 1); if (e) { errno = e; return -1; } return fsync(fd); }
INTERPOSE(my_fsync, fsync)
static int my_ftruncate(int fd, off_t n) { char b[MAXPATHLEN]; int e = hit("ftruncate", fdpath(fd, b), n, 1); if (e) { errno = e; return -1; } return ftruncate(fd, n); }
INTERPOSE(my_ftruncate, ftruncate)
static int my_lchflags(const char *p, uint32_t f) { int e = hit("lchflags", p, 0, 1); if (e) { errno = e; return -1; } return lchflags(p, f); }
INTERPOSE(my_lchflags, lchflags)
static int my_chmod(const char *p, mode_t f) { int e = hit("chmod", p, 0, 1); if (e) { errno = e; return -1; } return chmod(p, f); }
INTERPOSE(my_chmod, chmod)
