// fx.c - fault injection for exfat-doctor 1.2.2 (DYLD_INSERT_LIBRARIES).  Extended from audit/swift-core/fault/fault.c.
//
// FX_ROOTS="src=/a/b;dst=/c/d;log=/e/f"    the trees whose calls are counted (the first that matches a path wins)
// FX="rule;rule;..."   rule = key=value,...
//    op=NAME          one of the calls below, or * for any
//    root=src|dst|log only calls on this tree
//    path=SUBSTR  ends=SUFFIX  npath=SUBSTR(must not be in it)  exact=PATH
//    from= to=        byte range (pread/pwrite: overlap)
//    nth=N            the N-th counted call on `root` (all calls on that root are counted, whatever op)
//    skip=K count=N   the first K matches pass, then N fire (default: all; with nth: 1)
//    err=E            return this errno instead of doing it (0: do it)
//    after=1          do it, then return the error all the same
//    short=N          pread: at most N bytes; pwrite/write: write only N bytes
//    zero=1           pread returns 0 (end of file); readdir: end of the folder without an error
//    hide=NAME        readdir: leave out this name
//    flip=1           pread: one bit wrong in what is returned; pwrite: one bit wrong in what is written
//    delay=MS   sig=S (send signal S to this process before the call)  sigafter=S
//    since= until=    seconds since the start of the process
//    gate=FILE        fires only while FILE exists;   touch=FILE  made when the rule fires for the first time
//    grow=N           statfs: N blocks more than there really are
//    cut=N            close: cut the file to N bytes (a delayed write that got lost), then return err
// FX_OUT="root=src,nth=N[,op=..,path=..],stale=S,gone=G,cached=0|1,olderr=E,statok=0|1;..."    the disk is pulled at that call:
//    for S seconds the root still answers statfs/stat/lstat/getattrlist; below it: cached=1 looks (stat, lists, open) work,
//    cached=0 they give EIO; reads give EIO.  Then for G seconds ENOENT for everything.  Then it is back; descriptors and
//    folder handles from before give `olderr` (default EIO) for ever.
// FX_LOG=FILE  what fired, and at exit the number of calls per root;  FX_TRACE=1 every call
//
// Guard, always on: no path below /Volumes/Expansion, /Volumes/LaCie_18TB, /Volumes/SSD 2TB is ever touched, no /dev/disk is opened.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <signal.h>
#include <time.h>
#include <pthread.h>
#include <libproc.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/attr.h>
#include <sys/xattr.h>
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/mman.h>
#include <sys/file.h>
#include <sys/resource.h>

#define HOOK(mine, theirs) __attribute__((used)) static const struct { const void *a; const void *b; } hook_##theirs \
    __attribute__((section("__DATA,__interpose"))) = { (const void *)&mine, (const void *)&theirs };

typedef struct {
    char op[24], root[8], path[512], ends[256], npath[256], exact[1024], hide[256], gate[512], touch[512];
    long long from, to, nth, skip, count, shortn, grow, cut;
    int err, after, zero, flip, delay, sig, sigafter;
    double since, until;
    long long seen, fired;
} Rule;
static Rule R[64]; static int nR;

typedef struct {
    char root[8], op[24], path[512];
    long long nth, skip, seen; double stale, gone; int cached, olderr, statok;
    double t0; int gen;
} Out;
static Out O[8]; static int nO; static int gen;           // gen: how often the disk was pulled

static struct { char name[8]; char path[1024]; size_t len; long long calls; } T[6]; static int nT;
static char logpath[1024]; static int trace;
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t once = PTHREAD_ONCE_INIT;
static double start;
static int fdgen[4096];
typedef struct { DIR *d; int gen; char path[1024]; } D;
static D dirs[64];

static double now(void) { return (double)clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) / 1e9; }
static void msleep(int ms) { if (ms > 0) { struct timespec t = { ms / 1000, (ms % 1000) * 1000000L }; while (nanosleep(&t, &t) != 0 && errno == EINTR) {} } }

