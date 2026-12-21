// for the fuzz runs only: no waiting for the disk
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/attr.h>
extern int sync_volume_np(const char *path, int flags);
static int my_sync_volume(const char *p, int f) { (void)p; (void)f; return 0; }
static int my_fsync(int fd) { (void)fd; return 0; }
static int my_msync(void *a, size_t n, int f) { (void)a; (void)n; (void)f; return 0; }
#define IP(n, o) __attribute__((used)) static struct { const void *a, *b; } _ip_##o __attribute__((section("__DATA,__interpose"))) = { (const void *)(unsigned long)&n, (const void *)(unsigned long)&o }
IP(my_sync_volume, sync_volume_np);
IP(my_fsync, fsync);
IP(my_msync, msync);
