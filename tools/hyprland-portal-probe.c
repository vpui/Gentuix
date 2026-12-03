/* Interactive VM probe for XDG Desktop Portal FileChooser and ScreenCast. */
#include <gio/gio.h>
#include <gio/gunixfdlist.h>
#include <glib/gstdio.h>
#include <pipewire/pipewire.h>
#include <spa/param/buffers.h>
#include <spa/param/video/format-utils.h>
#include <spa/pod/builder.h>

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#define DEST "org.freedesktop.portal.Desktop"
#define DESKTOP "/org/freedesktop/portal/desktop"
#define CHOOSER "org.freedesktop.portal.FileChooser"
#define SCREENCAST "org.freedesktop.portal.ScreenCast"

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

static GVariant *request(GDBusConnection *bus, const char *interface, const char *method,
                         const char *session, const char *title, const char *folder)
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
    if (folder)
        g_variant_builder_add(&options, "{sv}", "current_folder", g_variant_new_bytestring(folder));
    if (g_str_equal(method, "CreateSession"))
        g_variant_builder_add(&options, "{sv}", "session_handle_token", g_variant_new_string(token));
    if (g_str_equal(method, "SelectSources")) {
        g_variant_builder_add(&options, "{sv}", "types", g_variant_new_uint32(1));
        g_variant_builder_add(&options, "{sv}", "multiple", g_variant_new_boolean(FALSE));
    }

    GVariant *parameters;
    if (title)
        parameters = g_variant_new("(ssa{sv})", "", title, &options);
    else if (!session)
        parameters = g_variant_new("(a{sv})", &options);
    else if (g_str_equal(method, "Start"))
        parameters = g_variant_new("(osa{sv})", session, "", &options);
    else
        parameters = g_variant_new("(oa{sv})", session, &options);

    g_autoptr(GError) error = NULL;
    g_autoptr(GVariant) handle = g_dbus_connection_call_sync(bus, DEST, DESKTOP, interface, method,
        parameters, G_VARIANT_TYPE("(o)"), G_DBUS_CALL_FLAGS_NONE, 8000, NULL, &error);
    const char *returned_path = NULL;
    if (handle)
        g_variant_get(handle, "(&o)", &returned_path);
    if (g_strcmp0(path, returned_path) == 0) {
        guint timer = g_timeout_add_seconds(60, response_timeout, &response);
        g_main_loop_run(loop);
        g_source_remove(timer);
    }
    g_dbus_connection_signal_unsubscribe(bus, signal);
    printf("%s response=%u%s%s\n", method, response.status, error ? " " : "", error ? error->message : "");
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
    g_autoptr(GVariant) results = request(bus, CHOOSER, "OpenFile", NULL, "Gentoo Installer file test", folder);
    if (!results)
        return FALSE;
    g_autofree const char **uris = NULL;
    if (!g_variant_lookup(results, "uris", "^a&s", &uris) || !uris[0] || uris[1])
        return FALSE;
    g_autoptr(GFile) selected = g_file_new_for_uri(uris[0]);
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

typedef struct {
    struct pw_main_loop *loop;
    struct pw_stream *stream;
    struct spa_video_info_raw format;
    unsigned frames;
    unsigned changed_frames;
    uint64_t previous_hash;
} Capture;

static void format_changed(void *data, uint32_t id, const struct spa_pod *param)
{
    Capture *capture = data;
    uint32_t type, subtype;
    if (id != SPA_PARAM_Format || !param || spa_format_parse(param, &type, &subtype) < 0 ||
        type != SPA_MEDIA_TYPE_video || subtype != SPA_MEDIA_SUBTYPE_raw ||
        spa_format_video_raw_parse(param, &capture->format) < 0)
        return;
    uint8_t space[256];
    struct spa_pod_builder builder = SPA_POD_BUILDER_INIT(space, sizeof(space));
    const struct spa_pod *buffers = spa_pod_builder_add_object(&builder,
        SPA_TYPE_OBJECT_ParamBuffers, SPA_PARAM_Buffers,
        SPA_PARAM_BUFFERS_dataType, SPA_POD_CHOICE_FLAGS_Int((1 << SPA_DATA_MemFd) | (1 << SPA_DATA_MemPtr)));
    pw_stream_update_params(capture->stream, &buffers, 1);
}

