#include "execution.h"
#include "i18n.h"

static Hardware machine(const char *arch, gboolean efi)
{
    return (Hardware){.arch = (char *)arch, .efi = efi, .disks = g_ptr_array_new()};
}

static gboolean has_issue(const GArray *issues, const char *id)
{
    for (guint i = 0; i < issues->len; ++i)
        if (g_str_equal(g_array_index(issues, ConfigIssue, i).id, id))
            return TRUE;
    return FALSE;
}

static void choices_survive_view_change(void)
{
    InstallConfig config;
    config_init(&config);
    g_assert_true(config_set(&config, OPT_LEVEL, "expert"));
    g_assert_true(config_set(&config, OPT_BUILD, "-O2 -pipe"));
    g_assert_true(config_set(&config, OPT_LEVEL, "guided"));
    g_assert_cmpint(config_level(&config), ==, LEVEL_GUIDED);
    g_assert_cmpstr(config_get(&config, OPT_BUILD), ==, "-O2 -pipe");
    g_assert_false(config_set(&config, OPT_LEVEL, "unsafe-new-view"));
    g_assert_false(config_set(&config, OPT_HOST, "line\nbreak"));
    config_reset_page(&config, PAGE_PACKAGES);
    g_assert_cmpstr(config_get(&config, OPT_BUILD), ==, "");
    g_assert_cmpstr(config_get(&config, OPT_PROFILE), ==, "hyprland");
    config_clear(&config);
}

static void profile_and_storage_conflicts(void)
{
    g_autoptr(GError) error = NULL;
    g_autoptr(GPtrArray) profiles = profiles_load("data", &error);
    g_assert_no_error(error);
    g_assert_cmpuint(profiles->len, >=, 10);
    const DesktopProfile *profile = profiles_find(profiles, "hyprland");
    g_assert_nonnull(profile);
    g_assert_cmpuint(strlen(profile->revision), ==, 40);

    InstallConfig config;
    config_init(&config);
    const Disk disk = {.name = "sda", .in_use = TRUE};
    Hardware hardware = machine("x86_64", FALSE);
    g_ptr_array_add(hardware.disks, (gpointer)&disk);
    config_set(&config, OPT_ACCOUNT, "root");
    config_set(&config, OPT_INIT, "openrc");
    config_set(&config, OPT_DISK, "sda");
    config_set(&config, OPT_FIRMWARE, "bios");
    config_set(&config, OPT_BOOTLOADER, "systemd-boot");

    g_autoptr(GArray) issues = validate_config(&config, profile, &hardware);
    g_assert_true(has_issue(issues, "issue.profile_init"));
    g_assert_true(has_issue(issues, "issue.account"));
    g_assert_true(has_issue(issues, "issue.disk_rejected"));
    g_assert_true(has_issue(issues, "issue.bootloader_bios"));
    g_assert_true(has_issue(issues, "issue.third_party"));
    g_ptr_array_unref(hardware.disks);
    config_clear(&config);
}

static void plan_is_structured_and_cannot_execute(void)
{
    g_autoptr(GError) error = NULL;
    g_autoptr(GPtrArray) profiles = profiles_load("data", &error);
    g_assert_no_error(error);
    InstallConfig config;
    config_init(&config);
    config_set(&config, OPT_ACCOUNT, "testuser");
    config_set(&config, OPT_SYSTEM_LANGUAGE, "en_US.UTF-8");
    config_set(&config, OPT_REGION, "pl_PL.UTF-8");
    config_set(&config, OPT_XKB, "pl,us,jp");
    config_set(&config, OPT_BUILD, "literal \"text\"");

    Hardware hardware = machine("x86_64", TRUE);
    const DesktopProfile *profile = profiles_find(profiles, config_get(&config, OPT_PROFILE));
    g_autoptr(DraftPlan) plan = plan_build(&config, profile, &hardware);
    g_assert_cmpstr(execution_blocker(plan), ==, "review.invalid");
    g_autofree char *json = plan_json(plan);
    struct json_object *document = json_tokener_parse(json);
    struct json_object *state = NULL, *requested = NULL, *setting = NULL, *confirmation = NULL;
    g_assert_nonnull(document);
    g_assert_true(json_object_object_get_ex(document, "state", &state));
    g_assert_cmpstr(json_object_get_string(state), ==, "draft");
    g_assert_true(json_object_object_get_ex(document, "confirmation", &confirmation));
    g_assert_null(confirmation);
    g_assert_true(json_object_object_get_ex(document, "requested_config", &requested));
    g_assert_true(json_object_object_get_ex(requested, "build_parameters", &setting));
    g_assert_cmpstr(json_object_get_string(setting), ==, "literal \"text\"");
    g_assert_true(json_object_object_get_ex(requested, "installer_language", &setting));
    g_assert_cmpstr(json_object_get_string(setting), ==, "pl");
    g_assert_true(json_object_object_get_ex(requested, "system_language", &setting));
    g_assert_cmpstr(json_object_get_string(setting), ==, "en_US.UTF-8");
    g_assert_false(json_object_object_get_ex(requested, "password", &setting));
    json_object_put(document);
    g_ptr_array_unref(hardware.disks);
    config_clear(&config);
}

