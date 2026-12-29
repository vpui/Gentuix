#define _GNU_SOURCE

#include "draft_import.h"
#include "execution.h"
#include "i18n.h"
#include "install_ui.h"
#include "sandbox.h"

#include <errno.h>
#include <fcntl.h>
#include <gtk/gtk.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct {
    InstallConfig config;
    Translations text;
    GPtrArray *profiles;
    Hardware *hardware;
    GtkWidget *window, *header, *root, *sidebar, *search, *results, *scroll, *content;
    GtkWidget *back, *next, *defaults, *copy_feedback;
    GtkWidget *fields[OPT_COUNT];
    enum Page page;
    enum Option refocus, reveal_option;
    char *system_font;
    guint repaint_source, reveal_source;
    gulong reveal_handler;
    gboolean imported_preferences;
} Wizard;

typedef struct {
    Wizard *wizard;
    enum Option option;
} OptionBinding;

static const char *message(Wizard *wizard, const char *group, const char *id)
{
    g_autofree char *key = g_strconcat(group, ".", id, NULL);
    const char *localized = tr(&wizard->text, key);
    return localized == key ? id : localized;
}

static GtkWidget *label(const char *text, const char *css_class)
{
    GtkWidget *widget = gtk_label_new(text);
    gtk_label_set_xalign(GTK_LABEL(widget), gtk_widget_get_default_direction() == GTK_TEXT_DIR_RTL ? 1 : 0);
    gtk_label_set_line_wrap(GTK_LABEL(widget), TRUE);
    gtk_label_set_line_wrap_mode(GTK_LABEL(widget), PANGO_WRAP_WORD_CHAR);
    if (css_class)
        gtk_style_context_add_class(gtk_widget_get_style_context(widget), css_class);
    return widget;
}

static void append(GtkWidget *parent, GtkWidget *child)
{
    gtk_box_pack_start(GTK_BOX(parent), child, FALSE, FALSE, 0);
}

static void clear(GtkWidget *container)
{
    GList *children = gtk_container_get_children(GTK_CONTAINER(container));
    for (GList *item = children; item; item = item->next)
        gtk_widget_destroy(GTK_WIDGET(item->data));
    g_list_free(children);
}

static gboolean option_visible(Wizard *wizard, enum Option option)
{
    return config_level(&wizard->config) >= options[option].level &&
           (!options[option].hyprland_only || config_hyprland(&wizard->config));
}

static const DesktopProfile *selected_profile(Wizard *wizard)
{
    return profiles_find(wizard->profiles, config_get(&wizard->config, OPT_PROFILE));
}

static const char *profile_name(Wizard *wizard, const DesktopProfile *profile)
{
    return !g_strcmp0(profile->id, "none") ? tr(&wizard->text, "profile.none") : profile->name;
}

static char *disk_title(const Disk *disk)
{
    g_autofree char *size = g_format_size_full(disk->size_bytes, G_FORMAT_SIZE_IEC_UNITS);
    return g_strdup_printf("/dev/%s  ·  %s%s%s", disk->name, size,
                           *disk->model ? "  ·  " : "", disk->model);
}

static void show_page(Wizard *wizard, enum Page page);

static gboolean reveal_field(gpointer data)
{
    Wizard *wizard = data;
    wizard->reveal_source = 0;
    GtkWidget *input = wizard->fields[wizard->reveal_option];
    if (!input || !gtk_widget_get_mapped(input))
        return G_SOURCE_REMOVE;

    gtk_widget_grab_focus(input);
    GtkWidget *item = gtk_widget_get_parent(input);
    GtkAdjustment *vertical = gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(wizard->scroll));
    gdouble page = gtk_adjustment_get_page_size(vertical);
    if (gtk_widget_get_allocated_height(item) > page)
        item = input;
    gint top;
    if (page > 0 && gtk_widget_translate_coordinates(item, wizard->content, 0, 0, NULL, &top))
        gtk_adjustment_clamp_page(vertical, MAX(0, top - 6),
                                  top + gtk_widget_get_allocated_height(item) + 6);
    return G_SOURCE_REMOVE;
}

static void reveal_after_allocation(GtkWidget *input, GtkAllocation *allocation, gpointer data)
{
    Wizard *wizard = data;
    if (allocation->height <= 1)
        return;
    g_signal_handler_disconnect(input, wizard->reveal_handler);
    wizard->reveal_handler = 0;
    wizard->reveal_source = g_idle_add_full(G_PRIORITY_LOW, reveal_field, wizard, NULL);
}

static void queue_reveal(Wizard *wizard, enum Option option)
{
    GtkWidget *input = wizard->fields[option];
    if (!input)
        return;

    wizard->reveal_option = option;
    /* A new page can still have GTK's initial 1×1 allocation. Wait for the
     * viewport to finish calculating its scroll range before revealing a row. */
    if (gtk_widget_get_allocated_height(input) <= 1)
        wizard->reveal_handler = g_signal_connect_after(input, "size-allocate",
                                                        G_CALLBACK(reveal_after_allocation), wizard);
    else
        wizard->reveal_source = g_idle_add_full(G_PRIORITY_LOW, reveal_field, wizard, NULL);
}

static gboolean repaint(gpointer data)
{
    Wizard *wizard = data;
    wizard->repaint_source = 0;
    show_page(wizard, wizard->page);
    queue_reveal(wizard, wizard->refocus);
    return G_SOURCE_REMOVE;
}

static void queue_repaint(Wizard *wizard)
{
    if (!wizard->repaint_source)
        wizard->repaint_source = g_idle_add(repaint, wizard);
}

