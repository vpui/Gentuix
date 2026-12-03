#include "ui.h"
#include "sandbox.h"

#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/keysym.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

struct WindowState {
    Display *display;
    Window window;
    GC gc;
    Visual *visual;
    int depth;
    int width, height;
    XImage *image;
};

static unsigned long channel(unsigned long mask, unsigned long byte)
{
    unsigned shift = 0;
    while (mask && !(mask & 1)) {
        ++shift;
        mask >>= 1;
    }
    return ((byte * mask + 127) / 255) << shift;
}

static unsigned long xcolor(const Visual *visual, uint32_t rgb)
{
    return channel(visual->red_mask, (rgb >> 16) & 255) |
           channel(visual->green_mask, (rgb >> 8) & 255) |
           channel(visual->blue_mask, rgb & 255);
}

static bool present(struct WindowState *window, struct Ui *ui, struct UiView view)
{
    if (!window->image || window->image->width != view.width || window->image->height != view.height) {
        if (window->image)
            XDestroyImage(window->image);
        window->image = XCreateImage(window->display, window->visual, (unsigned)window->depth,
                                     ZPixmap, 0, NULL, (unsigned)view.width, (unsigned)view.height, 32, 0);
        if (!window->image)
            return false;
        window->image->data = malloc((size_t)window->image->bytes_per_line * view.height);
        if (!window->image->data)
            return false;
    }

    ui_draw(ui);
    for (int y = 0; y < view.height; ++y) {
        const uint32_t *row = &ui->pixels[y * view.width];
        for (int x = 0; x < view.width; ++x)
            XPutPixel(window->image, x, y, xcolor(window->visual, row[x]));
    }
    XClearWindow(window->display, window->window);
    XPutImage(window->display, window->window, window->gc, window->image,
              0, 0, view.left, view.top, (unsigned)view.width, (unsigned)view.height);
    XFlush(window->display);
    return true;
}

static void key(struct Ui *ui, XKeyEvent *event)
{
    switch (XLookupKeysym(event, 0)) {
    case XK_Tab: ui_key(ui, event->state & ShiftMask ? UI_PREVIOUS : UI_NEXT); break;
    case XK_Return:
    case XK_KP_Enter:
    case XK_space: ui_key(ui, UI_ACTIVATE); break;
    case XK_Escape: ui_key(ui, UI_ESCAPE); break;
    }
}

int main(void)
{
    if (!geteuid()) {
        fprintf(stderr, "Gentoo Installer: uruchom program z terminala zwykłego użytkownika LiveGUI.\n");
        return 1;
    }
    if (!sandbox_enter()) {
        perror("Gentoo Installer: sandbox");
        return 1;
    }
    struct WindowState window = {.width = 800, .height = 560};
    window.display = XOpenDisplay(NULL);
    if (!window.display) {
        fprintf(stderr, "Gentoo Installer: nie można otworzyć sesji X11 lub XWayland.\n");
        return 1;
    }
    int screen = DefaultScreen(window.display);
    window.visual = DefaultVisual(window.display, screen);
    window.depth = DefaultDepth(window.display, screen);
    if (window.visual->class != TrueColor) {
        fprintf(stderr, "Gentoo Installer: sesja X11 nie obsługuje trybu TrueColor.\n");
        XCloseDisplay(window.display);
        return 1;
    }

    unsigned long background = xcolor(window.visual, UI_BACKDROP);
    window.window = XCreateSimpleWindow(window.display, RootWindow(window.display, screen),
                                       0, 0, (unsigned)window.width, (unsigned)window.height,
                                       0, background, background);
    window.gc = XCreateGC(window.display, window.window, 0, NULL);

    XStoreName(window.display, window.window, "Gentoo Installer");
    XSizeHints hints = {.flags = PMinSize, .min_width = UI_WIDTH, .min_height = UI_HEIGHT};
    XSetWMNormalHints(window.display, window.window, &hints);
    Atom wm_close = XInternAtom(window.display, "WM_DELETE_WINDOW", False);
    Atom wm_protocols = XInternAtom(window.display, "WM_PROTOCOLS", False);
    XSetWMProtocols(window.display, window.window, &wm_close, 1);
    XSelectInput(window.display, window.window, ExposureMask | StructureNotifyMask |
                 KeyPressMask | ButtonPressMask | PointerMotionMask | LeaveWindowMask);
    XMapWindow(window.display, window.window);

    static struct Ui ui;
    ui_init(&ui, getenv("WAYLAND_DISPLAY") ? "XWayland" : "X11");
    fprintf(stderr, "Gentoo Installer: %s, uid=%lu\n", ui.backend, (unsigned long)getuid());
    int status = 0;
    while (!ui.quit) {
        XEvent event;
        XNextEvent(window.display, &event);
        if (event.type == ConfigureNotify) {
            window.width = event.xconfigure.width;
            window.height = event.xconfigure.height;
        }
        struct UiView view = ui_view(&ui, window.width, window.height);
        int old_hover = ui.hover;
        switch (event.type) {
        case KeyPress: key(&ui, &event.xkey); break;
        case ButtonPress:
            if (event.xbutton.button == Button1)
                ui_pointer(&ui, view, event.xbutton.x, event.xbutton.y, true);
            break;
        case MotionNotify:
            ui_pointer(&ui, view, event.xmotion.x, event.xmotion.y, false);
            if (old_hover == ui.hover)
                continue;
            break;
        case LeaveNotify: ui.hover = -1; break;
        case ClientMessage:
            ui.quit = event.xclient.message_type == wm_protocols && event.xclient.format == 32 &&
                      (Atom)event.xclient.data.l[0] == wm_close;
            break;
        }

        if (!ui.quit && !present(&window, &ui, ui_view(&ui, window.width, window.height))) {
            fprintf(stderr, "Gentoo Installer: nie można przygotować obrazu okna.\n");
            status = 1;
            break;
        }
    }

    if (window.image)
        XDestroyImage(window.image);
    XFreeGC(window.display, window.gc);
    XDestroyWindow(window.display, window.window);
    XCloseDisplay(window.display);
    return status;
}
