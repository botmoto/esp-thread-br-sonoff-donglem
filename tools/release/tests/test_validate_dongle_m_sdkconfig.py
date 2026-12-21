import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "validate_sdkconfig", ROOT / "tools/release/validate_dongle_m_sdkconfig.py"
)
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class DongleMSdkconfigValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "sdkconfig"

    def tearDown(self):
        self.temporary.cleanup()

    def write_valid_config(self):
        lines = [f"{key}={value}" for key, value in VALIDATOR.REQUIRED_VALUES.items()]
        lines.extend(f"# {key} is not set" for key in VALIDATOR.REQUIRED_DISABLED)
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_accepts_all_required_effective_features(self):
        self.write_valid_config()
        self.assertEqual(VALIDATOR.validate_sdkconfig(self.path), [])

    def test_psram_profile_requires_the_requested_allocator_and_pool(self):
        self.write_valid_config()
        self.assertTrue(VALIDATOR.validate_sdkconfig(self.path, psram=True))
        overlay = ROOT / "examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m.psram"
        configured = self.path.read_text() + overlay.read_text()
        self.path.write_text(configured)
        self.assertEqual(VALIDATOR.validate_sdkconfig(self.path, psram=True), [])
        self.assertIn("without --psram", VALIDATOR.validate_sdkconfig(self.path)[0])
        for key, expected in VALIDATOR.PSRAM_VALUES.items():
            with self.subTest(key=key):
                wrong = "n" if expected == "y" else "1024"
                self.path.write_text(configured.replace(f"{key}={expected}", f"{key}={wrong}"))
                failures = VALIDATOR.validate_sdkconfig(self.path, psram=True)
                self.assertIn(f"{key}: expected {expected}, got {wrong}", failures)

    def test_rejects_disabled_trel(self):
        self.write_valid_config()
        contents = self.path.read_text(encoding="utf-8")
        self.path.write_text(
            contents.replace("CONFIG_OPENTHREAD_RADIO_TREL=y", "# CONFIG_OPENTHREAD_RADIO_TREL is not set"),
            encoding="utf-8",
        )
        failures = VALIDATOR.validate_sdkconfig(self.path)
        self.assertIn("CONFIG_OPENTHREAD_RADIO_TREL: expected y, got n", failures)

    def test_larger_pool_must_be_requested_and_verified_with_psram(self):
        self.write_valid_config()
        self.assertTrue(VALIDATOR.validate_sdkconfig(self.path, thread_buffers=128))
        overlay = ROOT / "examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m.psram"
        self.path.write_text(self.path.read_text() + overlay.read_text())
        self.assertTrue(VALIDATOR.validate_sdkconfig(self.path, psram=True, thread_buffers=128))
        with self.path.open("a") as stream:
            stream.write("CONFIG_OPENTHREAD_NUM_MESSAGE_BUFFERS=128\n")
        self.assertTrue(VALIDATOR.validate_sdkconfig(self.path, psram=True))
        self.assertEqual(VALIDATOR.validate_sdkconfig(self.path, psram=True, thread_buffers=128), [])

    def test_rejects_enabled_upstream_web_start(self):
        self.write_valid_config()
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write("CONFIG_OPENTHREAD_BR_START_WEB=y\n")
        failures = VALIDATOR.validate_sdkconfig(self.path)
        self.assertIn("CONFIG_OPENTHREAD_BR_START_WEB: expected disabled, got y", failures)

    def test_fault_injection_requires_explicit_private_mode(self):
        self.write_valid_config()
        self.path.write_text(self.path.read_text(encoding="utf-8") +
                             "CONFIG_ESP_BR_DONGLE_M_RCP_FAULT_INJECTION=y\n", encoding="utf-8")
        self.assertIn("CONFIG_ESP_BR_DONGLE_M_RCP_FAULT_INJECTION: expected disabled, got y",
                      VALIDATOR.validate_sdkconfig(self.path))
        self.assertEqual(VALIDATOR.validate_sdkconfig(self.path, fault_injection=True), [])


if __name__ == "__main__":
    unittest.main()