static void option_changed(GtkWidget *widget, gpointer data)
{
    OptionBinding *binding = data;
    Wizard *wizard = binding->wizard;
    enum Option option = binding->option;
    const char *value = GTK_IS_ENTRY(widget) ? gtk_entry_get_text(GTK_ENTRY(widget))
                                           : gtk_combo_box_get_active_id(GTK_COMBO_BOX(widget));
    if (!value || !config_set(&wizard->config, option, value))
        return;
    if (option == OPT_DISK) {
        const Disk *disk = hardware_disk(wizard->hardware, value);
        g_autofree char *fingerprint = disk_fingerprint(disk);
        config_bind_disk(&wizard->config, fingerprint);
    }
    if (option == OPT_LANGUAGE || option == OPT_LEVEL || option == OPT_PROFILE || option == OPT_TEXT_SCALE ||
        (options[option].hyprland_only && options[option].kind == KIND_CHOICE)) {
        wizard->refocus = option;
        queue_repaint(wizard);
    }
}

static void append_item(GtkWidget *widget, const char *id, const char *caption)
{
    gtk_combo_box_text_append(GTK_COMBO_BOX_TEXT(widget), id, caption);
}

static gboolean combo_scroll(GtkWidget *combo, GdkEventScroll *event, gpointer data)
{
    (void)data;
    gboolean open = FALSE;
    g_object_get(combo, "popup-shown", &open, NULL);
    if (open)
        return FALSE;

    /* Returning FALSE would also let GtkComboBox change the active item. */
    GtkWidget *scroll = gtk_widget_get_ancestor(combo, GTK_TYPE_SCROLLED_WINDOW);
    if (scroll)
        gtk_widget_event(scroll, (GdkEvent *)event);
    return TRUE;
}

static GtkWidget *field(Wizard *wizard, enum Option option)
{
    const OptionSpec *spec = &options[option];
    const char *value = config_get(&wizard->config, option);
    GtkWidget *input = spec->kind == KIND_TEXT ? gtk_entry_new() : gtk_combo_box_text_new();

    switch (spec->kind) {
    case KIND_TEXT:
        gtk_entry_set_max_length(GTK_ENTRY(input), 1024);
        gtk_entry_set_width_chars(GTK_ENTRY(input), 16);
        gtk_entry_set_text(GTK_ENTRY(input), value);
        break;
    case KIND_LANGUAGE:
        for (guint i = 0; i < wizard->text.catalog->len; ++i) {
            const Language *language = g_ptr_array_index(wizard->text.catalog, i);
            g_autofree char *caption = g_strdup_printf("%s  ·  %s", language->name,
                message(wizard, "translation", language->status));
            append_item(input, language->id, caption);
        }
        break;
    case KIND_PROFILE:
        for (guint i = 0; i < wizard->profiles->len; ++i) {
            const DesktopProfile *profile = g_ptr_array_index(wizard->profiles, i);
            g_autofree char *caption = g_strdup_printf("%s  ·  %s", profile_name(wizard, profile),
                message(wizard, "profile", profile->status));
            append_item(input, profile->id, caption);
        }
        break;
    case KIND_DISK:
        append_item(input, "", tr(&wizard->text, "lookup.blank"));
        for (guint i = 0; i < wizard->hardware->disks->len; ++i) {
            const Disk *disk = g_ptr_array_index(wizard->hardware->disks, i);
            if (!disk->read_only && disk->size_bytes && disk->use_known && !disk->in_use) {
                g_autofree char *title = disk_title(disk);
                g_autofree char *caption = disk->removable ?
                    g_strdup_printf("%s  ·  %s", title, tr(&wizard->text, "hardware.removable")) : g_strdup(title);
                append_item(input, disk->name, caption);
            }
        }
        break;
    case KIND_CHOICE: {
        g_auto(GStrv) choices = g_strsplit(spec->choices, "|", -1);
        for (guint i = 0; choices[i]; ++i)
            append_item(input, choices[i], message(wizard, "choice", choices[i]));
        break;
    }
    }

    if (spec->kind != KIND_TEXT && !gtk_combo_box_set_active_id(GTK_COMBO_BOX(input), value)) {
        if (spec->kind == KIND_DISK && *value) {
            append_item(input, value, tr(&wizard->text, "lookup.unknown_disk"));
            gtk_combo_box_set_active_id(GTK_COMBO_BOX(input), value);
        } else {
            gtk_combo_box_set_active(GTK_COMBO_BOX(input), 0);
        }
    }

    OptionBinding *binding = g_new(OptionBinding, 1);
    *binding = (OptionBinding){wizard, option};
    g_object_set_data_full(G_OBJECT(input), "installer-setting", binding, g_free);
    g_signal_connect(input, "changed", G_CALLBACK(option_changed), binding);
    if (GTK_IS_COMBO_BOX(input))
        g_signal_connect(input, "scroll-event", G_CALLBACK(combo_scroll), NULL);
    wizard->fields[option] = input;
    return input;
}

static GtkWidget *summary_row(const char *title, const char *value)
{
    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 4);
    append(box, label(title, "setting-label"));
    GtkWidget *text = label(value, NULL);
    gtk_label_set_selectable(GTK_LABEL(text), TRUE);
    append(box, text);
    return box;
}

