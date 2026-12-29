#include "prepared.h"

#include <json-c/json.h>
#include <string.h>

#define MIB G_GUINT64_CONSTANT(1048576)
#define GIB (1024 * MIB)
#define HYPRLAND_OVERLAY_REVISION "36437e0f1cca16bddf46b31d2487270ea30a3fff"
#define HYPRLAND_OVERLAY_SHA256 "d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245"

G_DEFINE_QUARK(gi-prepared-error, prepared_error)

static gboolean reject(GError **error, PreparedError code, const char *message)
{
    g_set_error_literal(error, PREPARED_ERROR, code, message);
    return FALSE;
}

static gboolean distinct_plain_keys(const char *payload, gsize length)
{
    /* JSON syntax has already been checked. All schema field names are
     * literal ASCII, so aliases written with escapes are unnecessary. */
    GHashTable *keys[24] = {0};
    guint depth = 0;
    gboolean valid = TRUE;
    for (gsize i = 0; i < length && valid; ++i) {
        char token = payload[i];
        if (token == '{' || token == '[') {
            if (depth == G_N_ELEMENTS(keys)) {
                valid = FALSE;
                break;
            }
            keys[depth++] = token == '{' ? g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL)
                                         : NULL;
        } else if (token == '}' || token == ']') {
            g_assert(depth);
            --depth;
            g_clear_pointer(&keys[depth], g_hash_table_unref);
        } else if (token == '"') {
            gsize first = i + 1;
            gboolean escaped = FALSE;
            for (++i; i < length && payload[i] != '"'; ++i) {
                if (payload[i] == '\\') {
                    escaped = TRUE;
                    ++i;
                }
            }
            gsize after = i + 1;
            while (after < length && g_ascii_isspace(payload[after]))
                ++after;
            if (depth && keys[depth - 1] && after < length && payload[after] == ':') {
                g_autofree char *key = g_strndup(payload + first, i - first);
                if (escaped || g_hash_table_contains(keys[depth - 1], key))
                    valid = FALSE;
                else
                    g_hash_table_add(keys[depth - 1], g_steal_pointer(&key));
            }
        }
    }

    for (guint i = 0; i < depth; ++i)
        g_clear_pointer(&keys[i], g_hash_table_unref);
    return valid;
}

struct json_object *prepared_parse_object(const char *payload, gsize length, GError **error)
{
    if (!payload || !length || length > PREPARED_MAX_DOCUMENT_BYTES ||
        memchr(payload, '\0', length) || !g_utf8_validate(payload, length, NULL)) {
        reject(error, PREPARED_INVALID, "Invalid UTF-8 document size or contents.");
        return NULL;
    }

    struct json_tokener *parser = json_tokener_new_ex(24);
    if (!parser) {
        reject(error, PREPARED_INVALID, "Cannot allocate a JSON parser.");
        return NULL;
    }

    json_tokener_set_flags(parser, JSON_TOKENER_STRICT | JSON_TOKENER_VALIDATE_UTF8);
    struct json_object *root = json_tokener_parse_ex(parser, payload, (int)length);
    gboolean valid = json_tokener_get_error(parser) == json_tokener_success &&
                     json_tokener_get_parse_end(parser) == length &&
                     json_object_is_type(root, json_type_object) && distinct_plain_keys(payload, length);
    json_tokener_free(parser);
    if (!valid) {
        json_object_put(root);
        reject(error, PREPARED_INVALID, "Expected one valid JSON object with unique, unescaped field names.");
        return NULL;
    }
    return root;
}

static struct json_object *member(struct json_object *object, const char *name)
{
    struct json_object *value = NULL;
    if (json_object_is_type(object, json_type_object))
        json_object_object_get_ex(object, name, &value);
    return value;
}

static const char *string_member(struct json_object *object, const char *name)
{
    struct json_object *value = member(object, name);
    if (!json_object_is_type(value, json_type_string))
        return NULL;

    const char *text = json_object_get_string(value);
    return strlen(text) == (gsize)json_object_get_string_len(value) ? text : NULL;
}

static gboolean member_is(struct json_object *object, const char *field, const char *expected)
{
    return g_strcmp0(string_member(object, field), expected) == 0;
}

static guint64 positive_member(struct json_object *object, const char *name)
{
    struct json_object *value = member(object, name);
    if (!json_object_is_type(value, json_type_int) || json_object_get_int64(value) <= 0)
        return 0;
    guint64 number = json_object_get_uint64(value);
    return number <= G_MAXINT64 ? number : 0;
}

static PreparedEvidence evidence_member(struct json_object *object, const char *name)
{
    struct json_object *value = member(object, name);
    if (!json_object_is_type(value, json_type_boolean))
        return PREPARED_UNKNOWN;
    return json_object_get_boolean(value) ? PREPARED_YES : PREPARED_NO;
}

gboolean prepared_facts_read(struct json_object *object, PreparedFacts *facts, GError **error)
{
    if (!facts || !json_object_is_type(object, json_type_object))
        return reject(error, PREPARED_INVALID, "Expected an independent executor facts object.");

#define EVIDENCE(key) .key = evidence_member(object, #key)
#define TEXT(key) .key = string_member(object, #key)
#define BYTES(key) .key = positive_member(object, #key)
    *facts = (PreparedFacts) {
        TEXT(boot_firmware),
        EVIDENCE(virtual_machine), EVIDENCE(physical_machine_authorized),
        EVIDENCE(live_origin_protected), EVIDENCE(target_idle),
        EVIDENCE(target_exclusive), EVIDENCE(boot_chain_verified), TEXT(target_stable_id),
        TEXT(target_topology), TEXT(target_device_number), TEXT(target_layout_sha256),
        BYTES(target_size_bytes), BYTES(workspace_available_bytes), BYTES(physical_ram_bytes),
        TEXT(verified_stage3_sha256), BYTES(verified_stage3_size_bytes),
        TEXT(verified_system_tree_sha256), BYTES(verified_system_tree_size_bytes),
        BYTES(verified_installed_bytes), TEXT(verified_resolution_sha256),
        TEXT(verified_repository_revision),
    };
#undef EVIDENCE
#undef TEXT
#undef BYTES
    return TRUE;
}

static gboolean lowercase_hex(const char *value, gsize length)
{
    if (!value || strlen(value) != length)
        return FALSE;
    for (const char *ch = value; *ch; ++ch)
        if (!g_ascii_isdigit(*ch) && (*ch < 'a' || *ch > 'f'))
            return FALSE;
    return TRUE;
}

static gboolean digest_matches(const char *recorded, const char *observed)
{
    return lowercase_hex(recorded, 64) && g_strcmp0(recorded, observed) == 0;
}

