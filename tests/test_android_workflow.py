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

    def test_advanced_features_ini_disables_vulkan_before_emulator(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        cfg_pos = text.find("Configure emulator graphics features")
        emu_pos = text.find("uses: reactivecircus/android-emulator-runner@v2")
        self.assertGreater(cfg_pos, 0, "missing Configure emulator graphics features step")
        self.assertGreater(emu_pos, cfg_pos, "advancedFeatures.ini must be written before emulator starts")
        self.assertIn("Vulkan = off", text)
        self.assertIn("GLDirectMem = on", text)
        self.assertIn("advancedFeatures.ini", text)

    def test_emulator_exit_diagnostics_runs_always_without_leaking_app_data(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        diag_pos = text.find("name: Emulator exit diagnostics")
        self.assertGreater(diag_pos, 0, "missing Emulator exit diagnostics step")
        block = text[diag_pos : diag_pos + 600]
        self.assertIn("if: always()", block)
        self.assertNotIn("results/", block)
        self.assertNotIn("logcat", block)


if __name__ == "__main__":
    unittest.main()
