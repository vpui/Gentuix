/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Read-only X11 QA probe. LXQt 2.4.1 hosts the XEmbed client in a hidden
 * container and presents it as a StatusNotifierItem. Match XID, panel PID
 * and active pixmap. A screenshot/click is still needed for visibility.
 */
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <limits.h>
#include <gio/gio.h>
#include <string.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>

static Display *display;
static Window root, tray;
static Atom embed, pid_atom;
static unsigned long applet_pid, panel_pid;
static unsigned clients, hits, visited, errors;

static int on_error(Display *d, XErrorEvent *event)
{
    (void)d;
    (void)event;
    ++errors;  /* A window disappeared. Retry with a fresh tree. */
    return 0;
}

static bool words(Window window, Atom atom, Atom type, unsigned long *out, unsigned count)
{
    Atom actual;
    int format;
    unsigned long n, remaining;
    unsigned char *data = NULL;
    int result = XGetWindowProperty(display, window, atom, 0, count, False, type,
                                    &actual, &format, &n, &remaining, &data);
    bool ok = result == Success && actual == type && format == 32 &&
              n == count && !remaining && data;
    if (ok) {
        for (unsigned i = 0; i < count; ++i)
            out[i] = ((unsigned long *)data)[i];
    }
    if (data)
        XFree(data);
    return ok;
}

static bool belongs(Window w, unsigned long pid, const char *name)
{
    unsigned long value;
    if (words(w, pid_atom, XA_CARDINAL, &value, 1))
        return value == pid;
    /* Some embedded GTK windows provide WM_CLASS but no EWMH process ID. */
    XClassHint hint = {0};
    if (!XGetClassHint(display, w, &hint))
        return false;
    bool ok = (hint.res_name && !strcasecmp(hint.res_name, name)) ||
              (hint.res_class && !strcasecmp(hint.res_class, name));
    if (hint.res_name)
        XFree(hint.res_name);
    if (hint.res_class)
        XFree(hint.res_class);
    return ok;
}

static GDBusConnection *bus;
#define WATCHER "org.kde.StatusNotifierWatcher"
#define ITEM "org.kde.StatusNotifierItem"

static GVariant *property(const char *service, const char *path, const char *interface, const char *name)
{
    g_autoptr(GVariant) result = g_dbus_connection_call_sync(bus, service, path,
        "org.freedesktop.DBus.Properties", "Get", g_variant_new("(ss)", interface, name),
        G_VARIANT_TYPE("(v)"), G_DBUS_CALL_FLAGS_NO_AUTO_START, 3000, NULL, NULL);
    GVariant *value = NULL;
    if (result)
        g_variant_get(result, "(v)", &value);
    return value;
}

static bool panel_service(const char *service)
{
    g_autoptr(GVariant) result = g_dbus_connection_call_sync(bus,
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
        "GetConnectionUnixProcessID", g_variant_new("(s)", service), G_VARIANT_TYPE("(u)"),
        G_DBUS_CALL_FLAGS_NO_AUTO_START, 2000, NULL, NULL);
    guint32 pid = 0;
    if (result)
        g_variant_get(result, "(u)", &pid);
    return pid == panel_pid;
}

static bool has_pixels(GVariant *image)
{
    if (!image || !g_variant_is_of_type(image, G_VARIANT_TYPE("(iiay)")))
        return false;
    gint32 width, height;
    g_autoptr(GVariant) data = NULL;
    g_variant_get(image, "(ii@ay)", &width, &height, &data);
    if (width < 2 || height < 2 || width > 1024 || height > 1024)
        return false;
    gsize length;
    const guint8 *argb = g_variant_get_fixed_array(data, &length, 1);
    if (!argb || length != (gsize)width * height * 4)
        return false;
    for (gsize i = 0; i < length; i += 4) {
        if (argb[i] != 0) {
            printf("NM_STATUSNOTIFIER nontransparent_pixmap=%dx%d\n", width, height);
            return true;
        }
    }
    return false;
}

static bool has_icon(GVariant *images)
{
    if (!images)
        return false;
    if (g_variant_is_of_type(images, G_VARIANT_TYPE("(iiay)")))
        return has_pixels(images);
    if (!g_variant_is_of_type(images, G_VARIANT_TYPE("a(iiay)")))
        return false;
    for (gsize i = 0; i < g_variant_n_children(images); ++i) {
        g_autoptr(GVariant) image = g_variant_get_child_value(images, i);
        if (has_pixels(image))
            return true;
    }
    return false;
}

