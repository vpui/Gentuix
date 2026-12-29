#include "prepared.h"

#include <json-c/json.h>
#include <string.h>

#define GIB G_GUINT64_CONSTANT(1073741824)
#define STAGE3_SHA "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
#define TREE_SHA "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
#define LAYOUT_SHA "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
#define REPO_COMMIT "0123456789012345678901234567890123456789"

typedef struct {
    struct json_object *plan;
    PreparedFacts facts;
    char *manifest;
} Fixture;

static struct json_object *part(struct json_object *root, const char *key)
{
    struct json_object *value = NULL;
    g_assert_true(json_object_object_get_ex(root, key, &value));
    return value;
}

static void set_string(struct json_object *object, const char *key, const char *value)
{
    json_object_object_add(object, key, json_object_new_string(value));
}

static void set_number(struct json_object *object, const char *key, guint64 value)
{
    json_object_object_add(object, key, json_object_new_uint64(value));
}

static void setup(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    fixture->plan = json_tokener_parse(
        "{"
        "\"schema_version\":2,\"state\":\"prepared\",\"installer_version\":\"" PREPARED_INSTALLER_VERSION "\","
        "\"configuration\":{\"architecture\":\"x86_64\",\"firmware\":\"uefi\",\"disk_encryption\":\"none\",\"secure_boot\":\"disabled\","
        "\"partitioning\":\"whole_disk\",\"partition_table\":\"gpt\",\"filesystem\":\"ext4\","
        "\"init\":\"systemd\",\"libc\":\"glibc\",\"desktop_profile\":\"none\","
        "\"profile\":\"default/linux/amd64/23.0/desktop/systemd\",\"bootloader\":\"grub\","
        "\"kernel\":\"gentoo-kernel-bin\",\"initramfs\":\"dracut\",\"package_mode\":\"prefer_binary\","
        "\"stability\":\"stable\",\"licenses\":\"@FREE\",\"hostname\":\"gentoo-reference\","
        "\"account\":\"tester\",\"system_language\":\"pl_PL.UTF-8\",\"timezone\":\"Europe/Warsaw\"},"
        "\"target\":{\"stable_id\":\"serial:gi-fixture-1234\","
        "\"topology\":\"/sys/devices/pci0000:00/virtio2/block/vda\",\"device_number\":\"252:0\","
        "\"size_bytes\":8589934592,\"layout_sha256\":\"" LAYOUT_SHA "\"},"
        "\"artifacts\":{\"stage3\":{\"sha256\":\"" STAGE3_SHA "\",\"size_bytes\":100000,"
        "\"filename\":\"stage3-amd64-desktop-systemd-20261220T170102Z.tar.xz\","
        "\"sha512\":\"" STAGE3_SHA STAGE3_SHA "\","
        "\"signer\":\"13EBBDBEDE7A12775DFDB1BABB572E0E2D182910\"},"
        "\"system_tree\":{\"sha256\":\"" TREE_SHA "\",\"size_bytes\":200000,\"path\":\"reference-root.tar\","
        "\"installed_bytes\":3221225472}},"
        "\"storage\":{\"esp_bytes\":536870912,\"minimum_target_bytes\":6442450944,"
        "\"minimum_workspace_bytes\":67108864,\"minimum_ram_bytes\":1073741824},"
        "\"dependency_resolution\":{\"repository_revision\":\"" REPO_COMMIT "\",\"exceptions\":[],"
        "\"packages\":[{\"atom\":\"=sys-apps/systemd-261.2::gentoo\",\"source\":\"stage3\"},"
        "{\"atom\":\"=sys-kernel/gentoo-kernel-bin-6.18.64::gentoo\",\"source\":\"binary\","
        "\"use\":\"initramfs\",\"repository\":\"gentoo\"}]},"
        "\"boot\":{\"version\":\"6.18.64-gentoo-dist\",\"kernel\":\"boot/vmlinuz-6.18.64-gentoo-dist\","
        "\"initramfs\":\"boot/initramfs-6.18.64-gentoo-dist.img\",\"loader\":\"grub-efi\","
        "\"kernel_sha256\":\"" TREE_SHA "\",\"initramfs_sha256\":\"" LAYOUT_SHA "\"},"
        "\"operations\":[\"verify_stage3_signature\",\"verify_staged_packages_and_boot_files\","
        "\"authorize_current_disk\",\"replace_gpt\",\"format_esp\",\"format_root\","
        "\"extract_prepared_system\",\"configure_locale_accounts_network\","
        "\"install_uefi_fallback\",\"verify_target_and_unmount\"],"
        "\"nonce\":\"0123456789abcdef0123456789abcdef\""
        "}"
    );
    g_assert_nonnull(fixture->plan);
    fixture->manifest = g_compute_checksum_for_string(G_CHECKSUM_SHA256,
        "=sys-apps/systemd-261.2::gentoo\tstage3\t\n"
        "=sys-kernel/gentoo-kernel-bin-6.18.64::gentoo\tbinary\tinitramfs\n", -1);
    set_string(part(fixture->plan, "dependency_resolution"), "manifest_sha256", fixture->manifest);

    fixture->facts = (PreparedFacts) {
        .boot_firmware = "uefi",
        .virtual_machine = PREPARED_YES,
        .live_origin_protected = PREPARED_YES,
        .target_idle = PREPARED_YES,
        .target_exclusive = PREPARED_YES,
        .boot_chain_verified = PREPARED_YES,
        .target_stable_id = "serial:gi-fixture-1234",
        .target_topology = "/sys/devices/pci0000:00/virtio2/block/vda",
        .target_device_number = "252:0",
        .target_layout_sha256 = LAYOUT_SHA,
        .target_size_bytes = 8 * GIB,
        .workspace_available_bytes = GIB,
        .physical_ram_bytes = GIB,
        .verified_stage3_sha256 = STAGE3_SHA,
        .verified_stage3_size_bytes = 100000,
        .verified_system_tree_sha256 = TREE_SHA,
        .verified_system_tree_size_bytes = 200000,
        .verified_installed_bytes = 3 * GIB,
        .verified_resolution_sha256 = fixture->manifest,
        .verified_repository_revision = REPO_COMMIT,
    };
}