static void receive_frame(void *data)
{
    Capture *capture = data;
    struct pw_buffer *buffer = pw_stream_dequeue_buffer(capture->stream);
    if (!buffer)
        return;
    if (buffer->buffer->n_datas) {
        const struct spa_data *plane = &buffer->buffer->datas[0];
        if (plane->data && plane->chunk && plane->maxsize) {
            uint32_t offset = plane->chunk->offset % plane->maxsize;
            uint32_t size = SPA_MIN(plane->chunk->size, plane->maxsize - offset);
            const uint8_t *pixels = (const uint8_t *)plane->data + offset;
            if (size >= 4096) {
                uint64_t hash = UINT64_C(14695981039346656037);
                for (uint32_t i = 0; i < size; i += 29)
                    hash = (hash ^ pixels[i]) * UINT64_C(1099511628211);
                if (capture->frames && hash != capture->previous_hash)
                    ++capture->changed_frames;
                capture->previous_hash = hash;
                ++capture->frames;
            }
        }
    }
    pw_stream_queue_buffer(capture->stream, buffer);
    if (capture->frames >= 3 && capture->changed_frames >= 1)
        pw_main_loop_quit(capture->loop);
}

static void stream_state(void *data, enum pw_stream_state old, enum pw_stream_state state, const char *error)
{
    (void)old;
    Capture *capture = data;
    if (state == PW_STREAM_STATE_ERROR) {
        fprintf(stderr, "PipeWire: %s\n", error);
        pw_main_loop_quit(capture->loop);
    }
}

static void capture_timeout(void *data, uint64_t expirations)
{
    (void)expirations;
    Capture *capture = data;
    pw_main_loop_quit(capture->loop);
}

static gboolean receive_stream(int fd, uint32_t node)
{
    static const struct pw_stream_events events = {
        PW_VERSION_STREAM_EVENTS, .state_changed = stream_state,
        .param_changed = format_changed, .process = receive_frame,
    };
    struct pw_main_loop *loop = pw_main_loop_new(NULL);
    if (!loop) {
        g_close(fd, NULL);
        return FALSE;
    }
    struct pw_loop *pw_loop = pw_main_loop_get_loop(loop);
    struct pw_context *context = pw_context_new(pw_loop, NULL, 0);
    if (!context) {
        g_close(fd, NULL);
        pw_main_loop_destroy(loop);
        return FALSE;
    }
    struct pw_core *core = pw_context_connect_fd(context, fd, NULL, 0);
    Capture capture = {.loop = loop};
    if (core) {
        capture.stream = pw_stream_new(core, "Gentoo Installer screen probe",
            pw_properties_new(PW_KEY_MEDIA_TYPE, "Video", PW_KEY_MEDIA_CATEGORY, "Capture", NULL));
    }
    if (capture.stream) {
        struct spa_hook hook;
        pw_stream_add_listener(capture.stream, &hook, &events, &capture);
        uint8_t space[512];
        struct spa_pod_builder builder = SPA_POD_BUILDER_INIT(space, sizeof(space));
        const struct spa_pod *format = spa_pod_builder_add_object(&builder,
            SPA_TYPE_OBJECT_Format, SPA_PARAM_EnumFormat,
            SPA_FORMAT_mediaType, SPA_POD_Id(SPA_MEDIA_TYPE_video),
            SPA_FORMAT_mediaSubtype, SPA_POD_Id(SPA_MEDIA_SUBTYPE_raw),
            SPA_FORMAT_VIDEO_format, SPA_POD_CHOICE_ENUM_Id(5, SPA_VIDEO_FORMAT_BGRx,
                SPA_VIDEO_FORMAT_BGRx, SPA_VIDEO_FORMAT_RGBx, SPA_VIDEO_FORMAT_BGRA, SPA_VIDEO_FORMAT_RGBA));
        int status = pw_stream_connect(capture.stream, PW_DIRECTION_INPUT, node,
            PW_STREAM_FLAG_AUTOCONNECT | PW_STREAM_FLAG_MAP_BUFFERS, &format, 1);
        struct spa_source *timer = pw_loop_add_timer(pw_loop, capture_timeout, &capture);
        if (status >= 0 && timer) {
            struct timespec deadline = {.tv_sec = 25};
            pw_loop_update_timer(pw_loop, timer, &deadline, NULL, false);
            pw_main_loop_run(loop);
        }
        if (timer)
            pw_loop_destroy_source(pw_loop, timer);
        pw_stream_destroy(capture.stream);
    }
    if (core)
        pw_core_disconnect(core);
    pw_context_destroy(context);
    pw_main_loop_destroy(loop);
    printf("PipeWire node=%u size=%ux%u frames=%u changes=%u fingerprint=%016" PRIx64 "\n",
        node, capture.format.size.width, capture.format.size.height,
        capture.frames, capture.changed_frames, capture.previous_hash);
    return capture.frames >= 3 && capture.changed_frames > 0 &&
           capture.format.size.width > 0 && capture.format.size.height > 0;
}

