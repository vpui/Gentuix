#ifndef INSTALLER_DRAFT_IMPORT_H
#define INSTALLER_DRAFT_IMPORT_H

#include "model.h"

#define DRAFT_IMPORT_MAX_BYTES (256 * 1024)

enum DraftImportResult {
    DRAFT_IMPORT_OK,
    DRAFT_IMPORT_INVALID,
    DRAFT_IMPORT_UNSUPPORTED,
};

/*
 * Replace the preferences in an initialized config using a schema-1 draft.
 * Its target, device fingerprint, execution consent and derived data never
 * enter the model. On failure the original config remains unchanged.
 */
enum DraftImportResult draft_import_preferences(InstallConfig *config, const char *data, gsize size);

#endif