static void teardown(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    json_object_put(fixture->plan);
    g_free(fixture->manifest);
}

static const char *payload(Fixture *fixture)
{
    return json_object_to_json_string_ext(fixture->plan, JSON_C_TO_STRING_PLAIN |
                                                        JSON_C_TO_STRING_NOSLASHESCAPE);
}

static void refuses(Fixture *fixture, PreparedError code)
{
    const char *bytes = payload(fixture);
    g_autofree char *approval = g_compute_checksum_for_string(G_CHECKSUM_SHA256, bytes, -1);
    g_autoptr(GError) error = NULL;
    g_assert_false(prepared_plan_check(bytes, strlen(bytes), &fixture->facts, approval, &error));
    g_assert_error(error, PREPARED_ERROR, (int)code);
}

static void accepts(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    const char *bytes = payload(fixture);
    g_autofree char *approval = g_compute_checksum_for_string(G_CHECKSUM_SHA256, bytes, -1);
    g_autoptr(GError) error = NULL;
    g_assert_true(prepared_plan_check(bytes, strlen(bytes), &fixture->facts, approval, &error));
    g_assert_no_error(error);
}

static void rejects_ambiguous_json(void)
{
    const char *documents[] = {
        "{\"state\":\"draft\",\"state\":\"prepared\"}",
        "{\"state\":\"draft\",\"st\\u0061te\":\"prepared\"}",
        "{\"target\":{\"id\":\"A\",\"id\":\"B\"}}",
        "{\"state\":\"draft\"}{\"state\":\"prepared\"}",
    };
    for (guint i = 0; i < G_N_ELEMENTS(documents); ++i) {
        g_autoptr(GError) error = NULL;
        g_assert_null(prepared_parse_object(documents[i], strlen(documents[i]), &error));
        g_assert_error(error, PREPARED_ERROR, PREPARED_INVALID);
    }
    const char valid[] = "{\"note\":\"quote: \\\" braces: } [\",\"objects\":[{\"x\":1},{\"x\":2}]}\n";
    struct json_object *parsed = prepared_parse_object(valid, sizeof(valid) - 1, NULL);
    g_assert_nonnull(parsed);
    json_object_put(parsed);
}

static void rejects_draft(void)
{
    const char draft[] = "{\"schema_version\":1,\"state\":\"draft\",\"confirmation\":null}";
    g_autoptr(GError) error = NULL;
    g_assert_false(prepared_plan_check(draft, strlen(draft), NULL, NULL, &error));
    g_assert_error(error, PREPARED_ERROR, PREPARED_DRAFT);
}

static void rejects_unsafe_runtime(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    fixture->facts.live_origin_protected = PREPARED_UNKNOWN;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.live_origin_protected = PREPARED_YES;
    fixture->facts.target_idle = PREPARED_NO;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.target_idle = PREPARED_YES;
    fixture->facts.target_exclusive = PREPARED_UNKNOWN;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.target_exclusive = PREPARED_YES;
    fixture->facts.virtual_machine = PREPARED_NO;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
}

static void rejects_target_exchange(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    fixture->facts.target_device_number = "252:1";
    refuses(fixture, PREPARED_CHANGED_TARGET);
    fixture->facts.target_device_number = "252:0";
    fixture->facts.target_stable_id = "serial:another-disk";
    refuses(fixture, PREPARED_CHANGED_TARGET);

    struct json_object *target = part(fixture->plan, "target");
    fixture->facts.target_stable_id = "vda";
    set_string(target, "stable_id", "vda");
    refuses(fixture, PREPARED_CHANGED_TARGET);
}

static void rejects_capacity(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *target = part(fixture->plan, "target");
    fixture->facts.target_size_bytes = GIB / 4;
    set_number(target, "size_bytes", GIB / 4);
    refuses(fixture, PREPARED_RESOURCES);
    fixture->facts.target_size_bytes = 8 * GIB;
    set_number(target, "size_bytes", 8 * GIB);

    struct json_object *storage = part(fixture->plan, "storage");
    set_number(storage, "minimum_target_bytes", 4 * GIB);
    refuses(fixture, PREPARED_RESOURCES);
    set_number(storage, "minimum_target_bytes", 6 * GIB);

    fixture->facts.workspace_available_bytes = 1;
    refuses(fixture, PREPARED_RESOURCES);
    fixture->facts.workspace_available_bytes = GIB;
    fixture->facts.physical_ram_bytes = 1;
    refuses(fixture, PREPARED_RESOURCES);
}

