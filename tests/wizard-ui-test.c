/* Test the widgets and their real GTK layout inside an existing X11 session. */
#define main wizard_launcher_main
#include "../src/wizard.c"
#undef main

static gboolean stop_wait(gpointer data)
{
    g_main_loop_quit(data);
    return G_SOURCE_REMOVE;
}

static void settle_layout(void)
{
    g_autoptr(GMainLoop) loop = g_main_loop_new(NULL, FALSE);
    g_timeout_add(250, stop_wait, loop);
    g_main_loop_run(loop);
}

static void search_reveals_field(Wizard *wizard)
{
    gtk_entry_set_text(GTK_ENTRY(wizard->search), message(wizard, "option", options[OPT_BUILD].id));
    settle_layout();
    GList *results = gtk_container_get_children(GTK_CONTAINER(wizard->results));
    g_assert_cmpuint(g_list_length(results), ==, 1);
    g_assert_true(GTK_IS_BUTTON(results->data));
    gtk_button_clicked(GTK_BUTTON(results->data));
    g_list_free(results);
    settle_layout();

    g_assert_cmpint(wizard->page, ==, PAGE_PACKAGES);
    GtkWidget *input = wizard->fields[OPT_BUILD];
    g_assert_true(gtk_window_get_focus(GTK_WINDOW(wizard->window)) == input);
    GtkAdjustment *vertical = gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(wizard->scroll));
    gdouble value = gtk_adjustment_get_value(vertical);
    gint y = -1;
    g_assert_true(gtk_widget_translate_coordinates(input, wizard->content, 0, 0, NULL, &y));
    gint bottom = y + gtk_widget_get_allocated_height(input);
    gdouble viewport_bottom = value + gtk_adjustment_get_page_size(vertical);
    g_assert_cmpfloat(value, >, 0);
    g_assert_cmpfloat(y, >=, value);
    g_assert_cmpfloat(bottom, <=, viewport_bottom);
    g_test_message("Search focused the compiler entry and revealed it from %d to %d within %.0f to %.0f",
                   y, bottom, value, viewport_bottom);
}

static void closed_combo_scrolls_page(Wizard *wizard)
{
    GtkAdjustment *vertical = gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(wizard->scroll));
    GtkWidget *combo = wizard->fields[OPT_STABILITY];
    gdouble before = gtk_adjustment_get_value(vertical);
    g_autofree char *original = g_strdup(config_get(&wizard->config, OPT_STABILITY));
    gint y = -1;
    g_assert_true(gtk_widget_translate_coordinates(combo, wizard->content, 0, 0, NULL, &y));
    if (y < before || y >= before + gtk_adjustment_get_page_size(vertical)) {
        gtk_adjustment_clamp_page(vertical, y, y + gtk_widget_get_allocated_height(combo));
        settle_layout();
        before = gtk_adjustment_get_value(vertical);
    }

    GdkEvent *event = gdk_event_new(GDK_SCROLL);
    event->scroll.window = g_object_ref(gtk_widget_get_window(combo));
    event->scroll.direction = GDK_SCROLL_UP;
    GdkSeat *seat = gdk_display_get_default_seat(gdk_display_get_default());
    gdk_event_set_device(event, gdk_seat_get_pointer(seat));
    g_assert_true(gtk_widget_event(combo, event));
    gdk_event_free(event);
    settle_layout();

    g_assert_cmpstr(config_get(&wizard->config, OPT_STABILITY), ==, original);
    g_assert_cmpstr(gtk_combo_box_get_active_id(GTK_COMBO_BOX(combo)), ==, original);
    gdouble after = gtk_adjustment_get_value(vertical);
    g_assert_cmpfloat(after, <, before);
    g_test_message("Wheel moved the form from %.0f to %.0f and left stability set to %s", before, after, original);
}

static gboolean contains_label(GtkWidget *widget, const char *text)
{
    if (GTK_IS_LABEL(widget))
        return strstr(gtk_label_get_text(GTK_LABEL(widget)), text) != NULL;
    if (!GTK_IS_CONTAINER(widget))
        return FALSE;

    GList *children = gtk_container_get_children(GTK_CONTAINER(widget));
    gboolean found = FALSE;
    for (GList *item = children; item && !found; item = item->next)
        found = contains_label(GTK_WIDGET(item->data), text);
    g_list_free(children);
    return found;
}

static void hidden_override_is_reviewed(Wizard *wizard)
{
    const char *override = "MAKEOPTS=-j2";
    g_assert_true(config_set(&wizard->config, OPT_BUILD, override));
    g_assert_true(config_set(&wizard->config, OPT_LEVEL, "guided"));
    g_assert_false(option_visible(wizard, OPT_BUILD));
    show_page(wizard, PAGE_REVIEW);
    g_assert_cmpstr(config_get(&wizard->config, OPT_BUILD), ==, override);
    g_assert_true(contains_label(wizard->content, override));
    g_assert_true(contains_label(wizard->content, tr(&wizard->text, "review.override_hidden")));
    g_test_message("The expert compiler override survived switching to guided view and appears in the review");
}

static void german_draft_at_larger_scale(Wizard *wizard)
{
    g_assert_true(config_set(&wizard->config, OPT_LANGUAGE, "de"));
    g_assert_true(config_set(&wizard->config, OPT_TEXT_SCALE, "150"));
    show_page(wizard, PAGE_WELCOME);
    settle_layout();

    g_assert_cmpstr(wizard->text.active->status, ==, "review");
    g_assert_true(contains_label(wizard->content, "Erste Schritte"));
    g_assert_cmpstr(gtk_button_get_label(GTK_BUTTON(wizard->next)), ==, "Weiter");
    g_autofree char *font_name = NULL;
    g_object_get(gtk_settings_get_default(), "gtk-font-name", &font_name, NULL);
    g_autoptr(PangoFontDescription) system = pango_font_description_from_string(wizard->system_font);
    g_autoptr(PangoFontDescription) current = pango_font_description_from_string(font_name);
    g_assert_cmpint(pango_font_description_get_size(current), ==,
                    pango_font_description_get_size(system) * 150 / 100);
    g_test_message("German draft labels and the applied 150%% font scale are present");
}