static void add_field(Wizard *wizard, enum Option option)
{
    const OptionSpec *spec = &options[option];
    GtkWidget *group = gtk_box_new(GTK_ORIENTATION_VERTICAL, 6);
    GtkWidget *input = field(wizard, option);
    GtkWidget *name = label(message(wizard, "option", spec->id), "setting-label");
    gtk_label_set_mnemonic_widget(GTK_LABEL(name), input);
    atk_object_set_name(gtk_widget_get_accessible(input), gtk_label_get_text(GTK_LABEL(name)));
    append(group, name);
    append(group, input);

    g_autofree char *key = g_strconcat("help.", spec->id, NULL);
    const char *hint = tr(&wizard->text, key);
    if (hint != key) {
        append(group, label(hint, "hint"));
        atk_object_set_description(gtk_widget_get_accessible(input), hint);
    }
    append(wizard->content, group);
}

static void show_disks(Wizard *wizard)
{
    append(wizard->content, label(tr(&wizard->text, "hardware.disks"), "section"));
    if (!wizard->hardware->disks->len)
        append(wizard->content, label(tr(&wizard->text, "hardware.no_disks"), "hint"));

    for (guint i = 0; i < wizard->hardware->disks->len; ++i) {
        const Disk *disk = g_ptr_array_index(wizard->hardware->disks, i);
        g_autofree char *title = disk_title(disk);
        const char *identifier = *disk->wwid ? disk->wwid : *disk->serial ? disk->serial : disk->device_number;
        g_autofree char *partitions = g_strjoinv(", ", disk->partitions);
        g_autoptr(GString) details = g_string_new(NULL);
        g_string_append_printf(details, "%s  %s\n%s  %s",
            tr(&wizard->text, "hardware.identifier"), identifier,
            tr(&wizard->text, "hardware.partitions"), *partitions ? partitions : tr(&wizard->text, "choice.none"));
        if (disk->logical_sector_bytes)
            g_string_append_printf(details, "\n%s  %" G_GUINT64_FORMAT " B",
                tr(&wizard->text, "hardware.logical_sector"), disk->logical_sector_bytes);
        if (disk->physical_sector_bytes)
            g_string_append_printf(details, "\n%s  %" G_GUINT64_FORMAT " B",
                tr(&wizard->text, "hardware.physical_sector"), disk->physical_sector_bytes);
        if (disk->read_only)
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "hardware.readonly"));
        if (disk->removable)
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "hardware.removable"));
        if (!disk->use_known)
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "issue.disk_use_unknown"));
        else if (disk->in_use)
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "hardware.using"));
        append(wizard->content, summary_row(title, details->str));
    }
}

static void show_hardware(Wizard *wizard)
{
    Hardware *hardware = wizard->hardware;
    g_autofree char *ram = g_strdup_printf("%" G_GUINT64_FORMAT " MiB", hardware->ram_mib);
    append(wizard->content, summary_row(tr(&wizard->text, "hardware.arch"), hardware->arch));
    append(wizard->content, summary_row(tr(&wizard->text, "hardware.kernel"), hardware->kernel));
    append(wizard->content, summary_row(tr(&wizard->text, "hardware.firmware"), hardware->efi ? "UEFI" : "BIOS"));
    append(wizard->content, summary_row(tr(&wizard->text, "hardware.ram"), ram));
    append(wizard->content, label(tr(&wizard->text, "hardware.graphics"), "section"));
    guint graphics_count = hardware->graphics ? hardware->graphics->len : 0;
    if (!graphics_count)
        append(wizard->content, label(tr(&wizard->text, "hardware.no_graphics"), "hint"));
    for (guint i = 0; i < graphics_count; ++i) {
        const GraphicsDevice *device = g_ptr_array_index(hardware->graphics, i);
        g_autofree char *description = g_strdup_printf("%s (%s:%s)", device->address,
                                                        device->vendor_id, device->device_id);
        const char *driver = device->driver ? device->driver : tr(&wizard->text, "hardware.no_graphics_driver");
        append(wizard->content, summary_row(description, driver));
    }
    add_field(wizard, OPT_GRAPHICS);
    show_disks(wizard);
}

static void show_profile(Wizard *wizard)
{
    const DesktopProfile *profile = selected_profile(wizard);
    if (!profile) {
        append(wizard->content, label(tr(&wizard->text, "desktop.profile_missing"), "hint"));
        return;
    }

    append(wizard->content, summary_row(tr(&wizard->text, "desktop.status"),
                                       message(wizard, "profile", profile->status)));
    append(wizard->content, summary_row(tr(&wizard->text, "desktop.repository"), profile->repository));
    if (profile->repository_url && *profile->repository_url)
        append(wizard->content, label(profile->repository_url, "hint"));
    if (profile->revision && *profile->revision)
        append(wizard->content, summary_row(tr(&wizard->text, "desktop.revision"), profile->revision));
    g_auto(GStrv) candidate_atoms = profile_candidate_atoms(profile, &wizard->config);
    if (candidate_atoms[0]) {
        g_autofree char *atoms = g_strjoinv(", ", candidate_atoms);
        append(wizard->content, summary_row(tr(&wizard->text, "desktop.atoms"), atoms));
    }
}

static void copy_draft(GtkWidget *button, gpointer data)
{
    Wizard *wizard = data;
    const char *json = g_object_get_data(G_OBJECT(button), "installer-draft");
    GtkClipboard *clipboard = gtk_clipboard_get_for_display(gtk_widget_get_display(wizard->window),
                                                           GDK_SELECTION_CLIPBOARD);
    gtk_clipboard_set_text(clipboard, json, -1);
    gtk_label_set_text(GTK_LABEL(wizard->copy_feedback), tr(&wizard->text, "review.copied"));
}