static void rejects_unverified_artifacts(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    fixture->facts.verified_stage3_sha256 = TREE_SHA;
    refuses(fixture, PREPARED_ARTIFACTS);
    fixture->facts.verified_stage3_sha256 = STAGE3_SHA;
    fixture->facts.verified_system_tree_sha256 = LAYOUT_SHA;
    refuses(fixture, PREPARED_ARTIFACTS);
    fixture->facts.verified_system_tree_sha256 = TREE_SHA;
    fixture->facts.verified_resolution_sha256 = LAYOUT_SHA;
    refuses(fixture, PREPARED_ARTIFACTS);
    fixture->facts.verified_resolution_sha256 = fixture->manifest;

    struct json_object *packages = part(part(fixture->plan, "dependency_resolution"), "packages");
    set_string(json_object_array_get_idx(packages, 1), "use", "changed");
    refuses(fixture, PREPARED_ARTIFACTS);
}

static void rejects_policy_conflict(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *config = part(fixture->plan, "configuration");
    set_string(config, "stability", "per_package");
    refuses(fixture, PREPARED_POLICY);
    set_string(config, "stability", "stable");
    set_string(config, "package_mode", "source");
    refuses(fixture, PREPARED_POLICY);
    set_string(config, "package_mode", "binary_only");
    accepts(fixture, NULL);

    struct json_object *packages = part(part(fixture->plan, "dependency_resolution"), "packages");
    set_string(json_object_array_get_idx(packages, 1), "source", "source");
    refuses(fixture, PREPARED_POLICY);
}

static void hyprland_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "hyprland");
    set_string(configuration, "desktop_variant", "sddm-uwsm-vmsvga");
    set_string(resolution, "overlay_revision", "36437e0f1cca16bddf46b31d2487270ea30a3fff");
    set_string(resolution, "overlay_sha256", "d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245");
    struct json_object *packages = json_tokener_parse(
        "[{\"atom\":\"=gnome-extra/polkit-gnome-0.105-r2::gentoo\",\"source\":\"binary\"},"
        "{\"atom\":\"=gui-apps/uwsm-0.27.1::gentoo\",\"source\":\"source\"},"
        "{\"atom\":\"=gui-libs/aquamarine-0.16.0::hyproverlay\",\"source\":\"source\"},"
        "{\"atom\":\"=gui-wm/hyprland-0.57.2::hyproverlay\",\"source\":\"source\","
        "\"use\":\"guiutils lua_single_target_lua5-4 systemd uwsm\",\"repository\":\"hyproverlay\"},"
        "{\"atom\":\"=media-libs/mesa-26.2.7::gentoo\",\"source\":\"source\","
        "\"use\":\"video_cards_vmware wayland\"}]");
    struct json_object *exceptions = json_tokener_parse(
        "[{\"atom\":\"=gui-apps/uwsm-0.27.1::gentoo\",\"keyword\":\"~amd64\"},"
        "{\"atom\":\"=gui-libs/aquamarine-0.16.0::hyproverlay\",\"keyword\":\"~amd64\"},"
        "{\"atom\":\"=gui-wm/hyprland-0.57.2::hyproverlay\",\"keyword\":\"~amd64\"}]");
    json_object_object_add(resolution, "packages", packages);
    json_object_object_add(resolution, "exceptions", exceptions);
    g_free(fixture->manifest);
    fixture->manifest = g_compute_checksum_for_string(G_CHECKSUM_SHA256,
        "=gnome-extra/polkit-gnome-0.105-r2::gentoo\tbinary\t\n"
        "=gui-apps/uwsm-0.27.1::gentoo\tsource\t\n"
        "=gui-libs/aquamarine-0.16.0::hyproverlay\tsource\t\n"
        "=gui-wm/hyprland-0.57.2::hyproverlay\tsource\tguiutils lua_single_target_lua5-4 systemd uwsm\n"
        "=media-libs/mesa-26.2.7::gentoo\tsource\tvideo_cards_vmware wayland\n", -1);
    fixture->facts.verified_resolution_sha256 = fixture->manifest;
    set_string(resolution, "manifest_sha256", fixture->manifest);
    accepts(fixture, NULL);

    set_string(configuration, "desktop_variant", "openrc-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "desktop_variant", "sddm-uwsm-vmsvga");
    set_string(configuration, "package_mode", "binary_only");
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "package_mode", "prefer_binary");
    set_string(json_object_array_get_idx(packages, 0), "atom", "=gnome-extra/polkit-gnome-0.105-r1::gentoo");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 0), "atom", "=gnome-extra/polkit-gnome-0.105-r2::gentoo");
    set_string(json_object_array_get_idx(packages, 3), "source", "binary");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "source", "source");
    set_string(json_object_array_get_idx(packages, 3), "use", "X guiutils lua_single_target_lua5-4 systemd uwsm");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "use", "guiutils lua_single_target_lua5-4 systemd uwsm");
    set_string(json_object_array_get_idx(packages, 4), "use", "video_cards_virgl wayland");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 4), "use", "video_cards_vmware wayland");
    set_string(json_object_array_get_idx(exceptions, 1), "atom", "=gui-libs/aquamarine-0.15.1::hyproverlay");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(exceptions, 1), "atom", "=gui-libs/aquamarine-0.16.0::hyproverlay");
    set_string(json_object_array_get_idx(exceptions, 0), "atom", "=gui-apps/uwsm-0.27.0::gentoo");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(exceptions, 0), "atom", "=dev-cpp/glaze-8.1.0::gentoo");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(exceptions, 0), "atom", "=gui-apps/uwsm-0.27.1::gentoo");
    set_string(resolution, "overlay_revision", REPO_COMMIT);
    refuses(fixture, PREPARED_POLICY);
}

