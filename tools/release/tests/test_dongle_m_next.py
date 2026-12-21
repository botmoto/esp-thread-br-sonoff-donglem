import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dongle_m_next as stack


class NextBuildTests(unittest.TestCase):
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