static gboolean fields_allowed(struct json_object *object, const char *const *fields)
{
    if (!json_object_is_type(object, json_type_object))
        return FALSE;
    json_object_object_foreach(object, field, value) {
        (void)value;
        if (!g_strv_contains(fields, field))
            return FALSE;
    }
    return TRUE;
}

static gboolean member_matches(struct json_object *object, const char *field, const char *pattern)
{
    const char *value = string_member(object, field);
    return value && g_regex_match_simple(pattern, value, 0, 0);
}

static gboolean preferences_valid(struct json_object *configuration)
{
    const char *const reserved_accounts[] = {"root", "nobody", "portage", "daemon", "bin", NULL};
    const char *account = string_member(configuration, "account");

    if (json_object_object_get_ex(configuration, "regional_formats", NULL) &&
        !member_matches(configuration, "regional_formats", "\\A(?:de_DE|en_US|pl_PL)\\.UTF-8\\z"))
        return FALSE;
    if (json_object_object_get_ex(configuration, "console_keymap", NULL) &&
        !member_matches(configuration, "console_keymap", "\\A(?:de|pl|us)\\z"))
        return FALSE;
    if (json_object_object_get_ex(configuration, "graphical_keymaps", NULL)) {
        const char *layouts = string_member(configuration, "graphical_keymaps");
        if (!layouts || !g_regex_match_simple("\\A(?:de|pl|us)(?:,(?:de|pl|us)){0,2}\\z", layouts, 0, 0))
            return FALSE;
        g_auto(GStrv) names = g_strsplit(layouts, ",", -1);
        for (guint i = 1; names[i]; ++i)
            for (guint j = 0; j < i; ++j)
                if (g_str_equal(names[i], names[j]))
                    return FALSE;
    }
    return member_matches(configuration, "hostname", "\\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\z") &&
           member_matches(configuration, "account", "\\A[a-z_][a-z0-9_-]{0,30}\\z") &&
           !g_strv_contains(reserved_accounts, account) &&
           member_matches(configuration, "system_language", "\\A(?:de_DE|en_US|pl_PL)\\.UTF-8\\z") &&
           (member_is(configuration, "timezone", "UTC") ||
            member_is(configuration, "timezone", "Europe/Berlin") ||
            member_is(configuration, "timezone", "Europe/Warsaw"));
}

typedef struct {
    const char *name;
    const char *licenses;
    const char *driver;
} HardwarePolicy;

/* Keep in step with HARDWARE_PROFILES in tools/reference_hardware.py. */
static const HardwarePolicy hardware_policies[] = {
    {"open", "@FREE linux-fw-redistributable intel-ucode", NULL},
    {"nvidia-580", "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025",
     "=x11-drivers/nvidia-drivers-580.196.11"},
    {"nvidia-595", "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025",
     "=x11-drivers/nvidia-drivers-595.112.13"},
};

static const HardwarePolicy *hardware_policy(struct json_object *configuration)
{
    const char *name = string_member(configuration, "hardware_profile");
    for (guint i = 0; i < G_N_ELEMENTS(hardware_policies); ++i)
        if (g_strcmp0(name, hardware_policies[i].name) == 0)
            return &hardware_policies[i];
    return NULL;
}

static gboolean hardware_configuration_valid(struct json_object *configuration)
{
    if (!json_object_object_get_ex(configuration, "hardware_profile", NULL))
        return TRUE;
    const HardwarePolicy *hardware = hardware_policy(configuration);
    return hardware && member_is(configuration, "init", "systemd") &&
           member_is(configuration, "kernel", "gentoo-kernel-bin") &&
           member_is(configuration, "package_mode", "prefer_binary") &&
           !(hardware->driver && (member_is(configuration, "desktop_profile", "none") ||
                                  member_is(configuration, "desktop_profile", "hyprland")));
}

static gboolean uefi_boot(struct json_object *configuration)
{
    return member_is(configuration, "firmware", "uefi");
}

static gboolean encrypted_root(struct json_object *configuration)
{
    return member_is(configuration, "disk_encryption", "luks2");
}

static gboolean signed_boot(struct json_object *configuration)
{
    return member_is(configuration, "secure_boot", "shim");
}

static gboolean boot_configuration_valid(struct json_object *configuration)
{
    const HardwarePolicy *hardware = hardware_policy(configuration);
    return (uefi_boot(configuration) || member_is(configuration, "firmware", "bios")) &&
           (encrypted_root(configuration) || member_is(configuration, "disk_encryption", "none")) &&
           /* The proprietary modules are not signed. Secure Boot has not been qualified with them. */
           (signed_boot(configuration) ? uefi_boot(configuration) && hardware && !hardware->driver :
                                         member_is(configuration, "secure_boot", "disabled"));
}

/* The reference variants name their VMSVGA renderer. Hardware profiles run the same session without it. */
static gboolean variant_is(struct json_object *configuration, const char *session)
{
    g_autofree char *reference = g_strconcat(session, "-vmsvga", NULL);
    return member_is(configuration, "desktop_variant", hardware_policy(configuration) ? session : reference);
}

