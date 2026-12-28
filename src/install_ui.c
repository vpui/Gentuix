#include "install_ui.h"

#include <json-c/json.h>
#include <string.h>

#define WORKER_SOCKET "/run/gentoo-installer/wizard.sock"
#define PROTOCOL_VERSION 1

typedef enum { VERIFYING, READY, RUNNING, CLOSED } InstallState;

typedef struct {
    const Translations *text;
    GtkWidget *dialog, *status, *spinner, *summary, *details;
    GtkWidget *form, *consent, *password, *repeat;
    /* Present only when the plan encrypts the disk. */
    GtkWidget *passphrase, *passphrase_repeat;
    gboolean signed_boot;
    GSocketConnection *connection;
    GDataInputStream *input;
    GCancellable *cancel;
    char *digest;
    InstallState state;
} InstallDialog;

static void set_status(InstallDialog *view, const char *key)
{
    gtk_label_set_text(GTK_LABEL(view->status), tr(view->text, key));
}

static struct json_object *member(struct json_object *object, const char *key, enum json_type type)
{
    struct json_object *value;
    return object && json_object_object_get_ex(object, key, &value) &&
           json_object_is_type(value, type) ? value : NULL;
}

static const char *string_member(struct json_object *object, const char *key)
{
    return json_object_get_string(member(object, key, json_type_string));
}

static struct json_object *request(const char *action)
{
    struct json_object *object = json_object_new_object();
    json_object_object_add(object, "protocol", json_object_new_int(PROTOCOL_VERSION));
    json_object_object_add(object, "action", json_object_new_string(action));
    return object;
}

static gboolean send_request(InstallDialog *view, struct json_object *object, GError **error)
{
    g_autofree char *line = g_strconcat(json_object_to_json_string_ext(object, JSON_C_TO_STRING_PLAIN), "\n", NULL);
    gsize length = strlen(line);
    GOutputStream *output = g_io_stream_get_output_stream(G_IO_STREAM(view->connection));
    gboolean sent = g_output_stream_write_all(output, line, length, NULL, NULL, error);
    explicit_bzero(line, length);
    return sent;
}

static void prepare_request(InstallDialog *view, const InstallConfig *config, const Disk *disk, GError **error)
{
    struct json_object *object = request("prepare");
    struct json_object *choices = json_object_new_object();
    for (enum Option option = 0; option < OPT_COUNT; ++option)
        if (option != OPT_LANGUAGE && option != OPT_LEVEL && option != OPT_TEXT_SCALE && option != OPT_DISK)
            json_object_object_add(choices, options[option].id, json_object_new_string(config_get(config, option)));
    json_object_object_add(object, "configuration", choices);
    struct json_object *selection = json_object_new_object();
    json_object_object_add(selection, "device_number", json_object_new_string(disk->device_number));
    json_object_object_add(selection, "size_bytes", json_object_new_uint64(disk->size_bytes));
    struct json_object *aliases = json_object_new_array();
    for (guint index = 0; disk->by_id && disk->by_id[index]; ++index)
        json_object_array_add(aliases, json_object_new_string(disk->by_id[index]));
    json_object_object_add(selection, "by_id", aliases);
    json_object_object_add(object, "selection", selection);
    send_request(view, object, error);
    json_object_put(object);
}

static void clear_secrets(InstallDialog *view)
{
    GtkWidget *const entries[] = {view->password, view->repeat, view->passphrase, view->passphrase_repeat};
    for (guint i = 0; i < G_N_ELEMENTS(entries); ++i)
        if (entries[i])
            gtk_entry_set_text(GTK_ENTRY(entries[i]), "");
}

static void finish(InstallDialog *view, const char *key, const char *detail)
{
    view->state = CLOSED;
    gtk_spinner_stop(GTK_SPINNER(view->spinner));
    gtk_widget_hide(view->spinner);
    gtk_widget_hide(view->form);
    clear_secrets(view);
    gtk_dialog_set_response_sensitive(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY, FALSE);
    gtk_dialog_set_response_sensitive(GTK_DIALOG(view->dialog), GTK_RESPONSE_CLOSE, TRUE);
    set_status(view, key);
    if (detail)
        gtk_label_set_text(GTK_LABEL(view->summary), detail);
}

static gboolean secret_ready(GtkWidget *entry, GtkWidget *repeated, gboolean ascii)
{
    const char *secret = gtk_entry_get_text(GTK_ENTRY(entry));
    glong length = g_utf8_strlen(secret, -1);
    /* The boot prompt cannot be relied on to type letters outside ASCII. */
    return length >= 12 && length <= 255 && !strcmp(secret, gtk_entry_get_text(GTK_ENTRY(repeated))) &&
           (!ascii || g_regex_match_simple("\\A[ -~]+\\z", secret, 0, 0));
}