static struct json_object *add_desktop_package_rows(Fixture *fixture, struct json_object *resolution,
                                                    const char *const rows[][3], guint count)
{
    struct json_object *packages = json_object_new_array();
    g_autoptr(GString) manifest = g_string_new(NULL);
    for (guint i = 0; i < count; ++i) {
        struct json_object *package = json_object_new_object();
        set_string(package, "atom", rows[i][0]);
        set_string(package, "source", rows[i][1]);
        set_string(package, "use", rows[i][2]);
        json_object_array_add(packages, package);
        g_string_append_printf(manifest, "%s\t%s\t%s\n", rows[i][0], rows[i][1], rows[i][2]);
    }
    json_object_object_add(resolution, "packages", packages);
    g_free(fixture->manifest);
    fixture->facts.verified_resolution_sha256 = fixture->manifest =
        g_compute_checksum_for_string(G_CHECKSUM_SHA256, manifest->str, manifest->len);
    set_string(resolution, "manifest_sha256", fixture->manifest);
    return packages;
}

static void hardware_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    const char *const rows[][3] = {
        {"=sys-boot/shim-16.1_p7", "binary", ""},
        {"=sys-firmware/intel-microcode-20261110_p20261111", "binary", "initramfs split-ucode"},
        {"=sys-firmware/sof-firmware-2026.09.2", "binary", ""},
        {"=sys-fs/cryptsetup-2.8.8", "binary", "argon2 openssl udev"},
        {"=sys-kernel/linux-firmware-20261019", "binary", "initramfs redistributable"},
        {"=x11-drivers/nvidia-drivers-595.112.13", "source", "X dist-kernel modules tools wayland"},
    };
    add_desktop_package_rows(fixture, resolution, rows, 5);
    set_string(configuration, "hardware_profile", "open");
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode");
    accepts(fixture, NULL);

    /* A physical machine needs both the administrator's option and a hardware profile. */
    fixture->facts.virtual_machine = PREPARED_NO;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.physical_machine_authorized = PREPARED_YES;
    accepts(fixture, NULL);
    fixture->facts.virtual_machine = PREPARED_UNKNOWN;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.virtual_machine = PREPARED_NO;
    json_object_object_del(configuration, "hardware_profile");
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.virtual_machine = PREPARED_YES;
    refuses(fixture, PREPARED_POLICY);

    /* The proprietary driver needs its own profile and licence. */
    set_string(configuration, "hardware_profile", "open");
    add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "hardware_profile", "nvidia-595");
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "desktop_profile", "hyprland");
    set_string(configuration, "desktop_variant", "sddm-uwsm");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "hardware_profile", "nvidia-390");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void hyprland_hardware(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    const char *const rows[][3] = {
        {"=gnome-extra/polkit-gnome-0.105-r2::gentoo", "binary", ""},
        {"=gui-apps/uwsm-0.27.1::gentoo", "source", ""},
        {"=gui-libs/aquamarine-0.16.0::hyproverlay", "source", ""},
        {"=gui-wm/hyprland-0.57.2::hyproverlay", "source", "guiutils lua_single_target_lua5-4 systemd uwsm"},
        {"=media-libs/mesa-26.2.7::gentoo", "stage3", "video_cards_intel wayland"},
        {"=sys-boot/shim-16.1_p7::gentoo", "binary", ""},
        {"=sys-firmware/intel-microcode-20261110_p20261111::gentoo", "binary", ""},
        {"=sys-firmware/sof-firmware-2026.09.2::gentoo", "binary", ""},
        {"=sys-fs/cryptsetup-2.8.8::gentoo", "binary", ""},
        {"=sys-kernel/linux-firmware-20261019::gentoo", "binary", ""},
    };
    add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    set_string(resolution, "overlay_revision", "36437e0f1cca16bddf46b31d2487270ea30a3fff");
    set_string(resolution, "overlay_sha256", "d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245");
    json_object_object_add(resolution, "exceptions", json_tokener_parse(
        "[{\"atom\":\"=gui-apps/uwsm-0.27.1::gentoo\",\"keyword\":\"~amd64\"},"
        "{\"atom\":\"=gui-libs/aquamarine-0.16.0::hyproverlay\",\"keyword\":\"~amd64\"},"
        "{\"atom\":\"=gui-wm/hyprland-0.57.2::hyproverlay\",\"keyword\":\"~amd64\"}]"));
    set_string(configuration, "desktop_profile", "hyprland");
    set_string(configuration, "desktop_variant", "sddm-uwsm");
    set_string(configuration, "hardware_profile", "open");
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode");
    accepts(fixture, NULL);
    fixture->facts.virtual_machine = PREPARED_NO;
    fixture->facts.physical_machine_authorized = PREPARED_YES;
    accepts(fixture, NULL);

    set_string(configuration, "desktop_variant", "sddm-uwsm-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "desktop_variant", "sddm-uwsm");
    set_string(configuration, "hardware_profile", "nvidia-595");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void set_operations(Fixture *fixture, const char *list)
{
    struct json_object *operations = json_object_new_array();
    g_auto(GStrv) names = g_strsplit(list, " ", -1);
    for (guint i = 0; names[i]; ++i)
        json_object_array_add(operations, json_object_new_string(names[i]));
    json_object_object_add(fixture->plan, "operations", operations);
}

#define CHECKS "verify_stage3_signature verify_staged_packages_and_boot_files authorize_current_disk replace_gpt "
#define SYSTEM "format_root extract_prepared_system configure_locale_accounts_network "

static void bios_boot(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *storage = part(fixture->plan, "storage");
    set_string(part(fixture->plan, "configuration"), "firmware", "bios");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_operations(fixture, CHECKS SYSTEM "install_bios_loader verify_target_and_unmount");
    /* The plan must match the mode in which this computer started. */
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.boot_firmware = NULL;
    refuses(fixture, PREPARED_UNSAFE_RUNTIME);
    fixture->facts.boot_firmware = "bios";
    refuses(fixture, PREPARED_RESOURCES);
    json_object_object_del(storage, "esp_bytes");
    refuses(fixture, PREPARED_RESOURCES);
    set_number(storage, "bios_boot_bytes", 1048576);
    accepts(fixture, NULL);
    set_string(part(fixture->plan, "configuration"), "secure_boot", "shim");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void encrypted_disk(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *storage = part(fixture->plan, "storage");
    const char *const rows[][3] = {
        {"=sys-apps/systemd-261.2", "stage3", ""},
        {"=sys-fs/cryptsetup-2.8.8", "binary", "argon2 openssl udev"},
    };
    set_string(part(fixture->plan, "configuration"), "disk_encryption", "luks1");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(part(fixture->plan, "configuration"), "disk_encryption", "luks2");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_operations(fixture, CHECKS "format_esp format_boot encrypt_root " SYSTEM
                   "build_encrypted_initramfs install_uefi_fallback verify_target_and_unmount");
    refuses(fixture, PREPARED_RESOURCES);
    set_number(storage, "boot_bytes", GIB);
    /* The boot partition and the LUKS2 header need room beside the root filesystem. */
    refuses(fixture, PREPARED_RESOURCES);
    set_number(storage, "minimum_target_bytes", 7 * GIB);
    refuses(fixture, PREPARED_POLICY);
    add_desktop_package_rows(fixture, part(fixture->plan, "dependency_resolution"), rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    /* An unencrypted plan must not carry the extra partition. */
    set_string(part(fixture->plan, "configuration"), "disk_encryption", "none");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void secure_boot(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    const char *const rows[][3] = {
        {"=sys-boot/shim-16.1_p7", "binary", ""},
        {"=sys-firmware/intel-microcode-20261110_p20261111", "binary", "initramfs split-ucode"},
        {"=sys-firmware/sof-firmware-2026.09.2", "binary", ""},
        {"=sys-fs/cryptsetup-2.8.8", "binary", "argon2 openssl udev"},
        {"=sys-kernel/linux-firmware-20261019", "binary", "initramfs redistributable"},
    };
    set_string(configuration, "secure_boot", "shim");
    set_operations(fixture, CHECKS "format_esp " SYSTEM
                   "install_uefi_fallback sign_boot_files verify_target_and_unmount");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "hardware_profile", "open");
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode");
    add_desktop_package_rows(fixture, part(fixture->plan, "dependency_resolution"), rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    /* The proprietary NVIDIA modules are not signed. */
    set_string(configuration, "hardware_profile", "nvidia-595");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "hardware_profile", "open");
    set_string(configuration, "secure_boot", "disabled");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void nvidia_desktop_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    const char *const rows[][3] = {
        {"=gnome-extra/polkit-gnome-0.105-r3", "binary", ""},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X wayland"},
        {"=sys-boot/shim-16.1_p7", "binary", ""},
        {"=sys-firmware/intel-microcode-20261110_p20261111", "binary", "initramfs split-ucode"},
        {"=sys-firmware/sof-firmware-2026.09.2", "binary", ""},
        {"=sys-fs/cryptsetup-2.8.8", "binary", "argon2 openssl udev"},
        {"=sys-kernel/linux-firmware-20261019", "binary", "initramfs redistributable"},
        {"=x11-base/xorg-server-21.1.26", "binary", "udev"},
        {"=x11-drivers/nvidia-drivers-580.196.11", "source", "X dist-kernel modules tools wayland"},
        {"=x11-misc/lightdm-1.32.0-r5", "source", "X non-root systemd"},
        {"=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "source", ""},
        {"=xfce-base/xfce4-meta-4.20", "source", ""},
        {"=xfce-base/xfce4-session-4.20.4-r1", "binary", "X policykit xscreensaver"},
        {"=xfce-base/xfwm4-4.20.0", "binary", ""},
        {"=xfce-extra/xfce4-screensaver-4.20.2", "binary", "X locking pam systemd"},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    set_string(configuration, "desktop_profile", "xfce");
    set_string(configuration, "desktop_variant", "lightdm-x11");
    set_string(configuration, "hardware_profile", "nvidia-580");
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025");
    accepts(fixture, NULL);
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode");
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "licenses", "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025");
    set_string(configuration, "desktop_variant", "lightdm-x11-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "desktop_variant", "lightdm-x11");
    set_string(configuration, "hardware_profile", "nvidia-595");
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "hardware_profile", "nvidia-580");
    set_string(json_object_array_get_idx(packages, 10), "use", "X modules tools wayland");
    refuses(fixture, PREPARED_POLICY);
}

static void openrc_console_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *stage3 = part(part(fixture->plan, "artifacts"), "stage3");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    const char *const rows[][3] = {
        {"=net-misc/dhcpcd-10.5.2", "binary", "ipv6 udev"},
        {"=sys-apps/openrc-0.64", "stage3", ""},
        {"=sys-kernel/installkernel-68-r1", "binary", "dracut"},
    };
    set_string(configuration, "init", "openrc");
    set_string(configuration, "profile", "default/linux/amd64/23.0/desktop");
    refuses(fixture, PREPARED_ARTIFACTS);
    set_string(stage3, "filename", "stage3-amd64-desktop-openrc-20261220T170102Z.tar.xz");
    refuses(fixture, PREPARED_POLICY);
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 2), "use", "dracut systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(configuration, "desktop_profile", "plasma");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void regional_preferences(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    set_string(configuration, "system_language", "en_US.UTF-8");
    set_string(configuration, "regional_formats", "de_DE.UTF-8");
    set_string(configuration, "console_keymap", "de");
    set_string(configuration, "graphical_keymaps", "pl,de,us");
    set_string(configuration, "timezone", "Europe/Berlin");
    accepts(fixture, NULL);
    set_string(configuration, "graphical_keymaps", "de,pl,de");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void plasma_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "plasma");
    set_string(configuration, "desktop_variant", "sddm-wayland-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "profile", "default/linux/amd64/23.0/desktop/plasma/systemd");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gui-apps/sddm-0.21.0_p20260819-r1", "binary", "systemd"},
        {"=kde-apps/dolphin-26.08.3", "binary", "handbook semantic-desktop"},
        {"=kde-plasma/kscreenlocker-6.7.6", "binary", ""},
        {"=kde-plasma/kwin-6.7.6-r1", "binary", "lock screencast systemd"},
        {"=kde-plasma/plasma-meta-6.7.6", "source", "sddm systemd"},
        {"=kde-plasma/plasma-workspace-6.7.6-r1", "binary", "systemd"},
        {"=kde-plasma/polkit-kde-agent-6.7.6", "binary", ""},
        {"=kde-plasma/xdg-desktop-portal-kde-6.7.6", "binary", ""},
        {"=media-video/pipewire-1.6.12", "source", "X sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 8), "use", "sound-server systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 8), "use", "X sound-server systemd");
    set_string(json_object_array_get_idx(packages, 3), "use", "lock systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "use", "lock screencast systemd");
    json_object_array_del_idx(packages, 6, 1);
    refuses(fixture, PREPARED_POLICY);
}

static void gnome_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "gnome");
    set_string(configuration, "desktop_variant", "gdm-wayland-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "profile", "default/linux/amd64/23.0/desktop/gnome/systemd");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-base/gdm-50.3-r2", "binary", "systemd"},
        {"=gnome-base/gnome-50.5", "source", ""},
        {"=gnome-base/gnome-session-50.1", "binary", "systemd"},
        {"=gnome-base/gnome-shell-50.6", "binary", "networkmanager pipewire systemd"},
        {"=gnome-base/nautilus-50.4-r1", "binary", "gnome"},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gnome-50.0", "binary", "wayland"},
        {"=x11-wm/mutter-50.6", "binary", "screencast systemd"},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 8), "use", "systemd");
    refuses(fixture, PREPARED_POLICY);
}