static gboolean supported_configuration(struct json_object *configuration)
{
    const char *const fields[] = {
        "architecture", "firmware", "partitioning", "partition_table", "filesystem", "init",
        "libc", "desktop_profile", "profile", "bootloader", "kernel", "initramfs",
        "package_mode", "stability", "licenses", "hostname", "account",
        "system_language", "timezone", "desktop_variant", "regional_formats", "console_keymap",
        "graphical_keymaps", "hardware_profile", "disk_encryption", "secure_boot", NULL
    };
    const char *const reference[][2] = {
        {"architecture", "x86_64"}, {"partitioning", "whole_disk"},
        {"partition_table", "gpt"}, {"filesystem", "ext4"},
        {"libc", "glibc"},
        {"initramfs", "dracut"},
    };

    if (!fields_allowed(configuration, fields) || !hardware_configuration_valid(configuration) ||
        !boot_configuration_valid(configuration))
        return FALSE;
    for (guint i = 0; i < G_N_ELEMENTS(reference); ++i)
        if (!member_is(configuration, reference[i][0], reference[i][1]))
            return FALSE;

    gboolean console = member_is(configuration, "desktop_profile", "none") &&
                       !json_object_object_get_ex(configuration, "desktop_variant", NULL);
    gboolean openrc = member_is(configuration, "init", "openrc");
    if (openrc ? (!console || !member_is(configuration, "kernel", "gentoo-kernel-bin") ||
                  !member_is(configuration, "package_mode", "prefer_binary")) :
                 !member_is(configuration, "init", "systemd"))
        return FALSE;
    gboolean hyprland = member_is(configuration, "desktop_profile", "hyprland") &&
                        variant_is(configuration, "sddm-uwsm") &&
                        member_is(configuration, "kernel", "gentoo-kernel-bin");
    gboolean plasma = member_is(configuration, "desktop_profile", "plasma") &&
                      variant_is(configuration, "sddm-wayland") &&
                      member_is(configuration, "kernel", "gentoo-kernel-bin") &&
                      member_is(configuration, "package_mode", "prefer_binary");
    gboolean gnome = member_is(configuration, "desktop_profile", "gnome") &&
                     variant_is(configuration, "gdm-wayland") &&
                     member_is(configuration, "kernel", "gentoo-kernel-bin") &&
                     member_is(configuration, "package_mode", "prefer_binary");
    gboolean lightdm_x11 = (member_is(configuration, "desktop_profile", "xfce") ||
                            member_is(configuration, "desktop_profile", "mate") ||
                            member_is(configuration, "desktop_profile", "cinnamon") ||
                            member_is(configuration, "desktop_profile", "i3")) &&
                           variant_is(configuration, "lightdm-x11") &&
                           member_is(configuration, "kernel", "gentoo-kernel-bin") &&
                           member_is(configuration, "package_mode", "prefer_binary");
    gboolean lxqt = member_is(configuration, "desktop_profile", "lxqt") &&
                    variant_is(configuration, "sddm-x11-openbox") &&
                    member_is(configuration, "kernel", "gentoo-kernel-bin") &&
                    member_is(configuration, "package_mode", "prefer_binary");
    const char *profile = plasma ? "default/linux/amd64/23.0/desktop/plasma/systemd" :
                          gnome ? "default/linux/amd64/23.0/desktop/gnome/systemd" :
                          openrc ? "default/linux/amd64/23.0/desktop" :
                                   "default/linux/amd64/23.0/desktop/systemd";
    return (console || hyprland || plasma || gnome || lightdm_x11 || lxqt) &&
           member_is(configuration, "profile", profile) &&
           member_is(configuration, "bootloader", "grub") &&
           (member_is(configuration, "kernel", "gentoo-kernel") ||
            member_is(configuration, "kernel", "gentoo-kernel-bin")) &&
           preferences_valid(configuration);
}

static gboolean boot_plan_supported(struct json_object *plan)
{
    const char *const boot_fields[] = {
        "version", "kernel", "initramfs", "loader", "kernel_sha256", "initramfs_sha256", NULL
    };
    struct json_object *configuration = member(plan, "configuration");
    gboolean uefi = uefi_boot(configuration);
    gboolean encrypted = encrypted_root(configuration);
    const char *stages[16];
    guint count = 0;
    stages[count++] = "verify_stage3_signature";
    stages[count++] = "verify_staged_packages_and_boot_files";
    stages[count++] = "authorize_current_disk";
    stages[count++] = "replace_gpt";
    if (uefi)
        stages[count++] = "format_esp";
    if (encrypted) {
        stages[count++] = "format_boot";
        stages[count++] = "encrypt_root";
    }
    stages[count++] = "format_root";
    stages[count++] = "extract_prepared_system";
    stages[count++] = "configure_locale_accounts_network";
    if (encrypted)
        stages[count++] = "build_encrypted_initramfs";
    stages[count++] = uefi ? "install_uefi_fallback" : "install_bios_loader";
    if (signed_boot(configuration))
        stages[count++] = "sign_boot_files";
    stages[count++] = "verify_target_and_unmount";
    struct json_object *boot = member(plan, "boot");
    struct json_object *operations = member(plan, "operations");

    if (!fields_allowed(boot, boot_fields) ||
        !member_matches(boot, "version", "\\A[0-9][A-Za-z0-9_.+-]{0,127}\\z") ||
        !lowercase_hex(string_member(boot, "kernel_sha256"), 64) ||
        !lowercase_hex(string_member(boot, "initramfs_sha256"), 64) ||
        !(member_is(boot, "loader", "grub") || member_is(boot, "loader", "grub-efi")) ||
        !lowercase_hex(string_member(plan, "nonce"), 32) ||
        !json_object_is_type(operations, json_type_array) ||
        json_object_array_length(operations) != count)
        return FALSE;

    const char *version = string_member(boot, "version");
    g_autofree char *kernel = g_strdup_printf("boot/vmlinuz-%s", version);
    g_autofree char *initramfs = g_strdup_printf("boot/initramfs-%s.img", version);
    if (!member_is(boot, "kernel", kernel) || !member_is(boot, "initramfs", initramfs))
        return FALSE;

    for (guint i = 0; i < count; ++i) {
        struct json_object *stage = json_object_array_get_idx(operations, i);
        if (!json_object_is_type(stage, json_type_string) ||
            json_object_get_string_len(stage) != (int)strlen(stages[i]) ||
            !g_str_equal(json_object_get_string(stage), stages[i]))
            return FALSE;
    }
    return TRUE;
}

static gboolean target_is_current(struct json_object *target, const PreparedFacts *facts)
{
    const char *const fields[] = {
        "stable_id", "topology", "device_number", "size_bytes", "layout_sha256", NULL
    };
    const char *identity = string_member(target, "stable_id");
    const char *topology = string_member(target, "topology");
    const char *number = string_member(target, "device_number");
    gboolean strong = identity && g_regex_match_simple(
        "^(wwn|serial):[A-Za-z0-9][A-Za-z0-9_./:+ -]{3,199}$", identity, 0, 0);
    if (strong) {
        const char *serial = strchr(identity, ':') + 1;
        strong = !g_regex_match_simple("^(unknown|none|unspecified|not available|null|(?:0x)?0+)$",
                                      serial, G_REGEX_CASELESS, 0);
    }
    gboolean real_path = topology && g_str_has_prefix(topology, "/sys/devices/") &&
                         strlen(topology) < 4096 && !strstr(topology, "//") &&
                         !strstr(topology, "/../") && !strstr(topology, "/./") &&
                         !g_str_has_suffix(topology, "/..") && !g_str_has_suffix(topology, "/.");
    guint64 size = positive_member(target, "size_bytes");

    return fields_allowed(target, fields) && strong && real_path && number &&
           g_regex_match_simple("^[0-9]{1,10}:[0-9]{1,10}$", number, 0, 0) &&
           size && size == facts->target_size_bytes &&
           g_strcmp0(identity, facts->target_stable_id) == 0 &&
           g_strcmp0(topology, facts->target_topology) == 0 &&
           g_strcmp0(number, facts->target_device_number) == 0 &&
           digest_matches(string_member(target, "layout_sha256"), facts->target_layout_sha256);
}

