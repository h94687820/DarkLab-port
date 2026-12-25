#!/usr/bin/env python3
"""Durable last-resort manual-repair gate sharing ResumeStore's SQLite database."""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
from resume_manager import ResumeStore

class ManualRecoveryGate:
    REQUIRED = "MANUAL_REPAIR_REQUIRED"
    SUBMITTED = "REPAIR_SUBMITTED"
    RESUMED = "RESUMED"

    def __init__(self, store: ResumeStore):
        self.store = store
        self.store.db.executescript("""
        CREATE TABLE IF NOT EXISTS manual_recovery (
            run_id TEXT NOT NULL, task TEXT NOT NULL, unit TEXT NOT NULL,
            state TEXT NOT NULL, failed_revision TEXT NOT NULL,
            repair_revision TEXT, diagnosis_json TEXT NOT NULL,
            created_at REAL NOT NULL, updated_at REAL NOT NULL,
            PRIMARY KEY (run_id, task, unit));
        """)
        self.store.db.commit()

    def require_manual_repair(self, run_id, task, unit, failed_revision, diagnosis):
        if not all((run_id, task, unit, failed_revision)):
            raise ValueError("run, task, unit and failed_revision are required")
        now = time.time()
        with self.store.db:
            self.store.db.execute("""
                INSERT INTO manual_recovery
                (run_id,task,unit,state,failed_revision,diagnosis_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(run_id,task,unit) DO UPDATE SET
                state=excluded.state, failed_revision=excluded.failed_revision,
                repair_revision=NULL, diagnosis_json=excluded.diagnosis_json,
                updated_at=excluded.updated_at
            """, (run_id, task, unit, self.REQUIRED, failed_revision,
                  json.dumps(diagnosis, sort_keys=True), now, now))
        return self.get(run_id, task, unit)

    def submit_repair(self, run_id, task, unit, repair_revision):
        row = self.get(run_id, task, unit)
        if not row or row["state"] != self.REQUIRED:
            raise RuntimeError("No manual repair is waiting for this unit")
        if not repair_revision or repair_revision == row["failed_revision"]:
            raise RuntimeError("Repair revision must differ from the failed revision")
        with self.store.db:
            self.store.db.execute("""
                UPDATE manual_recovery SET state=?,repair_revision=?,updated_at=?
                WHERE run_id=? AND task=? AND unit=? AND state=?
            """, (self.SUBMITTED, repair_revision, time.time(),
                  run_id, task, unit, self.REQUIRED))
        return self.get(run_id, task, unit)

    def mark_resumed(self, run_id, task, unit):
        row = self.get(run_id, task, unit)
        if not row or row["state"] != self.SUBMITTED:
            raise RuntimeError("A repair candidate must be submitted before resuming")
        unit_state = self.store.get_unit(run_id, task, unit)
        if not unit_state or unit_state["status"] != "complete":
            raise RuntimeError("The failed unit must pass execution and output checkpointing first")
        with self.store.db:
            self.store.db.execute("""
                UPDATE manual_recovery SET state=?,updated_at=?
                WHERE run_id=? AND task=? AND unit=? AND state=?
            """, (self.RESUMED, time.time(), run_id, task, unit, self.SUBMITTED))
        return self.get(run_id, task, unit)

    def get(self, run_id, task, unit):
        row = self.store.db.execute("""
            SELECT run_id,task,unit,state,failed_revision,repair_revision,
                   diagnosis_json,created_at,updated_at
            FROM manual_recovery WHERE run_id=? AND task=? AND unit=?
        """, (run_id, task, unit)).fetchone()
        if not row: return None
        result = dict(row)
        result["diagnosis"] = json.loads(result.pop("diagnosis_json"))
        return result

def main():
    parser = argparse.ArgumentParser(description="DarkLab manual recovery gate")
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("require", "submit-repair", "mark-resumed", "status"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--run-id", required=True)
        cmd.add_argument("--task", required=True)
        cmd.add_argument("--unit", required=True)
        if name == "require":
            cmd.add_argument("--failed-revision", required=True)
            cmd.add_argument("--diagnosis-json", required=True)
        if name == "submit-repair":
            cmd.add_argument("--repair-revision", required=True)
    args = parser.parse_args()
    store = ResumeStore(args.state_dir, args.workspace)
    try:
        gate = ManualRecoveryGate(store)
        if args.command == "require":
            result = gate.require_manual_repair(args.run_id,args.task,args.unit,
                args.failed_revision,json.loads(args.diagnosis_json))
        elif args.command == "submit-repair":
            result = gate.submit_repair(args.run_id,args.task,args.unit,args.repair_revision)
        elif args.command == "mark-resumed":
            result = gate.mark_resumed(args.run_id,args.task,args.unit)
        else:
            result = gate.get(args.run_id,args.task,args.unit)
        print(json.dumps(result, indent=2))
        return 0
    finally:
        store.db.close()

if __name__ == "__main__":
    raise SystemExit(main())