static void xfce_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "xfce");
    set_string(configuration, "desktop_variant", "gdm-wayland-vmsvga");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(configuration, "desktop_variant", "lightdm-x11-vmsvga");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-extra/polkit-gnome-0.105-r3", "binary", ""},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X"},
        {"=x11-base/xorg-server-21.1.26", "binary", "systemd xorg"},
        {"=x11-misc/lightdm-1.32.0-r5", "source", "X non-root systemd"},
        {"=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "source", ""},
        {"=xfce-base/xfce4-meta-4.20", "source", "editor pulseaudio upower"},
        {"=xfce-base/xfce4-session-4.20.4-r1", "binary", "X policykit xscreensaver"},
        {"=xfce-base/xfwm4-4.20.0", "binary", "opengl"},
        {"=xfce-extra/xfce4-screensaver-4.20.2", "binary", "X locking pam systemd"},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 5), "use", "X systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 5), "use", "X non-root systemd");
    set_string(json_object_array_get_idx(packages, 10), "use", "X locking systemd");
    refuses(fixture, PREPARED_POLICY);
}

static void lxqt_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "lxqt");
    set_string(configuration, "desktop_variant", "sddm-x11-openbox-vmsvga");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-extra/nm-applet-1.36.0", "binary", ""},
        {"=gui-apps/sddm-0.21.0_p20260819-r1", "binary", "systemd"},
        {"=gui-libs/xdg-desktop-portal-lxqt-1.4.0", "binary", ""},
        {"=lxqt-base/lxqt-meta-2.4.0", "source", "policykit powermanagement sddm"},
        {"=lxqt-base/lxqt-panel-2.4.1-r2", "source", "pulseaudio statusnotifier tray volume"},
        {"=lxqt-base/lxqt-policykit-2.4.0", "binary", ""},
        {"=lxqt-base/lxqt-session-2.4.0", "binary", "udev"},
        {"=media-video/pipewire-1.6.12", "source", "X sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X"},
        {"=x11-base/xorg-server-21.1.26", "binary", "systemd xorg"},
        {"=x11-misc/pcmanfm-qt-2.4.1", "binary", ""},
        {"=x11-misc/xscreensaver-6.12-r2", "source", "X locking pam systemd"},
        {"=x11-terms/qterminal-2.4.0", "binary", ""},
        {"=x11-wm/openbox-3.6.1-r11", "binary", ""},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 4), "use", "pulseaudio statusnotifier volume");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 4), "use", "pulseaudio statusnotifier tray volume");
    set_string(json_object_array_get_idx(packages, 3), "use", "policykit sddm");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "use", "policykit powermanagement sddm");
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 7), "use", "sound-server systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 7), "use", "X sound-server systemd");
    set_string(json_object_array_get_idx(packages, 3), "use", "policykit powermanagement sddm window-manager");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "use", "policykit powermanagement sddm");
    set_string(json_object_array_get_idx(packages, 12), "use", "X locking systemd");
    refuses(fixture, PREPARED_POLICY);
}

