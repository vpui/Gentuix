#ifndef INSTALLER_PROFILES_H
#define INSTALLER_PROFILES_H

#include "model.h"

typedef struct {
    char *id;
    char *name;
    char *status;
    char *session;
    char **init;
    char **atoms;
    char *repository;
    char *repository_url;
    GHashTable *components;
    char *revision;
    int order;
} DesktopProfile;

GPtrArray *profiles_load(const char *root, GError **error);
char **profile_candidate_atoms(const DesktopProfile *profile, const InstallConfig *config);
const DesktopProfile *profiles_find(const GPtrArray *catalog, const char *id);

#endif

