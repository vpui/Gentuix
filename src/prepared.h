#ifndef INSTALLER_PREPARED_H
#define INSTALLER_PREPARED_H

#include <glib.h>

struct json_object;

#define PREPARED_SCHEMA_VERSION 2
#define PREPARED_INSTALLER_VERSION GENTOO_INSTALLER_VERSION
#define PREPARED_MAX_DOCUMENT_BYTES (8U * 1024 * 1024)

typedef enum {
    PREPARED_UNKNOWN = 0,
    PREPARED_NO,
    PREPARED_YES
} PreparedEvidence;

typedef enum {
    PREPARED_INVALID,
    PREPARED_DRAFT,
    PREPARED_UNSUPPORTED,
    PREPARED_UNSAFE_RUNTIME,
    PREPARED_CHANGED_TARGET,
    PREPARED_RESOURCES,
    PREPARED_ARTIFACTS,
    PREPARED_POLICY,
    PREPARED_APPROVAL
} PreparedError;

#define PREPARED_ERROR (prepared_error_quark())
GQuark prepared_error_quark(void);

typedef struct {
    PreparedEvidence virtual_machine;
    PreparedEvidence physical_machine_authorized;
    PreparedEvidence live_origin_protected;
    PreparedEvidence target_idle;
    PreparedEvidence target_exclusive;
    PreparedEvidence boot_chain_verified;
    const char *boot_firmware;
    const char *target_stable_id;
    const char *target_topology;
    const char *target_device_number;
    const char *target_layout_sha256;
    guint64 target_size_bytes;
    guint64 workspace_available_bytes;
    guint64 physical_ram_bytes;
    const char *verified_stage3_sha256;
    guint64 verified_stage3_size_bytes;
    const char *verified_system_tree_sha256;
    guint64 verified_system_tree_size_bytes;
    guint64 verified_installed_bytes;
    const char *verified_resolution_sha256;
    const char *verified_repository_revision;
} PreparedFacts;

/*
 * Executor gate for the x86-64 GPT/ext4, glibc, whole-disk path with UEFI or BIOS
 * boot and an optional LUKS2 root, in the
 * reference VMs, and on a physical machine that the administrator authorized. This API performs no I/O and is
 * separate from the wizard's draft schema.
 *
 * Pass exact UTF-8 prepared-plan bytes as shown to the operator, an approval
 * SHA-256 from a fresh executor-controlled confirmation, and independent
 * facts from the same executor and held target lock. Never construct facts
 * or approval from untrusted plan fields. An explicit PREPARED_YES is
 * required for every safety decision. The caller retains the target lock
 * and rechecks the actual device and backing chain before irreversible I/O.
 *
 * Payload schema 2: state and installer_version, configuration, target,
 * storage, artifacts (signed stage3 and system_tree), dependency_resolution,
 * boot (version, paths, checksums and loader), the reference operations in
 * execution order, and a fresh nonce.
 * The resolution carries exact sorted package entries. Its manifest_sha256
 * covers concatenated ASCII rows 'atom<TAB>source<TAB>use<LF>', using an
 * empty string for absent USE. The worker computes verified_resolution_sha256
 * independently from the installed closure and the actual package provenance.
 * Stage3 authenticity, prepared tree and boot chain verification, workspace
 * ownership, and journal/locking behavior belong to the executor.
 */
gboolean prepared_plan_check(const char *payload, gsize length, const PreparedFacts *facts,
                             const char *approved_sha256, GError **error);

/* Parse a single UTF-8 object. Returned json-c reference is owned by the caller. */
struct json_object *prepared_parse_object(const char *payload, gsize length, GError **error);

/* Populate facts from a trusted object. String pointers borrow its lifetime. */
gboolean prepared_facts_read(struct json_object *object, PreparedFacts *facts, GError **error);

#endif