static const char *summary_value(Wizard *wizard, enum Option option, const char *value)
{
    if (!*value)
        return tr(&wizard->text, "choice.none");
    switch (options[option].kind) {
    case KIND_CHOICE:
        return message(wizard, "choice", value);
    case KIND_PROFILE: {
        const DesktopProfile *profile = profiles_find(wizard->profiles, value);
        return profile ? profile_name(wizard, profile) : value;
    }
    case KIND_LANGUAGE:
        for (guint i = 0; i < wizard->text.catalog->len; ++i) {
            const Language *language = g_ptr_array_index(wizard->text.catalog, i);
            if (g_str_equal(language->id, value))
                return language->name;
        }
        return value;
    case KIND_DISK:
    case KIND_TEXT:
        return value;
    }
    return value;
}

static void show_overrides(Wizard *wizard)
{
    append(wizard->content, label(tr(&wizard->text, "review.overrides"), "section"));
    gboolean any = FALSE;
    for (enum Option option = 0; option < OPT_COUNT; ++option) {
        const OptionSpec *spec = &options[option];
        const char *value = config_get(&wizard->config, option);
        if (g_str_equal(value, spec->initial))
            continue;

        any = TRUE;
        g_autoptr(GString) details = g_string_new(NULL);
        g_string_append_printf(details, "%s  ·  %s\n%s  ·  %s",
            tr(&wizard->text, "review.override_default"), summary_value(wizard, option, spec->initial),
            tr(&wizard->text, "review.override_selected"), summary_value(wizard, option, value));
        if (spec->hyprland_only && !config_hyprland(&wizard->config))
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "review.override_inactive"));
        else if (!option_visible(wizard, option))
            g_string_append_printf(details, "\n%s", tr(&wizard->text, "review.override_hidden"));

        append(wizard->content, summary_row(message(wizard, "option", spec->id), details->str));
    }
    if (!any)
        append(wizard->content, label(tr(&wizard->text, "review.override_none"), "hint"));
}

static void prepare_install(GtkButton *button, gpointer data)
{
    (void)button;
    Wizard *wizard = data;
    const Disk *disk = hardware_disk(wizard->hardware, config_get(&wizard->config, OPT_DISK));
    if (disk)
        install_dialog(GTK_WINDOW(wizard->window), &wizard->text, &wizard->config, disk);
}

static void show_review(Wizard *wizard)
{
    const DesktopProfile *profile = selected_profile(wizard);
    g_autoptr(DraftPlan) plan = plan_build(&wizard->config, profile, wizard->hardware);
    append(wizard->content, label(tr(&wizard->text, execution_blocker(plan)), "callout"));
    GtkWidget *prepare = gtk_button_new_with_label(tr(&wizard->text, "install.prepare"));
    gtk_widget_set_halign(prepare, GTK_ALIGN_START);
    gtk_style_context_add_class(gtk_widget_get_style_context(prepare), "suggested-action");
    gboolean valid = g_str_equal(execution_blocker(plan), "review.draft_only");
    const char *desktop = config_get(&wizard->config, OPT_PROFILE);
    const char *const reference_profiles[] = {
        "none", "hyprland", "plasma", "gnome", "xfce", "lxqt", "mate", "cinnamon", "i3", NULL
    };
    gtk_widget_set_sensitive(prepare, valid && g_strv_contains(reference_profiles, desktop));
    g_signal_connect(prepare, "clicked", G_CALLBACK(prepare_install), wizard);
    append(wizard->content, prepare);
    append(wizard->content, label(tr(&wizard->text, "install.scope"), "hint"));
    if (wizard->imported_preferences && !*config_get(&wizard->config, OPT_DISK))
        append(wizard->content, label(tr(&wizard->text, "import.applied"), "hint"));
    const char *storage_message = g_str_equal(config_get(&wizard->config, OPT_LAYOUT), "whole_disk")
                                  ? "review.erase_target" : "review.mapping_needed";
    append(wizard->content, label(tr(&wizard->text, storage_message), "hint"));

    char *json = plan_json(plan);
    GtkWidget *copy = gtk_button_new_with_label(tr(&wizard->text, "review.copy"));
    gtk_widget_set_halign(copy, GTK_ALIGN_START);
    g_object_set_data_full(G_OBJECT(copy), "installer-draft", json, g_free);
    g_signal_connect(copy, "clicked", G_CALLBACK(copy_draft), wizard);
    append(wizard->content, copy);
    wizard->copy_feedback = label("", "hint");
    append(wizard->content, wizard->copy_feedback);

    append(wizard->content, label(tr(&wizard->text, "review.proposed"), "section"));
    const enum Option important[] = {OPT_PROFILE, OPT_INIT, OPT_HOST, OPT_ACCOUNT,
                                     OPT_SYSTEM_LANGUAGE, OPT_DISK, OPT_LAYOUT, OPT_FS, OPT_ENCRYPTION,
                                     OPT_FIRMWARE, OPT_SECURE_BOOT, OPT_PACKAGE_MODE};
    for (guint i = 0; i < G_N_ELEMENTS(important); ++i) {
        enum Option option = important[i];
        const char *value = config_get(&wizard->config, option);
        append(wizard->content, summary_row(message(wizard, "option", options[option].id),
                                           summary_value(wizard, option, value)));
    }

    append(wizard->content, label(tr(&wizard->text, "review.issues"), "section"));
    guint errors = 0;
    for (guint i = 0; i < plan->issues->len; ++i)
        errors += g_array_index(plan->issues, ConfigIssue, i).error;
    g_autofree char *error_count = tr_count(&wizard->text, "review.errors", errors);
    append(wizard->content, label(error_count, "setting-label"));

    for (guint i = 0; i < plan->issues->len; ++i) {
        ConfigIssue issue = g_array_index(plan->issues, ConfigIssue, i);
        GtkWidget *row = summary_row(tr(&wizard->text, issue.error ? "review.error" : "review.pending"),
                                     tr(&wizard->text, issue.id));
        append(wizard->content, row);
    }

    show_overrides(wizard);

    GtkWidget *expander = gtk_expander_new(tr(&wizard->text, "review.details"));
    GtkWidget *editor = gtk_text_view_new();
    gtk_text_view_set_monospace(GTK_TEXT_VIEW(editor), TRUE);
    gtk_text_view_set_editable(GTK_TEXT_VIEW(editor), FALSE);
    gtk_text_view_set_wrap_mode(GTK_TEXT_VIEW(editor), GTK_WRAP_CHAR);
    gtk_text_buffer_set_text(gtk_text_view_get_buffer(GTK_TEXT_VIEW(editor)), json, -1);
    atk_object_set_name(gtk_widget_get_accessible(editor), tr(&wizard->text, "review.json"));
    gtk_container_add(GTK_CONTAINER(expander), editor);
    append(wizard->content, expander);
}

