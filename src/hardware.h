#ifndef INSTALLER_HARDWARE_H
#define INSTALLER_HARDWARE_H

#include <glib.h>

typedef struct {
    char *name;
    char *model;
    char *serial;
    char *wwid;
    char *device_number;
    char **partitions, **by_id;
    guint64 size_bytes;
    gboolean read_only, removable, in_use, use_known;
} Disk;

typedef struct {
    char *arch;
    char *kernel;
    guint64 ram_mib;
    gboolean efi;
    GPtrArray *disks;
} Hardware;

Hardware *hardware_probe(void);
void hardware_free(Hardware *hardware);
char *disk_fingerprint(const Disk *disk);
const Disk *hardware_disk(const Hardware *hardware, const char *name);

G_DEFINE_AUTOPTR_CLEANUP_FUNC(Hardware, hardware_free)
#endif