static void independent_translation_and_plural_forms(void)
{
    Translations text = {0};
    g_autoptr(GError) error = NULL;
    g_assert_true(translations_load(&text, "data", &error));
    g_assert_no_error(error);
    g_assert_true(translations_select(&text, "pl"));
    g_assert_cmpstr(tr(&text, "nav.next"), ==, "Dalej");
    g_autofree char *pl = tr_count(&text, "review.errors", 22);
    g_autofree char *teens = tr_count(&text, "review.errors", 112);
    g_assert_cmpstr(pl, ==, "22 błędy do poprawienia");
    g_assert_cmpstr(teens, ==, "112 błędów do poprawienia");
    g_assert_true(translations_select(&text, "en"));
    g_autofree char *en = tr_count(&text, "review.errors", 1);
    g_assert_cmpstr(en, ==, "1 error to fix");
    g_assert_true(translations_select(&text, "de"));
    g_assert_cmpstr(tr(&text, "nav.back"), ==, "Zurück");
    g_autofree char *de = tr_count(&text, "review.errors", 0);
    g_assert_cmpstr(de, ==, "0 Fehler zu beheben");
    const TranslationField fields[] = {
        {"disk", "VDI {hostname} 100%"}, {"capacity", "40 GiB"}, {"minimum", "9 GiB"},
        {"account", "anna"}, {"hostname", "gentoo-vm"},
    };
    g_autofree char *summary = tr_fields(&text, "install.summary", fields, G_N_ELEMENTS(fields));
    g_assert_cmpstr(summary, ==, "Datenträger VDI {hostname} 100% · 40 GiB (9 GiB benötigt)\n"
                                "Hyprland, systemd, GPT, EFI und ext4\nKonto anna · Rechnername gentoo-vm");
    g_hash_table_replace(text.active->messages, g_strdup("install.summary"), g_strdup("Unvollständig {disk}"));
    g_autofree char *fallback = tr_fields(&text, "install.summary", fields, G_N_ELEMENTS(fields));
    g_assert_cmpstr(fallback, ==, "Disk VDI {hostname} 100% · 40 GiB (9 GiB required)\n"
                                 "Hyprland, systemd, GPT, EFI and ext4\nAccount anna · hostname gentoo-vm");
    for (enum Option i = 0; i < OPT_COUNT; ++i) {
        g_autofree char *id = g_strconcat("option.", options[i].id, NULL);
        g_assert_true(translations_select(&text, "de"));
        g_assert_cmpstr(tr(&text, id), !=, id);
        g_assert_true(translations_select(&text, "pl"));
        g_assert_cmpstr(tr(&text, id), !=, id);
        g_assert_true(translations_select(&text, "en"));
    }
    translations_clear(&text);
}

static void target_change_invalidates_selection(void)
{
    InstallConfig config;
    config_init(&config);
    config_set(&config, OPT_ACCOUNT, "anna");
    config_set(&config, OPT_DISK, "sda");
    Disk disk = {.name = "sda", .model = "VM", .serial = "old", .wwid = "",
                 .device_number = "8:0", .size_bytes = G_GUINT64_CONSTANT(4294967296), .use_known = TRUE};
    g_autofree char *selection = disk_fingerprint(&disk);
    config_bind_disk(&config, selection);
    Hardware hardware = machine("x86_64", TRUE);
    g_ptr_array_add(hardware.disks, &disk);
    g_autoptr(GError) error = NULL;
    g_autoptr(GPtrArray) profiles = profiles_load("data", &error);
    g_assert_no_error(error);
    const DesktopProfile *profile = profiles_find(profiles, "hyprland");
    g_autoptr(DraftPlan) original = plan_build(&config, profile, &hardware);
    g_assert_cmpstr(execution_blocker(original), ==, "review.draft_only");
    g_assert_false(has_issue(original->issues, "issue.disk_changed"));

    disk.serial = "new";
    g_autoptr(DraftPlan) replaced = plan_build(&config, profile, &hardware);
    g_assert_true(has_issue(replaced->issues, "issue.disk_changed"));
    g_assert_cmpstr(execution_blocker(replaced), ==, "review.invalid");
    g_ptr_array_unref(hardware.disks);
    config_clear(&config);
}

static void selected_components_affect_package_roots(void)
{
    g_autoptr(GError) error = NULL;
    g_autoptr(GPtrArray) profiles = profiles_load("data", &error);
    g_assert_no_error(error);
    const DesktopProfile *profile = profiles_find(profiles, "hyprland");
    InstallConfig config;
    config_init(&config);
    config_set(&config, OPT_HYPR_XWAYLAND, "enabled");
    g_auto(GStrv) original = profile_candidate_atoms(profile, &config);
    g_assert_true(g_strv_contains((const gchar *const *)original, "x11-base/xwayland"));
    g_assert_true(g_strv_contains((const gchar *const *)original, "x11-misc/rofi::gentoo[wayland]"));
    config_set(&config, OPT_HYPR_XWAYLAND, "disabled");
    config_set(&config, OPT_HYPR_LAUNCHER, "wofi");
    g_auto(GStrv) changed = profile_candidate_atoms(profile, &config);
    g_assert_false(g_strv_contains((const gchar *const *)changed, "x11-base/xwayland"));
    g_assert_false(g_strv_contains((const gchar *const *)changed, "x11-misc/rofi::gentoo[wayland]"));
    g_assert_true(g_strv_contains((const gchar *const *)changed, "gui-apps/wofi"));
    g_assert_true(g_strv_contains((const gchar *const *)changed, "=gui-wm/hyprland-0.57.2::hyproverlay[-X]"));
    config_clear(&config);
}

int main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/model/views", choices_survive_view_change);
    g_test_add_func("/model/conflicts", profile_and_storage_conflicts);
    g_test_add_func("/model/plan", plan_is_structured_and_cannot_execute);
    g_test_add_func("/model/i18n", independent_translation_and_plural_forms);
    g_test_add_func("/model/target-swap", target_change_invalidates_selection);
    g_test_add_func("/model/components", selected_components_affect_package_roots);
    return g_test_run();
}

