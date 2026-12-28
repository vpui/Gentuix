#include "model.h"
#include <string.h>

#define TEXT(id, page, level, initial) { id, page, level, KIND_TEXT, initial, NULL, FALSE }
#define CHOICE(id, page, level, initial, list) { id, page, level, KIND_CHOICE, initial, list, FALSE }
#define HYPR_TEXT(id, level, initial) { id, PAGE_DESKTOP, level, KIND_TEXT, initial, NULL, TRUE }
#define HYPR_CHOICE(id, level, initial, list) { id, PAGE_DESKTOP, level, KIND_CHOICE, initial, list, TRUE }

const char *const page_ids[PAGE_COUNT] = {
    "welcome", "hardware", "base", "desktop", "locale", "storage", "packages", "review"
};

const OptionSpec options[OPT_COUNT] = {
    [OPT_LANGUAGE] = {"installer_language", PAGE_WELCOME, LEVEL_GUIDED, KIND_LANGUAGE, "pl", NULL, FALSE},
    [OPT_LEVEL] = CHOICE("view_level", PAGE_WELCOME, LEVEL_GUIDED, "guided", "guided|custom|expert"),
    [OPT_TEXT_SCALE] = CHOICE("text_scale", PAGE_WELCOME, LEVEL_GUIDED, "system", "system|125|150"),
    [OPT_GRAPHICS] = CHOICE("graphics_driver", PAGE_HARDWARE, LEVEL_GUIDED, "auto", "auto|nvidia"),
    [OPT_PROFILE] = {"desktop_profile", PAGE_DESKTOP, LEVEL_GUIDED, KIND_PROFILE, "hyprland", NULL, FALSE},
    [OPT_INIT] = CHOICE("init", PAGE_BASE, LEVEL_GUIDED, "systemd", "openrc|systemd"),
    [OPT_LIBC] = CHOICE("libc", PAGE_BASE, LEVEL_EXPERT, "glibc", "glibc|musl"),
    [OPT_STAGE3] = TEXT("stage3", PAGE_BASE, LEVEL_EXPERT, "auto"),
    [OPT_PORTAGE_PROFILE] = TEXT("portage_profile", PAGE_BASE, LEVEL_EXPERT, "auto"),
    [OPT_HOST] = TEXT("hostname", PAGE_BASE, LEVEL_GUIDED, "gentoo"),
    [OPT_ACCOUNT] = TEXT("account", PAGE_BASE, LEVEL_GUIDED, ""),
    [OPT_ADMIN] = CHOICE("administrative_access", PAGE_BASE, LEVEL_CUSTOM, "enabled", "enabled|disabled"),
    [OPT_SYSTEM_LANGUAGE] = TEXT("system_language", PAGE_LOCALE, LEVEL_GUIDED, "pl_PL.UTF-8"),
    [OPT_REGION] = TEXT("regional_formats", PAGE_LOCALE, LEVEL_CUSTOM, "pl_PL.UTF-8"),
    [OPT_TTY_KEYMAP] = TEXT("console_keymap", PAGE_LOCALE, LEVEL_CUSTOM, "pl"),
    [OPT_XKB] = TEXT("graphical_keymaps", PAGE_LOCALE, LEVEL_GUIDED, "pl,us"),
    [OPT_TIMEZONE] = TEXT("timezone", PAGE_LOCALE, LEVEL_GUIDED, "Europe/Warsaw"),
    [OPT_INPUT_METHOD] = CHOICE("input_method", PAGE_LOCALE, LEVEL_CUSTOM, "none", "none|ibus|fcitx5"),
    [OPT_FONTS] = CHOICE("font_set", PAGE_LOCALE, LEVEL_CUSTOM, "noto", "noto|noto-cjk|noto-arabic"),
    [OPT_DISK] = {"target_disk", PAGE_STORAGE, LEVEL_GUIDED, KIND_DISK, "", NULL, FALSE},
    [OPT_LAYOUT] = CHOICE("partitioning", PAGE_STORAGE, LEVEL_GUIDED, "whole_disk", "whole_disk|manual|reuse|alongside"),
    [OPT_FS] = CHOICE("filesystem", PAGE_STORAGE, LEVEL_GUIDED, "ext4", "ext4|btrfs"),
    [OPT_ENCRYPTION] = CHOICE("disk_encryption", PAGE_STORAGE, LEVEL_GUIDED, "none", "none|luks2"),
    [OPT_FIRMWARE] = CHOICE("firmware", PAGE_STORAGE, LEVEL_CUSTOM, "uefi", "uefi|bios"),
    [OPT_SECURE_BOOT] = CHOICE("secure_boot", PAGE_STORAGE, LEVEL_CUSTOM, "disabled", "disabled|shim"),
    [OPT_KERNEL] = CHOICE("kernel", PAGE_STORAGE, LEVEL_CUSTOM, "gentoo-kernel-bin", "gentoo-kernel-bin|gentoo-kernel"),
    [OPT_BOOTLOADER] = CHOICE("bootloader", PAGE_STORAGE, LEVEL_EXPERT, "grub", "grub|systemd-boot"),
    [OPT_INITRAMFS] = CHOICE("initramfs", PAGE_STORAGE, LEVEL_EXPERT, "dracut", "dracut|genkernel"),
    [OPT_PACKAGE_MODE] = CHOICE("package_mode", PAGE_PACKAGES, LEVEL_GUIDED, "prefer_binary", "prefer_binary|binary_only|source"),
    [OPT_PACKAGES] = TEXT("additional_packages", PAGE_PACKAGES, LEVEL_CUSTOM, ""),
    [OPT_BUNDLES] = CHOICE("application_set", PAGE_PACKAGES, LEVEL_CUSTOM, "none", "none|home|development|multimedia|gaming|server"),
    [OPT_USE] = TEXT("use_flags", PAGE_PACKAGES, LEVEL_EXPERT, ""),
    [OPT_STABILITY] = CHOICE("stability", PAGE_PACKAGES, LEVEL_EXPERT, "stable", "stable|per_package"),
    [OPT_LICENSE] = TEXT("licenses", PAGE_PACKAGES, LEVEL_EXPERT, "@FREE"),
    [OPT_BUILD] = TEXT("build_parameters", PAGE_PACKAGES, LEVEL_EXPERT, ""),
    [OPT_HYPR_XWAYLAND] = HYPR_CHOICE("hypr_xwayland", LEVEL_GUIDED, "disabled", "enabled|disabled"),
    [OPT_HYPR_MONITORS] = HYPR_TEXT("hypr_monitors", LEVEL_CUSTOM, "auto"),
    [OPT_HYPR_INPUT] = HYPR_CHOICE("hypr_input", LEVEL_CUSTOM, "default", "default|touchpad"),
    [OPT_HYPR_LOGIN] = HYPR_CHOICE("hypr_login", LEVEL_CUSTOM, "sddm", "sddm|greetd|tty"),
    [OPT_HYPR_TERMINAL] = HYPR_CHOICE("hypr_terminal", LEVEL_CUSTOM, "foot", "foot|kitty"),
    [OPT_HYPR_PANEL] = HYPR_CHOICE("hypr_panel", LEVEL_CUSTOM, "waybar", "waybar|none"),
    [OPT_HYPR_LAUNCHER] = HYPR_CHOICE("hypr_launcher", LEVEL_CUSTOM, "rofi", "rofi|wofi"),
    [OPT_HYPR_WALLPAPER] = HYPR_CHOICE("hypr_wallpaper", LEVEL_CUSTOM, "default", "default|none"),
    [OPT_HYPR_THEME] = HYPR_CHOICE("hypr_theme", LEVEL_CUSTOM, "default", "default|system"),
    [OPT_HYPR_FILES] = HYPR_CHOICE("hypr_file_manager", LEVEL_CUSTOM, "thunar", "thunar|none"),
    [OPT_HYPR_SCREENSHOT] = HYPR_CHOICE("hypr_screenshot", LEVEL_CUSTOM, "enabled", "enabled|disabled"),
    [OPT_HYPR_CLIPBOARD] = HYPR_CHOICE("hypr_clipboard", LEVEL_CUSTOM, "enabled", "enabled|disabled"),
    [OPT_HYPR_BLUETOOTH] = HYPR_CHOICE("hypr_bluetooth", LEVEL_CUSTOM, "disabled", "enabled|disabled"),
};