static void note(const char *fmt, ...) {
    if (!logpath[0]) return;
    char b[3000]; int e = errno;
    int n = snprintf(b, sizeof b, "%8.3f ", now() - start);
    va_list ap; va_start(ap, fmt); n += vsnprintf(b + n, sizeof b - 2 - (size_t)n, fmt, ap); va_end(ap);
    if (n > (int)sizeof b - 2) n = (int)sizeof b - 2;
    b[n++] = '\n';
    int fd = open(logpath, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) { (void)!write(fd, b, (size_t)n); close(fd); }
    errno = e;
}

static void at_end(void) {
    for (int i = 0; i < nT; i++) note("calls %s %lld", T[i].name, T[i].calls);
    for (int i = 0; i < nR; i++) note("rule %d %s %s%s%s seen %lld fired %lld", i, R[i].op, R[i].root, R[i].path, R[i].ends, R[i].seen, R[i].fired);
    for (int i = 0; i < nO; i++) note("outage %d %s", i, O[i].t0 > 0 ? "happened" : "did not happen");
    struct rusage_info_v4 r; memset(&r, 0, sizeof r);
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&r) == 0) note("usage diskread=%llu diskwritten=%llu maxfootprint=%llu", r.ri_diskio_bytesread, r.ri_diskio_byteswritten, r.ri_lifetime_max_phys_footprint);
}

static void setup(void) {
    start = now();
    char *e, *s, *f, *it, *sr, *fr;
    if ((e = getenv("FX_LOG"))) strlcpy(logpath, e, sizeof logpath);
    trace = getenv("FX_TRACE") != NULL;
    if ((e = getenv("FX_ROOTS"))) {
        s = strdup(e);
        for (it = strtok_r(s, ";", &sr); it && nT < 6; it = strtok_r(NULL, ";", &sr)) {
            char *q = strchr(it, '='); if (!q) continue; *q = 0;
            strlcpy(T[nT].name, it, sizeof T[nT].name); strlcpy(T[nT].path, q + 1, sizeof T[nT].path); T[nT].len = strlen(q + 1); nT++;
        }
    }
    if ((e = getenv("FX"))) {
        s = strdup(e);
        for (it = strtok_r(s, ";", &sr); it && nR < 64; it = strtok_r(NULL, ";", &sr)) {
            Rule x; memset(&x, 0, sizeof x); x.to = -1; x.err = EIO; x.count = -2; x.shortn = -1; x.until = -1; x.cut = -1; strcpy(x.op, "*");
            for (f = strtok_r(it, ",", &fr); f; f = strtok_r(NULL, ",", &fr)) {
                char *v = strchr(f, '='); if (!v) continue; *v++ = 0;
#define S(k) else if (!strcmp(f, #k)) strlcpy(x.k, v, sizeof x.k)
#define N(k) else if (!strcmp(f, #k)) x.k = atoll(v)
#define I(k) else if (!strcmp(f, #k)) x.k = atoi(v)
                if (0) {} S(op); S(root); S(path); S(ends); S(npath); S(exact); S(hide); S(gate); S(touch);
                N(from); N(to); N(nth); N(skip); N(count); N(grow); N(cut); I(err); I(after); I(zero); I(flip); I(delay); I(sig); I(sigafter);
                else if (!strcmp(f, "short")) x.shortn = atoll(v);
                else if (!strcmp(f, "since")) x.since = atof(v); else if (!strcmp(f, "until")) x.until = atof(v);
                else { fprintf(stderr, "fx: what is %s?\n", f); _exit(99); }
            }
            if (x.count == -2) x.count = x.nth ? 1 : -1;
            R[nR++] = x;
        }
    }
    if ((e = getenv("FX_OUT"))) {
        s = strdup(e);
        for (it = strtok_r(s, ";", &sr); it && nO < 8; it = strtok_r(NULL, ";", &sr)) {
            Out x; memset(&x, 0, sizeof x); x.stale = 1.5; x.gone = 3; x.olderr = EIO; strcpy(x.root, "src"); strcpy(x.op, "*");
            for (f = strtok_r(it, ",", &fr); f; f = strtok_r(NULL, ",", &fr)) {
                char *v = strchr(f, '='); if (!v) continue; *v++ = 0;
                if (0) {} S(root); S(op); S(path); N(nth); N(skip); I(cached); I(olderr); I(statok);
                else if (!strcmp(f, "stale")) x.stale = atof(v); else if (!strcmp(f, "gone")) x.gone = atof(v);
                else { fprintf(stderr, "fx: what is %s?\n", f); _exit(99); }
            }
            O[nO++] = x;
        }
    }
    if (logpath[0]) atexit(at_end);
}
static volatile int ready;
static char fakeroot[8], faketype[16]; static int fakemount;
static void setup_fake(void) {
    char *e = getenv("FX_FAKE"), *f, *fr; if (!e) return; e = strdup(e);
    for (f = strtok_r(e, ",", &fr); f; f = strtok_r(NULL, ",", &fr)) {
        char *v = strchr(f, '='); if (!v) continue; *v++ = 0;
        if (!strcmp(f, "root")) strlcpy(fakeroot, v, sizeof fakeroot);
        else if (!strcmp(f, "fstype")) strlcpy(faketype, v, sizeof faketype);
        else if (!strcmp(f, "mount")) fakemount = atoi(v);
        else { fprintf(stderr, "fx: what is %s?\n", f); _exit(99); }
    }
}
static void init(void) { }
__attribute__((constructor)) static void ctor(void) { pthread_once(&once, setup); setup_fake(); ready = 1; }