static gboolean material_path_valid(struct json_object *tree)
{
    const char *path = string_member(tree, "path");
    return path && strlen(path) < 4096 &&
           member_matches(tree, "path", "\\A[A-Za-z0-9_.+-]+(?:/[A-Za-z0-9_.+-]+)*\\z") &&
           !g_str_equal(path, ".") && !g_str_equal(path, "..") &&
           !g_str_has_prefix(path, "./") && !g_str_has_prefix(path, "../") &&
           !strstr(path, "/./") && !strstr(path, "/../") &&
           !g_str_has_suffix(path, "/.") && !g_str_has_suffix(path, "/..");
}

static gboolean artifacts_verified(struct json_object *artifacts, struct json_object *configuration,
                                   const PreparedFacts *facts)
{
    const char *const kinds[] = {"stage3", "system_tree", NULL};
    const char *const stage3_fields[] = {"sha256", "size_bytes", "filename", "sha512", "signer", NULL};
    const char *const tree_fields[] = {"sha256", "size_bytes", "installed_bytes", "path", NULL};
    struct json_object *stage3 = member(artifacts, "stage3");
    struct json_object *tree = member(artifacts, "system_tree");
    guint64 stage3_bytes = positive_member(stage3, "size_bytes");
    guint64 tree_bytes = positive_member(tree, "size_bytes");
    guint64 installed_bytes = positive_member(tree, "installed_bytes");
    gboolean openrc = member_is(configuration, "init", "openrc");
    const char *stage3_pattern = openrc ? "\\Astage3-amd64-desktop-openrc-[0-9]{8}T[0-9]{6}Z\\.tar\\.xz\\z" :
                                        "\\Astage3-amd64-desktop-systemd-[0-9]{8}T[0-9]{6}Z\\.tar\\.xz\\z";

    return fields_allowed(artifacts, kinds) && fields_allowed(stage3, stage3_fields) &&
           fields_allowed(tree, tree_fields) && material_path_valid(tree) &&
           stage3_bytes && tree_bytes && installed_bytes &&
           member_matches(stage3, "filename", stage3_pattern) &&
           lowercase_hex(string_member(stage3, "sha512"), 128) &&
           member_is(stage3, "signer", "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910") &&
           stage3_bytes == facts->verified_stage3_size_bytes &&
           tree_bytes == facts->verified_system_tree_size_bytes &&
           installed_bytes == facts->verified_installed_bytes &&
           digest_matches(string_member(stage3, "sha256"), facts->verified_stage3_sha256) &&
           digest_matches(string_member(tree, "sha256"), facts->verified_system_tree_sha256);
}

static gboolean resources_available(struct json_object *storage, struct json_object *configuration,
                                    const PreparedFacts *facts)
{
    const char *const fields[] = {
        "minimum_target_bytes", "minimum_workspace_bytes", "minimum_ram_bytes",
        uefi_boot(configuration) ? "esp_bytes" : "bios_boot_bytes",
        encrypted_root(configuration) ? "boot_bytes" : NULL, NULL
    };
    guint64 loader_bytes = uefi_boot(configuration) ? 512 * MIB : MIB;
    guint64 boot_bytes = encrypted_root(configuration) ? GIB : 0;
    /* Partitions beside the root filesystem, and the LUKS2 header inside its partition. */
    guint64 overhead = loader_bytes + (boot_bytes ? boot_bytes + 16 * MIB : 0);
    guint64 target_minimum = positive_member(storage, "minimum_target_bytes");
    guint64 workspace_minimum = positive_member(storage, "minimum_workspace_bytes");
    guint64 ram_minimum = positive_member(storage, "minimum_ram_bytes");

    guint64 reserve_bytes = MAX(2 * GIB, facts->verified_installed_bytes / 4) + 4 * MIB;

    return fields_allowed(storage, fields) && positive_member(storage, fields[3]) == loader_bytes &&
           (!boot_bytes || positive_member(storage, "boot_bytes") == boot_bytes) &&
           facts->verified_installed_bytes <= G_MAXINT64 - overhead - reserve_bytes &&
           target_minimum >= MAX(4 * GIB, overhead + facts->verified_installed_bytes + reserve_bytes) &&
           target_minimum <= facts->target_size_bytes && workspace_minimum >= 64 * MIB &&
           workspace_minimum <= facts->workspace_available_bytes && ram_minimum >= GIB &&
           ram_minimum <= facts->physical_ram_bytes;
}

static gboolean use_is_valid(const char *use, GRegex *pattern)
{
    return use && strlen(use) <= 8192 && g_regex_match(pattern, use, 0, NULL);
}

static gboolean use_has_flag(const char *use, const char *flag)
{
    gsize length = strlen(flag);
    for (const char *found = strstr(use, flag); found; found = strstr(found + length, flag))
        if ((found == use || found[-1] == ' ') && (found[length] == ' ' || !found[length]))
            return TRUE;
    return FALSE;
}

static gboolean provenance_allowed(const char *mode, const char *source)
{
    return g_strcmp0(source, "stage3") == 0 ||
           (g_strcmp0(source, "binary") == 0 && !g_str_equal(mode, "source")) ||
           (g_strcmp0(source, "source") == 0 && !g_str_equal(mode, "binary_only"));
}

static const char *const hyprland_exceptions[] = {
    "=dev-cpp/glaze-8.1.0::gentoo",
    "=dev-cpp/sdbus-c++-2.4.0::gentoo",
    "=dev-libs/hyprgraphics-0.6.0::hyproverlay",
    "=dev-libs/hyprland-protocols-0.8.0::hyproverlay",
    "=dev-libs/hyprlang-0.6.8::hyproverlay",
    "=dev-util/hyprwayland-scanner-0.4.6::hyproverlay",
    "=gui-apps/hypridle-0.1.8::hyproverlay",
    "=gui-apps/hyprlock-0.9.7::hyproverlay",
    "=gui-apps/uwsm-0.27.1::gentoo",
    "=gui-libs/aquamarine-0.16.0::hyproverlay",
    "=gui-libs/hyprcursor-0.1.14::hyproverlay",
    "=gui-libs/hyprland-guiutils-0.2.2::hyproverlay",
    "=gui-libs/hyprtoolkit-0.6.0::hyproverlay",
    "=gui-libs/hyprutils-0.14.3::hyproverlay",
    "=gui-libs/hyprwire-0.3.1::hyproverlay",
    "=gui-libs/xdg-desktop-portal-hyprland-1.5.0::hyproverlay",
    "=gui-wm/hyprland-0.57.2::hyproverlay",
    "=sys-auth/hyprpolkitagent-0.2.0::hyproverlay",
    NULL
};

