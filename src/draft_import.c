#include "draft_import.h"

#include <json-c/json.h>
#include <string.h>

static gboolean json_string(struct json_object *item, const char **value)
{
    if (!json_object_is_type(item, json_type_string))
        return FALSE;
    *value = json_object_get_string(item);
    return strlen(*value) == (gsize)json_object_get_string_len(item);
}

static enum DraftImportResult import_document(InstallConfig *config, struct json_object *document)
{
    struct json_object *schema, *state, *requested;
    const char *state_name;
    if (!json_object_is_type(document, json_type_object))
        return DRAFT_IMPORT_INVALID;
    if (!json_object_object_get_ex(document, "schema_version", &schema) ||
        !json_object_is_type(schema, json_type_int) || json_object_get_int64(schema) != 1 ||
        !json_object_object_get_ex(document, "state", &state) ||
        !json_string(state, &state_name) || !g_str_equal(state_name, "draft"))
        return DRAFT_IMPORT_UNSUPPORTED;
    if (!json_object_object_get_ex(document, "requested_config", &requested) ||
        !json_object_is_type(requested, json_type_object))
        return DRAFT_IMPORT_INVALID;

    InstallConfig imported;
    config_init(&imported);
    guint count = 0;
    for (enum Option option = 0; option < OPT_COUNT; ++option) {
        struct json_object *item;
        const char *value;
        if (option == OPT_DISK || !json_object_object_get_ex(requested, options[option].id, &item))
            continue;
        if (!json_string(item, &value) ||
            (options[option].kind == KIND_TEXT && g_utf8_strlen(value, -1) > 1024) ||
            !config_set(&imported, option, value)) {
            config_clear(&imported);
            return DRAFT_IMPORT_INVALID;
        }
        ++count;
    }
    if (!count) {
        config_clear(&imported);
        return DRAFT_IMPORT_INVALID;
    }
    config_clear(config);
    *config = imported;
    return DRAFT_IMPORT_OK;
}

enum DraftImportResult draft_import_preferences(InstallConfig *config, const char *data, gsize size)
{
    if (!data || !size || size > DRAFT_IMPORT_MAX_BYTES || !g_utf8_validate(data, (gssize)size, NULL))
        return DRAFT_IMPORT_INVALID;
    struct json_tokener *parser = json_tokener_new_ex(16);
    if (!parser)
        return DRAFT_IMPORT_INVALID;
    json_tokener_set_flags(parser, JSON_TOKENER_STRICT | JSON_TOKENER_VALIDATE_UTF8);
    struct json_object *document = json_tokener_parse_ex(parser, data, (int)size);
    enum DraftImportResult result = DRAFT_IMPORT_INVALID;
    if (json_tokener_get_error(parser) == json_tokener_success) {
        gsize consumed = json_tokener_get_parse_end(parser);
        while (consumed < size && g_ascii_isspace(data[consumed]))
            ++consumed;
        if (consumed == size)
            result = import_document(config, document);
    }
    json_object_put(document);
    json_tokener_free(parser);
    return result;
}
