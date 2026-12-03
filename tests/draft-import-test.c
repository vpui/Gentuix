#include "draft_import.h"
#include "plan.h"

#include <string.h>

static enum DraftImportResult import_text(InstallConfig *config, const char *json)
{
    return draft_import_preferences(config, json, strlen(json));
}

static void round_trip(void)
{
    InstallConfig exported, imported;
    config_init(&exported);
    config_init(&imported);
    config_set(&exported, OPT_LANGUAGE, "en");
    config_set(&exported, OPT_SYSTEM_LANGUAGE, "pl_PL.UTF-8");
    config_set(&exported, OPT_REGION, "en_GB.UTF-8");
    config_set(&exported, OPT_TTY_KEYMAP, "uk");
    config_set(&exported, OPT_XKB, "pl,us");
    config_set(&exported, OPT_TIMEZONE, "Europe/London");
    config_set(&exported, OPT_INPUT_METHOD, "ibus");
    config_set(&exported, OPT_FONTS, "noto-cjk");
    config_set(&exported, OPT_TEXT_SCALE, "150");
    config_set(&exported, OPT_LEVEL, "guided");
    config_set(&exported, OPT_BUILD, "-O2 -pipe");
    config_set(&exported, OPT_DISK, "vda");
    config_bind_disk(&exported, "exported-disk-fingerprint");

    Hardware hardware = {.arch = "x86_64", .efi = TRUE, .disks = g_ptr_array_new()};
    g_autoptr(DraftPlan) plan = plan_build(&exported, NULL, &hardware);
    g_autofree char *json = plan_json(plan);

    config_set(&imported, OPT_DISK, "sda");
    config_bind_disk(&imported, "current-disk-fingerprint");
    g_assert_cmpint(import_text(&imported, json), ==, DRAFT_IMPORT_OK);
    for (enum Option option = 0; option < OPT_COUNT; ++option)
        if (option != OPT_DISK)
            g_assert_cmpstr(config_get(&imported, option), ==, config_get(&exported, option));
    g_assert_cmpstr(config_get(&imported, OPT_DISK), ==, "");
    g_assert_null(imported.disk_fingerprint);
    config_clear(&imported);
    config_clear(&exported);
    g_ptr_array_unref(hardware.disks);
}

static void discard_execution_fields(void)
{
    InstallConfig config;
    config_init(&config);
    const char *json = "{"
        "\"schema_version\":1,\"state\":\"draft\","
        "\"confirmation\":{\"accepted\":true},\"dependency_resolution\":{\"status\":\"verified\"},"
        "\"resolved_artifacts\":{\"stage3\":\"forged\"},"
        "\"target_at_probe_time\":{\"kernel_name\":\"sda\",\"live_origin_protection_verified\":true},"
        "\"requested_config\":{\"hostname\":\"sample\",\"target_disk\":\"sda\",\"confirmation\":true}"
        "}";
    g_assert_cmpint(import_text(&config, json), ==, DRAFT_IMPORT_OK);
    g_assert_cmpstr(config_get(&config, OPT_HOST), ==, "sample");
    g_assert_cmpstr(config_get(&config, OPT_DISK), ==, "");
    Hardware hardware = {.arch = "x86_64", .efi = TRUE, .disks = g_ptr_array_new()};
    g_autoptr(DraftPlan) fresh = plan_build(&config, NULL, &hardware);
    g_autofree char *out = plan_json(fresh);
    g_assert_null(strstr(out, "\"accepted\""));
    g_assert_null(strstr(out, "\"target_at_probe_time\""));
    g_assert_null(strstr(out, "\"forged\""));
    g_assert_cmpint(fresh->issues->len, >, 0);
    config_clear(&config);
    g_ptr_array_unref(hardware.disks);
}

static void refuse_invalid_without_overwriting(void)
{
    InstallConfig config;
    config_init(&config);
    config_set(&config, OPT_HOST, "keep");
    config_set(&config, OPT_DISK, "sda");
    config_bind_disk(&config, "keep-fingerprint");

    const char *invalid[] = {
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{\"hostname\":\"new\",\"view_level\":\"broken\"}}",
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{\"hostname\":\"invalid\\u0000tail\"}}",
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{\"hostname\":null}}",
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{\"target_disk\":\"sda\"}}",
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{}}{}",
        "{\"schema_version\":1,\"state\":\"draft\",\"requested_config\":{\"hostname\":\"new\"},}",
    };
    for (guint i = 0; i < G_N_ELEMENTS(invalid); ++i)
        g_assert_cmpint(import_text(&config, invalid[i]), ==, DRAFT_IMPORT_INVALID);
    g_assert_cmpint(import_text(&config, "{\"schema_version\":2,\"state\":\"draft\"}"),
                    ==, DRAFT_IMPORT_UNSUPPORTED);
    g_assert_cmpint(import_text(&config, "{\"schema_version\":1,\"state\":\"confirmed\"}"),
                    ==, DRAFT_IMPORT_UNSUPPORTED);
    g_assert_cmpstr(config_get(&config, OPT_HOST), ==, "keep");
    g_assert_cmpstr(config_get(&config, OPT_DISK), ==, "sda");
    g_assert_cmpstr(config.disk_fingerprint, ==, "keep-fingerprint");
    config_clear(&config);
}

int main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/draft-import/round-trip", round_trip);
    g_test_add_func("/draft-import/discard-execution-fields", discard_execution_fields);
    g_test_add_func("/draft-import/refuse-invalid", refuse_invalid_without_overwriting);
    return g_test_run();
}
