#include "validation.h"

static void issue(GArray *issues, const char *id, enum Page page, gboolean error)
{
    ConfigIssue item = {id, page, error};
    g_array_append_val(issues, item);
}

static gboolean matches(const InstallConfig *config, enum Option option, const char *expression)
{
    return g_regex_match_simple(expression, config_get(config, option), 0, 0);
}

static gboolean equals(const InstallConfig *config, enum Option option, const char *value)
{
    return g_str_equal(config_get(config, option), value);
}

static gboolean has_nvidia_card(const Hardware *hardware)
{
    for (guint i = 0; hardware->graphics && i < hardware->graphics->len; ++i) {
        const GraphicsDevice *device = g_ptr_array_index(hardware->graphics, i);
        if (g_strcmp0(device->vendor_id, "0x10de") == 0)
            return TRUE;
    }
    return FALSE;
}

GArray *validate_config(const InstallConfig *config, const DesktopProfile *profile,
                        const Hardware *hardware)
{
    GArray *issues = g_array_new(FALSE, FALSE, sizeof(ConfigIssue));
    const char *init = config_get(config, OPT_INIT);
    if (!profile)
        issue(issues, "issue.profile_missing", PAGE_DESKTOP, TRUE);
    else {
        if (!g_strv_contains((const gchar *const *)profile->init, init))
            issue(issues, "issue.profile_init", PAGE_BASE, TRUE);
        issue(issues, "issue.profile_unverified", PAGE_DESKTOP, FALSE);
        if (!g_str_equal(profile->repository, "gentoo"))
            issue(issues, "issue.third_party", PAGE_DESKTOP, FALSE);
    }

    if (!g_str_equal(hardware->arch, "x86_64"))
        issue(issues, "issue.arch", PAGE_HARDWARE, TRUE);
    if (equals(config, OPT_GRAPHICS, "nvidia") && !has_nvidia_card(hardware))
        issue(issues, "issue.nvidia_missing", PAGE_HARDWARE, TRUE);
    if (!matches(config, OPT_HOST, "^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"))
        issue(issues, "issue.hostname", PAGE_BASE, TRUE);
    const gchar *const reserved_accounts[] = {"root", "bin", "daemon", "nobody", "portage", NULL};
    if (!matches(config, OPT_ACCOUNT, "^[a-z_][a-z_0-9-]{0,30}$") ||
        g_strv_contains(reserved_accounts, config_get(config, OPT_ACCOUNT)))
        issue(issues, "issue.account", PAGE_BASE, TRUE);
    if (!equals(config, OPT_LIBC, "glibc") || !equals(config, OPT_STAGE3, "auto") ||
        !equals(config, OPT_PORTAGE_PROFILE, "auto"))
        issue(issues, "issue.base_variant", PAGE_BASE, FALSE);

    if (!matches(config, OPT_SYSTEM_LANGUAGE, "^[A-Za-z0-9_.@-]{1,64}$") ||
        !matches(config, OPT_REGION, "^[A-Za-z0-9_.@-]{1,64}$") ||
        !matches(config, OPT_TTY_KEYMAP, "^[A-Za-z0-9_-]{1,48}$") ||
        !matches(config, OPT_XKB, "^[A-Za-z0-9_-]{1,24}(,[A-Za-z0-9_-]{1,24}){0,7}$") ||
        !matches(config, OPT_TIMEZONE, "^(UTC|[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){1,3})$"))
        issue(issues, "issue.locale_format", PAGE_LOCALE, TRUE);
    else if (config_hyprland(config) &&
             !matches(config, OPT_XKB, "^[a-z0-9_]{1,24}(,[a-z0-9_]{1,24}){0,3}$"))
        issue(issues, "issue.hypr_keymaps", PAGE_LOCALE, TRUE);

    const char *disk_name = config_get(config, OPT_DISK);
    const Disk *disk = hardware_disk(hardware, disk_name);
    if (!*disk_name)
        issue(issues, "issue.disk_missing", PAGE_STORAGE, TRUE);
    else if (!disk || disk->read_only || disk->removable || disk->in_use)
        issue(issues, "issue.disk_rejected", PAGE_STORAGE, TRUE);
    else {
        if (!disk->use_known)
            issue(issues, "issue.disk_use_unknown", PAGE_STORAGE, TRUE);
        if (disk->size_bytes < G_GUINT64_CONSTANT(4) * 1024 * 1024 * 1024)
            issue(issues, "issue.disk_small", PAGE_STORAGE, TRUE);
        g_autofree char *current = disk_fingerprint(disk);
        if (g_strcmp0(current, config->disk_fingerprint))
            issue(issues, "issue.disk_changed", PAGE_STORAGE, TRUE);
        if (!*disk->serial && !*disk->wwid)
            issue(issues, "issue.disk_identity", PAGE_STORAGE, FALSE);
    }

    issue(issues, "issue.live_origin_unknown", PAGE_STORAGE, FALSE);

    if (hardware->efi != equals(config, OPT_FIRMWARE, "uefi"))
        issue(issues, "issue.boot_mismatch", PAGE_STORAGE, TRUE);
    if (equals(config, OPT_FIRMWARE, "bios") && equals(config, OPT_BOOTLOADER, "systemd-boot"))
        issue(issues, "issue.bootloader_bios", PAGE_STORAGE, TRUE);
    if (equals(config, OPT_SECURE_BOOT, "shim")) {
        if (!equals(config, OPT_FIRMWARE, "uefi"))
            issue(issues, "issue.secure_boot_bios", PAGE_STORAGE, TRUE);
        if (equals(config, OPT_GRAPHICS, "nvidia"))
            issue(issues, "issue.secure_boot_nvidia", PAGE_STORAGE, TRUE);
    }
    if (!equals(config, OPT_LAYOUT, "whole_disk") || !equals(config, OPT_FS, "ext4"))
        issue(issues, "issue.storage_variant", PAGE_STORAGE, FALSE);

    if (equals(config, OPT_PACKAGE_MODE, "binary_only"))
        issue(issues, "issue.binary_only", PAGE_PACKAGES, FALSE);
    issue(issues, "issue.resolve", PAGE_PACKAGES, FALSE);
    return issues;
}

