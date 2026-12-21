import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dongle_m_next as stack
import build_dongle_m as build


class NextBuildTests(unittest.TestCase):
    def test_power_options_are_checked_against_the_effective_sdkconfig(self):
        for power, duty in (("balanced", 25), ("latency", 100), ("latency", 1)):
            settings = {"ESP_BR_DONGLE_M_WIFI_LOW_LATENCY": power == "latency",
                        "ESP_BR_DONGLE_M_LED_BRIGHTNESS": duty}
            stack.check_power(settings, power, duty)
            defaults = build.power_defaults(power, duty)
            self.assertIn("LOW_LATENCY=" + ("y" if power == "latency" else "n"), defaults)
            self.assertIn(f"BRIGHTNESS={duty}\n", defaults)
            for mismatch in ({}, {**settings, "ESP_BR_DONGLE_M_LED_BRIGHTNESS": 0},
                             {**settings, "ESP_BR_DONGLE_M_WIFI_LOW_LATENCY": power != "latency"}):
                with self.assertRaises(ValueError):
                    stack.check_power(mismatch, power, duty)

    def test_bad_power_options_rejected_before_build(self):
        for flags in (["--wifi-power", "balanced"], ["--next", "--led-brightness", "0"],
                      ["--next", "--led-brightness", "101"], ["--next", "--wifi-power", "max"]):
            with patch.object(sys, "argv", ["build", "--build-dir", "unused", *flags]), \
                    patch("sys.stderr"), patch("subprocess.run") as command, self.assertRaises(SystemExit):
                build.main()
            command.assert_not_called()

    def test_constraints_follow_component_pins(self):
        components = {"vendor/first": {"version": "1.0.1"}, "vendor/second": {"version": "2.0.0"}}
        with patch.dict(stack.PINS, components=components):
            self.assertEqual(stack.component_constraints(), "vendor/first==1.0.1;vendor/second==2.0.0")

    def test_compiler_must_match_the_sdk(self):
        tools = [{"name": "xtensa-esp-elf", "versions": [
            {"status": "supported", "name": "old"}, {"status": "recommended", "name": "selected"}]}]
        with tempfile.TemporaryDirectory() as path, patch("subprocess.check_output") as command:
            sdk = Path(path)
            (sdk / "tools").mkdir()
            (sdk / "tools/tools.json").write_text(json.dumps({"tools": tools}))
            command.return_value = "xtensa-esp-elf-gcc (crosstool-NG selected) 14.4.0\n"
            self.assertEqual(stack.check_compiler(sdk, "gcc"), "selected")
            command.return_value = "xtensa-esp-elf-gcc (crosstool-NG old) 14.4.0\n"
            with self.assertRaisesRegex(ValueError, "Xtensa compiler"):
                stack.check_compiler(sdk, "gcc")

    def test_prepare_never_overwrites_an_sdk(self):
        with tempfile.TemporaryDirectory() as folder, patch("subprocess.run") as command:
            with self.assertRaises(FileExistsError):
                stack.prepare(Path(folder))
            command.assert_not_called()

    def test_application_identifies_both_projects(self):
        idf, ot = stack.PINS["idf"][:8], stack.PINS["openthread"][:7]
        def sample(one, two):
            return f"openthread-esp32/{one}-{two}; esp32".encode()
        stack.check_image(sample(idf, ot))
        for data in (b"", sample(idf, "0000000"), sample("0000000", ot),
                     sample(idf, ot) + sample(idf, "0000000")):
            with self.assertRaises(ValueError):
                stack.check_image(data)

    def test_reject_modified_sdk_or_unrelated_submodule(self):
        with patch.object(stack, "git") as git:
            git.side_effect = [stack.PINS["idf"], " M components/lwip"]
            with self.assertRaisesRegex(ValueError, "unexpected changes"):
                stack.check_sdk(Path("/test"))
            git.side_effect = [stack.PINS["idf"], "", stack.PINS["openthread"], "",
                               "-1234567 components/esp_wifi/lib"]
            with self.assertRaisesRegex(ValueError, "missing IDF submodule"):
                stack.check_sdk(Path("/test"))
