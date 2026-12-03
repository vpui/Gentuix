#include "ui.h"
#include "sandbox.h"

#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/kd.h>
#include <linux/magic.h>
#include <linux/vt.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <limits.h>
#include <grp.h>
#include <unistd.h>

#define DEVICE_LIMIT 32
#define WORD_BITS (8 * sizeof(unsigned long))
#define BIT_ARRAY(max) ((max) / WORD_BITS + 1)

struct Framebuffer {
    unsigned char *memory;
    size_t size, stride, start;
    int width, height, bytes;
    struct fb_bitfield red, green, blue;
};

struct Input {
    struct pollfd fds[DEVICE_LIMIT];
    nfds_t count;
    bool keyboard;
    bool mouse;
};

static const int signals[] = {SIGINT, SIGTERM, SIGHUP, SIGCHLD};

static int supervise(pid_t child, const sigset_t *signals_to_wait)
{
    int status;
    for (;;) {
        pid_t waited = waitpid(child, &status, WNOHANG);
        if (waited == child)
            return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
        if (waited < 0)
            return 1;

        int signum;
        if (sigwait(signals_to_wait, &signum) != 0) {
            kill(child, SIGTERM);
            waitpid(child, NULL, 0);
            return 1;
        }
        if (signum != SIGCHLD)
            kill(child, SIGTERM);
    }
}

static int error(const char *message)
{
    fprintf(stderr, "Gentoo Installer: %s\n", message);
    return 1;
}

static bool rgb_field(struct fb_bitfield field, unsigned bits)
{
    return field.length > 0 && field.length <= 8 && !field.msb_right &&
           field.offset < bits && field.length <= bits - field.offset;
}

