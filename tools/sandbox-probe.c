#define _GNU_SOURCE

#include "sandbox.h"

#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

static bool denied(int result)
{
    return result < 0 && (errno == EACCES || errno == EPERM);
}

static bool deny_open(const char *path, int flags)
{
    int fd = open(path, flags, 0600);
    if (fd < 0)
        return denied(fd);

    close(fd);
    return false;
}

static bool null_descriptor(int fd)
{
    struct stat st;
    return fstat(fd, &st) == 0 && S_ISCHR(st.st_mode) &&
           major(st.st_rdev) == 1 && minor(st.st_rdev) == 3;
}

/* Allow a raw-node test only for a deliberately prepared, unmounted loop
 * fixture. Never open a raw disk here or write to the test block device. */
static bool verify_loop_fixture(const char *device)
{
    struct stat st;
    if (lstat(device, &st) < 0 || !S_ISBLK(st.st_mode) || major(st.st_rdev) != 7)
        return false;

    char path[120];
    snprintf(path, sizeof path, "/sys/dev/block/%u:%u/loop/backing_file",
             major(st.st_rdev), minor(st.st_rdev));
    FILE *sysfs = fopen(path, "r");
    if (!sysfs)
        return false;
    char backing[1024];
    bool read = fgets(backing, sizeof backing, sysfs) != NULL;
    fclose(sysfs);
    if (!read)
        return false;

    backing[strcspn(backing, "\r\n")] = '\0';
    static const char prefix[] = "/tmp/gentoo-sandbox-disk.";
    if (strncmp(backing, prefix, sizeof prefix - 1) != 0)
        return false;
    const char *suffix = strchr(backing + sizeof prefix - 1, '/');
    if (!suffix || strcmp(suffix, "/disk.img") != 0 ||
        stat(backing, &st) < 0 || !S_ISREG(st.st_mode) || st.st_size != 1024 * 1024)
        return false;

    /* access(2) checks the existing DAC/group/ACL privilege and does not
     * open or touch the device. Only the confined child may try open. */
    if (stat(device, &st) < 0 || faccessat(AT_FDCWD, device, W_OK, AT_EACCESS) < 0)
        return false;
    unsigned int major_number = major(st.st_rdev);
    unsigned int minor_number = minor(st.st_rdev);
    FILE *mounts = fopen("/proc/self/mountinfo", "r");
    if (!mounts)
        return false;
    char *line = NULL;
    size_t capacity = 0;
    bool unmounted = true;
    while (getline(&line, &capacity, mounts) >= 0) {
        unsigned int mounted_major, mounted_minor;
        if (sscanf(line, "%*u %*u %u:%u", &mounted_major, &mounted_minor) == 2 &&
            mounted_major == major_number && mounted_minor == minor_number) {
            unmounted = false;
            break;
        }
    }
    bool valid = unmounted && !ferror(mounts);
    free(line);
    fclose(mounts);
    return valid;
}

static bool check_loop(const char *device)
{
    if (!deny_open(device, O_WRONLY) || !deny_open(device, O_RDWR)) {
        puts("FAIL: opening the disposable block node for writing succeeded");
        return false;
    }

    int fd = open(device, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        puts("FAIL: cannot open the loop fixture read-only for the ioctl check");
        return false;
    }
    struct loop_info64 info;
    bool ioctl_denied = denied(ioctl(fd, LOOP_GET_STATUS64, &info));
    close(fd);
    if (!ioctl_denied) {
        puts("FAIL: ioctl on the disposable block node was not denied");
        return false;
    }
    puts("PASS: raw block-node write open and driver ioctl denied");
    return true;
}

static void report_credentials(void)
{
    FILE *status = fopen("/proc/self/status", "r");
    if (!status)
        return;
    char *line = NULL;
    size_t capacity = 0;
    while (getline(&line, &capacity, status) >= 0) {
        if (strncmp(line, "Uid:", 4) == 0 || strncmp(line, "Gid:", 4) == 0 ||
            strncmp(line, "Groups:", 7) == 0 || strncmp(line, "Cap", 3) == 0 ||
            strncmp(line, "NoNewPrivs:", 11) == 0 || strncmp(line, "Seccomp:", 8) == 0)
            fputs(line, stdout);
    }
    free(line);
    fclose(status);
}

int main(int argc, char **argv)
{
    if (argc > 2 || (argc == 2 && !verify_loop_fixture(argv[1]))) {
        fputs("Usage: sandbox-probe [/dev/loopN]\n"
              "Use only an unmounted 1 MiB /tmp/gentoo-sandbox-disk.XXXXXX/disk.img "
              "fixture with write access granted to the active user.\n", stderr);
        return 1;
    }

    char directory[] = "/tmp/gentoo-sandbox-probe.XXXXXX";
    if (!mkdtemp(directory)) {
        perror("mkdtemp");
        return 1;
    }

    char fixture[128], fresh[128];
    snprintf(fixture, sizeof fixture, "%s/fixture", directory);
    snprintf(fresh, sizeof fresh, "%s/fresh", directory);
    int fd = open(fixture, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0 || write(fd, "fixture", 7) != 7) {
        perror("fixture");
        if (fd >= 0)
            close(fd);
        unlink(fixture);
        rmdir(directory);
        return 1;
    }

    pid_t child = fork();
    if (child == 0) {
        int zero = open("/dev/zero", O_RDONLY | O_CLOEXEC);
        if (zero < 0 || dup2(zero, STDIN_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0 ||
            dup2(fd, 77) < 0) {
            puts("FAIL: test descriptors could not be prepared");
            return 1;
        }

        if (!sandbox_enter()) {
            printf("FAIL: sandbox_enter: %s (%d)\n", strerror(errno), errno);
            return 1;
        }
        if (fcntl(77, F_GETFD) != -1 || errno != EBADF ||
            !null_descriptor(STDIN_FILENO) || !null_descriptor(STDERR_FILENO)) {
            puts("FAIL: inherited descriptors were not closed or replaced");
            return 1;
        }
        if (prctl(PR_GET_NO_NEW_PRIVS, 0L, 0L, 0L, 0L) != 1 ||
            prctl(PR_GET_SECCOMP, 0L, 0L, 0L, 0L) != 2 ||
            !denied(syscall(SYS_io_uring_setup, 1U, NULL)) ||
            !denied(syscall(SYS_pidfd_getfd, -1, 77, 0U))) {
            puts("FAIL: kernel startup protection is missing");
            return 1;
        }
        int reader = open(fixture, O_RDONLY);
        if (reader < 0 || !deny_open(fixture, O_WRONLY) || !deny_open(fixture, O_RDWR) ||
            !deny_open(fixture, O_RDONLY | O_TRUNC) ||
            !denied(truncate(fixture, 0)) || !deny_open(fresh, O_CREAT | O_EXCL | O_WRONLY) ||
            !denied(unlink(fixture))) {
            puts("FAIL: expected read access and denied mutations");
            return 1;
        }
        close(reader);
        puts("PASS: inherited descriptors closed, read preserved, open/write/create/truncate/unlink denied");
        report_credentials();
        return argc == 2 && !check_loop(argv[1]) ? 1 : 0;
    }

    close(fd);
    int status;
    bool success = child > 0 && waitpid(child, &status, 0) == child &&
                   WIFEXITED(status) && WEXITSTATUS(status) == 0;
    unlink(fresh);
    unlink(fixture);
    rmdir(directory);
    return success ? 0 : 1;
}
