#include "plan.h"

static void put_string(struct json_object *object, const char *key, const char *value)
{
    json_object_object_add(object, key, json_object_new_string(value ? value : ""));
}

static struct json_object *string_list(char *const *values)
{
    struct json_object *array = json_object_new_array();
    for (guint i = 0; values && values[i]; ++i)
        json_object_array_add(array, json_object_new_string(values[i]));
    return array;
}

static void add_profile(struct json_object *root, const DesktopProfile *profile, const InstallConfig *config)
{
    if (!profile)
        return;

    struct json_object *entry = json_object_new_object();
    put_string(entry, "id", profile->id);
    put_string(entry, "status", profile->status);
    put_string(entry, "session", profile->session);
    put_string(entry, "repository", profile->repository);
    put_string(entry, "repository_url", profile->repository_url);
    put_string(entry, "revision", profile->revision);
    json_object_object_add(entry, "source_review_required",
                           json_object_new_boolean(!g_str_equal(profile->repository, "gentoo")));
    g_auto(GStrv) atoms = profile_candidate_atoms(profile, config);
    json_object_object_add(entry, "candidate_root_atoms", string_list(atoms));
    json_object_object_add(root, "desktop_profile_metadata", entry);
}

static void add_disk(struct json_object *root, const Disk *disk, const char *selection)
{
    if (!disk)
        return;

    struct json_object *entry = json_object_new_object();
    put_string(entry, "kernel_name", disk->name);
    put_string(entry, "model", disk->model);
    put_string(entry, "serial", disk->serial);
    put_string(entry, "wwid", disk->wwid);
    put_string(entry, "major_minor", disk->device_number);
    g_autofree char *current = disk_fingerprint(disk);
    json_object_object_add(entry, "selection_matches_current", json_object_new_boolean(!g_strcmp0(current, selection)));
    json_object_object_add(entry, "size_bytes", json_object_new_uint64(disk->size_bytes));
    json_object_object_add(entry, "logical_sector_bytes", disk->logical_sector_bytes ?
                           json_object_new_uint64(disk->logical_sector_bytes) : NULL);
    json_object_object_add(entry, "physical_sector_bytes", disk->physical_sector_bytes ?
                           json_object_new_uint64(disk->physical_sector_bytes) : NULL);
    json_object_object_add(entry, "partitions", string_list(disk->partitions));
    json_object_object_add(entry, "currently_in_use", (disk->in_use || disk->use_known) ? json_object_new_boolean(disk->in_use) : NULL);
    json_object_object_add(entry, "live_origin_protection_verified", NULL);
    json_object_object_add(root, "target_at_probe_time", entry);
}

static void add_operations(struct json_object *root, const InstallConfig *config)
{
    struct json_object *operations = json_object_new_array();
    const char *layout = config_get(config, OPT_LAYOUT);
    if (g_str_equal(layout, "whole_disk")) {
        json_object_array_add(operations, json_object_new_string("erase_partition_table"));
        json_object_array_add(operations, json_object_new_string("create_gpt"));
        gboolean uefi = g_str_equal(config_get(config, OPT_FIRMWARE), "uefi");
        json_object_array_add(operations, json_object_new_string(uefi ? "create_efi_system_partition" :
                                                                         "create_bios_boot_partition"));
        if (g_str_equal(config_get(config, OPT_ENCRYPTION), "luks2")) {
            json_object_array_add(operations, json_object_new_string("create_and_format_boot_partition"));
            json_object_array_add(operations, json_object_new_string("encrypt_system_partition"));
        }
        json_object_array_add(operations, json_object_new_string("create_and_format_system_partition"));
    } else {
        json_object_array_add(operations, json_object_new_string("partition_mapping_unresolved"));
    }
    json_object_array_add(operations, json_object_new_string("verify_and_extract_stage3"));
    json_object_array_add(operations, json_object_new_string("resolve_and_lock_packages"));
    json_object_array_add(operations, json_object_new_string("configure_target_and_boot"));
    json_object_object_add(root, "requested_operations", operations);
}

DraftPlan *plan_build(const InstallConfig *config, const DesktopProfile *profile,
                      const Hardware *hardware)
{
    DraftPlan *plan = g_new0(DraftPlan, 1);
    plan->issues = validate_config(config, profile, hardware);
    plan->document = json_object_new_object();
    json_object_object_add(plan->document, "schema_version", json_object_new_int(1));
    put_string(plan->document, "state", "draft");
    json_object_object_add(plan->document, "confirmation", NULL);
    json_object_object_add(plan->document, "dependency_resolution", NULL);
    json_object_object_add(plan->document, "resolved_artifacts", NULL);

    struct json_object *requested = json_object_new_object();
    for (enum Option i = 0; i < OPT_COUNT; ++i)
        put_string(requested, options[i].id, config_get(config, i));
    json_object_object_add(plan->document, "requested_config", requested);
    struct json_object *inactive = json_object_new_array();
    for (enum Option i = 0; i < OPT_COUNT; ++i)
        if (options[i].hyprland_only && !config_hyprland(config))
            json_object_array_add(inactive, json_object_new_string(options[i].id));
    json_object_object_add(plan->document, "inactive_options", inactive);

    add_profile(plan->document, profile, config);
    add_disk(plan->document, hardware_disk(hardware, config_get(config, OPT_DISK)), config->disk_fingerprint);
    add_operations(plan->document, config);

    struct json_object *issues = json_object_new_array();
    for (guint i = 0; i < plan->issues->len; ++i) {
        ConfigIssue issue = g_array_index(plan->issues, ConfigIssue, i);
        struct json_object *entry = json_object_new_object();
        put_string(entry, "code", issue.id);
        put_string(entry, "page", page_ids[issue.page]);
        put_string(entry, "severity", issue.error ? "error" : "pending");
        json_object_array_add(issues, entry);
    }
    json_object_object_add(plan->document, "validation", issues);
    return plan;
}

char *plan_json(const DraftPlan *plan)
{
    return g_strdup(json_object_to_json_string_ext(plan->document, JSON_C_TO_STRING_PRETTY |
                                                                   JSON_C_TO_STRING_NOSLASHESCAPE));
}

void plan_free(DraftPlan *plan)
{
    json_object_put(plan->document);
    g_array_unref(plan->issues);
    g_free(plan);
}

