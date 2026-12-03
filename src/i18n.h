#ifndef INSTALLER_I18N_H
#define INSTALLER_I18N_H

#include <glib.h>

typedef struct {
    char *id;
    char *name;
    char *status;
    gboolean rtl;
    GHashTable *messages;
    GPtrArray *plurals;
} Language;

typedef struct {
    GPtrArray *catalog;
    const Language *fallback;
    const Language *active;
} Translations;

typedef struct {
    const char *name;
    const char *value;
} TranslationField;

gboolean translations_load(Translations *translations, const char *root, GError **error);
void translations_clear(Translations *translations);
gboolean translations_select(Translations *translations, const char *id);
const char *tr(const Translations *translations, const char *id);
char *tr_count(const Translations *translations, const char *id, guint count);
char *tr_fields(const Translations *translations, const char *id,
                const TranslationField *fields, gsize count);

#endif

