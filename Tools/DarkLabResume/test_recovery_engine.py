"""Small isolated tests for the resume/recovery integration.

Run manually with:
  python3 -m unittest discover -s Tools/DarkLabResume -p 'test_*.py'
These tests never invoke Unreal, Gradle, GitHub Actions, or project build steps.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from resume_manager import ResumeStore
from recovery_engine import ErrorAnalyzer, RecoveryOrchestrator
from manual_fallback import ManualRecoveryGate


class RecoveryIntegrationTests(unittest.TestCase):
    def test_transient_failure_retries_same_unit_and_then_checkpoints(self):
        with tempfile.TemporaryDirectory(prefix="darklab-recovery-test-") as temp:
            root = Path(temp)
            workspace = root / "workspace"
            state = root / "state"
            logs = root / "logs"
            workspace.mkdir()
            store = ResumeStore(state, workspace)
            try:
                store.register_run("test-run", "pipeline-fingerprint")
                output = workspace / "unit-output.txt"
                marker = workspace / "first-attempt.marker"
                script = (
                    "from pathlib import Path; "
                    "marker=Path('first-attempt.marker'); "
                    "output=Path('unit-output.txt'); "
                    "first=not marker.exists(); "
                    "marker.write_text('seen'); "
                    "print('connection reset' if first else 'recovered'); "
                    "output.write_text('verified output') if not first else None; "
                    "raise SystemExit(7 if first else 0)"
                )
                runner = RecoveryOrchestrator(store, logs, max_retries=2, retry_base_seconds=0.01)
                result = runner.execute(
                    run_id="test-run", task="demo", unit="unit-1", ordinal=1,
                    input_hash="unit-input-fingerprint",
                    argv=[sys.executable, "-c", script], cwd=workspace,
                    outputs=["unit-output.txt"],
                )
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["attempts"], 2)
                self.assertTrue(output.is_file())
                self.assertEqual(store.get_unit("test-run", "demo", "unit-1")["status"], "complete")

                second = runner.execute(
                    run_id="test-run", task="demo", unit="unit-1", ordinal=1,
                    input_hash="unit-input-fingerprint",
                    argv=[sys.executable, "-c", "raise SystemExit(99)"],
                    cwd=workspace, outputs=["unit-output.txt"],
                )
                self.assertEqual(second["status"], "skip_completed")
                self.assertEqual(second["attempts"], 0)
            finally:
                store.db.close()

    def test_unknown_error_is_not_automatically_repaired(self):
        result = ErrorAnalyzer.analyze("unrecognized fatal condition", 9)
        self.assertEqual(result["classification"], "unknown")
        self.assertEqual(result["repair"], "diagnose_only")
        self.assertEqual(result["confidence"], 0.0)

    def test_completed_unit_cannot_be_marked_failed(self):
        with tempfile.TemporaryDirectory(prefix="darklab-resume-guard-") as temp:
            root = Path(temp)
            workspace = root / "workspace"
            workspace.mkdir()
            output = workspace / "done.txt"
            output.write_text("done")
            store = ResumeStore(root / "state", workspace)
            try:
                store.register_run("guard-run", "pipeline")
                self.assertTrue(store.begin("guard-run", "task", "unit", 1, "input"))
                store.checkpoint("guard-run", "task", "unit", ["done.txt"])
                with self.assertRaises(RuntimeError):
                    store.fail("guard-run", "task", "unit", "late failure")
                self.assertEqual(store.get_unit("guard-run", "task", "unit")["status"], "complete")
            finally:
                store.db.close()

    def test_unrecoverable_failure_requires_manual_repair_then_resumes_same_unit(self):
        with tempfile.TemporaryDirectory(prefix="darklab-manual-integration-") as temp:
            root = Path(temp)
            workspace = root / "workspace"
            workspace.mkdir()
            store = ResumeStore(root / "state", workspace)
            try:
                store.register_run("manual-integration", "pipeline")
                runner = RecoveryOrchestrator(store, root / "logs", max_retries=0)
                failed = runner.execute(
                    run_id="manual-integration", task="cook", unit="unit-7",
                    ordinal=7, input_hash="before-fix",
                    argv=[sys.executable, "-c", "print('unclassified failure'); raise SystemExit(9)"],
                    cwd=workspace, outputs=["unit-7.out"], failed_revision="failed-sha",
                )
                self.assertEqual(failed["status"], "manual_repair_required")
                self.assertEqual(failed["message"], "Please repair manually")
                gate = ManualRecoveryGate(store)
                self.assertEqual(gate.get("manual-integration", "cook", "unit-7")["state"],
                                 ManualRecoveryGate.REQUIRED)

                blocked = runner.execute(
                    run_id="manual-integration", task="cook", unit="unit-7",
                    ordinal=7, input_hash="before-fix",
                    argv=[sys.executable, "-c", "raise SystemExit(0)"],
                    cwd=workspace, outputs=["unit-7.out"],
                )
                self.assertEqual(blocked["status"], "manual_repair_required")

                gate.submit_repair("manual-integration", "cook", "unit-7", "repair-sha")
                success_script = "from pathlib import Path; Path('unit-7.out').write_text('fixed')"
                resumed = runner.execute(
                    run_id="manual-integration", task="cook", unit="unit-7",
                    ordinal=7, input_hash="after-fix",
                    argv=[sys.executable, "-c", success_script],
                    cwd=workspace, outputs=["unit-7.out"],
                    failed_revision="repair-sha",
                )
                self.assertEqual(resumed["status"], "complete")
                self.assertEqual(gate.get("manual-integration", "cook", "unit-7")["state"],
                                 ManualRecoveryGate.RESUMED)
            finally:
                store.db.close()


if __name__ == "__main__":
    unittest.main()