static int guarded(const char *p) {
    if (!p) return 0;
    const char *g[] = { "/Volumes/Expansion", "/Volumes/LaCie_18TB", "/Volumes/SSD 2TB" };
    for (int i = 0; i < 3; i++) { size_t n = strlen(g[i]); if (!strncmp(p, g[i], n) && (p[n] == 0 || p[n] == '/')) { note("GUARD %s", p); return 1; } }
    return 0;
}

static int ends_with(const char *s, const char *e) { size_t a = strlen(s), b = strlen(e); return a >= b && !strcmp(s + a - b, e); }

static int tree(const char *path) {
    for (int i = 0; i < nT; i++) if (!strncmp(path, T[i].path, T[i].len) && (path[T[i].len] == 0 || path[T[i].len] == '/')) return i;
    return -1;
}

typedef struct { int err; Rule *r; } Act;
enum { LOOK = 1, LIST = 2, READ = 4, STATFS = 8, ONFD = 16 };

// What is to become of this call?  `g`: the generation in which the descriptor (or folder handle) was opened, -1 for a path.
static Act hit(const char *op, const char *path, long long off, long long n, int kind, int g) {
    Act a = { 0, NULL };
    if (!ready || !path) return a;
    if (guarded(path)) { a.err = ENOENT; return a; }
    int t = tree(path); long long idx = 0;
    pthread_mutex_lock(&mu);
    if (t >= 0) idx = ++T[t].calls;
    double el = now() - start;
    // the disk is pulled?
    for (int i = 0; i < nO; i++) {
        Out *x = &O[i];
        if (x->t0 == 0 && t >= 0 && !strcmp(T[t].name, x->root) && (!strcmp(x->op, "*") || !strcmp(x->op, op)) && (!x->path[0] || strstr(path, x->path)) && (!x->nth || idx >= x->nth)
            && ++x->seen > x->skip) {
            x->t0 = now(); x->gen = ++gen; note("PULLED %s at call %lld: %s %s", x->root, idx, op, path);
        }
    }
    for (int i = 0; i < nO; i++) {
        Out *x = &O[i];
        if (x->t0 == 0 || t < 0 || strcmp(T[t].name, x->root)) continue;
        double d = now() - x->t0; int top = path[T[t].len] == 0;
        if (d >= x->stale + x->gone) { if (g >= 0 && g < x->gen) a.err = x->olderr; continue; }
        if (d < x->stale) {
            if (kind & READ) a.err = EIO;
            else if (top && !(kind & LIST)) a.err = 0;
            else if (kind & STATFS) a.err = 0;
            else a.err = x->cached ? 0 : EIO;
        } else a.err = (kind & ONFD) ? x->olderr : ENOENT;
    }
    Rule *hitr = NULL;
    for (int i = 0; i < nR && !hitr; i++) {
        Rule *x = &R[i];
        if (strcmp(x->op, "*") && strcmp(x->op, op)) continue;
        if (x->root[0] && (t < 0 || strcmp(T[t].name, x->root))) continue;
        if (x->path[0] && !strstr(path, x->path)) continue;
        if (x->ends[0] && !ends_with(path, x->ends)) continue;
        if (x->npath[0] && strstr(path, x->npath)) continue;
        if (x->exact[0] && strcmp(path, x->exact)) continue;
        if (x->to >= 0 && !(off < x->to && off + n > x->from)) continue;
        if (el < x->since || (x->until >= 0 && el > x->until)) continue;
        if (x->gate[0] && access(x->gate, F_OK) != 0) continue;
        x->seen++;
        if (x->nth) { if (idx < x->nth) continue; }
        else if (x->seen <= x->skip) continue;
        if (x->count >= 0 && x->fired >= x->count) continue;
        x->fired++;
        hitr = x;
        if (x->touch[0] && x->fired == 1) { int fd = open(x->touch, O_WRONLY | O_CREAT, 0644); if (fd >= 0) close(fd); }
        if (x->fired <= 20) note("FIRED rule %d at call %lld: %s %s off=%lld n=%lld err=%d", i, idx, op, path, off, n, x->err);
    }
    if (trace) note("%s %lld %s %s %lld %lld%s", t >= 0 ? T[t].name : "-", idx, op, path, off, n, a.err || hitr ? " *" : "");
    pthread_mutex_unlock(&mu);
    if (hitr) {
        a.r = hitr;
        msleep(hitr->delay);
        if (hitr->sig) { kill(getpid(), hitr->sig); if (hitr->sig == SIGKILL) pause(); }
        if (!a.err && !hitr->after && hitr->shortn < 0 && !hitr->zero && !hitr->flip && !hitr->hide[0] && !hitr->grow && hitr->cut < 0) a.err = hitr->err;
    }
    return a;
}

