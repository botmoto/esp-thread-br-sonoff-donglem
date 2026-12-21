/* SPDX-License-Identifier: Apache-2.0 */
#include "esp_br_status_stream.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char body[65536];
static size_t largest, live;
static int fail_alloc;

static void *tracked_malloc(size_t size)
{
    if (fail_alloc && --fail_alloc == 0) return NULL;
    if (size > largest) largest = size;
    void *p = malloc(size);
    assert(p);
    ++live;
    return p;
}

static void tracked_free(void *ptr)
{
    if (ptr) --live;
    free(ptr);
}

int httpd_resp_send_chunk(httpd_req_t *req, const char *data, size_t len)
{
    assert(!req->finished);
    if (++req->sends == req->fail_at) return ESP_FAIL;
    if (!len) {
        req->finished = 1;
        return ESP_OK;
    }
    assert(req->used + len < sizeof(body));
    memcpy(body + req->used, data, len);
    req->used += len;
    body[req->used] = '\0';
    return ESP_OK;
}

int httpd_resp_sendstr_chunk(httpd_req_t *req, const char *data)
{
    return httpd_resp_send_chunk(req, data, strlen(data));
}

int httpd_resp_set_type(httpd_req_t *req, const char *type)
{
    assert(strcmp(type, "application/json") == 0);
    return ESP_OK;
}

int httpd_resp_set_hdr(httpd_req_t *req, const char *key, const char *value)
{
    assert(strcmp(key, "Cache-Control") == 0 && strcmp(value, "no-store") == 0);
    return ESP_OK;
}

static void compare(cJSON *snapshot, int large)
{
    largest = 0;
    char *expected = cJSON_PrintUnformatted(snapshot);
    size_t before = largest;
    largest = 0;
    httpd_req_t req = {0};
    assert(esp_br_send_status(&req, snapshot) == ESP_OK);
    assert(req.finished && strcmp(body, expected) == 0);
    if (large) {
        assert(req.sends > 3 && largest < 1100 && before > 8192);
        printf("%zu JSON bytes, largest allocation %zu before and %zu after\n", req.used, before, largest);
    }
    cJSON_free(expected);
}

int main(void)
{
    cJSON_Hooks hooks = {tracked_malloc, tracked_free};
    cJSON_InitHooks(&hooks);
    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "error", 0);
    cJSON *result = cJSON_AddObjectToObject(root, "result");
    cJSON *neighbors = cJSON_AddArrayToObject(result, "neighbors");
    cJSON_AddStringToObject(root, "message", "Status: Success");
    compare(root, 0);

    for (unsigned i = 0; i < 100; ++i) {
        cJSON *row = cJSON_CreateObject();
        cJSON_AddItemToArray(neighbors, row);
        cJSON_AddNumberToObject(row, "rloc16", i);
        cJSON_AddNumberToObject(row, "error_rate", 100.0 * i / 65535);
        cJSON_AddNullToObject(row, "last_rssi");
        cJSON_AddBoolToObject(row, "child", i % 2);
        cJSON_AddStringToObject(row, "key\"\\", "escaped\nvalue\t\"\\");
    }
    compare(root, 1);
    size_t baseline = live;
    httpd_req_t disconnected = {.fail_at = 2};
    assert(esp_br_send_status(&disconnected, root) == ESP_FAIL);
    assert(disconnected.sends == 2 && !disconnected.finished && live == baseline);
    httpd_req_t low_memory = {0};
    fail_alloc = 1;
    assert(esp_br_send_status(&low_memory, root) == ESP_ERR_NO_MEM);
    assert(!low_memory.sends && live == baseline);

    char long_value[1700];
    memset(long_value, 'x', sizeof(long_value) - 1);
    long_value[sizeof(long_value) - 1] = '\0';
    cJSON_AddStringToObject(result, "version", long_value);
    compare(root, 0);
    cJSON_Delete(root);
    assert(live == 0);
    return 0;
}
