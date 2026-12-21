// Test library (DYLD_INSERT_LIBRARIES, only for programs built in this folder): disks that are not there.
// VM_TABLE=file, one line per disk that is plugged in, read again at every call:
//   mount point <TAB> /dev/diskNs1 <TAB> image (*.vimg) <TAB> UUID <TAB> format <TAB> bytes <TAB> bytes free <TAB> its name
// For a path in such a mount point statfs/getattrlist answer as for a disk of its own; getmntinfo lists it; /dev/diskNs1
// can be looked at, and /dev/rdiskNs1 opens the image, which reads as the huge disk that it describes.  (A disk that copies
// go to has "-" for its image.)  Of the disks that are really plugged in only the one that the tests lie on is listed.
// VM_FAULTS=file, read again at every call, lines:
//   refuse <errno> PATH        lstat/stat/opendir of PATH and what is below it fail
//   raw <errno> OFFSET LENGTH  reads of an image that touch these bytes fail
//   dead <errno> N             after N more reads of an image by one process every further one fails
//   rawslow MS                 every read of an image takes this long
//   bad TEXT OFFSET LENGTH     reads of files whose path contains TEXT fail with EIO where they touch these bytes
//   flip TEXT                  reads of files whose path contains TEXT come back with one changed byte
//   slow TEXT MS               reads of files whose path contains TEXT take this long
//   full TEXT                  writing to files whose path contains TEXT fails: the disk is full
//   gone TEXT                  reading and writing files whose path contains TEXT fails: their disk was pulled out
//   locked                     the app itself may not read the raw devices: it has to ask for the password
//   nolist <errno> PATH        opendir of PATH and what is below it fails, lstat/stat do not
//   nolist1 <errno> PATH       the same, but only of PATH itself
//   hang MS PATH               asking how much is free on the disk at PATH, or whether a file is there, takes this long
//   lazy MS PATH               lstat of PATH and of what is below it takes this long
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <spawn.h>
#include <stdlib.h>
#include <string.h>
#include <sys/attr.h>
#include <sys/mount.h>
#include <sys/param.h>
#include <sys/stat.h>
#include <unistd.h>

#define INTERPOSE(new, old) __attribute__((used)) static struct { const void *n; const void *o; } _ip_##old \
    __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&new, (const void *)(unsigned long)&old };

static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;

// ---- small files, read again when they change
typedef struct { const char *env; struct timespec when; off_t size; char *text; } Small;
static Small table = { "VM_TABLE" }, faults = { "VM_FAULTS" };

// a private copy of the text (the caller frees it)
static char *text(Small *s) {
    const char *f = getenv(s->env);
    if (!f || !*f) return strdup("");
    pthread_mutex_lock(&mu);
    struct stat st;
    if (stat(f, &st) != 0) { free(s->text); s->text = NULL; s->size = -1; }
    else if (!s->text || st.st_size != s->size || memcmp(&st.st_mtimespec, &s->when, sizeof s->when)) {
        FILE *h = fopen(f, "r");
        free(s->text); s->text = calloc(1, st.st_size + 1);
        if (h) { fread(s->text, 1, st.st_size, h); fclose(h); }
        s->size = st.st_size; s->when = st.st_mtimespec;
    }
    char *r = strdup(s->text ? s->text : "");
    pthread_mutex_unlock(&mu);
    return r;
}

typedef struct { char mount[MAXPATHLEN], node[64], image[MAXPATHLEN], uuid[64], fs[16], name[256]; uint64_t total, avail; } Disk;

static int parse(char *l, Disk *d) {
    char *c[8]; int n = 0;
    while (n < 8 && l) { c[n++] = strsep(&l, "\t"); }
    if (n < 8) return 0;
    strlcpy(d->mount, c[0], sizeof d->mount); strlcpy(d->node, c[1], sizeof d->node); strlcpy(d->image, c[2], sizeof d->image);
    strlcpy(d->uuid, c[3], sizeof d->uuid); strlcpy(d->fs, c[4], sizeof d->fs);
    d->total = strtoull(c[5], NULL, 10); d->avail = strtoull(c[6], NULL, 10);
    strlcpy(d->name, c[7], sizeof d->name);
    return 1;
}

static int inside(const char *path, const char *top) {
    size_t n = strlen(top);
    return strncmp(path, top, n) == 0 && (path[n] == 0 || path[n] == '/');
}