static void consent_changed(GtkWidget *widget, gpointer data)
{
    (void)widget;
    InstallDialog *view = data;
    gtk_dialog_set_response_sensitive(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY,
        view->state == READY && gtk_toggle_button_get_active(GTK_TOGGLE_BUTTON(view->consent)) &&
        secret_ready(view->password, view->repeat, FALSE) &&
        (!view->passphrase || secret_ready(view->passphrase, view->passphrase_repeat, TRUE)));
}

static gboolean show_plan(InstallDialog *view, struct json_object *message)
{
    const char *payload = string_member(message, "plan");
    const char *digest = string_member(message, "digest");
    if (!payload || !digest)
        return FALSE;
    g_autofree char *calculated = g_compute_checksum_for_string(G_CHECKSUM_SHA256, payload, -1);
    if (strcmp(digest, calculated))
        return FALSE;

    struct json_object *plan = json_tokener_parse(payload);
    struct json_object *target = member(plan, "target", json_type_object);
    struct json_object *config = member(plan, "configuration", json_type_object);
    struct json_object *storage = member(plan, "storage", json_type_object);
    struct json_object *size = member(target, "size_bytes", json_type_int);
    struct json_object *required = member(storage, "minimum_target_bytes", json_type_int);
    const char *stable = string_member(target, "stable_id");
    const char *account = string_member(config, "account");
    const char *hostname = string_member(config, "hostname");
    const char *desktop = string_member(config, "desktop_profile");
    const char *desktop_name = !g_strcmp0(desktop, "none") ? tr(view->text, "profile.none") :
                               !g_strcmp0(desktop, "hyprland") ? "Hyprland" :
                               !g_strcmp0(desktop, "plasma") ? "KDE Plasma" :
                               !g_strcmp0(desktop, "gnome") ? "GNOME" :
                               !g_strcmp0(desktop, "xfce") ? "Xfce" :
                               !g_strcmp0(desktop, "lxqt") ? "LXQt" :
                               !g_strcmp0(desktop, "mate") ? "MATE" :
                               !g_strcmp0(desktop, "cinnamon") ? "Cinnamon" :
                               !g_strcmp0(desktop, "i3") ? "i3" : NULL;
    const char *firmware = string_member(config, "firmware");
    const char *encryption = string_member(config, "disk_encryption");
    const char *secure_boot = string_member(config, "secure_boot");
    const char *init = string_member(config, "init");
    /* The window asked for a passphrase before the worker answered. Both must agree. */
    if (!firmware || !secure_boot || !init || !encryption ||
        g_str_equal(encryption, "luks2") != (view->passphrase != NULL)) {
        json_object_put(plan);
        return FALSE;
    }
    if (!stable || !size || !required || !account || !hostname || !desktop_name ||
        g_strcmp0(string_member(plan, "state"), "prepared")) {
        json_object_put(plan);
        return FALSE;
    }

    g_autofree char *capacity = g_format_size_full(json_object_get_uint64(size), G_FORMAT_SIZE_IEC_UNITS);
    g_autofree char *minimum = g_format_size_full(json_object_get_uint64(required), G_FORMAT_SIZE_IEC_UNITS);
    const char *hardware = string_member(config, "hardware_profile");
    g_autofree char *system = hardware ? g_strdup_printf("%s (%s)", desktop_name, hardware) : g_strdup(desktop_name);
    view->signed_boot = g_str_equal(secure_boot, "shim");
    g_autofree char *protection = g_strconcat(
        tr(view->text, view->passphrase ? "install.encrypted" : "install.unencrypted"),
        view->signed_boot ? " · Secure Boot" : "", NULL);
    const TranslationField fields[] = {
        {"disk", stable}, {"capacity", capacity}, {"minimum", minimum},
        {"account", account}, {"hostname", hostname},
        {"desktop", system}, {"init", g_str_equal(init, "openrc") ? "OpenRC" : init},
        {"firmware", g_str_equal(firmware, "bios") ? "BIOS" : "UEFI"}, {"protection", protection},
    };
    g_autofree char *summary = tr_fields(view->text, "install.summary", fields, G_N_ELEMENTS(fields));
    if (!summary) {
        json_object_put(plan);
        return FALSE;
    }
    gtk_label_set_text(GTK_LABEL(view->summary), summary);
    gtk_text_buffer_set_text(gtk_text_view_get_buffer(GTK_TEXT_VIEW(view->details)), payload, -1);
    json_object_put(plan);
    view->digest = g_strdup(digest);
    view->state = READY;
    gtk_spinner_stop(GTK_SPINNER(view->spinner));
    gtk_widget_hide(view->spinner);
    gtk_widget_show(view->form);
    gtk_widget_grab_focus(view->consent);
    set_status(view, "install.review");
    return TRUE;
}