// after the call: the error of a rule with after=1, or a signal
static int late(Act a) {
    if (!a.r) return 0;
    if (a.r->sigafter) { kill(getpid(), a.r->sigafter); if (a.r->sigafter == SIGKILL) pause(); }
    return a.r->after ? a.r->err : 0;
}
#define GIVE(bad) if (a.err) { errno = a.err; return bad; }
#define LATE(ok, bad) if (ok) { int e_ = late(a); if (e_) { errno = e_; return bad; } }

static const char *fdpath(int fd, char *b) { if (!ready) return NULL; int e = errno; if (fd < 0 || fcntl(fd, F_GETPATH, b) != 0) { errno = e; return NULL; } errno = e; return b; }
static int fg(int fd) { return fd >= 0 && fd < 4096 ? fdgen[fd] : 0; }

static int x_open(const char *path, int flags, ...) {
    mode_t mode = 0; if (flags & O_CREAT) { va_list ap; va_start(ap, flags); mode = (mode_t)va_arg(ap, int); va_end(ap); }
    if (!strncmp(path, "/dev/disk", 9) || !strncmp(path, "/dev/rdisk", 10)) { note("GUARD open %s", path); errno = EACCES; return -1; }
    Act a = hit("open", path, 0, 0, LOOK, -1); GIVE(-1)
    int fd = open(path, flags, mode); int e = errno;
    if (fd >= 0 && fd < 4096) fdgen[fd] = gen;
    if (fd >= 0) { int l = late(a); if (l) { close(fd); errno = l; return -1; } }
    errno = e; return fd;
}
HOOK(x_open, open)