// kind 0: the disk that `key` is on; 1: the disk with this device node (or its raw node)
static int findDisk(const char *key, int kind, Disk *d) {
    char *t = text(&table), *p = t, *l; int ok = 0;
    while (!ok && (l = strsep(&p, "\n"))) {
        if (!*l || !parse(l, d)) continue;
        if (kind == 0) ok = inside(key, d->mount);
        else ok = strcmp(key, d->node) == 0 || (strncmp(key, "/dev/r", 6) == 0 && strcmp(key + 6, d->node + 5) == 0);
    }
    free(t);
    return ok;
}

// Tests on the Mac's own disk go there by its link among the other disks, as if it was one of them: the app knows only disks that are in
// /Volumes.  So that link must not be resolved.
static const char own[] = "/Volumes/Macintosh HD";
static const char *lead(const char *p) { const char *here = getenv("VM_TABLE"); return here && inside(here, own) && !inside(p, own) ? own : ""; }

static int placeOf(int fd, char *path) {
    char p[MAXPATHLEN];
    if (fcntl(fd, F_GETPATH, p) != 0) return -1;
    snprintf(path, MAXPATHLEN, "%s%s", lead(p), p);
    return 0;
}

static char *my_realpath(const char *p, char *to) {
    char *r = realpath(p, NULL), *s = NULL;
    if (!r) return NULL;
    asprintf(&s, "%s%s", inside(p, own) ? lead(r) : "", r);
    free(r);
    if (!to) return s;
    strlcpy(to, s, MAXPATHLEN);
    free(s);
    return to;
}
INTERPOSE(my_realpath, realpath)

static void fill(struct statfs *s, const Disk *d) {
    s->f_bsize = 262144;
    s->f_blocks = d->total / s->f_bsize; s->f_bavail = s->f_bfree = d->avail / s->f_bsize;
    s->f_flags |= MNT_NODEV | MNT_NOSUID; s->f_flags &= ~MNT_RDONLY;
    strlcpy(s->f_mntonname, d->mount, sizeof s->f_mntonname);
    strlcpy(s->f_mntfromname, d->node, sizeof s->f_mntfromname);
    strlcpy(s->f_fstypename, d->fs, sizeof s->f_fstypename);
}

static void hang(const char *path) {
    char *t = text(&faults), *p = t, *l; int ms = 0, at;
    while ((l = strsep(&p, "\n"))) { int m; at = 0; if (sscanf(l, "hang %d %n", &m, &at) == 1 && at && inside(path, l + at)) ms = m; }
    free(t);
    if (ms) usleep(ms * 1000);
}

static void lazy(const char *path) {
    char *t = text(&faults), *p = t, *l; int ms = 0, at;
    while ((l = strsep(&p, "\n"))) { int m; at = 0; if (sscanf(l, "lazy %d %n", &m, &at) == 1 && at && inside(path, l + at)) ms = m; }
    free(t);
    if (ms) usleep(ms * 1000);
}

static int my_statfs(const char *p, struct statfs *s) {
    hang(p);
    int r = statfs(p, s);
    Disk d;
    if (r == 0 && findDisk(p, 0, &d)) fill(s, &d);
    else if (r == 0 && inside(p, own)) strlcpy(s->f_mntonname, own, sizeof s->f_mntonname);
    return r;
}
INTERPOSE(my_statfs, statfs)

// the disks that are there, without the ones that have nothing to do with the tests
static int listed(struct statfs *to, const struct statfs *real, int n) {
    const char *here = getenv("VM_TABLE"); int k = 0;
    for (int i = 0; i < n; i++)
        if (strncmp(real[i].f_mntonname, "/Volumes/", 9) || (here && inside(here, real[i].f_mntonname))) {
            to[k] = real[i];
            if (here && inside(here, own) && strcmp(real[i].f_mntonname, "/System/Volumes/Data") == 0) strlcpy(to[k].f_mntonname, own, sizeof to[k].f_mntonname);
            k++;
        }
    char *t = text(&table), *p = t, *l; Disk d;
    while ((l = strsep(&p, "\n"))) if (*l && parse(l, &d)) { struct stat st; if (stat(d.mount, &st) == 0) { to[k] = real[0]; fill(&to[k++], &d); } }
    free(t);
    return k;
}

static int my_getmntinfo_r_np(struct statfs **out, int flags) {
    struct statfs *real, *list;
    int n = getmntinfo_r_np(&real, flags);
    if (n <= 0) return n;
    list = malloc((n + 16) * sizeof *list);
    n = listed(list, real, n);
    free(real);
    *out = list;
    return n;
}
INTERPOSE(my_getmntinfo_r_np, getmntinfo_r_np)

