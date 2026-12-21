#include "i18n.h"

#include <string.h>

typedef struct {
    char *category;
    GRegex *pattern;
} PluralRule;

static void plural_free(gpointer data)
{
    PluralRule *rule = data;
    g_free(rule->category);
    g_clear_pointer(&rule->pattern, g_regex_unref);
    g_free(rule);
}

static void language_free(gpointer data)
{
    Language *language = data;
    g_free(language->id);
    g_free(language->name);
    g_free(language->status);
    g_hash_table_unref(language->messages);
    g_ptr_array_unref(language->plurals);
    g_free(language);
}

static Language *read_language(const char *path, GError **error)
{
    g_autoptr(GKeyFile) data = g_key_file_new();
    if (!g_key_file_load_from_file(data, path, G_KEY_FILE_NONE, error))
        return NULL;

    Language *language = g_new0(Language, 1);
    language->messages = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);
    language->plurals = g_ptr_array_new_with_free_func(plural_free);
    language->id = g_key_file_get_string(data, "language", "id", NULL);
    language->name = g_key_file_get_string(data, "language", "name", NULL);
    language->status = g_key_file_get_string(data, "language", "status", NULL);
    g_autofree char *direction = g_key_file_get_string(data, "language", "direction", NULL);
    language->rtl = !g_strcmp0(direction, "rtl");
    g_auto(GStrv) ids = g_key_file_get_keys(data, "messages", NULL, NULL);
    g_auto(GStrv) rules = g_key_file_get_keys(data, "integer plurals", NULL, NULL);
    if (!language->id || !language->name || !language->status || !ids ||
        (g_strcmp0(direction, "ltr") && !language->rtl)) {
        g_set_error(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_INVALID_VALUE,
                    "Invalid language catalogue: %s", path);
        language_free(language);
        return NULL;
    }

    for (guint i = 0; ids[i]; ++i) {
        char *value = g_key_file_get_string(data, "messages", ids[i], error);
        if (!value) {
            language_free(language);
            return NULL;
        }
        g_hash_table_insert(language->messages, g_strdup(ids[i]), value);
    }
    for (guint i = 0; rules && rules[i]; ++i) {
        g_autofree char *pattern = g_key_file_get_string(data, "integer plurals", rules[i], error);
        GRegex *regex = pattern ? g_regex_new(pattern, G_REGEX_OPTIMIZE, 0, error) : NULL;
        if (!regex) {
            language_free(language);
            return NULL;
        }
        PluralRule *rule = g_new(PluralRule, 1);
        *rule = (PluralRule){g_strdup(rules[i]), regex};
        g_ptr_array_add(language->plurals, rule);
    }
    return language;
}

void translations_clear(Translations *translations)
{
    g_clear_pointer(&translations->catalog, g_ptr_array_unref);
    translations->fallback = NULL;
    translations->active = NULL;
}

gboolean translations_select(Translations *translations, const char *id)
{
    for (guint i = 0; i < translations->catalog->len; ++i) {
        const Language *language = g_ptr_array_index(translations->catalog, i);
        if (g_str_equal(language->id, id)) {
            translations->active = language;
            return TRUE;
        }
    }
    return FALSE;
}

gboolean translations_load(Translations *translations, const char *root, GError **error)
{
    g_autofree char *path = g_build_filename(root, "locales", NULL);
    GDir *dir = g_dir_open(path, 0, error);
    if (!dir)
        return FALSE;
    translations->catalog = g_ptr_array_new_with_free_func(language_free);

    const char *filename;
    while ((filename = g_dir_read_name(dir))) {
        if (!g_str_has_suffix(filename, ".ini"))
            continue;
        g_autofree char *entry = g_build_filename(path, filename, NULL);
        Language *language = read_language(entry, error);
        if (!language || translations_select(translations, language->id)) {
            if (language) {
                g_set_error(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_INVALID_VALUE,
                            "Duplicate language: %s", language->id);
                language_free(language);
            }
            g_dir_close(dir);
            translations_clear(translations);
            return FALSE;
        }
        g_ptr_array_add(translations->catalog, language);
    }
    g_dir_close(dir);

    if (!translations_select(translations, "en")) {
        g_set_error_literal(error, G_KEY_FILE_ERROR, G_KEY_FILE_ERROR_NOT_FOUND,
                            "English fallback catalogue is missing.");
        translations_clear(translations);
        return FALSE;
    }
    translations->fallback = translations->active;
    return TRUE;
}

const char *tr(const Translations *translations, const char *id)
{
    const char *text = g_hash_table_lookup(translations->active->messages, id);
    if (!text)
        text = g_hash_table_lookup(translations->fallback->messages, id);
    return text ? text : id;
}

static char *render_fields(const char *format, const TranslationField *fields, gsize count)
{
    g_autoptr(GString) result = g_string_new(NULL);
    g_autofree gboolean *seen = g_new0(gboolean, count);
    const char *cursor = format;
    const char *opening;
    while ((opening = strchr(cursor, '{'))) {
        const char *ending = strchr(opening + 1, '}');
        if (!ending)
            return NULL;
        gsize length = ending - opening - 1;
        gsize index = 0;
        for (; index < count; ++index) {
            if (strlen(fields[index].name) == length &&
                strncmp(opening + 1, fields[index].name, length) == 0)
                break;
        }
        if (index == count || seen[index])
            return NULL;
        seen[index] = TRUE;
        g_string_append_len(result, cursor, opening - cursor);
        g_string_append(result, fields[index].value);
        cursor = ending + 1;
    }
    for (gsize index = 0; index < count; ++index) {
        if (!seen[index])
            return NULL;
    }
    g_string_append(result, cursor);
    return g_string_free(g_steal_pointer(&result), FALSE);
}

char *tr_fields(const Translations *translations, const char *id,
                const TranslationField *fields, gsize count)
{
    const char *preferred = tr(translations, id);
    char *result = render_fields(preferred, fields, count);
    const char *fallback = g_hash_table_lookup(translations->fallback->messages, id);
    if (!result && fallback && fallback != preferred)
        result = render_fields(fallback, fields, count);
    return result;
}

static const char *plural_category(const Language *language, const char *count)
{
    for (guint i = 0; i < language->plurals->len; ++i) {
        const PluralRule *rule = g_ptr_array_index(language->plurals, i);
        if (g_regex_match(rule->pattern, count, 0, NULL))
            return rule->category;
    }
    return "other";
}

char *tr_count(const Translations *translations, const char *id, guint count)
{
    g_autofree char *number = g_strdup_printf("%u", count);
    g_autofree char *key = g_strconcat(id, ".", plural_category(translations->active, number), NULL);
    const char *format = g_hash_table_lookup(translations->active->messages, key);
    if (!format) {
        g_free(key);
        key = g_strconcat(id, ".", plural_category(translations->fallback, number), NULL);
        format = g_hash_table_lookup(translations->fallback->messages, key);
    }
    g_auto(GStrv) parts = g_strsplit(format ? format : key, "{n}", -1);
    return g_strjoinv(number, parts);
}

