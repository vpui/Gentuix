#include "../src/install_ui.c"

#include <sys/socket.h>
#include <unistd.h>

static const char *status_of(InstallDialog *view)
{
    return gtk_label_get_text(GTK_LABEL(view->status));
}

static void receive_state(InstallDialog *view, int worker, const char *frame, InstallState expected)
{
    if (frame)
        g_assert_cmpint(write(worker, frame, strlen(frame)), ==, (gssize)strlen(frame));
    else
        g_assert_cmpint(shutdown(worker, SHUT_RDWR), ==, 0);
    gint64 deadline = g_get_monotonic_time() + 3 * G_USEC_PER_SEC;
    while (view->state != expected && g_get_monotonic_time() < deadline)
        g_main_context_iteration(NULL, FALSE);
    g_assert_cmpint(view->state, ==, expected);
}

static char *plan_frame(void)
{
    const char *plan = "{\"state\":\"prepared\",\"target\":{\"size_bytes\":42949672960,\"stable_id\":\"serial:test\"},"
        "\"configuration\":{\"account\":\"tester\",\"hostname\":\"gentoo\",\"desktop_profile\":\"plasma\"},"
        "\"storage\":{\"minimum_target_bytes\":1073741824}}";
    g_autofree char *digest = g_compute_checksum_for_string(G_CHECKSUM_SHA256, plan, -1);
    struct json_object *frame = json_object_new_object();
    json_object_object_add(frame, "protocol", json_object_new_int(PROTOCOL_VERSION));
    json_object_object_add(frame, "event", json_object_new_string("plan"));
    json_object_object_add(frame, "digest", json_object_new_string(digest));
    json_object_object_add(frame, "plan", json_object_new_string(plan));
    char *line = g_strconcat(json_object_to_json_string_ext(frame, JSON_C_TO_STRING_PLAIN), "\n", NULL);
    json_object_put(frame);
    return line;
}

/* The worker can end the session while the plan is on the screen. The window must report it at once
 * and must not say that an approval was sent. */
static void ended_while_waiting(const Translations *text, const char *frame, const char *expected)
{
    InstallConfig config;
    config_init(&config);
    Disk disk = {.device_number = "8:0", .size_bytes = 42949672960};
    GtkWidget *parent = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    g_autoptr(GList) before = gtk_window_list_toplevels();
    install_dialog(GTK_WINDOW(parent), text, &config, &disk);
    InstallDialog *view = NULL;
    g_autoptr(GList) windows = gtk_window_list_toplevels();
    for (GList *item = windows; item; item = item->next)
        if (!g_list_find(before, item->data))
            view = g_object_get_data(G_OBJECT(item->data), "installer-install-dialog");
    g_assert_nonnull(view);
    g_assert_cmpint(view->state, ==, CLOSED);

    int ends[2];
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_STREAM, 0, ends), ==, 0);
    g_autoptr(GSocket) socket = g_socket_new_from_fd(ends[0], NULL);
    view->connection = g_socket_connection_factory_create_connection(socket);
    view->cancel = g_cancellable_new();
    view->input = g_data_input_stream_new(g_io_stream_get_input_stream(G_IO_STREAM(view->connection)));
    view->state = VERIFYING;
    wait_for_event(view);

    g_autofree char *plan = plan_frame();
    receive_state(view, ends[1], plan, READY);
    gtk_entry_set_text(GTK_ENTRY(view->password), "example-password");
    receive_state(view, ends[1], frame, CLOSED);
    g_assert_cmpstr(status_of(view), ==, tr(text, expected));
    g_assert_cmpstr(gtk_entry_get_text(GTK_ENTRY(view->password)), ==, "");
    g_assert_false(gtk_widget_get_visible(view->form));
    gtk_widget_destroy(view->dialog);
    gtk_widget_destroy(parent);
    config_clear(&config);
    close(ends[1]);
}

int main(int argc, char **argv)
{
    gtk_init(&argc, &argv);
    Translations text = {0};
    g_assert_true(translations_load(&text, "data", NULL));
    g_assert_true(translations_select(&text, "pl"));
    ended_while_waiting(&text, "{\"protocol\":1,\"event\":\"expired\"}\n", "install.expired");
    ended_while_waiting(&text, NULL, "install.lost");
    translations_clear(&text);
    g_print("install window: ok\n");
    return 0;
}
