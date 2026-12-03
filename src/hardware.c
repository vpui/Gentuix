#include "hardware.h"

#include <string.h>
#include <sys/utsname.h>

static char *read_text(const char *directory, const char *file)
{
    g_autofree char *path = g_build_filename(directory, file, NULL);
    char *text = NULL;
    if (!g_file_get_contents(path, &text, NULL, NULL))
        return g_strdup("");
    char *valid = g_utf8_make_valid(text, -1);
    g_free(text);
    return g_strstrip(valid);
}

static guint64 number(const char *directory, const char *file)
{
    g_autofree char *text = read_text(directory, file);
    return g_ascii_strtoull(text, NULL, 10);
}

static gboolean contains_entries(const char *directory, const char *child)
{
    g_autofree char *path = g_build_filename(directory, child, NULL);
    GDir *dir = g_dir_open(path, 0, NULL);
    if (!dir)
        return FALSE;
    gboolean entries = g_dir_read_name(dir) != NULL;
    g_dir_close(dir);
    return entries;
}

static void free_disk(gpointer data)
{
    Disk *disk = data;
    g_free(disk->name);
    g_free(disk->model);
    g_free(disk->serial);
    g_free(disk->wwid);
    g_free(disk->device_number);
    g_strfreev(disk->partitions);
    g_strfreev(disk->by_id);
    g_free(disk);
}

static GHashTable *mounted_devices(gboolean *known)
{
    GHashTable *devices = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
    g_autofree char *mounts = read_text("/proc/self", "mountinfo");
    g_auto(GStrv) lines = g_strsplit(mounts, "\n", -1);
    *known = FALSE;
    for (guint i = 0; lines[i]; ++i) {
        g_auto(GStrv) fields = g_strsplit(lines[i], " ", 7);
        if (g_strv_length(fields) >= 7 && g_str_equal(fields[4], "/")) {
            *known = TRUE;
            break;
        }
    }
    for (guint i = 0; lines[i]; ++i) {
        g_auto(GStrv) fields = g_strsplit(lines[i], " ", 4);
        if (g_strv_length(fields) >= 3)
            g_hash_table_add(devices, g_strdup(fields[2]));
    }

    g_autofree char *swaps = read_text("/proc", "swaps");
    g_auto(GStrv) swap_lines = g_strsplit(swaps, "\n", -1);
    if (!g_str_has_prefix(swaps, "Filename"))
        *known = FALSE;
    for (guint i = 1; swap_lines[i]; ++i) {
        char *end = strpbrk(swap_lines[i], " \t");
        if (end)
            *end = '\0';
        if (g_str_has_prefix(swap_lines[i], "/dev/")) {
            g_autofree char *base = g_path_get_basename(swap_lines[i]);
            g_hash_table_add(devices, g_strdup(base));
        }
    }
    return devices;
}

static int compare_parts(gconstpointer a, gconstpointer b)
{
    return g_strcmp0(*(char *const *)a, *(char *const *)b);
}

static gboolean has_holders(const char *directory, gboolean *known)
{
    g_autofree char *path = g_build_filename(directory, "holders", NULL);
    GDir *dir = g_dir_open(path, 0, NULL);
    if (!dir) {
        *known = FALSE;
        return FALSE;
    }
    gboolean result = g_dir_read_name(dir) != NULL;
    g_dir_close(dir);
    return result;
}

static char **disk_aliases(const char *name)
{
    const char *directory = "/dev/disk/by-id";
    g_autofree char *device = g_build_filename("/dev", name, NULL);
    GPtrArray *aliases = g_ptr_array_new_with_free_func(g_free);
    GDir *dir = g_dir_open(directory, 0, NULL);
    if (dir) {
        const char *alias;
        while ((alias = g_dir_read_name(dir))) {
            g_autofree char *path = g_build_filename(directory, alias, NULL);
            g_autofree char *link = g_file_read_link(path, NULL);
            if (!link || !g_utf8_validate(alias, -1, NULL))
                continue;
            g_autofree char *resolved = g_canonicalize_filename(link, directory);
            if (g_str_equal(device, resolved))
                g_ptr_array_add(aliases, g_strdup(alias));
        }
        g_dir_close(dir);
    }
    g_ptr_array_sort(aliases, compare_parts);
    g_ptr_array_add(aliases, NULL);
    return (char **)g_ptr_array_free(aliases, FALSE);
}

