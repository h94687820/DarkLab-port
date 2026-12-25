#!/usr/bin/env python3
"""Two-phase synthetic checkpoint test for DarkLab recovery."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from resume_manager import ResumeStore
from recovery_engine import RecoveryOrchestrator
from manual_fallback import ManualRecoveryGate
TASK = "synthetic"
FINGERPRINT = "darklab-recovery-e2e-v1"
def command_for(unit: int, output: str, fail: bool = False) -> list[str]:
    code = ("print('synthetic unknown failure'); raise SystemExit(73)" if fail else
        "from pathlib import Path; Path(" + repr(output) + ").write_text(" +
        repr(f"verified unit {unit}\n") + "); print(" + repr(f"completed synthetic unit {unit}") + ")")
    return [sys.executable, "-c", code]
def prepare(root: Path, run_id: str, failed_revision: str) -> None:
    state, workspace, logs = root / "state", root / "workspace", root / "logs"
    workspace.mkdir(parents=True, exist_ok=True)
    store = ResumeStore(state, workspace)
    try:
        store.register_run(run_id, FINGERPRINT)
        runner = RecoveryOrchestrator(store, logs, max_retries=0)
        for n in range(1, 7):
            name = f"unit-{n:02d}.out"
            result = runner.execute(run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1", argv=command_for(n, name), cwd=workspace,
                outputs=[name], failed_revision=failed_revision)
            if result["status"] != "complete": raise RuntimeError(f"Unit {n} failed: {result}")
        failed = runner.execute(run_id=run_id, task=TASK, unit="unit-07", ordinal=7,
            input_hash="input-7-before-repair", argv=command_for(7, "unit-07.out", True),
            cwd=workspace, outputs=["unit-07.out"], failed_revision=failed_revision)
        if failed.get("status") != "manual_repair_required":
            raise RuntimeError(f"Expected manual fallback, got: {failed}")
        gate = ManualRecoveryGate(store).get(run_id, TASK, "unit-07")
        if not gate or gate["state"] != ManualRecoveryGate.REQUIRED:
            raise RuntimeError("Manual fallback state was not persisted")
        manifest = store.seal(run_id)
        (root / "pending.json").write_text(json.dumps({
            "run_id": run_id, "task": TASK, "unit": "unit-07",
            "failed_revision": failed_revision, "state": gate["state"],
            "completed_units": manifest["completed_units"], "message": "Please repair manually"
        }, indent=2), encoding="utf-8")
        print("Please repair manually")
        print("PREPARE_RESULT=MANUAL_GATE_AND_CHECKPOINT_SAVED")
        print(f"COMPLETED_BEFORE_FAILURE={manifest['completed_units']}")
    finally: store.db.close()
def continue_run(root: Path, repair_revision: str, source_run_id: str | None = None) -> None:
    state, workspace, logs = root / "state", root / "workspace", root / "logs"
    pending = json.loads((root / "pending.json").read_text(encoding="utf-8"))
    run_id = pending["run_id"]
    if source_run_id and run_id != f"e2e-{source_run_id}":
        raise RuntimeError("Checkpoint artifact run ID does not match the requested source workflow run")
    store = ResumeStore(state, workspace)
    try:
        verified = store.verify_import(run_id, TASK)
        if verified != 6: raise RuntimeError(f"Expected six restored outputs, got {verified}")
        gate = ManualRecoveryGate(store)
        gate.submit_repair(run_id, TASK, "unit-07", repair_revision)
        runner = RecoveryOrchestrator(store, logs, max_retries=0)
        for n in range(1, 7):
            name = f"unit-{n:02d}.out"
            result = runner.execute(run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1", argv=[sys.executable, "-c", "raise SystemExit(99)"],
                cwd=workspace, outputs=[name], failed_revision=repair_revision)
            if result["status"] != "skip_completed":
                raise RuntimeError(f"Completed unit {n} was not skipped: {result}")
        result = runner.execute(run_id=run_id, task=TASK, unit="unit-07", ordinal=7,
            input_hash="input-7-after-repair", argv=command_for(7, "unit-07.out"),
            cwd=workspace, outputs=["unit-07.out"], failed_revision=repair_revision)
        if result["status"] != "complete": raise RuntimeError(f"Unit 7 failed to resume: {result}")
        if gate.get(run_id, TASK, "unit-07")["state"] != ManualRecoveryGate.RESUMED:
            raise RuntimeError("Manual gate did not release after checkpoint")
        for n in range(8, 11):
            name = f"unit-{n:02d}.out"
            result = runner.execute(run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1", argv=command_for(n, name), cwd=workspace,
                outputs=[name], failed_revision=repair_revision)
            if result["status"] != "complete": raise RuntimeError(f"Unit {n} failed: {result}")
        checked, complete = store.verify(run_id)
        manifest = store.seal(run_id)
        if complete != 10 or manifest["completed_units"] != 10 or checked != 10:
            raise RuntimeError(f"Final checkpoint incomplete: units={complete}, files={checked}")
        print("CONTINUATION_RESULT=PASS")
        print("UNITS_1_TO_6=SKIPPED_AND_VERIFIED")
        print("UNIT_7=REPAIRED_AND_RECHECKPOINTED")
        print("UNITS_8_TO_10=COMPLETED")
        print("FINAL_COMPLETED_UNITS=10")
    finally: store.db.close()
def auto_recovery(root: Path) -> None:
    state, workspace, logs = root / "state", root / "workspace", root / "logs"
    workspace.mkdir(parents=True, exist_ok=True)
    store = ResumeStore(state, workspace)
    run_id = "darklab-auto-recovery-e2e"
    try:
        store.register_run(run_id, FINGERPRINT)
        for n in range(1, 7):
            name = f"unit-{n:02d}.out"
            result = RecoveryOrchestrator(store, logs, max_retries=0).execute(
                run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1", argv=command_for(n, name),
                cwd=workspace, outputs=[name],
            )
            if result["status"] != "complete":
                raise RuntimeError(f"Initial unit {n} failed: {result}")

        unit7_script = (
            "from pathlib import Path; "
            "token=Path('unit-07-repair-token'); "
            "output=Path('unit-07.out'); "
            "print('DARKLAB_FIXABLE: regenerate-token') if not token.exists() else print('repaired'); "
            "output.write_text('verified unit 7 after automatic repair') if token.exists() else None; "
            "raise SystemExit(0 if token.exists() else 17)"
        )

        def repair_unit7(context):
            if context["unit"] != "unit-07":
                raise RuntimeError("Unexpected unit passed to unit-7 repair handler")
            (context["workspace"] / "unit-07-repair-token").write_text(
                "created by registered automatic repair handler", encoding="utf-8"
            )

        runner = RecoveryOrchestrator(
            store, logs, max_retries=1, retry_base_seconds=0.01,
            repair_handlers={"repairable-input-token": repair_unit7},
        )
        repaired = runner.execute(
            run_id=run_id, task=TASK, unit="unit-07", ordinal=7,
            input_hash="input-7-v1", argv=[sys.executable, "-c", unit7_script],
            cwd=workspace, outputs=["unit-07.out"],
        )
        if repaired["status"] != "complete" or repaired.get("repairs") != 1:
            raise RuntimeError(f"Automatic repair of unit 7 did not complete: {repaired}")

        for n in range(8, 11):
            name = f"unit-{n:02d}.out"
            result = runner.execute(
                run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1", argv=command_for(n, name),
                cwd=workspace, outputs=[name],
            )
            if result["status"] != "complete":
                raise RuntimeError(f"Unit {n} failed: {result}")

        for n in range(1, 7):
            name = f"unit-{n:02d}.out"
            result = runner.execute(
                run_id=run_id, task=TASK, unit=f"unit-{n:02d}", ordinal=n,
                input_hash=f"input-{n}-v1",
                argv=[sys.executable, "-c", "raise SystemExit(99)"],
                cwd=workspace, outputs=[name],
            )
            if result["status"] != "skip_completed":
                raise RuntimeError(f"Completed unit {n} was not skipped: {result}")

        checked, complete = store.verify(run_id)
        manifest = store.seal(run_id)
        if complete != 10 or checked != 10 or manifest["completed_units"] != 10:
            raise RuntimeError(
                f"Final auto-recovery checkpoint incomplete: units={complete}, files={checked}"
            )
        print("AUTO_RECOVERY_RESULT=PASS")
        print("UNITS_1_TO_6=COMPLETED_AND_SKIPPED_ON_REENTRY")
        print("UNIT_7=AUTOMATICALLY_REPAIRED_AND_RECHECKPOINTED")
        print("UNITS_8_TO_10=COMPLETED")
        print("FINAL_COMPLETED_UNITS=10")
    finally:
        store.db.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("phase", choices=("prepare","continue","auto"))
    p.add_argument("--root", type=Path, default=Path("darklab-recovery-checkpoint-demo"))
    p.add_argument("--run-id", default="darklab-e2e-run")
    p.add_argument("--failed-revision", default="synthetic-before-repair")
    p.add_argument("--repair-revision", default="synthetic-after-repair")
    p.add_argument("--source-run-id")
    a=p.parse_args()
    if a.phase=="prepare": prepare(a.root.resolve(),a.run_id,a.failed_revision)
    elif a.phase=="continue": continue_run(a.root.resolve(),a.repair_revision,a.source_run_id)
    else: auto_recovery(a.root.resolve())
if __name__=="__main__": main()