static void read_event(GObject *source, GAsyncResult *result, gpointer data);

static void wait_for_event(InstallDialog *view)
{
    g_data_input_stream_read_line_async(view->input, G_PRIORITY_DEFAULT, view->cancel, read_event,
                                        g_object_ref(view->dialog));
}

static void read_event(GObject *source, GAsyncResult *result, gpointer data)
{
    g_autoptr(GtkWidget) dialog = data;
    InstallDialog *view = g_object_get_data(G_OBJECT(dialog), "installer-install-dialog");
    g_autoptr(GError) error = NULL;
    g_autofree char *line = g_data_input_stream_read_line_finish_utf8(G_DATA_INPUT_STREAM(source), result, NULL, &error);
    if (g_cancellable_is_cancelled(view->cancel) || view->state == CLOSED)
        return;
    if (!line) {
        finish(view, view->state == RUNNING ? "install.lost_running" : "install.lost",
               error ? error->message : NULL);
        return;
    }

    struct json_object *message = json_tokener_parse(line);
    const char *event = string_member(message, "event");
    gboolean keep_reading = FALSE;
    if (json_object_get_int(member(message, "protocol", json_type_int)) != PROTOCOL_VERSION || !event) {
        finish(view, "install.protocol", NULL);
    } else if (view->state == VERIFYING && !strcmp(event, "plan") && show_plan(view, message)) {
        /* Keep listening while the user reviews this exact plan: the worker can end the session. */
        keep_reading = TRUE;
    } else if (view->state == READY && !strcmp(event, "expired")) {
        finish(view, "install.expired", NULL);
    } else if (!strcmp(event, "error")) {
        gboolean attempted = json_object_get_boolean(member(message, "attempted", json_type_boolean));
        finish(view, attempted ? "install.failed_running" : "install.refused", string_member(message, "detail"));
    } else if (view->state == RUNNING && !strcmp(event, "finished") &&
               !g_strcmp0(view->digest, string_member(message, "digest"))) {
        finish(view, "install.finished",
               tr(view->text, view->signed_boot ? "install.restart_signed" : "install.restart"));
    } else if (view->state == VERIFYING && !strcmp(event, "verifying")) {
        set_status(view, "install.verifying");
        keep_reading = TRUE;
    } else if (view->state == VERIFYING && !strcmp(event, "preparing")) {
        const char *stage = string_member(message, "stage");
        static const char *const stages[] = {
            "fetch_sources", "fetch_stage3", "fetch_repository", "fetch_kernel",
            "unpack_sources", "resolve_packages", "fetch_packages", "verify_packages",
            "merge_packages", "build_initramfs", "archive_system", NULL
        };
        if (stage && g_strv_contains(stages, stage)) {
            g_autofree char *key = g_strconcat("install.", stage, NULL);
            set_status(view, key);
            keep_reading = TRUE;
        } else {
            finish(view, "install.protocol", NULL);
        }
    } else if (view->state == RUNNING && !strcmp(event, "accepted")) {
        keep_reading = TRUE;
    } else if (view->state == RUNNING && !strcmp(event, "progress")) {
        const char *stage = string_member(message, "stage");
        const char *state = string_member(message, "state");
        if (stage && state) {
            g_autofree char *key = g_strconcat("install.stage.", stage, NULL);
            gtk_label_set_text(GTK_LABEL(view->status), tr(view->text, key));
        }
        keep_reading = TRUE;
    } else {
        finish(view, "install.protocol", NULL);
    }
    json_object_put(message);
    if (keep_reading)
        wait_for_event(view);
}

