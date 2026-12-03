#include "execution.h"

const char *execution_blocker(const DraftPlan *plan)
{
    for (guint i = 0; i < plan->issues->len; ++i)
        if (g_array_index(plan->issues, ConfigIssue, i).error)
            return "review.invalid";
    return "review.draft_only";
}