static void mate_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "mate");
    set_string(configuration, "desktop_variant", "lightdm-x11-vmsvga");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-extra/nm-applet-1.36.0", "binary", "modemmanager"},
        {"=mate-base/caja-1.28.0-r3", "binary", ""},
        {"=mate-base/mate-1.28.0", "binary", "base extras"},
        {"=mate-base/mate-panel-1.28.7", "binary", "X introspection wayland"},
        {"=mate-base/mate-session-manager-1.28.0-r1", "binary", "systemd"},
        {"=mate-extra/mate-polkit-1.28.1-r2", "binary", ""},
        {"=mate-extra/mate-screensaver-1.28.0", "binary", "X pam systemd"},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X"},
        {"=x11-base/xorg-server-21.1.26", "binary", "systemd xorg"},
        {"=x11-misc/lightdm-1.32.0-r5", "source", "X non-root systemd"},
        {"=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "source", ""},
        {"=x11-terms/mate-terminal-1.28.1", "binary", ""},
        {"=x11-wm/marco-1.28.1-r3", "binary", "startup-notification"},
    };
    /* Rebuild a valid manifest without nm-applet. */
    add_desktop_package_rows(fixture, resolution, rows + 1, G_N_ELEMENTS(rows) - 1);
    refuses(fixture, PREPARED_POLICY);
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 3), "use", "introspection wayland");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 3), "use", "X introspection wayland");
    set_string(json_object_array_get_idx(packages, 6), "use", "X systemd");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 6), "use", "X pam systemd");
    accepts(fixture, NULL);
    json_object_array_del_idx(packages, 3, 1);
    refuses(fixture, PREPARED_POLICY);
    add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    set_string(configuration, "init", "openrc");
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void cinnamon_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "cinnamon");
    set_string(configuration, "desktop_variant", "lightdm-x11-vmsvga");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-extra/cinnamon-6.6.9", "source", "networkmanager"},
        {"=gnome-extra/cinnamon-screensaver-6.6.1", "source", "systemd"},
        {"=gnome-extra/cinnamon-session-6.6.4", "source", "systemd"},
        {"=gnome-extra/nemo-6.6.4", "source", ""},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X"},
        {"=sys-apps/xdg-desktop-portal-xapp-1.1.3", "binary", ""},
        {"=x11-base/xorg-server-21.1.26", "binary", "systemd xorg"},
        {"=x11-misc/lightdm-1.32.0-r5", "source", "X non-root systemd"},
        {"=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "source", ""},
        {"=x11-terms/gnome-terminal-3.58.0", "source", "X"},
        {"=x11-wm/muffin-6.6.3", "source", "introspection systemd"},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 0), "use", "networkmanager wayland");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 0), "use", "networkmanager");
    set_string(json_object_array_get_idx(packages, 2), "use", "");
    refuses(fixture, PREPARED_POLICY);
}

