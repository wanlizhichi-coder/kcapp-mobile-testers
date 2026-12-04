import re
import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "agent-testers.yml"


class AndroidEmulatorOptionsTests(unittest.TestCase):
    def test_swiftshader_disables_vulkan_to_avoid_api34_host_oom(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        m = re.search(r"^\s*emulator-options:\s*(.+)$", text, re.MULTILINE)
        self.assertIsNotNone(m, "missing emulator-options in agent-testers.yml")
        opts = m.group(1).strip()
        self.assertIn("-gpu swiftshader_indirect", opts)
        self.assertIn("-feature -Vulkan", opts)
        self.assertIn("-camera-back none", opts)
        self.assertIn("-camera-front none", opts)
        self.assertIn("-dns-server 127.0.0.1", opts)
        self.assertIn("-no-window", opts)
        self.assertIn("-no-snapshot", opts)


if __name__ == "__main__":
    unittest.main()