static int x_close(int fd) {
    char b[MAXPATHLEN];
    if (ready && (nR || trace)) {
        const char *p = fd > 2 ? fdpath(fd, b) : NULL;
        if (p && tree(p) >= 0) {
            Act a = hit("close", p, 0, 0, ONFD, -1);
            if (a.r && a.r->cut >= 0) { ftruncate(fd, a.r->cut); }
            int r = close(fd); if (a.r && a.r->err) { errno = a.r->err; return -1; } return r;
        }
    }
    return close(fd);
}
HOOK(x_close, close)

static ssize_t x_pread(int fd, void *buf, size_t n, off_t off) {
    char b[MAXPATHLEN]; const char *p = fdpath(fd, b); Act a = hit("pread", p, off, (long long)n, READ | ONFD, fg(fd)); GIVE(-1)
    if (a.r && a.r->zero) return 0;
    if (a.r && a.r->shortn >= 0 && (size_t)a.r->shortn < n) n = (size_t)a.r->shortn;
    ssize_t r = pread(fd, buf, n, off);
    if (r > 0 && a.r && a.r->flip) ((unsigned char *)buf)[r / 2] ^= 0x10;
    LATE(r >= 0, -1)
    return r;
}
HOOK(x_pread, pread)

static ssize_t x_pwrite(int fd, const void *buf, size_t n, off_t off) {
    char b[MAXPATHLEN]; const char *p = fdpath(fd, b); Act a = hit("pwrite", p, off, (long long)n, READ | ONFD, fg(fd)); GIVE(-1)
    if (a.r && a.r->zero) return 0;
    if (a.r && a.r->shortn >= 0 && (size_t)a.r->shortn < n) n = (size_t)a.r->shortn;
    if (n > 0 && a.r && a.r->flip) { unsigned char *c = malloc(n); memcpy(c, buf, n); c[n / 2] ^= 0x10; ssize_t r = pwrite(fd, c, n, off); free(c); return r; }
    ssize_t r = pwrite(fd, buf, n, off); LATE(r >= 0, -1) return r;
}
HOOK(x_pwrite, pwrite)

static ssize_t x_write(int fd, const void *buf, size_t n) {
    char b[MAXPATHLEN]; const char *p = fd > 2 ? fdpath(fd, b) : NULL;
    if (!p || tree(p) < 0) return write(fd, buf, n);
    Act a = hit("write", p, 0, (long long)n, READ | ONFD, fg(fd)); GIVE(-1)
    if (a.r && a.r->shortn >= 0 && (size_t)a.r->shortn < n) n = (size_t)a.r->shortn;
    ssize_t r = write(fd, buf, n); LATE(r >= 0, -1) return r;
}
HOOK(x_write, write)

static int x_lstat(const char *path, struct stat *st) { Act a = hit("lstat", path, 0, 0, LOOK, -1); GIVE(-1) int r = lstat(path, st); LATE(r == 0, -1) return r; }
HOOK(x_lstat, lstat)
static int x_stat(const char *path, struct stat *st) { Act a = hit("stat", path, 0, 0, LOOK, -1); GIVE(-1) int r = stat(path, st); LATE(r == 0, -1) return r; }
HOOK(x_stat, stat)
static int x_fstat(int fd, struct stat *st) {
    char b[MAXPATHLEN]; const char *p = fd > 2 ? fdpath(fd, b) : NULL;
    if (!p || tree(p) < 0) return fstat(fd, st);
    Act a = hit("fstat", p, 0, 0, LOOK | ONFD, fg(fd)); GIVE(-1) int r = fstat(fd, st); LATE(r == 0, -1) return r;
}
HOOK(x_fstat, fstat)

static DIR *x_opendir(const char *path) {
    Act a = hit("opendir", path, 0, 0, LIST, -1); GIVE(NULL)
    DIR *d = opendir(path); int e = errno;
    if (d && ready) { pthread_mutex_lock(&mu); for (int i = 0; i < 64; i++) if (!dirs[i].d) { dirs[i].d = d; dirs[i].gen = gen; strlcpy(dirs[i].path, path, sizeof dirs[i].path); break; } pthread_mutex_unlock(&mu); }
    errno = e; return d;
}
HOOK(x_opendir, opendir)