static void i3_policy(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *configuration = part(fixture->plan, "configuration");
    struct json_object *resolution = part(fixture->plan, "dependency_resolution");
    set_string(configuration, "desktop_profile", "i3");
    set_string(configuration, "desktop_variant", "lightdm-x11-vmsvga");
    refuses(fixture, PREPARED_POLICY);

    const char *const rows[][3] = {
        {"=gnome-extra/nm-applet-1.36.0", "binary", ""},
        {"=gnome-extra/polkit-gnome-0.105-r3", "binary", ""},
        {"=media-video/pipewire-1.6.12", "binary", "sound-server systemd"},
        {"=media-video/wireplumber-0.5.21", "binary", "systemd"},
        {"=sys-apps/xdg-desktop-portal-gtk-1.15.3", "binary", "X"},
        {"=x11-base/xorg-server-21.1.26", "binary", "systemd xorg"},
        {"=x11-misc/dmenu-5.4", "binary", ""},
        {"=x11-misc/i3lock-2.16", "source", ""},
        {"=x11-misc/i3status-2.15", "source", "pulseaudio"},
        {"=x11-misc/lightdm-1.32.0-r5", "source", "X non-root systemd"},
        {"=x11-misc/lightdm-gtk-greeter-2.0.9-r1", "source", ""},
        {"=x11-terms/xfce4-terminal-1.2.0-r1", "binary", "X"},
        {"=x11-wm/i3-4.25.1", "binary", ""},
        {"=xfce-base/thunar-4.20.10", "source", ""},
    };
    struct json_object *packages = add_desktop_package_rows(fixture, resolution, rows, G_N_ELEMENTS(rows));
    accepts(fixture, NULL);
    set_string(json_object_array_get_idx(packages, 13), "use", "trash-panel-plugin");
    refuses(fixture, PREPARED_POLICY);
    set_string(json_object_array_get_idx(packages, 13), "use", "");
    set_string(json_object_array_get_idx(packages, 7), "atom", "=x11-misc/i3lock-2.15");
    refuses(fixture, PREPARED_POLICY);
}