static gboolean read_hyprland_exceptions(struct json_object *exceptions, GHashTable *accepted)
{
    const char *const fields[] = {"atom", "keyword", NULL};
    for (gsize i = 0; i < json_object_array_length(exceptions); ++i) {
        struct json_object *entry = json_object_array_get_idx(exceptions, i);
        const char *atom = string_member(entry, "atom");
        if (!fields_allowed(entry, fields) || !atom ||
            !g_strv_contains(hyprland_exceptions, atom) ||
            !member_is(entry, "keyword", "~amd64") ||
            !g_hash_table_add(accepted, (gpointer)atom))
            return FALSE;
    }

    return g_hash_table_contains(accepted, "=gui-wm/hyprland-0.57.2::hyproverlay") &&
           g_hash_table_contains(accepted, "=gui-libs/aquamarine-0.16.0::hyproverlay") &&
           g_hash_table_contains(accepted, "=gui-apps/uwsm-0.27.1::gentoo");
}

static gboolean closure_ready(struct json_object *configuration, struct json_object *resolution,
                              const PreparedFacts *facts, GError **error)
{
    const char *const fields[] = {"repository_revision", "manifest_sha256", "exceptions", "packages",
                                  "overlay_revision", "overlay_sha256", NULL};
    const char *revision = string_member(resolution, "repository_revision");
    const char *manifest = string_member(resolution, "manifest_sha256");
    struct json_object *packages = member(resolution, "packages");
    struct json_object *exceptions = member(resolution, "exceptions");
    const char *mode = string_member(configuration, "package_mode");
    gboolean hyprland = member_is(configuration, "desktop_profile", "hyprland");
    gboolean plasma = member_is(configuration, "desktop_profile", "plasma");
    gboolean gnome = member_is(configuration, "desktop_profile", "gnome");
    gboolean xfce = member_is(configuration, "desktop_profile", "xfce");
    gboolean lxqt = member_is(configuration, "desktop_profile", "lxqt");
    gboolean mate = member_is(configuration, "desktop_profile", "mate");
    gboolean cinnamon = member_is(configuration, "desktop_profile", "cinnamon");
    gboolean i3 = member_is(configuration, "desktop_profile", "i3");
    gboolean openrc = member_is(configuration, "init", "openrc");
    gboolean lightdm_x11 = xfce || mate || cinnamon || i3;
    gboolean online_desktop = plasma || gnome || lxqt || lightdm_x11;
    const HardwarePolicy *hardware = hardware_policy(configuration);
    g_autoptr(GHashTable) accepted = g_hash_table_new(g_str_hash, g_str_equal);

    if (!fields_allowed(resolution, fields) || !lowercase_hex(revision, 40) ||
        g_strcmp0(revision, facts->verified_repository_revision) ||
        !digest_matches(manifest, facts->verified_resolution_sha256) ||
        !json_object_is_type(packages, json_type_array) || !json_object_array_length(packages))
        return reject(error, PREPARED_ARTIFACTS, "The pinned, verified package closure is missing or has changed.");
    if (!member_is(configuration, "stability", "stable") ||
        !member_is(configuration, "licenses", hardware ? hardware->licenses : "@FREE") ||
        !mode || (!g_str_equal(mode, "prefer_binary") && !g_str_equal(mode, "binary_only") &&
                  !g_str_equal(mode, "source")) ||
        !json_object_is_type(exceptions, json_type_array))
        return reject(error, PREPARED_POLICY, "The profile requires stable keywords and exactly the licenses of its drivers.");

    if (hyprland) {
        if (g_str_equal(mode, "binary_only") ||
            !member_is(resolution, "overlay_revision", HYPRLAND_OVERLAY_REVISION) ||
            !member_is(resolution, "overlay_sha256", HYPRLAND_OVERLAY_SHA256) ||
            !read_hyprland_exceptions(exceptions, accepted))
            return reject(error, PREPARED_POLICY, "Hyprland requires its audited overlay and exact keyword exceptions.");
    } else if (json_object_array_length(exceptions) ||
               json_object_object_get_ex(resolution, "overlay_revision", NULL) ||
               json_object_object_get_ex(resolution, "overlay_sha256", NULL)) {
        return reject(error, PREPARED_POLICY, "This reference does not allow package exceptions or overlays.");
    }
    if (openrc) {
        g_hash_table_add(accepted, "=net-misc/dhcpcd-10.5.2");
        g_hash_table_add(accepted, "=sys-kernel/installkernel-68-r1");
    }
    if (hardware) {
        g_hash_table_add(accepted, "=sys-firmware/intel-microcode-20261110_p20261111");
        g_hash_table_add(accepted, "=sys-firmware/sof-firmware-2026.09.2");
        g_hash_table_add(accepted, "=sys-kernel/linux-firmware-20261019");
        g_hash_table_add(accepted, "=sys-fs/cryptsetup-2.8.8");
        g_hash_table_add(accepted, "=sys-boot/shim-16.1_p7");
        if (hardware->driver)
            g_hash_table_add(accepted, (gpointer)hardware->driver);
    }
    if (plasma) {
        const char *const plasma_packages[] = {
            "=gui-apps/sddm-0.21.0_p20260819-r1", "=kde-apps/dolphin-26.08.3", "=kde-plasma/kscreenlocker-6.7.6",
            "=kde-plasma/kwin-6.7.6-r1", "=kde-plasma/plasma-meta-6.7.6", "=kde-plasma/plasma-workspace-6.7.6-r1",
            "=kde-plasma/polkit-kde-agent-6.7.6", "=kde-plasma/xdg-desktop-portal-kde-6.7.6",
            "=media-video/pipewire-1.6.12", "=media-video/wireplumber-0.5.21",
        };
        for (guint i = 0; i < G_N_ELEMENTS(plasma_packages); ++i)
            g_hash_table_add(accepted, (gpointer)plasma_packages[i]);
    }
    if (gnome) {
        const char *const gnome_packages[] = {
            "=gnome-base/gdm-50.3-r2", "=gnome-base/gnome-50.5", "=gnome-base/gnome-session-50.1",
            "=gnome-base/gnome-shell-50.6", "=gnome-base/nautilus-50.4-r1", "=media-video/pipewire-1.6.12",
            "=media-video/wireplumber-0.5.21", "=sys-apps/xdg-desktop-portal-gnome-50.0", "=x11-wm/mutter-50.6",
        };
        for (guint i = 0; i < G_N_ELEMENTS(gnome_packages); ++i)
            g_hash_table_add(accepted, (gpointer)gnome_packages[i]);
    }
    if (xfce) {
        const char *const xfce_packages[] = {
            "=gnome-extra/polkit-gnome-0.105-r3", "=media-video/pipewire-1.6.12", "=media-video/wireplumber-0.5.21",
            "=sys-apps/xdg-desktop-portal-gtk-1.15.3", "=x11-base/xorg-server-21.1.26", "=x11-misc/lightdm-1.32.0-r5",
            "=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "=xfce-base/xfce4-meta-4.20", "=xfce-base/xfce4-session-4.20.4-r1",
            "=xfce-base/xfwm4-4.20.0", "=xfce-extra/xfce4-screensaver-4.20.2",
        };
        for (guint i = 0; i < G_N_ELEMENTS(xfce_packages); ++i)
            g_hash_table_add(accepted, (gpointer)xfce_packages[i]);
    }
    if (lxqt) {
        const char *const lxqt_packages[] = {
            "=lxqt-base/lxqt-panel-2.4.1-r2", "=gnome-extra/nm-applet-1.36.0",
            "=gui-apps/sddm-0.21.0_p20260819-r1", "=gui-libs/xdg-desktop-portal-lxqt-1.4.0", "=lxqt-base/lxqt-meta-2.4.0",
            "=lxqt-base/lxqt-policykit-2.4.0", "=lxqt-base/lxqt-session-2.4.0", "=media-video/pipewire-1.6.12",
            "=media-video/wireplumber-0.5.21", "=sys-apps/xdg-desktop-portal-gtk-1.15.3", "=x11-base/xorg-server-21.1.26",
            "=x11-misc/pcmanfm-qt-2.4.1", "=x11-misc/xscreensaver-6.12-r2", "=x11-terms/qterminal-2.4.0",
            "=x11-wm/openbox-3.6.1-r11",
        };
        for (guint i = 0; i < G_N_ELEMENTS(lxqt_packages); ++i)
            g_hash_table_add(accepted, (gpointer)lxqt_packages[i]);
    }
    if (mate) {
        const char *const mate_packages[] = {
            "=gnome-extra/nm-applet-1.36.0",
            "=mate-base/caja-1.28.0-r3", "=mate-base/mate-1.28.0", "=mate-base/mate-panel-1.28.7",
            "=mate-base/mate-session-manager-1.28.0-r1",
            "=mate-extra/mate-polkit-1.28.1-r2", "=mate-extra/mate-screensaver-1.28.0", "=media-video/pipewire-1.6.12",
            "=media-video/wireplumber-0.5.21", "=sys-apps/xdg-desktop-portal-gtk-1.15.3", "=x11-base/xorg-server-21.1.26",
            "=x11-misc/lightdm-1.32.0-r5", "=x11-misc/lightdm-gtk-greeter-2.0.9-r1",
            "=x11-terms/mate-terminal-1.28.1", "=x11-wm/marco-1.28.1-r3",
        };
        for (guint i = 0; i < G_N_ELEMENTS(mate_packages); ++i)
            g_hash_table_add(accepted, (gpointer)mate_packages[i]);
    }
    if (cinnamon) {
        const char *const cinnamon_packages[] = {
            "=gnome-extra/cinnamon-6.6.9", "=gnome-extra/cinnamon-screensaver-6.6.1",
            "=gnome-extra/cinnamon-session-6.6.4", "=gnome-extra/nemo-6.6.4", "=media-video/pipewire-1.6.12",
            "=media-video/wireplumber-0.5.21", "=sys-apps/xdg-desktop-portal-gtk-1.15.3",
            "=sys-apps/xdg-desktop-portal-xapp-1.1.3", "=x11-base/xorg-server-21.1.26",
            "=x11-misc/lightdm-1.32.0-r5", "=x11-misc/lightdm-gtk-greeter-2.0.9-r1",
            "=x11-terms/gnome-terminal-3.58.0", "=x11-wm/muffin-6.6.3",
        };
        for (guint i = 0; i < G_N_ELEMENTS(cinnamon_packages); ++i)
            g_hash_table_add(accepted, (gpointer)cinnamon_packages[i]);
    }
    if (i3) {
        const char *const i3_packages[] = {
            "=gnome-extra/nm-applet-1.36.0", "=gnome-extra/polkit-gnome-0.105-r3",
            "=media-video/pipewire-1.6.12", "=media-video/wireplumber-0.5.21",
            "=sys-apps/xdg-desktop-portal-gtk-1.15.3", "=x11-base/xorg-server-21.1.26",
            "=x11-misc/dmenu-5.4", "=x11-misc/i3lock-2.16", "=x11-misc/i3status-2.15",
            "=x11-misc/lightdm-1.32.0-r5", "=x11-misc/lightdm-gtk-greeter-2.0.9-r1",
            "=x11-terms/xfce4-terminal-1.2.0-r1", "=x11-wm/i3-4.25.1", "=xfce-base/thunar-4.20.10",
        };
        for (guint i = 0; i < G_N_ELEMENTS(i3_packages); ++i)
            g_hash_table_add(accepted, (gpointer)i3_packages[i]);
    }

    g_autoptr(GRegex) atom_pattern = g_regex_new(
        "^=[A-Za-z0-9+_][A-Za-z0-9+_.-]*/[A-Za-z0-9+_][A-Za-z0-9+_-]*-[0-9][A-Za-z0-9._-]*(::gentoo|::hyproverlay)?$",
        0, 0, NULL);
    g_autoptr(GRegex) use_pattern = g_regex_new(
        "\\A(?:[A-Za-z0-9+_@.-]+(?: [A-Za-z0-9+_@.-]+)*)?\\z", 0, 0, NULL);
    g_autoptr(GChecksum) checksum = g_checksum_new(G_CHECKSUM_SHA256);
    const char *previous = NULL;
    gboolean hyprland_mesa = FALSE;
    gboolean hyprland_polkit_agent = FALSE;
    gboolean openrc_package = FALSE;
    gboolean cryptsetup = FALSE;
    const char *const entry_fields[] = {"atom", "source", "use", "repository", NULL};

    for (gsize i = 0; i < json_object_array_length(packages); ++i) {
        struct json_object *entry = json_object_array_get_idx(packages, i);
        const char *atom = string_member(entry, "atom");
        const char *source = string_member(entry, "source");
        struct json_object *unused = NULL;
        gboolean has_use = json_object_is_type(entry, json_type_object) &&
                           json_object_object_get_ex(entry, "use", &unused);
        const char *use = has_use ? string_member(entry, "use") : "";
        gboolean has_repository = json_object_is_type(entry, json_type_object) &&
                                  json_object_object_get_ex(entry, "repository", &unused);
        if (!fields_allowed(entry, entry_fields) || !atom || strlen(atom) > 512 ||
            strchr(atom, '\n') || !g_regex_match(atom_pattern, atom, 0, NULL) ||
            (previous && strcmp(previous, atom) >= 0) ||
            !use_is_valid(use, use_pattern) || !provenance_allowed(mode, source))
            return reject(error, PREPARED_POLICY, "An exact package or its USE/provenance violates the plan policy.");
        gboolean overlay = g_str_has_suffix(atom, "::hyproverlay");
        if ((overlay && (!hyprland || !g_str_equal(source, "source") ||
                         !g_hash_table_contains(accepted, atom))) ||
            (has_repository && !member_is(entry, "repository", overlay ? "hyproverlay" : "gentoo")))
            return reject(error, PREPARED_POLICY, "The package repository is outside the verified profile.");
        if (g_str_has_prefix(atom, "=x11-drivers/nvidia-drivers-") &&
            (!hardware || g_strcmp0(atom, hardware->driver) ||
             !use_has_flag(use, "modules") || !use_has_flag(use, "dist-kernel")))
            return reject(error, PREPARED_POLICY, "The NVIDIA driver does not match the approved hardware profile.");
        if (g_str_has_prefix(atom, "=sys-fs/cryptsetup-"))
            cryptsetup = TRUE;
        if (openrc && g_str_has_prefix(atom, "=sys-apps/openrc-"))
            openrc_package = TRUE;
        if (openrc && g_str_equal(atom, "=sys-kernel/installkernel-68-r1") &&
            (!use_has_flag(use, "dracut") || use_has_flag(use, "systemd")))
            return reject(error, PREPARED_POLICY, "The initramfs installer must match the OpenRC profile.");
        if (hyprland && g_str_equal(atom, "=gui-wm/hyprland-0.57.2::hyproverlay") &&
            (!use_has_flag(use, "systemd") || !use_has_flag(use, "uwsm") ||
             !use_has_flag(use, "guiutils") || !use_has_flag(use, "lua_single_target_lua5-4") ||
             use_has_flag(use, "X") || use_has_flag(use, "hyprpm")))
            return reject(error, PREPARED_POLICY, "Hyprland USE flags do not match the approved session variant.");
        if (hyprland && g_str_equal(atom, "=media-libs/mesa-26.2.7::gentoo") &&
            use_has_flag(use, hardware ? "video_cards_intel" : "video_cards_vmware") && use_has_flag(use, "wayland"))
            hyprland_mesa = TRUE;
        if (hyprland && g_str_equal(atom, "=gnome-extra/polkit-gnome-0.105-r2::gentoo"))
            hyprland_polkit_agent = TRUE;
        if (plasma && g_str_equal(atom, "=kde-plasma/kwin-6.7.6-r1") &&
            (!use_has_flag(use, "systemd") || !use_has_flag(use, "screencast") || !use_has_flag(use, "lock")))
            return reject(error, PREPARED_POLICY, "KWin lacks the planned systemd session, lock or screencast support.");
        if (gnome && g_str_equal(atom, "=gnome-base/gdm-50.3-r2") && !use_has_flag(use, "systemd"))
            return reject(error, PREPARED_POLICY, "GDM lacks the planned systemd session support.");
        if (gnome && g_str_equal(atom, "=gnome-base/gnome-shell-50.6") &&
            (!use_has_flag(use, "systemd") || !use_has_flag(use, "pipewire") || !use_has_flag(use, "networkmanager")))
            return reject(error, PREPARED_POLICY, "GNOME Shell lacks the planned systemd, PipeWire or NetworkManager support.");
        if (gnome && g_str_equal(atom, "=x11-wm/mutter-50.6") &&
            (!use_has_flag(use, "systemd") || !use_has_flag(use, "screencast")))
            return reject(error, PREPARED_POLICY, "Mutter lacks the planned systemd session or screencast support.");
        if (gnome && g_str_equal(atom, "=sys-apps/xdg-desktop-portal-gnome-50.0") && !use_has_flag(use, "wayland"))
            return reject(error, PREPARED_POLICY, "The GNOME portal lacks the planned Wayland support.");
        if (lightdm_x11 && g_str_equal(atom, "=x11-misc/lightdm-1.32.0-r5") &&
            (!use_has_flag(use, "X") || !use_has_flag(use, "non-root") || !use_has_flag(use, "systemd")))
            return reject(error, PREPARED_POLICY, "LightDM lacks the required X11, unprivileged greeter or systemd support.");
        if (xfce && g_str_equal(atom, "=xfce-base/xfce4-session-4.20.4-r1") &&
            (!use_has_flag(use, "X") || !use_has_flag(use, "policykit") || !use_has_flag(use, "xscreensaver")))
            return reject(error, PREPARED_POLICY, "The Xfce session lacks X11, polkit or screen locking support.");
        if (xfce && g_str_equal(atom, "=xfce-extra/xfce4-screensaver-4.20.2") &&
            (!use_has_flag(use, "X") || !use_has_flag(use, "locking") ||
             !use_has_flag(use, "pam") || !use_has_flag(use, "systemd")))
            return reject(error, PREPARED_POLICY, "The Xfce screen locker lacks X11, PAM authentication or systemd support.");
        if (lxqt && g_str_equal(atom, "=lxqt-base/lxqt-meta-2.4.0") &&
            (!use_has_flag(use, "policykit") || !use_has_flag(use, "sddm") ||
             !use_has_flag(use, "powermanagement") ||
             use_has_flag(use, "wayland") || use_has_flag(use, "window-manager")))
            return reject(error, PREPARED_POLICY, "LXQt lacks the planned X11, Openbox, power, SDDM or polkit configuration.");
        if (lxqt && g_str_equal(atom, "=lxqt-base/lxqt-panel-2.4.1-r2") &&
            (!use_has_flag(use, "tray") || !use_has_flag(use, "statusnotifier") ||
             !use_has_flag(use, "pulseaudio") || !use_has_flag(use, "volume")))
            return reject(error, PREPARED_POLICY, "The LXQt panel lacks the network tray or volume controls.");
        if (lxqt && g_str_equal(atom, "=x11-misc/xscreensaver-6.12-r2") &&
            (!use_has_flag(use, "X") || !use_has_flag(use, "locking") ||
             !use_has_flag(use, "pam") || !use_has_flag(use, "systemd")))
            return reject(error, PREPARED_POLICY, "XScreenSaver lacks X11, PAM authentication or systemd support.");
        if (mate && g_str_equal(atom, "=mate-base/mate-panel-1.28.7") && !use_has_flag(use, "X"))
            return reject(error, PREPARED_POLICY, "The MATE panel lacks X11 support.");
        if (mate && g_str_equal(atom, "=mate-base/mate-session-manager-1.28.0-r1") && !use_has_flag(use, "systemd"))
            return reject(error, PREPARED_POLICY, "The MATE session lacks the planned systemd session support.");
        if (mate && g_str_equal(atom, "=mate-extra/mate-screensaver-1.28.0") &&
            (!use_has_flag(use, "X") || !use_has_flag(use, "pam") || !use_has_flag(use, "systemd")))
            return reject(error, PREPARED_POLICY, "The MATE screen locker lacks X11, PAM authentication or systemd support.");
        if (cinnamon && g_str_equal(atom, "=gnome-extra/cinnamon-6.6.9") &&
            (!use_has_flag(use, "networkmanager") || use_has_flag(use, "wayland")))
            return reject(error, PREPARED_POLICY, "Cinnamon lacks the planned X11 and internal NetworkManager configuration.");
        if (cinnamon && (g_str_equal(atom, "=gnome-extra/cinnamon-session-6.6.4") ||
                         g_str_equal(atom, "=gnome-extra/cinnamon-screensaver-6.6.1") ||
                         g_str_equal(atom, "=x11-wm/muffin-6.6.3")) && !use_has_flag(use, "systemd"))
            return reject(error, PREPARED_POLICY, "The Cinnamon session lacks the planned systemd session support.");
        if (i3 && g_str_equal(atom, "=xfce-base/thunar-4.20.10") && use_has_flag(use, "trash-panel-plugin"))
            return reject(error, PREPARED_POLICY, "Thunar must use the i3 preset without the Xfce panel plugin.");
        if ((lightdm_x11 || lxqt) && g_str_equal(atom, "=sys-apps/xdg-desktop-portal-gtk-1.15.3") && !use_has_flag(use, "X"))
            return reject(error, PREPARED_POLICY, "The GTK portal lacks the planned X11 support.");
        if (online_desktop && g_str_equal(atom, "=media-video/pipewire-1.6.12") &&
            (!use_has_flag(use, "systemd") || !use_has_flag(use, "sound-server")))
            return reject(error, PREPARED_POLICY, "PipeWire lacks the planned systemd sound server support.");
        if ((plasma || lxqt) && g_str_equal(atom, "=media-video/pipewire-1.6.12") && !use_has_flag(use, "X"))
            return reject(error, PREPARED_POLICY, "This desktop requires PipeWire with X11 support.");
        g_hash_table_remove(accepted, atom);
        /* The Hyprland closure names the repository of every package. */
        if (g_str_has_suffix(atom, "::gentoo")) {
            g_autofree char *plain = g_strndup(atom, strlen(atom) - strlen("::gentoo"));
            g_hash_table_remove(accepted, plain);
        }

        g_autofree char *row = g_strdup_printf("%s\t%s\t%s\n", atom, source, use);
        g_checksum_update(checksum, (const guchar *)row, strlen(row));
        previous = atom;
    }

    if (openrc && (!openrc_package || g_hash_table_size(accepted)))
        return reject(error, PREPARED_POLICY, "The OpenRC closure needs OpenRC, dhcpcd and the matching installkernel.");
    if (g_hash_table_size(accepted))
        return reject(error, PREPARED_POLICY, online_desktop || hardware ?
                      "The verified closure is missing packages needed by the desktop session or its hardware." :
                      "An exception does not correspond to a package in the verified closure.");
    if (encrypted_root(configuration) && !cryptsetup)
        return reject(error, PREPARED_POLICY, "The package closure lacks cryptsetup for the encrypted root.");
    if (hyprland && !hyprland_mesa)
        return reject(error, PREPARED_POLICY, "The package closure does not provide Mesa for the planned graphics and Wayland.");
    if (hyprland && !hyprland_polkit_agent)
        return reject(error, PREPARED_POLICY, "The package closure does not provide the GTK authentication agent for Hyprland.");

    return digest_matches(manifest, g_checksum_get_string(checksum)) ||
           reject(error, PREPARED_ARTIFACTS, "The package table does not match its verified digest.");
}

