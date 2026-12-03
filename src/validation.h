#ifndef INSTALLER_VALIDATION_H
#define INSTALLER_VALIDATION_H

#include "hardware.h"
#include "model.h"
#include "profiles.h"

typedef struct {
    const char *id;
    enum Page page;
    gboolean error;
} ConfigIssue;

GArray *validate_config(const InstallConfig *config, const DesktopProfile *profile,
                        const Hardware *hardware);

#endif

