#include "execution.h"
#include "i18n.h"

#include <glib/gstdio.h>
#include <unistd.h>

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
    config_set(&config, OPT_ACCOUNT, "portage");
    config_set(&config, OPT_HOST, "Gentoo");
    config_set(&config, OPT_INIT, "openrc");
    config_set(&config, OPT_DISK, "sda");
    config_set(&config, OPT_FIRMWARE, "bios");
    config_set(&config, OPT_BOOTLOADER, "systemd-boot");

    g_autoptr(GArray) issues = validate_config(&config, profile, &hardware);
    g_assert_true(has_issue(issues, "issue.profile_init"));
    g_assert_true(has_issue(issues, "issue.account"));
    g_assert_true(has_issue(issues, "issue.hostname"));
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

static void secure_boot_limits(void)
{
    InstallConfig config;
    config_init(&config);
    Hardware hardware = machine("x86_64", FALSE);
    config_set(&config, OPT_FIRMWARE, "bios");
    config_set(&config, OPT_ENCRYPTION, "luks2");
    g_autoptr(GArray) bios = validate_config(&config, NULL, &hardware);
    g_assert_false(has_issue(bios, "issue.boot_mismatch"));
    g_assert_false(has_issue(bios, "issue.storage_variant"));
    config_set(&config, OPT_SECURE_BOOT, "shim");
    config_set(&config, OPT_GRAPHICS, "nvidia");
    g_autoptr(GArray) refused = validate_config(&config, NULL, &hardware);
    g_assert_true(has_issue(refused, "issue.secure_boot_bios"));
    g_assert_true(has_issue(refused, "issue.secure_boot_nvidia"));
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
        {"account", "anna"}, {"hostname", "gentoo-vm"}, {"desktop", "Hyprland"},
        {"init", "systemd"}, {"firmware", "UEFI"}, {"protection", "LUKS2"},
    };
    g_autofree char *summary = tr_fields(&text, "install.summary", fields, G_N_ELEMENTS(fields));
    g_assert_cmpstr(summary, ==, "Datenträger VDI {hostname} 100% · 40 GiB (9 GiB benötigt)\n"
                                "Hyprland, systemd, GPT, UEFI und ext4\nLUKS2\nKonto anna · Rechnername gentoo-vm");
    g_hash_table_replace(text.active->messages, g_strdup("install.summary"), g_strdup("Unvollständig {disk}"));
    g_autofree char *fallback = tr_fields(&text, "install.summary", fields, G_N_ELEMENTS(fields));
    g_assert_cmpstr(fallback, ==, "Disk VDI {hostname} 100% · 40 GiB (9 GiB required)\n"
                                 "Hyprland, systemd, GPT, UEFI and ext4\nLUKS2\nAccount anna · hostname gentoo-vm");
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

static gboolean hardware_issue(const InstallConfig *config, const Hardware *hardware, const char *id)
{
    g_autoptr(GArray) issues = validate_config(config, NULL, hardware);
    for (guint i = 0; i < issues->len; ++i) {
        ConfigIssue issue = g_array_index(issues, ConfigIssue, i);
        if (g_str_equal(issue.id, id))
            return issue.error && issue.page == PAGE_HARDWARE;
    }
    return FALSE;
}

static void nvidia_choice_needs_an_nvidia_card(void)
{
    InstallConfig config;
    config_init(&config);
    GraphicsDevice intel = {.vendor_id = "0x8086", .device_id = "0x46a6"};
    GraphicsDevice nvidia = {.vendor_id = "0x10de", .device_id = "0x2684"};
    Hardware hardware = {.arch = "x86_64", .efi = TRUE, .disks = g_ptr_array_new(), .graphics = g_ptr_array_new()};
    g_ptr_array_add(hardware.graphics, &intel);
    g_assert_false(hardware_issue(&config, &hardware, "issue.nvidia_missing"));
    g_assert_true(config_set(&config, OPT_GRAPHICS, "nvidia"));
    g_assert_true(hardware_issue(&config, &hardware, "issue.nvidia_missing"));
    g_ptr_array_add(hardware.graphics, &nvidia);
    g_assert_false(hardware_issue(&config, &hardware, "issue.nvidia_missing"));
    g_assert_false(config_set(&config, OPT_GRAPHICS, "nouveau"));
    g_ptr_array_unref(hardware.graphics);
    g_ptr_array_unref(hardware.disks);
    config_clear(&config);
}

