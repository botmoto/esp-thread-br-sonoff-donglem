"""Exercise the compact response with no cJSON or web server dependency."""

import json
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[1] / "src/esp_br_settings.c"

STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int esp_err_t, httpd_req_t, otInstance;
typedef struct { unsigned total_free_bytes, largest_free_block, minimum_free_bytes; } multi_heap_info_t;
typedef struct { uint16_t mTotalBuffers, mFreeBuffers, mMaxUsedBuffers; } otBufferInfo;
enum { MALLOC_CAP_INTERNAL = 1, MALLOC_CAP_8BIT = 2, MALLOC_CAP_SPIRAM = 4 };
static bool ready, busy, locked, external;
static otInstance instance;
static otBufferInfo counters = {65, 57, 65};

static void heap_caps_get_info(multi_heap_info_t *out, unsigned caps)
{
    if (caps == (MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)) {
        *out = (multi_heap_info_t){27396, 7680, 40};
    } else {
        assert(caps == (MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
        *out = external ? (multi_heap_info_t){UINT32_MAX, UINT32_MAX, UINT32_MAX} : (multi_heap_info_t){0};
    }
}

#define heap_caps_get_total_size(caps) (external ? UINT32_MAX : 0)
#define CONFIG_OPENTHREAD_PLATFORM_MSGPOOL_MANAGEMENT 1
#define CONFIG_OPENTHREAD_PLATFORM_MALLOC_CAP_SPIRAM 1
#define esp_openthread_get_instance() (&instance)
#define atomic_load_explicit(flag, order) ready
#define pdMS_TO_TICKS(ms) (ms)
#define esp_openthread_lock_acquire(ticks) (locked = !busy && (ticks) <= 50)
#define otMessageGetBufferInfo(ins, info) do { assert(locked); *(info) = counters; } while (0)
#define esp_openthread_lock_release() do { assert(locked); locked = false; } while (0)
#define httpd_resp_send_err(req, code, text) (-1)
#define httpd_resp_set_type(req, type) ((void)(req))
#define httpd_resp_set_hdr(req, key, value) assert(strcmp(value, "no-store") == 0)

static int httpd_resp_send(httpd_req_t *req, const char *body, int length)
{
    assert(!locked && (int)strlen(body) == length);
    puts(body);
    return *req;
}
"""

CASES = """
int main(void)
{
    httpd_req_t request = 0;
    assert(memory_get_handler(&request) == 0);
    ready = external = true;
    assert(memory_get_handler(&request) == 0);
    counters.mTotalBuffers = 128;
    assert(memory_get_handler(&request) == 0);
    external = false;
    assert(memory_get_handler(&request) == 0);
    busy = true;
    assert(memory_get_handler(&request) == 0);
    busy = false;
    counters.mFreeBuffers = UINT16_MAX;
    request = -7;
    assert(memory_get_handler(&request) == -7);
}
"""


class MemoryStatusTests(unittest.TestCase):
    def test_snapshots(self):
        source = SETTINGS.read_text()
        start = source.index("static esp_err_t memory_get_handler(")
        handler = source[start:source.index("\n}", start) + 2]
        cc = shlex.split(os.environ.get("CC", "cc"))
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "memory"
            subprocess.run([*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", binary],
                           input=STUBS + handler + CASES, text=True, check=True)
            responses = subprocess.check_output([binary], text=True).splitlines()
        off, online, larger, fallback, busy, unknown = [json.loads(line)["result"] for line in responses]
        self.assertEqual(larger["buffers"]["total"], 128)
        self.assertEqual(fallback["buffers"]["total"], 65)
        self.assertEqual(off["internal"], {"free": 27396, "largest": 7680, "minimum": 40})
        self.assertEqual(off["psram"]["size"], 0)
        self.assertEqual(online["psram"]["free"], 2**32 - 1)
        self.assertEqual(online["buffers"], {"total": 65, "free": 57, "max_used": 65})
        for sample in (off, busy, unknown):
            self.assertIsNone(sample["buffers"])