static void profiles_survive_review(Wizard *wizard)
{
    const char *levels[] = {"guided", "custom", "expert"};
    const char *languages[] = {"pl", "en", "de"};
    g_autofree char *locale = g_strdup(config_get(&wizard->config, OPT_SYSTEM_LANGUAGE));
    g_autofree char *keymaps = g_strdup(config_get(&wizard->config, OPT_XKB));
    g_autofree char *build = g_strdup(config_get(&wizard->config, OPT_BUILD));

    for (guint i = 0; i < wizard->profiles->len; ++i) {
        const DesktopProfile *profile = g_ptr_array_index(wizard->profiles, i);
        const char *level = levels[i % G_N_ELEMENTS(levels)];
        const char *language = languages[i % G_N_ELEMENTS(languages)];
        g_test_message("Reviewing %s in %s mode (%s)", profile->id, level, language);
        show_page(wizard, PAGE_DESKTOP);
        g_assert_true(gtk_combo_box_set_active_id(GTK_COMBO_BOX(wizard->fields[OPT_PROFILE]), profile->id));
        settle_layout();
        show_page(wizard, PAGE_WELCOME);
        g_assert_true(gtk_combo_box_set_active_id(GTK_COMBO_BOX(wizard->fields[OPT_LEVEL]), level));
        settle_layout();
        g_assert_true(gtk_combo_box_set_active_id(GTK_COMBO_BOX(wizard->fields[OPT_LANGUAGE]), language));
        settle_layout();

        show_page(wizard, PAGE_REVIEW);
        g_assert_cmpstr(config_get(&wizard->config, OPT_PROFILE), ==, profile->id);
        g_assert_cmpstr(config_get(&wizard->config, OPT_LEVEL), ==, level);
        g_assert_cmpstr(config_get(&wizard->config, OPT_LANGUAGE), ==, language);
        g_assert_cmpstr(config_get(&wizard->config, OPT_SYSTEM_LANGUAGE), ==, locale);
        g_assert_cmpstr(config_get(&wizard->config, OPT_XKB), ==, keymaps);
        g_assert_cmpstr(config_get(&wizard->config, OPT_BUILD), ==, build);
        show_page(wizard, PAGE_DESKTOP);
        GtkComboBox *combo = GTK_COMBO_BOX(wizard->fields[OPT_PROFILE]);
        g_assert_cmpstr(gtk_combo_box_get_active_id(combo), ==, profile->id);
    }
}

static void graphics_choice_on_hardware_page(Wizard *wizard)
{
    show_page(wizard, PAGE_HARDWARE);
    settle_layout();
    GtkWidget *combo = wizard->fields[OPT_GRAPHICS];
    g_assert_nonnull(combo);
    g_assert_true(gtk_combo_box_set_active_id(GTK_COMBO_BOX(combo), "nvidia"));
    settle_layout();
    g_assert_cmpstr(config_get(&wizard->config, OPT_GRAPHICS), ==, "nvidia");
    g_assert_true(gtk_widget_get_sensitive(wizard->defaults));
    config_reset_page(&wizard->config, PAGE_HARDWARE);
    g_assert_cmpstr(config_get(&wizard->config, OPT_GRAPHICS), ==, "auto");
}

static void wizard_scenario(void)
{
    Wizard wizard = {0};
    g_assert_true(translations_load(&wizard.text, "data", NULL));
    wizard.profiles = profiles_load("data", NULL);
    g_assert_nonnull(wizard.profiles);
    config_init(&wizard.config);
    g_assert_true(config_set(&wizard.config, OPT_LEVEL, "expert"));
    g_assert_true(config_set(&wizard.config, OPT_LANGUAGE, "en"));
    g_assert_true(config_set(&wizard.config, OPT_TEXT_SCALE, "125"));
    g_assert_true(config_set(&wizard.config, OPT_STABILITY, "per_package"));
    wizard.hardware = hardware_probe();
    g_object_get(gtk_settings_get_default(), "gtk-font-name", &wizard.system_font, NULL);
    setup_window(&wizard);
    gtk_window_resize(GTK_WINDOW(wizard.window), 620, 440);
    show_page(&wizard, PAGE_WELCOME);
    gtk_widget_show_all(wizard.window);
    settle_layout();

    search_reveals_field(&wizard);
    closed_combo_scrolls_page(&wizard);
    hidden_override_is_reviewed(&wizard);
    german_draft_at_larger_scale(&wizard);
    profiles_survive_review(&wizard);
    graphics_choice_on_hardware_page(&wizard);
    g_signal_handlers_disconnect_matched(wizard.window, G_SIGNAL_MATCH_DATA, 0, 0, NULL, NULL, NULL);
    gtk_widget_destroy(wizard.window);
    g_free(wizard.system_font);
    hardware_free(wizard.hardware);
    config_clear(&wizard.config);
    translations_clear(&wizard.text);
    g_ptr_array_unref(wizard.profiles);
}

int main(int argc, char **argv)
{
    gtk_test_init(&argc, &argv, NULL);
    g_test_add_func("/wizard/search-scroll-and-review", wizard_scenario);
    return g_test_run();
}
