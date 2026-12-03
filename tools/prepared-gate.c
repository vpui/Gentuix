#include "prepared.h"

#include <errno.h>
#include <fcntl.h>
#include <json-c/json.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

static char *read_document(const char *path, gsize *length, GError **error)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        g_set_error(error, PREPARED_ERROR, PREPARED_INVALID, "Cannot open %s: %s.",
                    path, g_strerror(errno));
        return NULL;
    }

    struct stat info;
    if (fstat(fd, &info) < 0 || !S_ISREG(info.st_mode) || info.st_uid != geteuid() ||
        (info.st_mode & (S_IWGRP | S_IWOTH)) || info.st_nlink != 1 || info.st_size <= 0 ||
        (guint64)info.st_size > PREPARED_MAX_DOCUMENT_BYTES) {
        close(fd);
        g_set_error(error, PREPARED_ERROR, PREPARED_INVALID,
                    "%s must be a bounded regular file owned by the caller and write-protected from others.",
                    path);
        return NULL;
    }

    *length = (gsize)info.st_size;
    char *contents = g_malloc(*length);
    gsize offset = 0;
    while (offset < *length) {
        ssize_t count = read(fd, contents + offset, *length - offset);
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            break;
        offset += (gsize)count;
    }
    char extra;
    ssize_t trailing;
    do {
        trailing = read(fd, &extra, 1);
    } while (trailing < 0 && errno == EINTR);
    close(fd);
    if (offset == *length && trailing == 0)
        return contents;

    g_free(contents);
    g_set_error(error, PREPARED_ERROR, PREPARED_INVALID, "Unexpected read result for %s.", path);
    return NULL;
}

int main(int argc, char **argv)
{
    if (argc != 4) {
        fputs("Usage: prepared-gate PAYLOAD FACTS APPROVAL_SHA256\n", stderr);
        return 2;
    }

    g_autoptr(GError) error = NULL;
    gsize payload_length, facts_length;
    g_autofree char *payload = read_document(argv[1], &payload_length, &error);
    g_autofree char *data = payload ? read_document(argv[2], &facts_length, &error) : NULL;
    struct json_object *object = data ? prepared_parse_object(data, facts_length, &error) : NULL;
    PreparedFacts facts;
    gboolean allowed = object && prepared_facts_read(object, &facts, &error) &&
                       prepared_plan_check(payload, payload_length, &facts, argv[3], &error);
    json_object_put(object);
    if (!allowed) {
        fprintf(stderr, "Prepared gate refused: %s\n", error ? error->message : "unknown error");
        return 1;
    }
    return 0;
}