static void rejects_replayed_approval(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    const char *bytes = payload(fixture);
    g_autofree char *approval = g_compute_checksum_for_string(G_CHECKSUM_SHA256, bytes, -1);
    g_autoptr(GError) error = NULL;
    g_assert_false(prepared_plan_check(bytes, strlen(bytes), &fixture->facts, NULL, &error));
    g_assert_error(error, PREPARED_ERROR, PREPARED_APPROVAL);
    g_clear_error(&error);

    struct json_object *config = part(fixture->plan, "configuration");
    set_string(config, "hostname", "changed-gentoo");
    bytes = payload(fixture);
    g_assert_false(prepared_plan_check(bytes, strlen(bytes), &fixture->facts, approval, &error));
    g_assert_error(error, PREPARED_ERROR, PREPARED_APPROVAL);
    set_string(fixture->plan, "confirmation", approval);
    refuses(fixture, PREPARED_UNSUPPORTED);
}

static void rejects_invalid_material(Fixture *fixture, gconstpointer unused)
{
    (void)unused;
    struct json_object *tree = part(part(fixture->plan, "artifacts"), "system_tree");
    set_string(tree, "path", "staged/../another-root.tar");
    refuses(fixture, PREPARED_ARTIFACTS);
    set_string(tree, "path", "staged/reference-root.tar");

    struct json_object *packages = part(part(fixture->plan, "dependency_resolution"), "packages");
    struct json_object *entry = json_object_array_get_idx(packages, 1);
    set_string(entry, "repository", "guru");
    refuses(fixture, PREPARED_POLICY);
    set_string(entry, "repository", "gentoo");

    struct json_object *config = part(fixture->plan, "configuration");
    set_string(config, "account", "portage");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(config, "account", "tester");
    set_string(config, "kernel", "gentoo-kernel");
    accepts(fixture, NULL);

    struct json_object *stage3 = part(part(fixture->plan, "artifacts"), "stage3");
    set_string(stage3, "sha512", STAGE3_SHA);
    refuses(fixture, PREPARED_ARTIFACTS);
    set_string(stage3, "sha512", STAGE3_SHA STAGE3_SHA);

    struct json_object *boot = part(fixture->plan, "boot");
    set_string(boot, "version", "6.18.65-gentoo-dist");
    refuses(fixture, PREPARED_UNSUPPORTED);
    set_string(boot, "version", "6.18.64-gentoo-dist");

    struct json_object *operations = part(fixture->plan, "operations");
    json_object_array_put_idx(operations, 0, json_object_new_string("replace_gpt"));
    refuses(fixture, PREPARED_UNSUPPORTED);
}

int main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/prepared/draft", rejects_draft);
    g_test_add_func("/prepared/ambiguous-json", rejects_ambiguous_json);
    g_test_add("/prepared/accepted-verified", Fixture, NULL, setup, accepts, teardown);
    g_test_add("/prepared/unverified-live-and-lock", Fixture, NULL, setup, rejects_unsafe_runtime, teardown);
    g_test_add("/prepared/exchanged-or-renamed-target", Fixture, NULL, setup, rejects_target_exchange, teardown);
    g_test_add("/prepared/capacity", Fixture, NULL, setup, rejects_capacity, teardown);
    g_test_add("/prepared/stale-artifact-and-closure", Fixture, NULL, setup, rejects_unverified_artifacts, teardown);
    g_test_add("/prepared/package-policy", Fixture, NULL, setup, rejects_policy_conflict, teardown);
    g_test_add("/prepared/hardware-policy", Fixture, NULL, setup, hardware_policy, teardown);
    g_test_add("/prepared/nvidia-desktop-policy", Fixture, NULL, setup, nvidia_desktop_policy, teardown);
    g_test_add("/prepared/bios", Fixture, NULL, setup, bios_boot, teardown);
    g_test_add("/prepared/encryption", Fixture, NULL, setup, encrypted_disk, teardown);
    g_test_add("/prepared/secure-boot", Fixture, NULL, setup, secure_boot, teardown);
    g_test_add("/prepared/openrc-console-policy", Fixture, NULL, setup, openrc_console_policy, teardown);
    g_test_add("/prepared/regional-preferences", Fixture, NULL, setup, regional_preferences, teardown);
    g_test_add("/prepared/hyprland-hardware", Fixture, NULL, setup, hyprland_hardware, teardown);
    g_test_add("/prepared/hyprland-policy", Fixture, NULL, setup, hyprland_policy, teardown);
    g_test_add("/prepared/plasma-policy", Fixture, NULL, setup, plasma_policy, teardown);
    g_test_add("/prepared/gnome-policy", Fixture, NULL, setup, gnome_policy, teardown);
    g_test_add("/prepared/xfce-policy", Fixture, NULL, setup, xfce_policy, teardown);
    g_test_add("/prepared/lxqt-policy", Fixture, NULL, setup, lxqt_policy, teardown);
    g_test_add("/prepared/mate-policy", Fixture, NULL, setup, mate_policy, teardown);
    g_test_add("/prepared/cinnamon-policy", Fixture, NULL, setup, cinnamon_policy, teardown);
    g_test_add("/prepared/i3-policy", Fixture, NULL, setup, i3_policy, teardown);
    g_test_add("/prepared/approval-replay", Fixture, NULL, setup, rejects_replayed_approval, teardown);
    g_test_add("/prepared/invalid-worker-material", Fixture, NULL, setup, rejects_invalid_material, teardown);
    return g_test_run();
}