static int my_getattrlist(const char *p, void *al, void *buf, size_t size, uint32_t opt) {
    struct attrlist *a = al; Disk d;
    if (a->volattr & ATTR_VOL_UUID && findDisk(p, 0, &d)) {
        uint32_t len = 20; memset(buf, 0, size); memcpy(buf, &len, 4);
        const char *u = d.uuid; uint8_t *o = (uint8_t *)buf + 4;
        for (int i = 0; i < 16 && *u; i++) { while (*u == '-') u++; unsigned x = 0; sscanf(u, "%2x", &x); o[i] = x; u += 2; }
        return 0;
    }
    if (a->volattr & ATTR_VOL_NAME && findDisk(p, 0, &d) && size >= 12 + MAXPATHLEN / 4) {
        uint32_t n = strlen(d.name) + 1, len = 12 + n; int32_t at = 8;
        memset(buf, 0, size); memcpy(buf, &len, 4); memcpy((char *)buf + 4, &at, 4); memcpy((char *)buf + 8, &n, 4); memcpy((char *)buf + 12, d.name, n);
        return 0;
    }
    return getattrlist(p, al, buf, size, opt);
}
INTERPOSE(my_getattrlist, getattrlist)

// ---- faults
static int refused(const char *path) {
    char *t = text(&faults), *p = t, *l; int e = 0;
    while (!e && (l = strsep(&p, "\n"))) {
        int code, at = 0;
        if (sscanf(l, "refuse %d %n", &code, &at) == 1 && at && inside(path, l + at)) e = code;
    }
    free(t);
    return e;
}
static int touches(uint64_t o, uint64_t l, uint64_t at, uint64_t n) { return at < o + l && at + n > o; }

static int my_lstat(const char *p, struct stat *s) {
    Disk d; int e;
    if (strncmp(p, "/dev/disk", 9) == 0 && findDisk(p, 1, &d)) return lstat("/dev/null", s);
    if ((e = refused(p))) { errno = e; return -1; }
    lazy(p);
    return lstat(p, s);
}
INTERPOSE(my_lstat, lstat)
static int my_stat(const char *p, struct stat *s) { hang(p); int e = refused(p); if (e) { errno = e; return -1; } return stat(p, s); }
INTERPOSE(my_stat, stat)
static int nolist(const char *path) {
    char *t = text(&faults), *p = t, *l; int e = 0;
    while (!e && (l = strsep(&p, "\n"))) {
        int code, at = 0;
        if (sscanf(l, "nolist %d %n", &code, &at) == 1 && at && inside(path, l + at)) e = code;
        at = 0;
        if (sscanf(l, "nolist1 %d %n", &code, &at) == 1 && at && strcmp(path, l + at) == 0) e = code;
    }
    free(t);
    return e;
}
static DIR *my_opendir(const char *p) { int e = refused(p); if (!e) e = nolist(p); if (e) { errno = e; return NULL; } return opendir(p); }
INTERPOSE(my_opendir, opendir)

static int my_open(const char *p, int flags, ...) {
    mode_t m = 0; if (flags & O_CREAT) { va_list v; va_start(v, flags); m = va_arg(v, int); va_end(v); }
    Disk d; int e;
    if (strncmp(p, "/dev/rdisk", 10) == 0 && findDisk(p, 1, &d)) return open(d.image, flags, m);
    if ((e = refused(p))) { errno = e; return -1; }
    return open(p, flags, m);
}
INTERPOSE(my_open, open)
static int my_access(const char *p, int how) {
    hang(p);
    Disk d;
    if (strncmp(p, "/dev/rdisk", 10) == 0 && findDisk(p, 1, &d)) {
        char *t = text(&faults); int locked = strstr(t, "locked") != NULL;
        free(t);
        if (locked) { errno = EACCES; return -1; }
        return access(d.image, how);
    }
    return access(p, how);
}
INTERPOSE(my_access, access)

// the program that asks for an administrator's password is never started by a test
static int my_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *fa, const posix_spawnattr_t *at, char *const argv[], char *const env[]) {
    if (strstr(path, "osascript") && strncmp(path, "/usr/bin", 8) == 0) { fprintf(stderr, "!! osascript was to be started\n"); return EPERM; }
    return posix_spawn(pid, path, fa, at, argv, env);
}
INTERPOSE(my_spawn, posix_spawn)

// ---- the images
typedef struct { uint64_t v, len, f; } Seg;
static struct { char path[MAXPATHLEN]; uint64_t size; uint32_t n; Seg *seg; } disk;
static int reads = 0;