static struct dirent *x_readdir(DIR *d) {
    char path[1024]; int g = 0, known = 0;
    if (!ready) return readdir(d);
    pthread_mutex_lock(&mu); for (int i = 0; i < 64; i++) if (dirs[i].d == d) { known = 1; g = dirs[i].gen; strlcpy(path, dirs[i].path, sizeof path); break; } pthread_mutex_unlock(&mu);
    if (!known) return readdir(d);
    Act a = hit("readdir", path, 0, 0, LIST | ONFD, g); GIVE(NULL)
    if (a.r && a.r->zero) { errno = 0; return NULL; }
    struct dirent *e = readdir(d);
    while (e && a.r && a.r->hide[0] && !strcmp(e->d_name, a.r->hide)) { note("HIDDEN %s/%s", path, e->d_name); e = readdir(d); }
    return e;
}
HOOK(x_readdir, readdir)

static int x_closedir(DIR *d) { if (!ready) return closedir(d); pthread_mutex_lock(&mu); for (int i = 0; i < 64; i++) if (dirs[i].d == d) dirs[i].d = NULL; pthread_mutex_unlock(&mu); return closedir(d); }
HOOK(x_closedir, closedir)

static int x_statfs(const char *path, struct statfs *s) {
    Act a = hit("statfs", path, 0, 0, STATFS, -1); GIVE(-1)
    int r = statfs(path, s); if (r == 0 && a.r && a.r->grow) s->f_blocks += (uint64_t)a.r->grow;
    if (r == 0 && fakeroot[0]) { int t = tree(path); if (t >= 0 && !strcmp(T[t].name, fakeroot)) {
        if (faketype[0]) strlcpy(s->f_fstypename, faketype, sizeof s->f_fstypename);
        if (fakemount) strlcpy(s->f_mntonname, T[t].path, sizeof s->f_mntonname); } }
    LATE(r == 0, -1) return r;
}
HOOK(x_statfs, statfs)

static int x_getattrlist(const char *path, void *al, void *buf, size_t sz, unsigned int opt) { Act a = hit("getattrlist", path, 0, 0, STATFS, -1); GIVE(-1)
    struct statfs real; const char *q = path;
    if (fakemount && al && ((struct attrlist *)al)->volattr) { int t = tree(path); if (t >= 0 && path[T[t].len] == 0 && !strcmp(T[t].name, fakeroot) && statfs(path, &real) == 0) q = real.f_mntonname; }
    int r = getattrlist(q, al, buf, sz, opt); LATE(r == 0, -1) return r; }