static void on_response(GtkDialog *dialog, gint response, gpointer data)
{
    InstallDialog *view = data;
    if (response == GTK_RESPONSE_APPLY) {
        if (view->state != READY ||
            !gtk_widget_is_sensitive(gtk_dialog_get_widget_for_response(dialog, GTK_RESPONSE_APPLY)))
            return;
        struct json_object *object = request("approve");
        json_object_object_add(object, "digest", json_object_new_string(view->digest));
        json_object_object_add(object, "password", json_object_new_string(gtk_entry_get_text(GTK_ENTRY(view->password))));
        if (view->passphrase)
            json_object_object_add(object, "disk_passphrase",
                                   json_object_new_string(gtk_entry_get_text(GTK_ENTRY(view->passphrase))));
        g_autoptr(GError) error = NULL;
        gboolean sent = send_request(view, object, &error);
        json_object_put(object);
        clear_secrets(view);
        if (!sent) {
            finish(view, "install.lost_running", error->message);
            return;
        }
        view->state = RUNNING;
        gtk_widget_hide(view->form);
        gtk_widget_show(view->spinner);
        gtk_spinner_start(GTK_SPINNER(view->spinner));
        gtk_dialog_set_response_sensitive(dialog, GTK_RESPONSE_APPLY, FALSE);
        gtk_dialog_set_response_sensitive(dialog, GTK_RESPONSE_CLOSE, FALSE);
        set_status(view, "install.running");
    } else if (view->state != RUNNING)
        gtk_widget_destroy(GTK_WIDGET(dialog));
}

static gboolean on_delete(GtkWidget *widget, GdkEvent *event, gpointer data)
{
    (void)widget;
    (void)event;
    InstallDialog *view = data;
    if (view->state != RUNNING)
        gtk_widget_destroy(widget);
    return TRUE;
}

static void on_destroy(GtkWidget *widget, gpointer data)
{
    (void)widget;
    InstallDialog *view = data;
    if (view->cancel)
        g_cancellable_cancel(view->cancel);
    if (view->connection)
        g_socket_close(g_socket_connection_get_socket(view->connection), NULL);
}

static void free_dialog(gpointer data)
{
    InstallDialog *view = data;
    g_clear_object(&view->input);
    g_clear_object(&view->cancel);
    g_clear_object(&view->connection);
    g_free(view->digest);
    g_free(view);
}

static GtkWidget *install_label(const char *value)
{
    GtkWidget *label = gtk_label_new(value);
    gtk_label_set_line_wrap(GTK_LABEL(label), TRUE);
    gtk_label_set_xalign(GTK_LABEL(label), gtk_widget_get_default_direction() == GTK_TEXT_DIR_RTL ? 1 : 0);
    gtk_label_set_selectable(GTK_LABEL(label), TRUE);
    return label;
}

static GtkWidget *add_password(InstallDialog *view, const char *key)
{
    const char *caption = tr(view->text, key);
    GtkWidget *entry = gtk_entry_new();
    GtkWidget *label = gtk_label_new_with_mnemonic(caption);
    gtk_label_set_xalign(GTK_LABEL(label), gtk_widget_get_default_direction() == GTK_TEXT_DIR_RTL ? 1 : 0);
    gtk_label_set_mnemonic_widget(GTK_LABEL(label), entry);
    gtk_entry_set_visibility(GTK_ENTRY(entry), FALSE);
    gtk_entry_set_input_purpose(GTK_ENTRY(entry), GTK_INPUT_PURPOSE_PASSWORD);
    gtk_entry_set_max_length(GTK_ENTRY(entry), 255);
    gtk_box_pack_start(GTK_BOX(view->form), label, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(view->form), entry, FALSE, FALSE, 0);
    g_signal_connect(entry, "changed", G_CALLBACK(consent_changed), view);
    return entry;
}