static void rtl_catalogue_uses_english_rules_for_its_fallback(void)
{
    Translations text = {0};
    g_autoptr(GError) error = NULL;
    g_autofree char *root = g_dir_make_tmp("gentuix-locale-XXXXXX", &error);
    g_assert_no_error(error);
    g_autofree char *directory = g_build_filename(root, "locales", NULL);
    g_assert_cmpint(g_mkdir(directory, 0700), ==, 0);
    g_autofree char *english = g_build_filename(directory, "en.ini", NULL);
    g_autofree char *arabic = g_build_filename(directory, "ar.ini", NULL);
    g_autofree char *catalogue = NULL;
    g_assert_true(g_file_get_contents("data/locales/en.ini", &catalogue, NULL, &error));
    g_assert_no_error(error);
    g_assert_true(g_file_set_contents(english, catalogue, -1, &error));
    g_assert_no_error(error);
    g_assert_true(g_file_set_contents(arabic,
        "[language]\nid=ar\nname=العربية\nstatus=review\ndirection=rtl\n"
        "[integer plurals]\nzero=^0$\ntwo=^2$\n"
        "[messages]\nnav.next=التالي\nreview.errors.zero=لا أخطاء ({n})\nreview.errors.other={n} أخطاء\n",
        -1, &error));
    g_assert_no_error(error);
    g_assert_true(translations_load(&text, root, &error));
    g_assert_no_error(error);
    g_assert_true(translations_select(&text, "ar"));
    g_assert_true(text.active->rtl);
    g_assert_cmpstr(text.active->status, ==, "review");
    g_assert_cmpstr(tr(&text, "nav.next"), ==, "التالي");
    g_autofree char *zero = tr_count(&text, "review.errors", 0);
    g_autofree char *two = tr_count(&text, "review.errors", 2);
    g_assert_cmpstr(zero, ==, "لا أخطاء (0)");
    g_assert_cmpstr(two, ==, "2 errors to fix");
    translations_clear(&text);
    g_assert_cmpint(g_unlink(arabic), ==, 0);
    g_assert_cmpint(g_unlink(english), ==, 0);
    g_assert_cmpint(g_rmdir(directory), ==, 0);
    g_assert_cmpint(g_rmdir(root), ==, 0);
}

static void disk_usage_requires_swap_inventory(void)
{
    g_autoptr(GError) error = NULL;
    g_autofree char *root = g_dir_make_tmp("gentuix-proc-XXXXXX", &error);
    g_assert_no_error(error);
    g_autofree char *self = g_build_filename(root, "self", NULL);
    g_autofree char *mountinfo = g_build_filename(self, "mountinfo", NULL);
    g_autofree char *swaps = g_build_filename(root, "swaps", NULL);
    g_assert_cmpint(g_mkdir(self, 0700), ==, 0);
    g_assert_true(g_file_set_contents(mountinfo, "36 25 8:1 / / rw - ext4 /dev/sda1 rw\n", -1, &error));
    g_assert_no_error(error);

    const char *invalid[] = {
        NULL, "", " \n", "unexpected header\n", "Filename only\n",
        "Filename Type Size Used Priority\n/dev/sdb2 partition",
        "Filename Type Size Used Priority\nsdb2 partition 4096 0 -2"
    };
    for (guint i = 0; i < G_N_ELEMENTS(invalid); ++i) {
        if (invalid[i]) {
            g_assert_true(g_file_set_contents(swaps, invalid[i], -1, &error));
            g_assert_no_error(error);
        }
        gboolean known = TRUE;
        g_autoptr(GHashTable) used = hardware_probe_usage(root, &known);
        g_assert_false(known);
        g_assert_true(g_hash_table_contains(used, "8:1"));
    }

    const char *header = "Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n";
    g_assert_true(g_file_set_contents(swaps, header, -1, &error));
    g_assert_no_error(error);
    gboolean known = FALSE;
    g_autoptr(GHashTable) idle = hardware_probe_usage(root, &known);
    g_assert_true(known);
    g_assert_cmpuint(g_hash_table_size(idle), ==, 1);

    g_autofree char *active = g_strconcat(header, "/dev/sdb2   partition\t4096 0 -2\n", NULL);
    g_assert_true(g_file_set_contents(swaps, active, -1, &error));
    g_assert_no_error(error);
    g_autoptr(GHashTable) used = hardware_probe_usage(root, &known);
    g_assert_true(known);
    g_assert_true(g_hash_table_contains(used, "sdb2"));
    g_assert_cmpint(g_unlink(mountinfo), ==, 0);
    g_autoptr(GHashTable) partial = hardware_probe_usage(root, &known);
    g_assert_false(known);
    g_assert_true(g_hash_table_contains(partial, "sdb2"));
    g_assert_cmpint(g_unlink(swaps), ==, 0);
    g_assert_cmpint(g_rmdir(self), ==, 0);
    g_assert_cmpint(g_rmdir(root), ==, 0);
}