static int load(int fd, const char *path) {
    if (strcmp(disk.path, path) == 0) return 0;
    struct { char magic[8]; uint32_t n, pad; uint64_t size; } h;
    if (pread(fd, &h, sizeof h, 0) != sizeof h || memcmp(h.magic, "VIMG0001", 8)) return -1;
    Seg *s = malloc(h.n * sizeof(Seg));
    if (pread(fd, s, h.n * sizeof(Seg), sizeof h) != (ssize_t)(h.n * sizeof(Seg))) return -1;
    free(disk.seg);
    disk.seg = s; disk.n = h.n; disk.size = h.size; strlcpy(disk.path, path, sizeof disk.path);
    return 0;
}

static ssize_t vread(int fd, char *buf, size_t n, uint64_t at) {
    char *t = text(&faults), *p = t, *l; int e = 0, ms = 0;
    int k = __sync_add_and_fetch(&reads, 1);
    while (!e && (l = strsep(&p, "\n"))) {
        int code, after; unsigned long long o, len;
        if (sscanf(l, "raw %d %llu %llu", &code, &o, &len) == 3 && touches(o, len, at, n)) e = code;
        if (sscanf(l, "dead %d %d", &code, &after) == 2 && k > after) e = code;
        sscanf(l, "rawslow %d", &ms);
    }
    free(t);
    if (ms) usleep(ms * 1000);
    if (e) { errno = e; return -1; }
    if (at >= disk.size) return 0;
    if (at + n > disk.size) n = disk.size - at;
    memset(buf, 0, n);
    uint32_t lo = 0, hi = disk.n;
    while (lo < hi) { uint32_t m = (lo + hi) / 2; if (disk.seg[m].v + disk.seg[m].len <= at) lo = m + 1; else hi = m; }
    for (; lo < disk.n && disk.seg[lo].v < at + n; lo++) {
        Seg *s = &disk.seg[lo];
        uint64_t a = s->v > at ? s->v : at, b = s->v + s->len < at + n ? s->v + s->len : at + n, done = a;
        while (done < b) {
            ssize_t r = pread(fd, buf + (done - at), b - done, s->f + (done - s->v));
            if (r <= 0) { errno = EIO; return -1; }
            done += r;
        }
    }
    return n;
}

static ssize_t my_pread(int fd, void *buf, size_t n, off_t at) {
    char path[MAXPATHLEN];
    if (placeOf(fd, path) != 0) return pread(fd, buf, n, at);
    size_t k = strlen(path);
    if (k > 5 && strcmp(path + k - 5, ".vimg") == 0) {
        pthread_mutex_lock(&mu); int ok = load(fd, path); pthread_mutex_unlock(&mu);
        if (ok == 0) return vread(fd, buf, n, at);
    }
    char *t = text(&faults), *p = t, *l; int e = 0, flip = 0, ms = 0;
    while ((l = strsep(&p, "\n"))) {
        char w[512]; unsigned long long o, len; int m;
        if (sscanf(l, "gone %511s", w) == 1 && strstr(path, w)) e = ENXIO;
        if (sscanf(l, "bad %511s %llu %llu", w, &o, &len) == 3 && strstr(path, w) && touches(o, len, at, n)) e = EIO;
        if (sscanf(l, "flip %511s", w) == 1 && strstr(path, w)) flip = 1;
        if (sscanf(l, "slow %511s %d", w, &m) == 2 && strstr(path, w)) ms = m;
    }
    free(t);
    if (ms) usleep(ms * 1000);
    if (e) { errno = e; return -1; }
    ssize_t r = pread(fd, buf, n, at);
    if (flip && r > 0 && at == 0) ((char *)buf)[0] ^= 0x55;
    return r;
}
INTERPOSE(my_pread, pread)

// ---- writing
static int cannotWrite(int fd) {
    char path[MAXPATHLEN]; int e = 0;
    if (placeOf(fd, path) != 0) return 0;
    char *t = text(&faults), *p = t, *l;
    while (!e && (l = strsep(&p, "\n"))) {
        char w[512];
        if (sscanf(l, "full %511s", w) == 1 && strstr(path, w)) e = ENOSPC;
        if (sscanf(l, "gone %511s", w) == 1 && strstr(path, w)) e = ENXIO;
    }
    free(t);
    return e;
}
static ssize_t my_write(int fd, const void *b, size_t n) { int e = cannotWrite(fd); if (e) { errno = e; return -1; } return write(fd, b, n); }
INTERPOSE(my_write, write)
static ssize_t my_pwrite(int fd, const void *b, size_t n, off_t at) { int e = cannotWrite(fd); if (e) { errno = e; return -1; } return pwrite(fd, b, n, at); }
INTERPOSE(my_pwrite, pwrite)
static int my_fsync(int fd) { int e = cannotWrite(fd); if (e == ENXIO) { errno = e; return -1; } return fsync(fd); }
INTERPOSE(my_fsync, fsync)