static Disk *probe_disk(const char *name, GHashTable *mounted, gboolean mount_use_known)
{
    g_autofree char *root = g_build_filename("/sys/block", name, NULL);
    if (!contains_entries(root, "device") ||
        g_str_has_prefix(name, "sr") || g_str_has_prefix(name, "fd"))
        return NULL;

    Disk *disk = g_new0(Disk, 1);
    disk->name = g_strdup(name);
    disk->by_id = disk_aliases(name);
    disk->use_known = mount_use_known;
    disk->size_bytes = number(root, "size") * 512;
    disk->read_only = number(root, "ro") != 0;
    disk->removable = number(root, "removable") != 0;
    disk->device_number = read_text(root, "dev");
    disk->model = read_text(root, "device/model");
    disk->serial = read_text(root, "device/serial");
    disk->wwid = read_text(root, "wwid");

    if (!*disk->wwid) {
        g_free(disk->wwid);
        disk->wwid = read_text(root, "device/wwid");
    }

    disk->in_use = g_hash_table_contains(mounted, disk->device_number) ||
                   g_hash_table_contains(mounted, disk->name) || has_holders(root, &disk->use_known);
    GPtrArray *partitions = g_ptr_array_new_with_free_func(g_free);
    GDir *dir = g_dir_open(root, 0, NULL);
    if (dir) {
        const char *child;
        while ((child = g_dir_read_name(dir))) {
            g_autofree char *partition = g_build_filename(root, child, NULL);
            if (!number(partition, "partition"))
                continue;
            g_ptr_array_add(partitions, g_strdup(child));
            g_autofree char *dev = read_text(partition, "dev");
            disk->in_use |= g_hash_table_contains(mounted, dev) ||
                            g_hash_table_contains(mounted, child) || has_holders(partition, &disk->use_known);
        }
        g_dir_close(dir);
    } else {
        disk->use_known = FALSE;
    }

    g_ptr_array_sort(partitions, compare_parts);
    g_ptr_array_add(partitions, NULL);
    disk->partitions = (char **)g_ptr_array_free(partitions, FALSE);
    return disk;
}

Hardware *hardware_probe(void)
{
    Hardware *hardware = g_new0(Hardware, 1);
    hardware->disks = g_ptr_array_new_with_free_func(free_disk);
    struct utsname info;
    gboolean have_uname = uname(&info) == 0;
    hardware->arch = g_strdup(have_uname ? info.machine : "");
    hardware->kernel = g_strdup(have_uname ? info.release : "");
    hardware->efi = g_file_test("/sys/firmware/efi", G_FILE_TEST_IS_DIR);
    g_autofree char *memory = read_text("/proc", "meminfo");
    if (g_str_has_prefix(memory, "MemTotal:"))
        hardware->ram_mib = g_ascii_strtoull(memory + strlen("MemTotal:"), NULL, 10) / 1024;

    GDir *dir = g_dir_open("/sys/block", 0, NULL);
    gboolean known;
    g_autoptr(GHashTable) mounted = mounted_devices(&known);
    if (dir) {
        const char *name;
        while ((name = g_dir_read_name(dir))) {
            Disk *disk = probe_disk(name, mounted, known);
            if (disk)
                g_ptr_array_add(hardware->disks, disk);
        }
        g_dir_close(dir);
    }
    return hardware;
}

void hardware_free(Hardware *hardware)
{
    g_free(hardware->arch);
    g_free(hardware->kernel);
    g_ptr_array_unref(hardware->disks);
    g_free(hardware);
}

char *disk_fingerprint(const Disk *disk)
{
    if (!disk)
        return NULL;
    g_autoptr(GChecksum) checksum = g_checksum_new(G_CHECKSUM_SHA256);
    const char *fields[] = {disk->name, disk->model, disk->serial, disk->wwid, disk->device_number};
    for (guint i = 0; i < G_N_ELEMENTS(fields); ++i) {
        const char *field = fields[i] ? fields[i] : "";
        g_checksum_update(checksum, (const guchar *)field, strlen(field) + 1);
    }
    g_autofree char *size = g_strdup_printf("%" G_GUINT64_FORMAT, disk->size_bytes);
    g_checksum_update(checksum, (const guchar *)size, strlen(size) + 1);
    for (guint i = 0; disk->partitions && disk->partitions[i]; ++i)
        g_checksum_update(checksum, (const guchar *)disk->partitions[i], strlen(disk->partitions[i]) + 1);
    for (guint i = 0; disk->by_id && disk->by_id[i]; ++i)
        g_checksum_update(checksum, (const guchar *)disk->by_id[i], strlen(disk->by_id[i]) + 1);
    return g_strdup(g_checksum_get_string(checksum));
}

const Disk *hardware_disk(const Hardware *hardware, const char *name)
{
    for (guint i = 0; i < hardware->disks->len; ++i) {
        const Disk *disk = g_ptr_array_index(hardware->disks, i);
        if (g_str_equal(name, disk->name))
            return disk;
    }
    return NULL;
}

