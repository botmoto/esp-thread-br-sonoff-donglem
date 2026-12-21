"""Run the Dongle-M station startup code with a fake Wi-Fi driver on the host."""

import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

NETWORK = Path(__file__).resolve().parents[1] / "src/dongle_m_network.c"

DRIVER = """
#include <assert.h>
#include <stdbool.h>
#include <string.h>

typedef int esp_err_t;
enum { ESP_OK, ESP_FAIL };
typedef enum { WIFI_PS_NONE, WIFI_PS_MIN_MODEM } wifi_ps_type_t;
typedef struct { struct { char ssid[32], password[64]; } sta; } wifi_config_t;

static int writes, reads, warnings, confirmations;
static esp_err_t set_result, get_result, connect_result;
static wifi_ps_type_t reported_mode;
static bool started;

#define ESP_LOGW(...) (++warnings)
#define ESP_LOGI(...) (++confirmations)

void example_wifi_start(void) { started = true; }
const char *netif_for_ifkey(const char *key) { return key; }
void dongle_m_settings_apply_dhcp_hostname(const char *key) { (void)key; }

esp_err_t esp_wifi_set_ps(wifi_ps_type_t mode)
{
    assert(started && mode == WIFI_PS_NONE);
    ++writes;
    return set_result;
}

esp_err_t esp_wifi_get_ps(wifi_ps_type_t *mode)
{
    assert(started && writes == 1 && set_result == ESP_OK);
    ++reads;
    *mode = reported_mode;
    return get_result;
}

esp_err_t example_wifi_sta_do_connect(wifi_config_t config, bool wait)
{
    assert(started && !wait && strcmp(config.sta.ssid, "test") == 0);
    started = false;
    return connect_result;
}
"""

CASES = """
static void check(int expected_writes, int expected_reads, int expected_warnings, int expected_confirmations)
{
    writes = reads = warnings = confirmations = 0;
    assert(wifi_start_nonblocking("test", "") == (connect_result == ESP_OK));
    assert(!started && writes == expected_writes && reads == expected_reads);
    assert(warnings == expected_warnings && confirmations == expected_confirmations);
}

int main(void)
{
#if CONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY
    check(1, 1, 0, 1);
    connect_result = ESP_FAIL;
    check(1, 1, 0, 1);
    connect_result = ESP_OK;

    reported_mode = WIFI_PS_MIN_MODEM;
    check(1, 1, 1, 0);
    reported_mode = WIFI_PS_NONE;
    get_result = ESP_FAIL;
    check(1, 1, 1, 0);
    set_result = ESP_FAIL;
    check(1, 0, 1, 0);
    connect_result = ESP_FAIL;
    check(1, 0, 1, 0);
#else
    check(0, 0, 0, 0);
    connect_result = ESP_FAIL;
    check(0, 0, 0, 0);
#endif
    return 0;
}
"""


class WifiLatencyTests(unittest.TestCase):
    def test_station_startup(self):
        source = NETWORK.read_text()
        start = source.index("static void wifi_configure_power_save(")
        station = source.index("static bool wifi_start_nonblocking(", start)
        end = source.index("\n}", station) + 2
        program = DRIVER + source[start:end] + CASES
        cc = shlex.split(os.environ.get("CC", "cc"))
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as tmp:
                binary = Path(tmp) / "station"
                flags = ["-DCONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY=1"] if enabled else []
                subprocess.run(
                    [*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", *flags, "-x", "c", "-", "-o", binary],
                    input=program, text=True, check=True,
                )
                subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