void config_init(InstallConfig *config)
{
    config->disk_fingerprint = NULL;
    for (enum Option option = 0; option < OPT_COUNT; ++option)
        config->value[option] = g_strdup(options[option].initial);
}

void config_clear(InstallConfig *config)
{
    g_clear_pointer(&config->disk_fingerprint, g_free);
    for (enum Option option = 0; option < OPT_COUNT; ++option)
        g_clear_pointer(&config->value[option], g_free);
}

void config_bind_disk(InstallConfig *config, const char *fingerprint)
{
    char *copy = g_strdup(fingerprint);
    g_free(config->disk_fingerprint);
    config->disk_fingerprint = copy;
}

void config_reset_page(InstallConfig *config, enum Page page)
{
    for (enum Option option = 0; option < OPT_COUNT; ++option)
        if (options[option].page == page)
            config_set(config, option, options[option].initial);
}

const char *config_get(const InstallConfig *config, enum Option option)
{
    return config->value[option];
}

gboolean config_set(InstallConfig *config, enum Option option, const char *value)
{
    if (!value || !g_utf8_validate(value, -1, NULL) || strlen(value) > 4096)
        return FALSE;

    if (options[option].kind == KIND_CHOICE) {
        g_auto(GStrv) choices = g_strsplit(options[option].choices, "|", -1);
        if (!g_strv_contains((const gchar *const *)choices, value))
            return FALSE;
    }

    for (const char *p = value; *p; ++p)
        if (g_ascii_iscntrl(*p))
            return FALSE;

    char *copy = g_strdup(value);
    g_free(config->value[option]);
    config->value[option] = copy;
    if (option == OPT_DISK)
        config_bind_disk(config, NULL);
    return TRUE;
}

enum Level config_level(const InstallConfig *config)
{
    const char *level = config_get(config, OPT_LEVEL);
    if (g_str_equal(level, "expert"))
        return LEVEL_EXPERT;
    return g_str_equal(level, "custom") ? LEVEL_CUSTOM : LEVEL_GUIDED;
}

gboolean config_hyprland(const InstallConfig *config)
{
    return g_str_equal(config_get(config, OPT_PROFILE), "hyprland");
}