static const char *runtime_problem(const PreparedFacts *facts, struct json_object *configuration)
{
    if (!facts || (facts->virtual_machine != PREPARED_YES &&
                   (facts->virtual_machine != PREPARED_NO || facts->physical_machine_authorized != PREPARED_YES ||
                    !hardware_policy(configuration))))
        return "The installer requires a positively identified VM, or an authorized machine with a hardware profile.";
    if (!facts->boot_firmware || !member_is(configuration, "firmware", facts->boot_firmware))
        return "The planned boot mode differs from the mode of the running live system.";
    if (facts->live_origin_protected == PREPARED_NO)
        return "The target conflicts with the protected live environment.";
    if (facts->live_origin_protected != PREPARED_YES)
        return "Cannot establish that the target is separate from all live media.";
    if (facts->target_idle == PREPARED_NO)
        return "The target is busy.";
    if (facts->target_idle != PREPARED_YES)
        return "Cannot establish that the target is idle.";
    if (facts->target_exclusive != PREPARED_YES)
        return "The executor does not hold an exclusive target lock.";
    if (facts->boot_chain_verified != PREPARED_YES)
        return "The staged boot chain has not been verified.";
    return NULL;
}

gboolean prepared_plan_check(const char *payload, gsize length, const PreparedFacts *facts,
                             const char *approved_sha256, GError **error)
{
    struct json_object *root = prepared_parse_object(payload, length, error);
    if (!root)
        return FALSE;

    const char *const fields[] = {
        "schema_version", "state", "installer_version", "configuration", "target",
        "storage", "artifacts", "dependency_resolution", "boot", "operations", "nonce", NULL
    };
    struct json_object *configuration = member(root, "configuration");
    gboolean pass = FALSE;
    const char *problem = runtime_problem(facts, configuration);

    if (member_is(root, "state", "draft") || positive_member(root, "schema_version") == 1)
        reject(error, PREPARED_DRAFT, "A draft has no execution authority. Prepare the artifacts and resolve the plan.");
    else if (!fields_allowed(root, fields) || positive_member(root, "schema_version") != PREPARED_SCHEMA_VERSION ||
             !member_is(root, "state", "prepared") ||
             !member_is(root, "installer_version", PREPARED_INSTALLER_VERSION) ||
             !supported_configuration(configuration) || !boot_plan_supported(root))
        reject(error, PREPARED_UNSUPPORTED, "Unsupported execution-plan version, state, or reference configuration.");
    else if (problem)
        reject(error, PREPARED_UNSAFE_RUNTIME, problem);
    else if (!target_is_current(member(root, "target"), facts))
        reject(error, PREPARED_CHANGED_TARGET, "The target is weakly identified or differs from the current snapshot.");
    else if (!artifacts_verified(member(root, "artifacts"), configuration, facts))
        reject(error, PREPARED_ARTIFACTS, "The authenticated stage3 or prepared system tree is missing or differs.");
    else if (!resources_available(member(root, "storage"), configuration, facts))
        reject(error, PREPARED_RESOURCES, "The target disk, workspace, or memory is too small for this plan.");
    else if (closure_ready(configuration, member(root, "dependency_resolution"), facts, error)) {
        g_autofree char *digest = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                                              (const guchar *)payload, length);
        if (digest_matches(approved_sha256, digest))
            pass = TRUE;
        else
            reject(error, PREPARED_APPROVAL, "Fresh authorization for these exact plan bytes is required.");
    }

    json_object_put(root);
    return pass;
}

