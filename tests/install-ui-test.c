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

static char *plan_frame(const char *encryption)
{
    g_autofree char *plan = g_strdup_printf(
        "{\"state\":\"prepared\",\"target\":{\"size_bytes\":42949672960,\"stable_id\":\"serial:test\"},"
        "\"configuration\":{\"account\":\"tester\",\"hostname\":\"gentoo\",\"desktop_profile\":\"plasma\","
        "\"init\":\"systemd\",\"firmware\":\"uefi\",\"secure_boot\":\"disabled\",\"disk_encryption\":\"%s\"},"
        "\"storage\":{\"minimum_target_bytes\":1073741824}}", encryption);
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

typedef struct {
    InstallConfig config;
    GtkWidget *parent;
    InstallDialog *view;
    int worker;
} Session;

/* Open the real window and connect it to this test instead of the root worker. */
static void open_session(Session *session, const Translations *text, const char *encryption)
{
    config_init(&session->config);
    g_assert_true(config_set(&session->config, OPT_ENCRYPTION, encryption));
    Disk disk = {.device_number = "8:0", .size_bytes = 42949672960};
    session->parent = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    g_autoptr(GList) before = gtk_window_list_toplevels();
    install_dialog(GTK_WINDOW(session->parent), text, &session->config, &disk);
    g_autoptr(GList) windows = gtk_window_list_toplevels();
    InstallDialog *view = NULL;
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
    session->view = view;
    session->worker = ends[1];
}

static void close_session(Session *session)
{
    gtk_widget_destroy(session->view->dialog);
    gtk_widget_destroy(session->parent);
    config_clear(&session->config);
    close(session->worker);
}

static void type(GtkWidget *entry, const char *value)
{
    gtk_entry_set_text(GTK_ENTRY(entry), value);
}

static gboolean can_erase(InstallDialog *view)
{
    return gtk_widget_get_sensitive(gtk_dialog_get_widget_for_response(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY));
}

/* The worker can end the session while the plan is on the screen. The window must report it at once
 * and must not say that an approval was sent. */
static void ended_while_waiting(const Translations *text, const char *frame, const char *expected)
{
    Session session;
    open_session(&session, text, "none");
    InstallDialog *view = session.view;
    g_autofree char *plan = plan_frame("none");
    receive_state(view, session.worker, plan, READY);
    type(view->password, "example-password");
    receive_state(view, session.worker, frame, CLOSED);
    g_assert_cmpstr(status_of(view), ==, tr(text, expected));
    g_assert_cmpstr(gtk_entry_get_text(GTK_ENTRY(view->password)), ==, "");
    g_assert_false(gtk_widget_get_visible(view->form));
    close_session(&session);
}

static void encryption_needs_a_typable_passphrase(const Translations *text)
{
    Session session;
    open_session(&session, text, "luks2");
    InstallDialog *view = session.view;
    g_autofree char *plan = plan_frame("luks2");
    receive_state(view, session.worker, plan, READY);
    g_assert_nonnull(strstr(gtk_label_get_text(GTK_LABEL(view->summary)), tr(text, "install.encrypted")));
    gtk_toggle_button_set_active(GTK_TOGGLE_BUTTON(view->consent), TRUE);
    type(view->password, "example-password");
    type(view->repeat, "example-password");
    g_assert_false(can_erase(view));
    type(view->passphrase, "zażółć gęślą jaźń");
    type(view->passphrase_repeat, "zażółć gęślą jaźń");
    g_assert_false(can_erase(view));
    type(view->passphrase, "example disk phrase");
    g_assert_false(can_erase(view));
    type(view->passphrase_repeat, "example disk phrase");
    g_assert_true(can_erase(view));

    gtk_dialog_response(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY);
    g_assert_cmpint(view->state, ==, RUNNING);
    g_assert_cmpstr(gtk_entry_get_text(GTK_ENTRY(view->passphrase)), ==, "");
    char buffer[1024] = {0};
    g_assert_cmpint(read(session.worker, buffer, sizeof buffer - 1), >, 0);
    struct json_object *approval = json_tokener_parse(buffer);
    g_assert_cmpstr(string_member(approval, "disk_passphrase"), ==, "example disk phrase");
    g_assert_cmpstr(string_member(approval, "password"), ==, "example-password");
    json_object_put(approval);
    receive_state(view, session.worker, "{\"protocol\":1,\"event\":\"error\",\"attempted\":true}\n", CLOSED);
    close_session(&session);
}

/* A plan without the requested encryption must never reach the approval form. */
static void unexpected_plaintext_plan_is_refused(const Translations *text)
{
    Session session;
    open_session(&session, text, "luks2");
    g_autofree char *plan = plan_frame("none");
    receive_state(session.view, session.worker, plan, CLOSED);
    g_assert_cmpstr(status_of(session.view), ==, tr(text, "install.protocol"));
    close_session(&session);
}

int main(int argc, char **argv)
{
    gtk_init(&argc, &argv);
    Translations text = {0};
    g_assert_true(translations_load(&text, "data", NULL));
    g_assert_true(translations_select(&text, "pl"));
    ended_while_waiting(&text, "{\"protocol\":1,\"event\":\"expired\"}\n", "install.expired");
    ended_while_waiting(&text, NULL, "install.lost");
    encryption_needs_a_typable_passphrase(&text);
    unexpected_plaintext_plan_is_refused(&text);
    translations_clear(&text);
    g_print("install window: ok\n");
    return 0;
}
