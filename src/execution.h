#ifndef INSTALLER_EXECUTION_H
#define INSTALLER_EXECUTION_H

#include "plan.h"

/* DraftPlan only contains editable requests. Any future authorization must be
 * a separate worker-owned type obtained from a resolved and confirmed plan. */
const char *execution_blocker(const DraftPlan *plan);

#endif

