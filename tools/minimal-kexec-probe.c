/* In-memory handoff for the pinned Gentoo Minimal VM boot paths. */
#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <linux/kexec.h>
#include <linux/magic.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <string.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/vfs.h>
#include <unistd.h>

#if !defined(__linux__) || !defined(__x86_64__)
#error "The experiment targets x86-64 Linux guests"
#endif

static const char optical_cmdline[] =
    "nodhcp secureconsole root=live:CDLABEL=gentoo-amd64-livegui "
    "rd.live.dir=/ rd.live.squashimg=image.squashfs cdroot "
    "console=ttyS0,115200 console=tty0 gentoo_installer_kexec_trial=1";

/* Avoid the intermittent VirtualBox SMP bring-up stall after the handoff. */
static const char compact_cmdline_format[] =
    "maxcpus=1 nodhcp secureconsole root=live:CDLABEL=%s "
    "rd.live.dir=/ rd.live.squashimg=image.squashfs cdroot "
    "console=ttyS0,115200 console=tty0 gentoo_installer_compact=1";

static int fail(const char *message)
{
    fprintf(stderr, "%s\n", message);
    return 1;
}

static int value_is(const char *path, const char *expected)
{
    FILE *file = fopen(path, "r");
    if (file == NULL)
        return 0;

    char value[128];
    int matched = fgets(value, sizeof(value), file) != NULL && strcmp(value, expected) == 0;
    fclose(file);
    return matched;
}

static const char *minimal_label(const char *release)
{
    if (strcmp(release, "6.18.57") == 0)
        return "Gentoo-amd64-20261101";
    if (strcmp(release, "6.18.65") == 0)
        return "Gentoo-amd64-20261129";
    if (strcmp(release, "6.18.68") == 0)
        return "Gentoo-amd64-20261220";
    return NULL;
}

int main(int argc, char **argv)
{
    int compact = argc == 3 && strcmp(argv[1], "--compact") == 0;
    int query = argc == 2 && strcmp(argv[1], "--compact-release") == 0;
    if (argc != 2 && !compact)
        return fail("Pass the verified optical mount or --compact and its private staged directory.");

    struct utsname system;
    if (geteuid() != 0 || uname(&system) != 0 ||
        !value_is("/sys/class/dmi/id/product_name", "VirtualBox\n"))
        return fail("Run only in the pinned VirtualBox Gentoo Minimal guest.");
    const char *label = minimal_label(system.release);
    if (!label || (!compact && !query && strcmp(system.release, "6.18.57") != 0))
        return fail("The running Minimal kernel is outside the laboratory configuration.");
    if (query) {
        puts(label);
        return 0;
    }

    if (!value_is("/sys/kernel/kexec_loaded", "0\n") ||
        !value_is("/proc/sys/kernel/kexec_load_disabled", "0\n"))
        return fail("The guest has a loaded image or has disabled kexec.");

    int media = open(argv[compact ? 2 : 1], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (media < 0) {
        perror("open verified mount");
        return 1;
    }

    int boot = media;
    if (compact) {
        struct stat st;
        if (fstat(media, &st) != 0 || st.st_uid != 0 || (st.st_mode & 077) != 0) {
            close(media);
            return fail("Use a private, root-owned directory for the verified compact runtime.");
        }
    } else {
        struct statfs fs;
        if (fstatfs(media, &fs) != 0 || fs.f_type != ISOFS_SUPER_MAGIC) {
            close(media);
            return fail("The verified mount must be ISO9660.");
        }
        boot = openat(media, "boot", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
        close(media);
    }
    if (boot < 0) {
        perror("open optical boot directory");
        return 1;
    }

    int kernel = openat(boot, "gentoo", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    int initrd = openat(boot, "gentoo.igz", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    close(boot);
    struct stat kernel_stat, initrd_stat;
    if (kernel < 0 || initrd < 0 || fstat(kernel, &kernel_stat) != 0 ||
        fstat(initrd, &initrd_stat) != 0 || !S_ISREG(kernel_stat.st_mode) ||
        !S_ISREG(initrd_stat.st_mode)) {
        if (kernel >= 0)
            close(kernel);
        if (initrd >= 0)
            close(initrd);
        return fail("The verified files do not contain a regular kernel and initramfs pair.");
    }

    char compact_cmdline[400];
    if (compact)
        snprintf(compact_cmdline, sizeof(compact_cmdline), compact_cmdline_format, label);
    const char *cmdline = compact ? compact_cmdline : optical_cmdline;
    long loaded = syscall(SYS_kexec_file_load, kernel, initrd, strlen(cmdline) + 1, cmdline, 0UL);
    int saved_errno = errno;
    close(initrd);
    close(kernel);
    if (loaded < 0) {
        errno = saved_errno;
        perror("kexec_file_load");
        return 1;
    }

    puts("kexec_file_load accepted the kernel and initramfs.");
    fflush(NULL);
    sync();
    if (reboot(LINUX_REBOOT_CMD_KEXEC) < 0) {
        perror("kexec reboot");
        if (syscall(SYS_kexec_file_load, -1, -1, 0UL, NULL, KEXEC_FILE_UNLOAD) < 0)
            perror("unload probe image");
        return 1;
    }

    return 0;
}