static bool registered(Window w)
{
    g_autoptr(GVariant) host = property(WATCHER, "/StatusNotifierWatcher", WATCHER, "IsStatusNotifierHostRegistered");
    g_autoptr(GVariant) items = property(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisteredStatusNotifierItems");
    if (!host || !g_variant_is_of_type(host, G_VARIANT_TYPE_BOOLEAN) || !g_variant_get_boolean(host) ||
        !items || !g_variant_is_of_type(items, G_VARIANT_TYPE_STRING_ARRAY)) {
        fprintf(stderr, "Cannot verify StatusNotifier host or list of items\n");
        return false;
    }
    g_auto(GStrv) names = g_variant_dup_strv(items, NULL);
    for (unsigned i = 0; names[i]; ++i) {
        char *name = names[i];
        const char *slash = strchr(name, '/');
        g_autofree char *service = slash ? g_strndup(name, slash - name) : g_strdup(name);
        const char *path = slash ? slash : "/StatusNotifierItem";
        if (!g_dbus_is_name(service) || !g_variant_is_object_path(path) || !panel_service(service))
            continue;
        g_autoptr(GVariant) xid = property(service, path, ITEM, "WindowId");
        if (!xid || !g_variant_is_of_type(xid, G_VARIANT_TYPE_INT32) ||
            (guint32)g_variant_get_int32(xid) != w)
            continue;
        g_autoptr(GVariant) status = property(service, path, ITEM, "Status");
        g_autoptr(GVariant) images = property(service, path, ITEM, "IconPixmap");
        bool active = status && g_variant_is_of_type(status, G_VARIANT_TYPE_STRING) &&
                      !strcmp(g_variant_get_string(status, NULL), "Active");
        bool pixels = has_icon(images);
        printf("NM_STATUSNOTIFIER xid=0x%lx panel_pid=%lu active=%d pixels=%d\n", w, panel_pid, active, pixels);
        return active && pixels;
    }
    fprintf(stderr, "No panel-owned StatusNotifier item matching the applet XID\n");
    return false;
}

static void scan(Window w, unsigned depth)
{
    if (++visited > 16384 || depth > 64) {
        ++errors;
        return;
    }
    unsigned long flags[2];
    if (w != root && words(w, embed, embed, flags, 2)) {
        ++clients;
        if (belongs(w, applet_pid, "nm-applet")) {
            XWindowAttributes attr;
            if (XGetWindowAttributes(display, w, &attr)) {
                bool mapped = (flags[1] & 1UL) != 0;
                bool sized = attr.width >= 2 && attr.height >= 2;
                printf("NM_XEMBED icon=0x%lx mapped=%d map_state=%d size=%dx%d\n",
                       w, mapped, attr.map_state, attr.width, attr.height);
                if (mapped && sized && registered(w))
                    ++hits;
            }
        }
    }
    Window root_return, parent, *children = NULL;
    unsigned n = 0;
    if (XQueryTree(display, w, &root_return, &parent, &children, &n)) {
        for (unsigned i = 0; i < n && visited < 16384; ++i)
            scan(children[i], depth + 1);
    }
    if (children)
        XFree(children);
}

static unsigned long number(const char *s)
{
    char *end;
    unsigned long v = strtoul(s, &end, 10);
    return *s && !*end && v <= INT_MAX ? v : 0;
}

int main(int argc, char **argv)
{
    if (argc != 3 || !(panel_pid = number(argv[1])) || !(applet_pid = number(argv[2])) ||
        applet_pid == panel_pid) {
        fprintf(stderr, "Usage: tray-probe LXQT_PANEL_PID NM_APPLET_PID\n");
        return 2;
    }
    display = XOpenDisplay(NULL);
    if (!display) {
        fprintf(stderr, "X11 display unavailable\n");
        return 2;
    }
    XSetErrorHandler(on_error);
    root = DefaultRootWindow(display);
    char name[80];
    snprintf(name, sizeof name, "_NET_SYSTEM_TRAY_S%d", DefaultScreen(display));
    Atom selection = XInternAtom(display, name, True);
    embed = XInternAtom(display, "_XEMBED_INFO", True);
    pid_atom = XInternAtom(display, "_NET_WM_PID", True);
    tray = selection ? XGetSelectionOwner(display, selection) : None;
    if (!tray || !embed || !pid_atom) {
        fprintf(stderr, "FAIL no active X11 tray or XEmbed metadata\n");
        XCloseDisplay(display);
        return 1;
    }
    printf("LXQT_TRAY selection=%s owner=0x%lx owner_identifies_as_panel=%d panel_pid=%lu applet_pid=%lu\n",
           name, tray, belongs(tray, panel_pid, "lxqt-panel"), panel_pid, applet_pid);
    bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (!bus) {
        XCloseDisplay(display);
        fprintf(stderr, "No session bus\n");
        return 2;
    }
    scan(root, 0);
    g_object_unref(bus);
    bool same = XGetSelectionOwner(display, selection) == tray;
    XSync(display, False);
    XCloseDisplay(display);
    printf("LXQT_TRAY xembed_clients=%u matches=%u xerrors=%u owner_unchanged=%d\n",
           clients, hits, errors, same);
    if (errors || !same || visited >= 16384) {
        fprintf(stderr, "INCOMPLETE X11 tree changed; retry when settled\n");
        return 3;
    }
    if (hits != 1) {
        fprintf(stderr, "FAIL expected exactly one active nm-applet with panel-owned SNI proxy\n");
        return 1;
    }
    puts("PASS nm-applet XEmbed matched LXQt StatusNotifier proxy and icon pixels");
    return 0;
}