static gboolean check_screen(GDBusConnection *bus)
{
    g_autoptr(GVariant) created = request(bus, SCREENCAST, "CreateSession", NULL, NULL, NULL);
    const char *session;
    if (!created || !g_variant_lookup(created, "session_handle", "&s", &session))
        return FALSE;
    g_autoptr(GVariant) selected = request(bus, SCREENCAST, "SelectSources", session, NULL, NULL);
    g_autoptr(GVariant) started = selected ? request(bus, SCREENCAST, "Start", session, NULL, NULL) : NULL;
    g_autoptr(GVariant) streams = started ? g_variant_lookup_value(started, "streams", G_VARIANT_TYPE("a(ua{sv})")) : NULL;
    gboolean passed = FALSE;
    if (streams && g_variant_n_children(streams) == 1) {
        guint32 node;
        g_autoptr(GVariant) details = NULL;
        g_variant_get_child(streams, 0, "(u@a{sv})", &node, &details);
        g_autoptr(GUnixFDList) fds = NULL;
        g_autoptr(GError) error = NULL;
        g_autoptr(GVariant) result = g_dbus_connection_call_with_unix_fd_list_sync(bus, DEST, DESKTOP,
            SCREENCAST, "OpenPipeWireRemote", g_variant_new("(oa{sv})", session, NULL), G_VARIANT_TYPE("(h)"),
            G_DBUS_CALL_FLAGS_NONE, 8000, NULL, &fds, NULL, &error);
        if (result) {
            int32_t handle;
            g_variant_get(result, "(h)", &handle);
            int fd = g_unix_fd_list_get(fds, handle, &error);
            if (fd >= 0)
                passed = receive_stream(fd, node);
        }
        if (error)
            fprintf(stderr, "OpenPipeWireRemote: %s\n", error->message);
    }
    g_autoptr(GVariant) closed = g_dbus_connection_call_sync(bus, DEST, session, "org.freedesktop.portal.Session",
        "Close", NULL, NULL, G_DBUS_CALL_FLAGS_NONE, 3000, NULL, NULL);
    return passed;
}

int main(int argc, char **argv)
{
    if (!((argc == 3 && g_str_equal(argv[1], "file")) ||
          (argc == 2 && g_str_equal(argv[1], "screen")))) {
        fprintf(stderr, "Usage: %s file /absolute/test-file | screen\n", argv[0]);
        return 2;
    }
    g_autoptr(GError) error = NULL;
    g_autoptr(GDBusConnection) bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &error);
    if (!bus) {
        fprintf(stderr, "Session D-Bus: %s\n", error->message);
        return 2;
    }
    pw_init(NULL, NULL);
    gboolean passed = argc == 3 ? check_file(bus, argv[2]) : check_screen(bus);
    puts(passed ? "PASS" : "FAIL");
    pw_deinit();
    return passed ? 0 : 1;
}
