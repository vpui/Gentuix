#define _GNU_SOURCE

#include "sandbox.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/audit.h>
#include <linux/capability.h>
#include <linux/filter.h>
#include <linux/landlock.h>
#include <linux/magic.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/fsuid.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <unistd.h>

#ifndef LANDLOCK_ACCESS_FS_IOCTL_DEV
#define LANDLOCK_ACCESS_FS_IOCTL_DEV (1ULL << 15)
#endif

static bool safe_output(int fd)
{
    struct stat st;
    if (fstat(fd, &st) < 0)
        return false;
    if (S_ISFIFO(st.st_mode))
        return true;
    if (!S_ISCHR(st.st_mode))
        return false;
    if (major(st.st_rdev) == 1 && minor(st.st_rdev) == 3)
        return true;

    struct statfs fs;
    return fstatfs(fd, &fs) == 0 && fs.f_type == DEVPTS_SUPER_MAGIC;
}

static bool reset_descriptors(void)
{
    close(STDIN_FILENO);
    for (int fd = STDOUT_FILENO; fd <= STDERR_FILENO; ++fd)
        if (!safe_output(fd))
            close(fd);

    /* Descriptors 0–2 are guaranteed valid before any library can reuse them. */
    int input = open("/dev/null", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (input < 0)
        return false;
    struct stat st;
    if (input != STDIN_FILENO || fstat(input, &st) < 0 ||
        !S_ISCHR(st.st_mode) || major(st.st_rdev) != 1 || minor(st.st_rdev) != 3) {
        close(input);
        errno = EPERM;
        return false;
    }
    for (int fd = STDOUT_FILENO; fd <= STDERR_FILENO; ++fd)
        if (fcntl(fd, F_GETFD) < 0 && dup2(input, fd) < 0)
            return false;

    return syscall(SYS_close_range, (unsigned)STDERR_FILENO + 1, UINT_MAX, 0) == 0;
}

static bool user_credentials(void)
{
    uid_t uid, euid, saved_uid;
    gid_t gid, egid, saved_gid;
    if (getresuid(&uid, &euid, &saved_uid) < 0 ||
        getresgid(&gid, &egid, &saved_gid) < 0)
        return false;

    struct __user_cap_header_struct head = {.version = _LINUX_CAPABILITY_VERSION_3};
    struct __user_cap_data_struct caps[_LINUX_CAPABILITY_U32S_3];
    if (syscall(SYS_capget, &head, caps) < 0)
        return false;
    if (!uid || !gid || uid != euid || uid != saved_uid ||
        gid != egid || gid != saved_gid || (uid_t)setfsuid((uid_t)-1) != uid ||
        (gid_t)setfsgid((gid_t)-1) != gid) {
        errno = EPERM;
        return false;
    }
    for (size_t i = 0; i < sizeof caps / sizeof *caps; ++i) {
        if (caps[i].effective || caps[i].permitted) {
            errno = EPERM;
            return false;
        }
        caps[i].inheritable = 0;
    }

    /* LiveGUI gives the session an inheritable CAP_WAKE_ALARM. Clear it
     * and any other inheritable bit before starting the unprivileged GUI. */
    return syscall(SYS_capset, &head, caps) == 0 &&
           prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0L, 0L, 0L) == 0 &&
           prctl(PR_SET_NO_NEW_PRIVS, 1L, 0L, 0L, 0L) == 0 &&
           prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) == 0;
}

static bool deny_filesystem_writes(void)
{
    long abi = syscall(SYS_landlock_create_ruleset, NULL, 0, LANDLOCK_CREATE_RULESET_VERSION);
    if (abi < 0)
        return false;
    if (abi < 5) {
        errno = ENOTSUP;
        return false;
    }

    /* No write rules are granted. Device access through ACLs, groups and
     * symlinks is therefore still confined, including driver-specific ioctls. */
    struct landlock_ruleset_attr rules = {
        .handled_access_fs = LANDLOCK_ACCESS_FS_WRITE_FILE | LANDLOCK_ACCESS_FS_TRUNCATE |
            LANDLOCK_ACCESS_FS_IOCTL_DEV | LANDLOCK_ACCESS_FS_REMOVE_DIR |
            LANDLOCK_ACCESS_FS_REMOVE_FILE | LANDLOCK_ACCESS_FS_MAKE_CHAR |
            LANDLOCK_ACCESS_FS_MAKE_DIR | LANDLOCK_ACCESS_FS_MAKE_REG |
            LANDLOCK_ACCESS_FS_MAKE_SOCK | LANDLOCK_ACCESS_FS_MAKE_FIFO |
            LANDLOCK_ACCESS_FS_MAKE_BLOCK | LANDLOCK_ACCESS_FS_MAKE_SYM |
            LANDLOCK_ACCESS_FS_REFER | LANDLOCK_ACCESS_FS_EXECUTE
    };
    /* Filesystem-only ruleset. Size it for the oldest ABI we accept. */
    int fd = (int)syscall(SYS_landlock_create_ruleset, &rules, sizeof rules.handled_access_fs, 0);
    if (fd < 0)
        return false;
    long result = syscall(SYS_landlock_restrict_self, fd, 0);
    int error = errno;
    close(fd);
    errno = error;
    return result == 0;
}

/* Keep common display and clipboard sockets usable. They are trusted peers.
 * Block io_uring before any rings exist, cross-process FD pickup and legacy
 * tty injection on the standard output and error descriptors we retain. */
static bool deny_descriptor_bypasses(void)
{
#define DENY (SECCOMP_RET_ERRNO | EACCES)
#define REJECT_SYSCALL(number) \
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, number, 0, 1), BPF_STMT(BPF_RET | BPF_K, DENY)
    struct sock_filter code[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 0x40000000U, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        REJECT_SYSCALL(SYS_io_uring_setup),
        REJECT_SYSCALL(SYS_io_uring_enter),
        REJECT_SYSCALL(SYS_io_uring_register),
        REJECT_SYSCALL(SYS_pidfd_getfd),
        REJECT_SYSCALL(SYS_ptrace),
        REJECT_SYSCALL(SYS_process_vm_writev),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_ioctl, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[1])),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, TIOCSTI, 2, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, TIOCLINUX, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
        BPF_STMT(BPF_RET | BPF_K, DENY)
    };
#undef REJECT_SYSCALL
#undef DENY
    struct sock_fprog filter = {
        .len = (unsigned short)(sizeof code / sizeof *code),
        .filter = code
    };
    return syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &filter) == 0;
}

bool sandbox_lock_access(void)
{
    return user_credentials() && deny_filesystem_writes() && deny_descriptor_bypasses();
}

bool sandbox_enter(void)
{
    return reset_descriptors() && sandbox_lock_access();
}