static void target_change_invalidates_selection(void)
{
    InstallConfig config;
    config_init(&config);
    config_set(&config, OPT_ACCOUNT, "anna");
    config_set(&config, OPT_DISK, "sda");
    Disk disk = {.name = "sda", .model = "VM", .serial = "old", .wwid = "",
                 .device_number = "8:0", .size_bytes = G_GUINT64_CONSTANT(4294967296),
                 .logical_sector_bytes = 512, .physical_sector_bytes = 4096, .use_known = TRUE};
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

    disk.use_known = FALSE;
    g_autoptr(DraftPlan) unknown = plan_build(&config, profile, &hardware);
    g_assert_true(has_issue(unknown->issues, "issue.disk_use_unknown"));
    g_assert_cmpstr(execution_blocker(unknown), ==, "review.invalid");
    disk.use_known = TRUE;

    // The worker decides whether this computer may be installed on a flash drive.
    disk.removable = TRUE;
    g_autoptr(DraftPlan) flash_drive = plan_build(&config, profile, &hardware);
    g_assert_false(has_issue(flash_drive->issues, "issue.disk_rejected"));
    disk.removable = FALSE;

    disk.logical_sector_bytes = 4096;
    g_autoptr(DraftPlan) changed_geometry = plan_build(&config, profile, &hardware);
    g_assert_true(has_issue(changed_geometry->issues, "issue.disk_changed"));
    disk.logical_sector_bytes = 512;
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

static void detects_multiple_pci_graphics_devices(void)
{
    g_autofree char *root = g_dir_make_tmp("gentuix-pci-XXXXXX", NULL);
    g_assert_nonnull(root);
    const char *const devices[][4] = {
        {"0000:01:00.0", "0x030200\n", "0x10de\n", "0x1f95\n"},
        {"0000:00:02.0", "0x030000\n", "0x8086\n", "0x9a78\n"},
        {"0000:00:1f.6", "0x020000\n", "0x8086\n", "0x15e3\n"},
    };
    const char *const fields[] = {"class", "vendor", "device"};
    for (guint i = 0; i < G_N_ELEMENTS(devices); ++i) {
        g_autofree char *device = g_build_filename(root, devices[i][0], NULL);
        g_assert_cmpint(g_mkdir(device, 0700), ==, 0);
        for (guint j = 0; j < G_N_ELEMENTS(fields); ++j) {
            g_autofree char *path = g_build_filename(device, fields[j], NULL);
            g_assert_true(g_file_set_contents(path, devices[i][j + 1], -1, NULL));
        }
    }
    g_autofree char *driver = g_build_filename(root, devices[1][0], "driver", NULL);
    g_assert_cmpint(symlink("../../../drivers/i915", driver), ==, 0);
    g_autoptr(GPtrArray) graphics = hardware_probe_graphics(root);
    g_assert_cmpuint(graphics->len, ==, 2);
    GraphicsDevice *integrated = g_ptr_array_index(graphics, 0);
    GraphicsDevice *discrete = g_ptr_array_index(graphics, 1);
    g_assert_cmpstr(integrated->vendor_id, ==, "0x8086");
    g_assert_cmpstr(integrated->driver, ==, "i915");
    g_assert_cmpstr(discrete->address, ==, "0000:01:00.0");
    g_assert_cmpstr(discrete->device_id, ==, "0x1f95");
    g_assert_null(discrete->driver);

    g_assert_cmpint(g_remove(driver), ==, 0);
    for (guint i = 0; i < G_N_ELEMENTS(devices); ++i) {
        g_autofree char *device = g_build_filename(root, devices[i][0], NULL);
        for (guint j = 0; j < G_N_ELEMENTS(fields); ++j) {
            g_autofree char *path = g_build_filename(device, fields[j], NULL);
            g_assert_cmpint(g_remove(path), ==, 0);
        }
        g_assert_cmpint(g_rmdir(device), ==, 0);
    }
    g_assert_cmpint(g_rmdir(root), ==, 0);
}

int main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/model/views", choices_survive_view_change);
    g_test_add_func("/model/conflicts", profile_and_storage_conflicts);
    g_test_add_func("/model/plan", plan_is_structured_and_cannot_execute);
    g_test_add_func("/model/i18n", independent_translation_and_plural_forms);
    g_test_add_func("/model/secure-boot-limits", secure_boot_limits);
    g_test_add_func("/model/i18n-rtl-fallback", rtl_catalogue_uses_english_rules_for_its_fallback);
    g_test_add_func("/model/disk-usage", disk_usage_requires_swap_inventory);
    g_test_add_func("/model/target-swap", target_change_invalidates_selection);
    g_test_add_func("/model/components", selected_components_affect_package_roots);
    g_test_add_func("/model/hardware-graphics", detects_multiple_pci_graphics_devices);
    g_test_add_func("/model/nvidia-choice", nvidia_choice_needs_an_nvidia_card);
    return g_test_run();
}

