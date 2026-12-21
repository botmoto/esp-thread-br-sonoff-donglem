/* SPDX-License-Identifier: Apache-2.0 */

#include "esp_br_status_stream.h"
#include <stdbool.h>
#include <string.h>

// Keep one output block instead of allocating a second copy of every table.
// Only the fixed-depth, locally built status tree is accepted here.
typedef struct {
    httpd_req_t *req;
    size_t used;
    char data[1024];
} status_writer_t;

static bool flush(status_writer_t *writer)
{
    if (writer->used && httpd_resp_send_chunk(writer->req, writer->data, writer->used) != ESP_OK) {
        return false;
    }
    writer->used = 0;
    return true;
}

static bool put_char(status_writer_t *writer, char ch)
{
    if (writer->used == sizeof(writer->data) && !flush(writer)) {
        return false;
    }
    writer->data[writer->used++] = ch;
    return true;
}

// Let cJSON handle string escaping and numeric formatting, just as for a
// non-streamed response. Never submit partially formatted bytes.
static bool put_scalar(status_writer_t *writer, cJSON *item)
{
    char *out = writer->data + writer->used;
    if (writer->used == sizeof(writer->data) ||
        !cJSON_PrintPreallocated(item, out, sizeof(writer->data) - writer->used, false)) {
        if (!flush(writer)) {
            return false;
        }
        out = writer->data;
        if (!cJSON_PrintPreallocated(item, out, sizeof(writer->data), false)) {
            // Only an unusually long individual string needs its own allocation.
            char *value = cJSON_PrintUnformatted(item);
            if (!value) {
                return false;
            }
            esp_err_t err = httpd_resp_sendstr_chunk(writer->req, value);
            cJSON_free(value);
            return err == ESP_OK;
        }
    }
    writer->used += strlen(out);
    return true;
}

static bool put_value(status_writer_t *writer, cJSON *item)
{
    bool object = cJSON_IsObject(item);
    if (!object && !cJSON_IsArray(item)) {
        return put_scalar(writer, item);
    }
    if (!put_char(writer, object ? '{' : '[')) {
        return false;
    }
    cJSON *child;
    cJSON_ArrayForEach(child, item) {
        if (child != item->child && !put_char(writer, ',')) {
            return false;
        }
        if (object) {
            cJSON key = {.type = cJSON_String, .valuestring = child->string};
            if (!put_scalar(writer, &key) || !put_char(writer, ':')) {
                return false;
            }
        }
        if (!put_value(writer, child)) {
            return false;
        }
    }
    return put_char(writer, object ? '}' : ']');
}

esp_err_t esp_br_send_status(httpd_req_t *req, cJSON *snapshot)
{
    status_writer_t *writer = cJSON_malloc(sizeof(*writer));
    if (!writer) {
        return ESP_ERR_NO_MEM;
    }
    writer->req = req;
    writer->used = 0;
    bool ok = httpd_resp_set_type(req, "application/json") == ESP_OK &&
              httpd_resp_set_hdr(req, "Cache-Control", "no-store") == ESP_OK &&
              put_value(writer, snapshot) && flush(writer);
    cJSON_free(writer);
    // On failure the server must close the socket. A terminating chunk would
    // make an incomplete response look successful to the client.
    return ok && httpd_resp_send_chunk(req, NULL, 0) == ESP_OK ? ESP_OK : ESP_FAIL;
}