void install_dialog(GtkWindow *parent, const Translations *text,
                    const InstallConfig *config, const Disk *disk)
{
    InstallDialog *view = g_new0(InstallDialog, 1);
    view->text = text;
    view->state = VERIFYING;
    view->dialog = gtk_dialog_new_with_buttons(tr(text, "install.title"), parent,
        GTK_DIALOG_MODAL | GTK_DIALOG_DESTROY_WITH_PARENT,
        tr(text, "nav.close"), GTK_RESPONSE_CLOSE, tr(text, "install.erase"), GTK_RESPONSE_APPLY, NULL);
    g_object_set_data_full(G_OBJECT(view->dialog), "installer-install-dialog", view, free_dialog);
    gtk_window_set_default_size(GTK_WINDOW(view->dialog), 710, 530);
    GtkWidget *container = gtk_dialog_get_content_area(GTK_DIALOG(view->dialog));
    GtkWidget *viewport = gtk_scrolled_window_new(NULL, NULL);
    gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(viewport), GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
    gtk_box_pack_start(GTK_BOX(container), viewport, TRUE, TRUE, 0);
    GtkWidget *content = gtk_box_new(GTK_ORIENTATION_VERTICAL, 10);
    gtk_container_set_border_width(GTK_CONTAINER(content), 14);
    gtk_container_add(GTK_CONTAINER(viewport), content);

    view->status = install_label(tr(text, "install.verifying"));
    view->summary = install_label("");
    view->spinner = gtk_spinner_new();
    gtk_widget_set_halign(view->spinner, GTK_ALIGN_START);
    gtk_box_pack_start(GTK_BOX(content), view->status, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(content), view->spinner, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(content), view->summary, FALSE, FALSE, 0);
    view->form = gtk_box_new(GTK_ORIENTATION_VERTICAL, 8);
    gtk_box_pack_start(GTK_BOX(content), view->form, FALSE, FALSE, 0);
    GtkWidget *expander = gtk_expander_new(tr(text, "install.full_plan"));
    GtkWidget *scroll = gtk_scrolled_window_new(NULL, NULL);
    gtk_widget_set_size_request(scroll, -1, 200);
    view->details = gtk_text_view_new();
    gtk_text_view_set_editable(GTK_TEXT_VIEW(view->details), FALSE);
    gtk_text_view_set_monospace(GTK_TEXT_VIEW(view->details), TRUE);
    gtk_text_view_set_wrap_mode(GTK_TEXT_VIEW(view->details), GTK_WRAP_WORD_CHAR);
    atk_object_set_name(gtk_widget_get_accessible(view->details), tr(text, "install.full_plan"));
    gtk_container_add(GTK_CONTAINER(scroll), view->details);
    gtk_container_add(GTK_CONTAINER(expander), scroll);
    gtk_box_pack_start(GTK_BOX(view->form), expander, FALSE, FALSE, 0);
    view->consent = gtk_check_button_new_with_label(tr(text, "install.consent"));
    GtkWidget *consent_label = gtk_bin_get_child(GTK_BIN(view->consent));
    gtk_label_set_line_wrap(GTK_LABEL(consent_label), TRUE);
    gtk_box_pack_start(GTK_BOX(view->form), view->consent, FALSE, FALSE, 0);
    view->password = add_password(view, "install.password");
    view->repeat = add_password(view, "install.repeat");
    if (g_str_equal(config_get(config, OPT_ENCRYPTION), "luks2")) {
        view->passphrase = add_password(view, "install.passphrase");
        view->passphrase_repeat = add_password(view, "install.passphrase_repeat");
        gtk_box_pack_start(GTK_BOX(view->form), install_label(tr(text, "install.passphrase_hint")), FALSE, FALSE, 0);
    }
    g_signal_connect(view->consent, "toggled", G_CALLBACK(consent_changed), view);
    g_signal_connect(view->dialog, "response", G_CALLBACK(on_response), view);
    g_signal_connect(view->dialog, "delete-event", G_CALLBACK(on_delete), view);
    g_signal_connect(view->dialog, "destroy", G_CALLBACK(on_destroy), view);
    gtk_dialog_set_default_response(GTK_DIALOG(view->dialog), GTK_RESPONSE_CLOSE);
    gtk_dialog_set_response_sensitive(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY, FALSE);
    gtk_style_context_add_class(gtk_widget_get_style_context(
        gtk_dialog_get_widget_for_response(GTK_DIALOG(view->dialog), GTK_RESPONSE_APPLY)), "destructive-action");

    gtk_widget_show_all(view->dialog);
    gtk_widget_hide(view->form);
    gtk_spinner_start(GTK_SPINNER(view->spinner));
    g_autoptr(GSocketClient) client = g_socket_client_new();
    g_socket_client_set_timeout(client, 4);
    g_autoptr(GSocketAddress) address = g_unix_socket_address_new(WORKER_SOCKET);
    g_autoptr(GError) error = NULL;
    view->connection = g_socket_client_connect(client, G_SOCKET_CONNECTABLE(address), NULL, &error);
    if (!view->connection) {
        finish(view, "install.unavailable", error->message);
        return;
    }
    GSocket *socket = g_socket_connection_get_socket(view->connection);
    g_autoptr(GCredentials) credentials = g_socket_get_credentials(socket, &error);
    if (!credentials || g_credentials_get_unix_user(credentials, &error) != 0) {
        finish(view, "install.untrusted", NULL);
        return;
    }
    prepare_request(view, config, disk, &error);
    if (error) {
        finish(view, "install.lost", error->message);
        return;
    }
    g_socket_set_timeout(socket, 0);
    view->cancel = g_cancellable_new();
    view->input = g_data_input_stream_new(g_io_stream_get_input_stream(G_IO_STREAM(view->connection)));
    wait_for_event(view);
}