static bool open_framebuffer(struct Framebuffer *frame)
{
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return false;

    struct fb_fix_screeninfo fixed;
    struct fb_var_screeninfo var;
    bool valid = ioctl(fd, FBIOGET_FSCREENINFO, &fixed) == 0 &&
                 ioctl(fd, FBIOGET_VSCREENINFO, &var) == 0;
    if (valid) {
        unsigned bits = var.bits_per_pixel;
        size_t right = (size_t)var.xoffset + var.xres;
        size_t bottom = (size_t)var.yoffset + var.yres;
        valid = fixed.visual == FB_VISUAL_TRUECOLOR && fixed.type == FB_TYPE_PACKED_PIXELS &&
                !var.grayscale && !var.nonstd &&
                (bits == 16 || bits == 24 || bits == 32) &&
                var.xres >= UI_WIDTH && var.yres >= UI_HEIGHT &&
                var.xres <= 8192 && var.yres <= 8192 &&
                right <= var.xres_virtual && bottom <= var.yres_virtual &&
                right * (bits / 8) <= fixed.line_length &&
                bottom <= fixed.smem_len / fixed.line_length &&
                rgb_field(var.red, bits) && rgb_field(var.green, bits) && rgb_field(var.blue, bits);
    }
    if (valid) {
        frame->size = fixed.smem_len;
        frame->memory = mmap(NULL, frame->size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        frame->stride = fixed.line_length;
        frame->start = (size_t)var.yoffset * frame->stride + (size_t)var.xoffset * (var.bits_per_pixel / 8);
        frame->width = (int)var.xres;
        frame->height = (int)var.yres;
        frame->bytes = (int)var.bits_per_pixel / 8;
        frame->red = var.red;
        frame->green = var.green;
        frame->blue = var.blue;
    }
    close(fd);
    return valid && frame->memory != MAP_FAILED;
}

static uint32_t shift_component(uint32_t value, struct fb_bitfield field)
{
    return (value >> (8 - field.length)) << field.offset;
}

static uint32_t color(struct Framebuffer *frame, uint32_t rgb)
{
    return shift_component((rgb >> 16) & 255, frame->red) |
           shift_component((rgb >> 8) & 255, frame->green) |
           shift_component(rgb & 255, frame->blue);
}

static uint32_t pointer_pixel(uint32_t pixel, int x, int y)
{
    if (x < 0 || y < 0 || y > 14 || x > y / 2 + 1)
        return pixel;
    return x == 0 || y == 0 || x == y / 2 + 1 || y == 14 ? 0x101817 : 0xffffff;
}

static void present(struct Framebuffer *frame, struct Ui *ui, struct UiView view, int mx, int my)
{
    ui_draw(ui);
    for (int y = 0; y < frame->height; ++y) {
        unsigned char *dest = frame->memory + frame->start + (size_t)y * frame->stride;
        bool view_row = y >= view.top && y < view.top + view.height;
        int sy = y - view.top;
        for (int x = 0; x < frame->width; ++x) {
            uint32_t rgb = UI_BACKDROP;
            if (view_row && x >= view.left && x < view.left + view.width)
                rgb = ui->pixels[sy * view.width + x - view.left];
            uint32_t pixel = color(frame, pointer_pixel(rgb, x - mx, y - my));
            memcpy(dest + x * frame->bytes, &pixel, (size_t)frame->bytes);
        }
    }
}

static bool bit(const unsigned long *bits, unsigned num)
{
    return (bits[num / WORD_BITS] & (1UL << (num % WORD_BITS))) != 0;
}

static void open_input(struct Input *input)
{
    glob_t devices;
    if (glob("/dev/input/event*", 0, NULL, &devices) != 0)
        return;

    for (size_t i = 0; i < devices.gl_pathc && input->count < DEVICE_LIMIT; ++i) {
        int fd = open(devices.gl_pathv[i], O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        unsigned long keys[BIT_ARRAY(KEY_MAX)] = {0};
        unsigned long relative[BIT_ARRAY(REL_MAX)] = {0};
        bool has_keys = ioctl(fd, EVIOCGBIT(EV_KEY, sizeof keys), keys) >= 0;
        bool keyboard = has_keys && bit(keys, KEY_ESC) && bit(keys, KEY_ENTER) && bit(keys, KEY_TAB);
        bool mouse = has_keys && bit(keys, BTN_LEFT) &&
                     ioctl(fd, EVIOCGBIT(EV_REL, sizeof relative), relative) >= 0 &&
                     bit(relative, REL_X) && bit(relative, REL_Y);
        if ((!keyboard && !mouse) || ioctl(fd, EVIOCGRAB, 1) < 0) {
            close(fd);
            continue;
        }
        input->fds[input->count++] = (struct pollfd) {.fd = fd, .events = POLLIN};
        input->keyboard |= keyboard;
        input->mouse |= mouse;
    }
    globfree(&devices);
}

static int move(int previous, int delta, int limit)
{
    long next = (long)previous + delta;
    if (next < 0)
        return 0;
    if (next >= limit)
        return limit - 1;
    return (int)next;
}

static void key(struct Ui *ui, unsigned code, int value, unsigned *shift)
{
    if (code == KEY_LEFTSHIFT || code == KEY_RIGHTSHIFT) {
        unsigned mask = code == KEY_LEFTSHIFT ? 1 : 2;
        *shift = value ? *shift | mask : *shift & ~mask;
    }
    if (value != 1)
        return;

    switch (code) {
    case KEY_TAB: ui_key(ui, *shift ? UI_PREVIOUS : UI_NEXT); break;
    case KEY_ENTER:
    case KEY_SPACE: ui_key(ui, UI_ACTIVATE); break;
    case KEY_ESC: ui_key(ui, UI_ESCAPE); break;
    }
}

static int run(struct Framebuffer *frame, struct Input *input)
{
    static struct Ui ui;
    ui_init(&ui, "Framebuffer Linux");
    struct UiView view = ui_view(&ui, frame->width, frame->height);
    int mx = frame->width / 2;
    int my = frame->height / 2;
    unsigned shift = 0;
    fprintf(stderr, "Gentoo Installer: framebuffer %dx%d, uid=%lu, klawiatura=%s, mysz=%s\n",
            frame->width, frame->height, (unsigned long)getuid(),
            input->keyboard ? "tak" : "nie", input->mouse ? "tak" : "nie");

    while (!ui.quit) {
        present(frame, &ui, view, mx, my);
        if (poll(input->fds, input->count, -1) < 0)
            return error("Przerwano odczyt urządzeń wejściowych.");

        for (nfds_t i = 0; i < input->count && !ui.quit; ++i) {
            if (input->fds[i].revents & (POLLHUP | POLLERR | POLLNVAL))
                return error("Urządzenie wejściowe zostało odłączone.");
            if (!(input->fds[i].revents & POLLIN))
                continue;

            struct input_event events[32];
            ssize_t count = read(input->fds[i].fd, events, sizeof events);
            if (count <= 0 || (size_t)count % sizeof *events != 0)
                return error("Nie udało się odczytać urządzenia wejściowego.");

            for (size_t j = 0; j < (size_t)count / sizeof *events && !ui.quit; ++j) {
                struct input_event event = events[j];
                if (event.type == EV_REL && event.code == REL_X)
                    mx = move(mx, event.value, frame->width);
                if (event.type == EV_REL && event.code == REL_Y)
                    my = move(my, event.value, frame->height);
                if (event.type == EV_KEY && event.code == BTN_LEFT && event.value == 1)
                    ui_pointer(&ui, view, mx, my, true);
                if (event.type == EV_KEY)
                    key(&ui, event.code, event.value, &shift);
                view = ui_view(&ui, frame->width, frame->height);
            }
        }
        ui_pointer(&ui, view, mx, my, false);
    }

    return 0;
}

static unsigned long account_id(const char *value)
{
    if (value[0] < '0' || value[0] > '9')
        return 0;
    char *end;
    errno = 0;
    unsigned long id = strtoul(value, &end, 10);
    return errno || *end || id >= UINT32_MAX ? 0 : id;
}

static int active_console(void)
{
    struct stat terminal;
    if (fstat(STDIN_FILENO, &terminal) < 0 || !S_ISCHR(terminal.st_mode))
        return -1;

    int tty = open("/dev/tty", O_RDWR | O_CLOEXEC);
    struct vt_stat active;
    int mode;
    struct stat console;
    if (tty < 0)
        return -1;

    char path[32];
    bool valid = ioctl(tty, VT_GETSTATE, &active) == 0;
    if (valid) {
        snprintf(path, sizeof path, "/dev/tty%u", active.v_active);
        valid = stat(path, &console) == 0 && terminal.st_rdev == console.st_rdev &&
                ioctl(tty, KDGETMODE, &mode) == 0 && mode == KD_TEXT;
    }
    if (!valid) {
        close(tty);
        return -1;
    }
    return tty;
}

static bool sanitize_console_descriptors(void)
{
    struct stat console;
    if (fstat(STDIN_FILENO, &console) < 0 || !S_ISCHR(console.st_mode) ||
        syscall(SYS_close_range, 3U, UINT_MAX, 0) < 0)
        return false;

    for (int fd = STDOUT_FILENO; fd <= STDERR_FILENO; ++fd) {
        struct stat st;
        struct statfs fs;
        if (fstat(fd, &st) == 0 &&
            (S_ISFIFO(st.st_mode) ||
             (S_ISCHR(st.st_mode) &&
              (st.st_rdev == console.st_rdev ||
               (major(st.st_rdev) == 1 && minor(st.st_rdev) == 3) ||
               (fstatfs(fd, &fs) == 0 && fs.f_type == DEVPTS_SUPER_MAGIC)))))
            continue;

        int output = open("/dev/null", O_WRONLY | O_NOFOLLOW | O_CLOEXEC);
        if (output < 0)
            return false;
        bool safe = fstat(output, &st) == 0 && S_ISCHR(st.st_mode) &&
                    major(st.st_rdev) == 1 && minor(st.st_rdev) == 3 && dup2(output, fd) >= 0;
        if (output != fd)
            close(output);
        if (!safe)
            return false;
    }
    return true;
}

int main(int argc, char **argv)
{
    if (argc != 3 || getuid() != 0 || geteuid() != 0)
        return error("Uruchom launcher jako root z aktywnej konsoli tekstowej.");
    uid_t uid = (uid_t)account_id(argv[1]);
    gid_t gid = (gid_t)account_id(argv[2]);
    if (!uid || !gid)
        return error("Brakuje poprawnego konta bez uprawnień administratora.");

    if (!sanitize_console_descriptors())
        return error("Nie udało się odizolować deskryptorów procesu konsoli.");

    int tty = active_console();
    if (tty < 0)
        return error("Przełącz się na aktywną lokalną konsolę tekstową, np. na tty1.");
    struct Framebuffer frame;
    if (!open_framebuffer(&frame)) {
        close(tty);
        return error("Brak zgodnego /dev/fb0. Wymagany jest tryb RGB co najmniej 624x400.");
    }

    sigset_t events, original_mask;
    sigemptyset(&events);
    for (size_t i = 0; i < sizeof signals / sizeof *signals; ++i)
        sigaddset(&events, signals[i]);
    if (sigprocmask(SIG_BLOCK, &events, &original_mask) < 0) {
        munmap(frame.memory, frame.size);
        close(tty);
        return error("Nie udało się przygotować obsługi zakończenia procesu.");
    }

    struct Input input = {0};
    open_input(&input);
    int result = 1;
    if (!input.keyboard) {
        error("Brak dostępnej klawiatury evdev. Sprawdź /dev/input/event*.");
    } else if (ioctl(tty, KDSETMODE, KD_GRAPHICS) < 0) {
        error("Konsola odmówiła przełączenia na grafikę.");
    } else {
        pid_t supervisor = getpid();
        pid_t child = fork();
        if (child == 0) {
            close(tty);

            if (setgroups(0, NULL) < 0 || setgid(gid) < 0 || setuid(uid) < 0 ||
                prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) < 0 ||
                prctl(PR_SET_PDEATHSIG, SIGTERM) < 0 || getppid() != supervisor ||
                sigprocmask(SIG_SETMASK, &original_mask, NULL) < 0 || !sandbox_lock_access())
                _exit(error("Nie udało się ograniczyć uprawnień procesu GUI."));
            _exit(run(&frame, &input));
        }

        if (child < 0) {
            error("Nie udało się uruchomić procesu GUI.");
        } else {
            result = supervise(child, &events);
        }
        if (ioctl(tty, KDSETMODE, KD_TEXT) < 0)
            result = error("Nie udało się przywrócić konsoli tekstowej.");
    }
    for (nfds_t i = 0; i < input.count; ++i)
        close(input.fds[i].fd);
    munmap(frame.memory, frame.size);
    close(tty);
    sigprocmask(SIG_SETMASK, &original_mask, NULL);
    return result;
}
