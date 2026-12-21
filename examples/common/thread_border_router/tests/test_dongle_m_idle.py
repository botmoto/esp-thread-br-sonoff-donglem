"""Compile the production LED and UART loops against deterministic host drivers."""

import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
COMPONENT = TESTS.parent


def run_host(name, *flags):
    cc = shlex.split(os.environ.get("CC", "cc"))
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        # ESP-IDF drivers are stubbed directly in the host tests.
        for header in (
            "sdkconfig.h", "driver/ledc.h", "esp_log.h", "esp_openthread.h", "esp_openthread_lock.h",
            "freertos/FreeRTOS.h", "freertos/task.h", "openthread/instance.h", "openthread/thread.h",
            "driver/uart.h", "driver/uart_vfs.h", "esp_check.h", "esp_console.h", "esp_random.h",
            "freertos/queue.h", "soc/soc_caps.h",
        ):
            (tmp / header).parent.mkdir(exist_ok=True)
            (tmp / header).touch()
        sources = [TESTS / f"dongle_m_{name}_idle_test.c"]
        if name == "console":
            sources.append(COMPONENT / "src/dongle_m_console_admission.c")
        binary = tmp / name
        subprocess.run([
            *cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-DCONFIG_ESP_BR_BOARD_SONOFF_DONGLE_M=1",
            "-I", COMPONENT / "include", "-I", TESTS / "mocks", "-I", tmp, *flags, *sources, "-o", binary,
        ], check=True)
        subprocess.run([binary], check=True, timeout=10)


class DongleIdleTests(unittest.TestCase):
    def test_console(self):
        run_host("console")

    def test_led(self):
        for brightness in (100, 25, 1):
            with self.subTest(brightness=brightness):
                run_host("led", f"-DCONFIG_ESP_BR_DONGLE_M_LED_BRIGHTNESS={brightness}")

    def test_overlapping_pulses(self):
        run_host("led", "-DCONFIG_ESP_BR_DONGLE_M_LED_BRIGHTNESS=100", "-DOVERLAP=1")


if __name__ == "__main__":
    unittest.main()