static char *read_import_file(const char *path, gsize *size)
{
    /* Inspect without opening a device or following the selected final link. */
    int entry = open(path, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (entry < 0)
        return NULL;
    struct stat info;
    if (fstat(entry, &info) < 0 || !S_ISREG(info.st_mode) ||
        info.st_size <= 0 || info.st_size > DRAFT_IMPORT_MAX_BYTES) {
        close(entry);
        return NULL;
    }

    char descriptor[64];
    g_snprintf(descriptor, sizeof descriptor, "/proc/self/fd/%d", entry);
    int fd = open(descriptor, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    close(entry);
    if (fd < 0)
        return NULL;

    g_autoptr(GString) data = g_string_sized_new((gsize)info.st_size);
    char buffer[4096];
    while (data->len <= DRAFT_IMPORT_MAX_BYTES) {
        ssize_t count = read(fd, buffer, MIN(sizeof buffer, DRAFT_IMPORT_MAX_BYTES + 1 - data->len));
        if (count == 0) {
            close(fd);
            *size = data->len;
            return g_string_free(g_steal_pointer(&data), FALSE);
        }
        if (count > 0)
            g_string_append_len(data, buffer, count);
        else if (errno != EINTR)
            break;
    }
    close(fd);
    return NULL;
}

static gboolean import_catalog_matches(Wizard *wizard, const InstallConfig *imported)
{
    if (!profiles_find(wizard->profiles, config_get(imported, OPT_PROFILE)))
        return FALSE;
    const char *requested = config_get(imported, OPT_LANGUAGE);
    for (guint i = 0; i < wizard->text.catalog->len; ++i) {
        const Language *language = g_ptr_array_index(wizard->text.catalog, i);
        if (g_str_equal(language->id, requested))
            return TRUE;
    }
    return FALSE;
}

static void import_error(Wizard *wizard, const char *reason)
{
    GtkWidget *dialog = gtk_message_dialog_new(GTK_WINDOW(wizard->window),
        GTK_DIALOG_MODAL | GTK_DIALOG_DESTROY_WITH_PARENT, GTK_MESSAGE_ERROR, GTK_BUTTONS_NONE,
        "%s", tr(&wizard->text, "import.failed"));
    gtk_message_dialog_format_secondary_text(GTK_MESSAGE_DIALOG(dialog), "%s", tr(&wizard->text, reason));
    gtk_dialog_add_button(GTK_DIALOG(dialog), tr(&wizard->text, "nav.close"), GTK_RESPONSE_CLOSE);
    g_signal_connect_swapped(dialog, "response", G_CALLBACK(gtk_widget_destroy), dialog);
    gtk_widget_show(dialog);
}

static void import_selected(GtkDialog *dialog, gint response, gpointer data)
{
    Wizard *wizard = data;
    g_autofree char *path = NULL;
    if (response == GTK_RESPONSE_ACCEPT)
        path = gtk_file_chooser_get_filename(GTK_FILE_CHOOSER(dialog));
    gtk_widget_destroy(GTK_WIDGET(dialog));
    if (!path)
        return;

    gsize size;
    g_autofree char *bytes = read_import_file(path, &size);
    if (!bytes) {
        import_error(wizard, "import.file");
        return;
    }

    InstallConfig imported;
    config_init(&imported);
    enum DraftImportResult result = draft_import_preferences(&imported, bytes, size);
    const char *error = NULL;
    if (result != DRAFT_IMPORT_OK)
        error = result == DRAFT_IMPORT_INVALID ? "import.invalid" : "import.unsupported";
    else if (!import_catalog_matches(wizard, &imported))
        error = "import.catalog";
    if (error) {
        config_clear(&imported);
        import_error(wizard, error);
        return;
    }

    config_clear(&wizard->config);
    wizard->config = imported;
    wizard->imported_preferences = TRUE;
    show_page(wizard, PAGE_REVIEW);
}

static void import_draft(GtkButton *button, gpointer data)
{
    (void)button;
    Wizard *wizard = data;
    GtkWidget *dialog = gtk_file_chooser_dialog_new(tr(&wizard->text, "import.title"),
        GTK_WINDOW(wizard->window), GTK_FILE_CHOOSER_ACTION_OPEN,
        tr(&wizard->text, "import.cancel"), GTK_RESPONSE_CANCEL,
        tr(&wizard->text, "import.load"), GTK_RESPONSE_ACCEPT, NULL);
    gtk_window_set_modal(GTK_WINDOW(dialog), TRUE);
    gtk_window_set_destroy_with_parent(GTK_WINDOW(dialog), TRUE);
    gtk_file_chooser_set_local_only(GTK_FILE_CHOOSER(dialog), TRUE);
    GtkFileFilter *json = gtk_file_filter_new();
    gtk_file_filter_set_name(json, tr(&wizard->text, "import.filter"));
    gtk_file_filter_add_pattern(json, "*.json");
    gtk_file_chooser_add_filter(GTK_FILE_CHOOSER(dialog), json);
    gtk_dialog_set_default_response(GTK_DIALOG(dialog), GTK_RESPONSE_ACCEPT);
    g_signal_connect(dialog, "response", G_CALLBACK(import_selected), wizard);
    gtk_widget_show(dialog);
}

static void show_import_action(Wizard *wizard)
{
    GtkWidget *button = gtk_button_new_with_label(tr(&wizard->text, "import.open"));
    gtk_widget_set_halign(button, GTK_ALIGN_START);
    g_signal_connect(button, "clicked", G_CALLBACK(import_draft), wizard);
    append(wizard->content, button);
    append(wizard->content, label(tr(&wizard->text, "import.help"), "hint"));
}

static void select_page(GtkButton *button, gpointer data)
{
    Wizard *wizard = data;
    show_page(wizard, GPOINTER_TO_INT(g_object_get_data(G_OBJECT(button), "installer-page")));
}

static void rebuild_sidebar(Wizard *wizard)
{
    clear(wizard->sidebar);
    for (enum Page page = 0; page < PAGE_COUNT; ++page) {
        const char *title = message(wizard, "page", page_ids[page]);
        GtkWidget *button = gtk_button_new();
        gtk_button_set_relief(GTK_BUTTON(button), GTK_RELIEF_NONE);
        GtkWidget *caption = label(title, NULL);
        gtk_container_add(GTK_CONTAINER(button), caption);
        atk_object_set_name(gtk_widget_get_accessible(button), title);
        if (page == wizard->page)
            gtk_style_context_add_class(gtk_widget_get_style_context(button), "current-step");
        g_object_set_data(G_OBJECT(button), "installer-page", GINT_TO_POINTER(page));
        g_signal_connect(button, "clicked", G_CALLBACK(select_page), wizard);
        append(wizard->sidebar, button);
    }
    gtk_widget_show_all(wizard->sidebar);
}

static void pick_search(GtkButton *button, gpointer data)
{
    Wizard *wizard = data;
    enum Option option = GPOINTER_TO_INT(g_object_get_data(G_OBJECT(button), "installer-option"));
    gtk_entry_set_text(GTK_ENTRY(wizard->search), "");
    show_page(wizard, options[option].page);
    queue_reveal(wizard, option);
}

static void search_changed(GtkSearchEntry *entry, gpointer data)
{
    Wizard *wizard = data;
    clear(wizard->results);
    const char *input = gtk_entry_get_text(GTK_ENTRY(entry));
    if (!*input) {
        gtk_widget_hide(wizard->results);
        return;
    }

    g_autofree char *query = g_utf8_casefold(input, -1);
    guint count = 0;
    for (enum Option option = 0; option < OPT_COUNT && count < 8; ++option) {
        if (!option_visible(wizard, option))
            continue;
        const OptionSpec *spec = &options[option];
        const char *title = message(wizard, "option", spec->id);
        g_autofree char *lower = g_utf8_casefold(title, -1);
        if (!strstr(lower, query))
            continue;

        g_autofree char *caption = g_strdup_printf("%s  ·  %s", title,
            message(wizard, "page", page_ids[spec->page]));
        GtkWidget *button = gtk_button_new_with_label(caption);
        gtk_button_set_relief(GTK_BUTTON(button), GTK_RELIEF_NONE);
        g_object_set_data(G_OBJECT(button), "installer-option", GINT_TO_POINTER(option));
        g_signal_connect(button, "clicked", G_CALLBACK(pick_search), wizard);
        append(wizard->results, button);
        ++count;
    }
    if (!count)
        append(wizard->results, label(tr(&wizard->text, "nav.no_results"), "hint"));
    gtk_widget_show_all(wizard->results);
    gtk_widget_show(wizard->results);
}

static void show_page(Wizard *wizard, enum Page page)
{
    if (wizard->reveal_source) {
        g_source_remove(wizard->reveal_source);
        wizard->reveal_source = 0;
    }
    if (wizard->reveal_handler) {
        g_signal_handler_disconnect(wizard->fields[wizard->reveal_option], wizard->reveal_handler);
        wizard->reveal_handler = 0;
    }
    wizard->page = page;
    if (!translations_select(&wizard->text, config_get(&wizard->config, OPT_LANGUAGE))) {
        translations_select(&wizard->text, "en");
        config_set(&wizard->config, OPT_LANGUAGE, "en");
    }
    if (!selected_profile(wizard)) {
        const DesktopProfile *first = g_ptr_array_index(wizard->profiles, 0);
        config_set(&wizard->config, OPT_PROFILE, first->id);
    }
    GtkTextDirection direction = wizard->text.active->rtl ? GTK_TEXT_DIR_RTL : GTK_TEXT_DIR_LTR;
    gtk_widget_set_default_direction(direction);
    const char *zoom = config_get(&wizard->config, OPT_TEXT_SCALE);
    g_autoptr(PangoFontDescription) font = pango_font_description_from_string(wizard->system_font ? wizard->system_font : "Sans 10");
    int size = pango_font_description_get_size(font);
    if (size && !g_str_equal(zoom, "system")) {
        int scaled = size * (int)g_ascii_strtoll(zoom, NULL, 10) / 100;
        if (pango_font_description_get_size_is_absolute(font))
            pango_font_description_set_absolute_size(font, scaled);
        else
            pango_font_description_set_size(font, scaled);
    }
    g_autofree char *font_name = pango_font_description_to_string(font);
    g_object_set(gtk_settings_get_default(), "gtk-font-name", font_name, NULL);

    if (page == PAGE_HARDWARE || page == PAGE_STORAGE || page == PAGE_REVIEW) {
        hardware_free(wizard->hardware);
        wizard->hardware = hardware_probe();
    }

    gtk_window_set_title(GTK_WINDOW(wizard->window), tr(&wizard->text, "window.title"));
    gtk_header_bar_set_subtitle(GTK_HEADER_BAR(wizard->header), tr(&wizard->text, "window.subtitle"));
    gtk_entry_set_placeholder_text(GTK_ENTRY(wizard->search), tr(&wizard->text, "nav.search"));
    atk_object_set_name(gtk_widget_get_accessible(wizard->search), tr(&wizard->text, "nav.search"));
    gtk_button_set_label(GTK_BUTTON(wizard->back), tr(&wizard->text, "nav.back"));
    gtk_button_set_label(GTK_BUTTON(wizard->next),
                         tr(&wizard->text, page == PAGE_REVIEW ? "nav.close" : "nav.next"));
    gtk_button_set_label(GTK_BUTTON(wizard->defaults), tr(&wizard->text, "nav.defaults"));
    gtk_widget_set_sensitive(wizard->back, page > PAGE_WELCOME);
    gtk_widget_set_sensitive(wizard->defaults, page != PAGE_REVIEW);
    rebuild_sidebar(wizard);

    clear(wizard->content);
    memset(wizard->fields, 0, sizeof wizard->fields);
    g_autofree char *position = tr_count(&wizard->text, "nav.position", (guint)page + 1);
    append(wizard->content, label(position, "hint"));
    append(wizard->content, label(message(wizard, "page", page_ids[page]), "page-title"));
    append(wizard->content, label(message(wizard, "desc", page_ids[page]), "hint"));

    if (page == PAGE_HARDWARE)
        show_hardware(wizard);
    else if (page == PAGE_REVIEW)
        show_review(wizard);
    else {
        for (enum Option option = 0; option < OPT_COUNT; ++option) {
            if (options[option].page != page || !option_visible(wizard, option))
                continue;
            add_field(wizard, option);
            if (option == OPT_PROFILE)
                show_profile(wizard);
        }
        if (page == PAGE_STORAGE)
            show_disks(wizard);
        else if (page == PAGE_WELCOME)
            show_import_action(wizard);
    }

    gtk_widget_show_all(wizard->content);
    gtk_adjustment_set_value(gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(wizard->scroll)), 0);
    search_changed(GTK_SEARCH_ENTRY(wizard->search), wizard);
}

static void back(GtkButton *button, gpointer data)
{
    (void)button;
    Wizard *wizard = data;
    if (wizard->page > PAGE_WELCOME)
        show_page(wizard, wizard->page - 1);
}

static void next(GtkButton *button, gpointer data)
{
    (void)button;
    Wizard *wizard = data;
    if (wizard->page == PAGE_REVIEW)
        gtk_widget_destroy(wizard->window);
    else
        show_page(wizard, wizard->page + 1);
}

static void defaults(GtkButton *button, gpointer data)
{
    (void)button;
    Wizard *wizard = data;
    config_reset_page(&wizard->config, wizard->page);
    show_page(wizard, wizard->page);
}

static gboolean window_key(GtkWidget *window, GdkEventKey *event, gpointer data)
{
    (void)window;
    Wizard *wizard = data;
    if ((event->state & GDK_CONTROL_MASK) && event->keyval == GDK_KEY_f) {
        gtk_widget_grab_focus(wizard->search);
        return TRUE;
    }
    return FALSE;
}

static void setup_window(Wizard *wizard)
{
    wizard->window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_default_size(GTK_WINDOW(wizard->window), 970, 670);
    gtk_widget_set_size_request(wizard->window, 620, 420);
    g_signal_connect(wizard->window, "destroy", G_CALLBACK(gtk_main_quit), NULL);
    g_signal_connect(wizard->window, "key-press-event", G_CALLBACK(window_key), wizard);

    wizard->root = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_container_add(GTK_CONTAINER(wizard->window), wizard->root);
    GtkWidget *bar = wizard->header = gtk_header_bar_new();
    gtk_header_bar_set_title(GTK_HEADER_BAR(bar), tr(&wizard->text, "window.title"));
    gtk_header_bar_set_subtitle(GTK_HEADER_BAR(bar), tr(&wizard->text, "window.subtitle"));
    gtk_header_bar_set_show_close_button(GTK_HEADER_BAR(bar), TRUE);
    if (g_strcmp0(g_getenv("GENTOO_INSTALLER_COMPACT_GUI"), "1") == 0)
        gtk_header_bar_set_decoration_layout(GTK_HEADER_BAR(bar), ":close");
    gtk_window_set_titlebar(GTK_WINDOW(wizard->window), bar);

    GtkWidget *middle = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    GtkWidget *side_scroll = gtk_scrolled_window_new(NULL, NULL);
    gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(side_scroll), GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
    gtk_widget_set_size_request(side_scroll, 177, -1);
    GtkWidget *side = gtk_box_new(GTK_ORIENTATION_VERTICAL, 8);
    gtk_style_context_add_class(gtk_widget_get_style_context(side), "wizard-sidebar");
    wizard->sidebar = gtk_box_new(GTK_ORIENTATION_VERTICAL, 3);
    append(side, wizard->sidebar);
    gtk_container_add(GTK_CONTAINER(side_scroll), side);
    append(middle, side_scroll);

    GtkWidget *column = gtk_box_new(GTK_ORIENTATION_VERTICAL, 11);
    gtk_widget_set_margin_start(column, 20);
    gtk_widget_set_margin_end(column, 20);
    gtk_widget_set_margin_top(column, 16);
    gtk_widget_set_margin_bottom(column, 14);
    wizard->search = gtk_search_entry_new();
    g_signal_connect(wizard->search, "search-changed", G_CALLBACK(search_changed), wizard);
    append(column, wizard->search);
    wizard->results = gtk_box_new(GTK_ORIENTATION_VERTICAL, 2);
    append(column, wizard->results);

    wizard->scroll = gtk_scrolled_window_new(NULL, NULL);
    gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(wizard->scroll), GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
    wizard->content = gtk_box_new(GTK_ORIENTATION_VERTICAL, 14);
    gtk_widget_set_margin_start(wizard->content, 2);
    gtk_widget_set_margin_end(wizard->content, 12);
    gtk_widget_set_margin_bottom(wizard->content, 12);
    gtk_container_add(GTK_CONTAINER(wizard->scroll), wizard->content);
    gtk_box_pack_start(GTK_BOX(column), wizard->scroll, TRUE, TRUE, 0);
    gtk_box_pack_start(GTK_BOX(middle), column, TRUE, TRUE, 0);
    gtk_box_pack_start(GTK_BOX(wizard->root), middle, TRUE, TRUE, 0);
    append(wizard->root, gtk_separator_new(GTK_ORIENTATION_HORIZONTAL));

    GtkWidget *footer = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 10);
    gtk_widget_set_margin_top(footer, 10);
    gtk_widget_set_margin_bottom(footer, 10);
    gtk_widget_set_margin_start(footer, 12);
    gtk_widget_set_margin_end(footer, 12);
    wizard->defaults = gtk_button_new();
    wizard->back = gtk_button_new();
    wizard->next = gtk_button_new();
    gtk_style_context_add_class(gtk_widget_get_style_context(wizard->next), "suggested-action");
    g_signal_connect(wizard->defaults, "clicked", G_CALLBACK(defaults), wizard);
    g_signal_connect(wizard->back, "clicked", G_CALLBACK(back), wizard);
    g_signal_connect(wizard->next, "clicked", G_CALLBACK(next), wizard);
    append(footer, wizard->defaults);
    gtk_box_pack_end(GTK_BOX(footer), wizard->next, FALSE, FALSE, 0);
    gtk_box_pack_end(GTK_BOX(footer), wizard->back, FALSE, FALSE, 0);
    append(wizard->root, footer);
}

