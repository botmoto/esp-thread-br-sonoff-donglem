"""Run the real status writer against ESP-IDF's cJSON and a fake HTTP sink."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
SOURCE = TESTS.parent / "src"
CJSON = Path(os.environ.get("CJSON_PATH", Path(os.environ.get("IDF_PATH", "")) / "components/json/cJSON"))

HTTP = """
#pragma once
#include <stddef.h>
typedef int esp_err_t;
enum { ESP_OK = 0, ESP_FAIL = -1, ESP_ERR_NO_MEM = 257 };
typedef struct { size_t used; int sends, fail_at, finished; } httpd_req_t;
int httpd_resp_send_chunk(httpd_req_t *, const char *, size_t);
int httpd_resp_sendstr_chunk(httpd_req_t *, const char *);
int httpd_resp_set_type(httpd_req_t *, const char *);
int httpd_resp_set_hdr(httpd_req_t *, const char *, const char *);
"""


class StatusStreamTests(unittest.TestCase):
    @unittest.skipUnless((CJSON / "cJSON.c").is_file(), "requires ESP-IDF cJSON sources")
    def test_status_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "esp_http_server.h").write_text(HTTP)
            binary = directory / "status_stream"
            cc = shlex.split(os.environ.get("CC", "cc"))
            subprocess.run([*cc, "-std=c11", "-fsanitize=address,undefined", "-I", directory, "-I", SOURCE,
                            "-I", CJSON, SOURCE / "esp_br_status_stream.c", TESTS / "test_status_stream.c",
                            CJSON / "cJSON.c", "-lm", "-o", binary], check=True)
            subprocess.run([binary], check=True)
