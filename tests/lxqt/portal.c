/* SPDX-License-Identifier: GPL-2.0-or-later */
/* VM FileChooser test, derived from tools/hyprland-portal-probe.c. */
#include <gio/gio.h>
#include <stdio.h>
#include <string.h>

#define DEST "org.freedesktop.portal.Desktop"
#define DESKTOP "/org/freedesktop/portal/desktop"
#define CHOOSER "org.freedesktop.portal.FileChooser"

typedef struct {
    GMainLoop *loop;
    GVariant *results;
    guint status;
} Request;

static void receive_response(GDBusConnection *bus, const char *sender, const char *path,
                             const char *interface, const char *signal,
                             GVariant *parameters, void *data)
{
    (void)bus; (void)sender; (void)path; (void)interface; (void)signal;
    Request *request = data;
    g_variant_get(parameters, "(u@a{sv})", &request->status, &request->results);
    g_main_loop_quit(request->loop);
}

static gboolean response_timeout(void *data)
{
    Request *request = data;
    g_main_loop_quit(request->loop);
    return G_SOURCE_CONTINUE;
}

static GVariant *request(GDBusConnection *bus, const char *folder)
{
    static unsigned sequence;
    const char *bus_name = g_dbus_connection_get_unique_name(bus);
    g_autofree char *sender = g_strdup(bus_name + 1);
    g_strdelimit(sender, ".", '_');
    g_autofree char *token = g_strdup_printf("gi_%u_%u", g_random_int(), ++sequence);
    g_autofree char *path = g_strdup_printf("/org/freedesktop/portal/desktop/request/%s/%s", sender, token);
    g_autoptr(GMainLoop) loop = g_main_loop_new(NULL, FALSE);
    Request response = {.loop = loop, .status = 3};
    guint signal = g_dbus_connection_signal_subscribe(
        bus, DEST, "org.freedesktop.portal.Request", "Response", path, NULL,
        G_DBUS_SIGNAL_FLAGS_NONE, receive_response, &response, NULL);

    GVariantBuilder options;
    g_variant_builder_init(&options, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&options, "{sv}", "handle_token", g_variant_new_string(token));
    g_variant_builder_add(&options, "{sv}", "current_folder", g_variant_new_bytestring(folder));
    GVariant *parameters = g_variant_new("(ssa{sv})", "", "Gentuix portal QA", &options);
    g_autoptr(GError) error = NULL;
    g_autoptr(GVariant) handle = g_dbus_connection_call_sync(bus, DEST, DESKTOP, CHOOSER, "OpenFile",
        parameters, G_VARIANT_TYPE("(o)"), G_DBUS_CALL_FLAGS_NONE, 8000, NULL, &error);
    const char *returned_path = NULL;
    if (handle)
        g_variant_get(handle, "(&o)", &returned_path);
    if (g_strcmp0(path, returned_path) == 0) {
        guint timer = g_timeout_add_seconds(120, response_timeout, &response);
        g_main_loop_run(loop);
        g_source_remove(timer);
    }
    g_dbus_connection_signal_unsubscribe(bus, signal);
    printf("%s response=%u%s%s\n", "OpenFile", response.status, error ? " " : "", error ? error->message : "");
    fflush(stdout);
    if (response.status) {
        g_clear_pointer(&response.results, g_variant_unref);
        return NULL;
    }
    return response.results;
}

static gboolean check_file(GDBusConnection *bus, const char *fixture)
{
    g_autofree char *folder = g_path_get_dirname(fixture);
    g_autoptr(GVariant) results = request(bus, folder);
    if (!results)
        return FALSE;
    g_autofree const char **uris = NULL;
    if (!g_variant_lookup(results, "uris", "^a&s", &uris) || !uris[0] || uris[1])
        return FALSE;
    g_autoptr(GFile) selected = g_file_new_for_uri(uris[0]);
    g_autoptr(GFile) wanted = g_file_new_for_path(fixture);
    if (!g_file_equal(wanted, selected)) {
        fprintf(stderr, "Unexpected file selected.\n");
        return FALSE;
    }
    g_autofree char *expected = NULL;
    g_autofree char *actual = NULL;
    gsize expected_size, actual_size;
    if (!g_file_get_contents(fixture, &expected, &expected_size, NULL) ||
        !g_file_load_contents(selected, NULL, &actual, &actual_size, NULL, NULL) ||
        !expected_size || expected_size != actual_size ||
        memcmp(expected, actual, expected_size) != 0)
        return FALSE;
    printf("FileChooser returned one readable URI with the test contents (%zu bytes)\n", actual_size);
    return TRUE;
}

int main(int argc, char **argv)
{
    if (argc != 2 || !g_path_is_absolute(argv[1])) return 2;
    g_autoptr(GError) error = NULL;
    g_autoptr(GDBusConnection) bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &error);
    if (!bus) {
        fprintf(stderr, "Session D-Bus unavailable: %s\n", error->message);
        return 2;
    }
    return check_file(bus, argv[1]) ? 0 : 1;
}