int main(int argc, char **argv)
{
    if (!sandbox_enter()) {
        perror("Gentoo Installer: sandbox");
        return 1;
    }
    const char *root = g_getenv("GENTOO_INSTALLER_DATA");
    if (!root || !*root) {
        fputs("Gentoo Installer: start with the bundled launcher.\n", stderr);
        return 1;
    }

    Wizard wizard = {0};
    g_autoptr(GError) error = NULL;
    if (!translations_load(&wizard.text, root, &error)) {
        fprintf(stderr, "Gentoo Installer: %s\n", error->message);
        return 1;
    }
    wizard.profiles = profiles_load(root, &error);
    if (!wizard.profiles) {
        fprintf(stderr, "Gentoo Installer: %s\n", error->message);
        translations_clear(&wizard.text);
        return 1;
    }
    config_init(&wizard.config);
    translations_select(&wizard.text, config_get(&wizard.config, OPT_LANGUAGE));

    int status = 1;
    if (gtk_init_check(&argc, &argv)) {
        g_autofree char *path = g_build_filename(root, "wizard.css", NULL);
        g_autoptr(GtkCssProvider) styles = gtk_css_provider_new();
        gtk_css_provider_load_from_path(styles, path, NULL);
        gtk_style_context_add_provider_for_screen(gdk_screen_get_default(), GTK_STYLE_PROVIDER(styles),
                                                  GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);

        g_object_get(gtk_settings_get_default(), "gtk-font-name", &wizard.system_font, NULL);
        wizard.hardware = hardware_probe();
        config_set(&wizard.config, OPT_FIRMWARE, wizard.hardware->efi ? "uefi" : "bios");
        setup_window(&wizard);
        show_page(&wizard, PAGE_WELCOME);
        gtk_widget_show_all(wizard.window);
        search_changed(GTK_SEARCH_ENTRY(wizard.search), &wizard);
        gtk_main();

        if (wizard.repaint_source)
            g_source_remove(wizard.repaint_source);
        if (wizard.reveal_source)
            g_source_remove(wizard.reveal_source);
        hardware_free(wizard.hardware);
        g_free(wizard.system_font);
        status = 0;
    } else {
        fputs("Gentoo Installer: cannot open the graphical session.\n", stderr);
    }
    config_clear(&wizard.config);
    translations_clear(&wizard.text);
    g_ptr_array_unref(wizard.profiles);
    return status;
}

