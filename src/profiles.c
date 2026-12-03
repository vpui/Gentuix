#include "profiles.h"

static void profile_free(gpointer data)
{
    DesktopProfile *profile = data;
    g_free(profile->id);
    g_free(profile->name);
    g_free(profile->status);
    g_free(profile->session);
    g_strfreev(profile->init);
    g_strfreev(profile->atoms);
    g_free(profile->repository);
    g_free(profile->repository_url);
    g_hash_table_unref(profile->components);
    g_free(profile->revision);
    g_free(profile);
}

static int compare_profiles(gconstpointer a, gconstpointer b)
{
    const DesktopProfile *first = *(DesktopProfile *const *)a;
    const DesktopProfile *second = *(DesktopProfile *const *)b;
    if (first->order != second->order)
        return first->order < second->order ? -1 : 1;
    return g_strcmp0(first->id, second->id);
}

const DesktopProfile *profiles_find(const GPtrArray *catalog, const char *id)
{
    for (guint i = 0; i < catalog->len; ++i) {
        const DesktopProfile *profile = g_ptr_array_index(catalog, i);
        if (g_str_equal(profile->id, id))
            return profile;
    }
    return NULL;
}

static gboolean is_slug(const char *text)
{
    return text && g_regex_match_simple("^[a-z0-9][a-z0-9_-]{0,47}$", text, 0, 0);
}

static DesktopProfile *load_file(const char *path, GError **error)
{
    g_autoptr(GKeyFile) file = g_key_file_new();
    if (!g_key_file_load_from_file(file, path, G_KEY_FILE_NONE, error))
        return NULL;

    DesktopProfile *profile = g_new0(DesktopProfile, 1);
    profile->id = g_key_file_get_string(file, "profile", "id", NULL);
    profile->name = g_key_file_get_string(file, "profile", "name", NULL);
    profile->status = g_key_file_get_string(file, "profile", "status", NULL);
    profile->session = g_key_file_get_string(file, "profile", "session", NULL);
    profile->init = g_key_file_get_string_list(file, "profile", "init", NULL, NULL);
    profile->atoms = g_key_file_get_string_list(file, "profile", "atoms", NULL, NULL);
    profile->repository = g_key_file_get_string(file, "profile", "repository", NULL);
    profile->repository_url = g_key_file_get_string(file, "profile", "repository_url", NULL);
    profile->revision = g_key_file_get_string(file, "profile", "revision", NULL);
    profile->order = g_key_file_get_integer(file, "profile", "order", NULL);
    profile->components = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, (GDestroyNotify)g_strfreev);
    g_auto(GStrv) keys = g_key_file_get_keys(file, "components", NULL, NULL);
    for (guint i = 0; keys && keys[i]; ++i) {
        char **values = g_key_file_get_string_list(file, "components", keys[i], NULL, error);
        if (!values) {
            profile_free(profile);
            return NULL;
        }
        g_hash_table_insert(profile->components, g_strdup(keys[i]), values);
    }

    if (g_key_file_get_integer(file, "profile", "schema", NULL) != 1 ||
        !is_slug(profile->id) || !profile->name || !*profile->name ||
        !is_slug(profile->session) || !profile->init || !profile->init[0] ||
        !is_slug(profile->repository) ||
        (g_strcmp0(profile->repository, "gentoo") &&
         (!profile->repository_url || !g_str_has_prefix(profile->repository_url, "https://") ||
          !profile->revision || !g_regex_match_simple("^([a-f0-9]{40}|[a-f0-9]{64})$", profile->revision, 0, 0))) ||
        (g_strcmp0(profile->status, "planned") && g_strcmp0(profile->status, "candidate"))) {
        g_set_error(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_INVALID_VALUE,
                    "Invalid profile manifest: %s", path);
        profile_free(profile);
        return NULL;
    }

    return profile;
}

GPtrArray *profiles_load(const char *root, GError **error)
{
    g_autofree char *directory = g_build_filename(root, "profiles", NULL);
    GDir *dir = g_dir_open(directory, 0, error);
    if (!dir)
        return NULL;
    GPtrArray *catalog = g_ptr_array_new_with_free_func(profile_free);
    const char *name;

    while ((name = g_dir_read_name(dir))) {
        if (!g_str_has_suffix(name, ".ini"))
            continue;
        g_autofree char *path = g_build_filename(directory, name, NULL);
        DesktopProfile *profile = load_file(path, error);
        if (!profile || profiles_find(catalog, profile->id)) {
            if (profile) {
                g_set_error(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_INVALID_VALUE,
                            "Duplicate profile: %s", profile->id);
                profile_free(profile);
            }
            g_dir_close(dir);
            g_ptr_array_unref(catalog);
            return NULL;
        }
        g_ptr_array_add(catalog, profile);
    }
    g_dir_close(dir);

    if (!catalog->len) {
        g_set_error(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_NOT_FOUND,
                    "Empty profile catalogue: %s", directory);
        g_ptr_array_unref(catalog);
        return NULL;
    }

    g_ptr_array_sort(catalog, compare_profiles);
    return catalog;
}

static void append_atoms(GPtrArray *atoms, char *const *source)
{
    for (guint i = 0; source && source[i]; ++i)
        if (*source[i] && !g_ptr_array_find_with_equal_func(atoms, source[i], g_str_equal, NULL))
            g_ptr_array_add(atoms, g_strdup(source[i]));
}

char **profile_candidate_atoms(const DesktopProfile *profile, const InstallConfig *config)
{
    GPtrArray *atoms = g_ptr_array_new_with_free_func(g_free);
    append_atoms(atoms, profile->atoms);

    for (enum Option i = 0; i < OPT_COUNT; ++i) {
        if (options[i].hyprland_only && !g_str_equal(profile->id, "hyprland"))
            continue;
        g_autofree char *key = g_strconcat(options[i].id, ".", config_get(config, i), NULL);
        append_atoms(atoms, g_hash_table_lookup(profile->components, key));
    }

    g_ptr_array_add(atoms, NULL);
    return (char **)g_ptr_array_free(atoms, FALSE);
}