HOOK(x_getattrlist, getattrlist)
static int x_setattrlist(const char *path, void *al, void *buf, size_t sz, unsigned int opt) { Act a = hit("setattrlist", path, 0, 0, LOOK, -1); GIVE(-1) int r = setattrlist(path, al, buf, sz, opt); LATE(r == 0, -1) return r; }
HOOK(x_setattrlist, setattrlist)
static ssize_t x_getxattr(const char *path, const char *name, void *v, size_t sz, u_int32_t pos, int opt) { Act a = hit("getxattr", path, 0, 0, READ, -1); GIVE(-1) ssize_t r = getxattr(path, name, v, sz, pos, opt); LATE(r >= 0, -1) return r; }
HOOK(x_getxattr, getxattr)
static ssize_t x_listxattr(const char *path, char *names, size_t sz, int opt) { Act a = hit("listxattr", path, 0, 0, READ, -1); GIVE(-1) ssize_t r = listxattr(path, names, sz, opt); LATE(r >= 0, -1) return r; }
HOOK(x_listxattr, listxattr)
static int x_setxattr(const char *path, const char *name, const void *v, size_t sz, u_int32_t pos, int opt) { Act a = hit("setxattr", path, 0, 0, LOOK, -1); GIVE(-1) int r = setxattr(path, name, v, sz, pos, opt); LATE(r == 0, -1) return r; }
HOOK(x_setxattr, setxattr)
static ssize_t x_readlink(const char *path, char *buf, size_t n) { Act a = hit("readlink", path, 0, 0, LOOK, -1); GIVE(-1) ssize_t r = readlink(path, buf, n); LATE(r >= 0, -1) return r; }
HOOK(x_readlink, readlink)
static int x_symlink(const char *to, const char *path) { Act a = hit("symlink", path, 0, 0, LOOK, -1); GIVE(-1) int r = symlink(to, path); LATE(r == 0, -1) return r; }
HOOK(x_symlink, symlink)
static int x_mkdir(const char *path, mode_t m) { Act a = hit("mkdir", path, 0, 0, LOOK, -1); GIVE(-1) int r = mkdir(path, m); LATE(r == 0, -1) return r; }
HOOK(x_mkdir, mkdir)
static int x_rename(const char *from, const char *to) { Act a = hit("rename", from, 0, 0, LOOK, -1); GIVE(-1) int r = rename(from, to); LATE(r == 0, -1) return r; }
HOOK(x_rename, rename)
static int x_renamex(const char *from, const char *to, unsigned int f) { Act a = hit("rename", from, 0, 0, LOOK, -1); GIVE(-1) int r = renamex_np(from, to, f); LATE(r == 0, -1) return r; }
HOOK(x_renamex, renamex_np)
static int x_unlink(const char *path) { Act a = hit("unlink", path, 0, 0, LOOK, -1); GIVE(-1) int r = unlink(path); LATE(r == 0, -1) return r; }
HOOK(x_unlink, unlink)
static int x_ftruncate(int fd, off_t n) { char b[MAXPATHLEN]; Act a = hit("ftruncate", fdpath(fd, b), 0, n, READ | ONFD, fg(fd)); GIVE(-1) int r = ftruncate(fd, n); LATE(r == 0, -1) return r; }
HOOK(x_ftruncate, ftruncate)
static int x_fsync(int fd) { char b[MAXPATHLEN]; Act a = hit("fsync", fdpath(fd, b), 0, 0, READ | ONFD, fg(fd)); GIVE(-1) int r = fsync(fd); LATE(r == 0, -1) return r; }
HOOK(x_fsync, fsync)
static int x_chmod(const char *path, mode_t m) { Act a = hit("chmod", path, 0, 0, LOOK, -1); GIVE(-1) int r = chmod(path, m); LATE(r == 0, -1) return r; }
HOOK(x_chmod, chmod)
static int x_lchflags(const char *path, unsigned int f) { Act a = hit("lchflags", path, 0, 0, LOOK, -1); GIVE(-1) int r = lchflags(path, f); LATE(r == 0, -1) return r; }
HOOK(x_lchflags, lchflags)
static int x_syncvol(const char *path, int flags) { Act a = hit("syncvol", path, 0, 0, READ, -1); GIVE(-1) if (getenv("FX_REALSYNC")) return sync_volume_np(path, flags); return 0; }
HOOK(x_syncvol, sync_volume_np)
static void x_sync(void) { note("sync() called (not done)"); }
HOOK(x_sync, sync)
static int x_flock(int fd, int op) { char b[MAXPATHLEN]; Act a = hit("flock", fdpath(fd, b), 0, 0, ONFD, -1); GIVE(-1) return flock(fd, op); }
HOOK(x_flock, flock)
static void *x_mmap(void *addr, size_t n, int prot, int flags, int fd, off_t off) {
    char b[MAXPATHLEN]; const char *p = fd > 2 ? fdpath(fd, b) : NULL;
    if (!p || tree(p) < 0) return mmap(addr, n, prot, flags, fd, off);
    Act a = hit("mmap", p, off, (long long)n, LOOK | ONFD, fg(fd)); GIVE(MAP_FAILED) return mmap(addr, n, prot, flags, fd, off);
}
HOOK(x_mmap, mmap)
static int x_msync(void *addr, size_t n, int flags) { Act a = hit("msync", "msync", 0, (long long)n, LOOK, -1); GIVE(-1) return msync(addr, n, flags); }
HOOK(x_msync, msync)
