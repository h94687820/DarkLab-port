"""Isolated tests for the last-resort manual recovery gate."""
import tempfile, unittest
from pathlib import Path
from resume_manager import ResumeStore
from manual_fallback import ManualRecoveryGate

class ManualFallbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="darklab-manual-gate-")
        root = Path(self.temp.name)
        self.workspace = root / "workspace"
        self.workspace.mkdir()
        self.store = ResumeStore(root / "state", self.workspace)
        self.store.register_run("manual-test", "pipeline-fingerprint")
        self.gate = ManualRecoveryGate(self.store)

    def tearDown(self):
        self.store.db.close()
        self.temp.cleanup()

    def test_manual_repair_requires_new_revision_and_successful_unit(self):
        self.store.begin("manual-test","cook","unit-7",7,"input-v1")
        self.store.fail("manual-test","cook","unit-7","simulated unrecoverable error")
        pending = self.gate.require_manual_repair("manual-test","cook","unit-7",
            "failed-sha", {"classification":"unknown","message":"simulated"})
        self.assertEqual(pending["state"], ManualRecoveryGate.REQUIRED)
        with self.assertRaises(RuntimeError):
            self.gate.submit_repair("manual-test","cook","unit-7","failed-sha")
        self.gate.submit_repair("manual-test","cook","unit-7","repair-sha")
        with self.assertRaises(RuntimeError):
            self.gate.mark_resumed("manual-test","cook","unit-7")
        (self.workspace / "unit-7.out").write_text("verified after manual fix")
        self.store.begin("manual-test","cook","unit-7",7,"input-v1")
        self.store.checkpoint("manual-test","cook","unit-7",["unit-7.out"])
        resumed = self.gate.mark_resumed("manual-test","cook","unit-7")
        self.assertEqual(resumed["state"], ManualRecoveryGate.RESUMED)

    def test_missing_gate_cannot_be_resumed(self):
        with self.assertRaises(RuntimeError):
            self.gate.mark_resumed("manual-test","cook","missing")

if __name__ == "__main__":
    unittest.main()
