#ifndef INSTALLER_PLAN_H
#define INSTALLER_PLAN_H

#include "validation.h"
#include <json-c/json.h>

typedef struct {
    struct json_object *document;
    GArray *issues;
} DraftPlan;

DraftPlan *plan_build(const InstallConfig *config, const DesktopProfile *profile,
                      const Hardware *hardware);
char *plan_json(const DraftPlan *plan);
void plan_free(DraftPlan *plan);

G_DEFINE_AUTOPTR_CLEANUP_FUNC(DraftPlan, plan_free)
#endif

