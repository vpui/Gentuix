#ifndef INSTALLER_MODEL_H
#define INSTALLER_MODEL_H

#include <glib.h>

enum Page {
    PAGE_WELCOME, PAGE_HARDWARE, PAGE_BASE, PAGE_DESKTOP, PAGE_LOCALE,
    PAGE_STORAGE, PAGE_PACKAGES, PAGE_REVIEW, PAGE_COUNT
};

enum Level { LEVEL_GUIDED, LEVEL_CUSTOM, LEVEL_EXPERT };
enum Kind { KIND_CHOICE, KIND_LANGUAGE, KIND_TEXT, KIND_PROFILE, KIND_DISK };

enum Option {
    OPT_LANGUAGE, OPT_LEVEL, OPT_TEXT_SCALE, OPT_GRAPHICS, OPT_PROFILE,
    OPT_INIT, OPT_LIBC, OPT_STAGE3, OPT_PORTAGE_PROFILE, OPT_HOST, OPT_ACCOUNT, OPT_ADMIN,
    OPT_SYSTEM_LANGUAGE, OPT_REGION, OPT_TTY_KEYMAP, OPT_XKB, OPT_TIMEZONE, OPT_INPUT_METHOD, OPT_FONTS,
    OPT_DISK, OPT_LAYOUT, OPT_FS, OPT_ENCRYPTION, OPT_FIRMWARE, OPT_SECURE_BOOT, OPT_KERNEL, OPT_BOOTLOADER, OPT_INITRAMFS,
    OPT_PACKAGE_MODE, OPT_PACKAGES, OPT_BUNDLES, OPT_USE, OPT_STABILITY, OPT_LICENSE, OPT_BUILD,
    OPT_HYPR_XWAYLAND, OPT_HYPR_MONITORS, OPT_HYPR_INPUT, OPT_HYPR_LOGIN, OPT_HYPR_TERMINAL,
    OPT_HYPR_PANEL, OPT_HYPR_LAUNCHER, OPT_HYPR_WALLPAPER, OPT_HYPR_THEME, OPT_HYPR_FILES,
    OPT_HYPR_SCREENSHOT, OPT_HYPR_CLIPBOARD, OPT_HYPR_BLUETOOTH,
    OPT_COUNT
};

typedef struct {
    const char *id;
    enum Page page;
    enum Level level;
    enum Kind kind;
    const char *initial;
    const char *choices;
    gboolean hyprland_only;
} OptionSpec;

typedef struct {
    char *value[OPT_COUNT];
    char *disk_fingerprint;
} InstallConfig;

extern const OptionSpec options[OPT_COUNT];
extern const char *const page_ids[PAGE_COUNT];

void config_init(InstallConfig *config);
void config_clear(InstallConfig *config);
void config_bind_disk(InstallConfig *config, const char *fingerprint);
void config_reset_page(InstallConfig *config, enum Page page);
gboolean config_set(InstallConfig *config, enum Option option, const char *value);
const char *config_get(const InstallConfig *config, enum Option option);
enum Level config_level(const InstallConfig *config);
gboolean config_hyprland(const InstallConfig *config);

#endif

