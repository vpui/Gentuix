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
        "\"configuration\":{\"architecture\":\"x86_64\",\"firmware\":\"uefi\","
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
        "\"filename\":\"stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz\","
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
    g_test_add("/prepared/hyprland-policy", Fixture, NULL, setup, hyprland_policy, teardown);
    g_test_add("/prepared/approval-replay", Fixture, NULL, setup, rejects_replayed_approval, teardown);
    g_test_add("/prepared/invalid-worker-material", Fixture, NULL, setup, rejects_invalid_material, teardown);
    return g_test_run();
}

