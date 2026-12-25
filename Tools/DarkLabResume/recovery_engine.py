#!/usr/bin/env python3
"""Evidence-based failure analysis and bounded recovery for DarkLab units.

This module deliberately performs only conservative, pre-approved repairs.
Unknown or destructive failures are recorded and returned to the caller.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Sequence

from resume_manager import ResumeStore
from manual_fallback import ManualRecoveryGate


RULES = [
    {
        "id": "transient-network",
        "patterns": [
            r"connection reset",
            r"connection timed out",
            r"temporary failure in name resolution",
            r"tls handshake timeout",
            r"502 bad gateway",
            r"503 service unavailable",
            r"504 gateway timeout",
        ],
        "cause": "Transient network or remote-service failure",
        "repair": "bounded_retry",
        "confidence": 0.96,
    },
    {
        "id": "repairable-input-token",
        "patterns": [r"darklab_fixable:\s*regenerate-token"],
        "cause": "A required generated input token is missing and has an explicitly registered safe repair",
        "repair": "registered_repair",
        "confidence": 0.99,
    },
    {
        "id": "disk-full",
        "patterns": [r"no space left on device", r"not enough space on the disk"],
        "cause": "Runner storage is exhausted",
        "repair": "manual_or_storage_policy",
        "confidence": 0.99,
    },
    {
        "id": "permission-denied",
        "patterns": [r"permission denied", r"operation not permitted"],
        "cause": "Filesystem permission or ownership mismatch",
        "repair": "manual_permission_review",
        "confidence": 0.88,
    },
    {
        "id": "missing-input",
        "patterns": [r"no such file or directory", r"file not found", r"cannot find the path"],
        "cause": "Required input or tool path is missing",
        "repair": "manual_dependency_review",
        "confidence": 0.82,
    },
    {
        "id": "compiler-diagnostic",
        "patterns": [r"fatal error:", r":\d+:\d+:\s*error:", r"undefined reference"],
        "cause": "Compiler or linker diagnostic",
        "repair": "source_diagnostic_required",
        "confidence": 0.90,
    },
]


def digest_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()


class ErrorAnalyzer:
    """Classify logs using explicit signatures; unknown errors stay unknown."""

    @staticmethod
    def analyze(log_text: str, exit_code: int) -> dict:
        normalized = log_text[-200_000:].lower()
        matches = []
        for rule in RULES:
            hit = [p for p in rule["patterns"] if re.search(p, normalized, re.I)]
            if hit:
                matches.append({
                    "rule_id": rule["id"],
                    "cause": rule["cause"],
                    "repair": rule["repair"],
                    "confidence": rule["confidence"],
                    "evidence": hit,
                })
        matches.sort(key=lambda item: item["confidence"], reverse=True)
        if not matches:
            return {
                "classification": "unknown",
                "cause": "No supported root-cause signature found",
                "repair": "diagnose_only",
                "confidence": 0.0,
                "evidence": [],
                "exit_code": exit_code,
            }
        best = matches[0]
        return {
            "classification": best["rule_id"],
            "cause": best["cause"],
            "repair": best["repair"],
            "confidence": best["confidence"],
            "evidence": best["evidence"],
            "exit_code": exit_code,
            "other_matches": matches[1:],
        }


class RecoveryOrchestrator:
    """Run one registered unit, retry only known transient failures, then checkpoint."""

    def __init__(self, store: ResumeStore, log_dir: Path,
                 max_retries: int = 3, retry_base_seconds: float = 2.0,
                 repair_handlers: dict[str, Callable[[dict], None]] | None = None):
        if max_retries < 0 or max_retries > 5:
            raise ValueError("max_retries must be between 0 and 5")
        self.store = store
        self.log_dir = log_dir.resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.max_retries = max_retries
        self.retry_base_seconds = max(0.1, retry_base_seconds)
        self.repair_handlers = dict(repair_handlers or {})
        self._create_history()

    def _create_history(self) -> None:
        self.store.db.executescript("""
        CREATE TABLE IF NOT EXISTS recovery_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            task TEXT NOT NULL,
            unit TEXT NOT NULL,
            attempt INTEGER NOT NULL,
            exit_code INTEGER NOT NULL,
            classification TEXT NOT NULL,
            cause TEXT NOT NULL,
            confidence REAL NOT NULL,
            log_path TEXT NOT NULL,
            log_sha256 TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS recovery_attempts (
            attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            task TEXT NOT NULL,
            unit TEXT NOT NULL,
            repair_key TEXT NOT NULL,
            outcome TEXT NOT NULL,
            details TEXT NOT NULL,
            created_at REAL NOT NULL,
            UNIQUE(run_id, task, unit, repair_key)
        );
        """)
        self.store.db.commit()

    def _record(self, run_id: str, task: str, unit: str, attempt: int,
                exit_code: int, diagnosis: dict, log_path: Path) -> None:
        log_hash, _ = self._hash_file(log_path)
        with self.store.db:
            self.store.db.execute(
                """INSERT INTO recovery_events
                   (run_id,task,unit,attempt,exit_code,classification,cause,
                    confidence,log_path,log_sha256,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id, task, unit, attempt, exit_code,
                 diagnosis["classification"], diagnosis["cause"],
                 diagnosis["confidence"], str(log_path), log_hash, time.time()),
            )

    @staticmethod
    def _hash_file(path: Path) -> tuple[str, int]:
        h = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                h.update(block)
                size += len(block)
        return h.hexdigest(), size

    @staticmethod
    def _safe_component(value: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
        return (cleaned[:72] or "unit")

    def _run_command(self, argv: Sequence[str], cwd: Path, env: dict | None,
                     log_path: Path) -> int:
        if not argv or any(not isinstance(arg, str) for arg in argv):
            raise ValueError("Command must be a non-empty argument list")
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            process = subprocess.Popen(
                list(argv), cwd=str(cwd), env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                sys.stdout.write(line)
                sys.stdout.flush()
                log.write(line)
                log.flush()
            return process.wait()

    def _already_attempted(self, run_id: str, task: str, unit: str,
                           repair_key: str) -> bool:
        return self.store.db.execute(
            """SELECT 1 FROM recovery_attempts
               WHERE run_id=? AND task=? AND unit=? AND repair_key=?""",
            (run_id, task, unit, repair_key),
        ).fetchone() is not None

    def _record_attempt(self, run_id: str, task: str, unit: str,
                        repair_key: str, outcome: str, details: dict) -> None:
        with self.store.db:
            self.store.db.execute(
                """INSERT OR IGNORE INTO recovery_attempts
                   (run_id,task,unit,repair_key,outcome,details,created_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (run_id, task, unit, repair_key, outcome,
                 json.dumps(details, sort_keys=True), time.time()),
            )

    def execute(self, *, run_id: str, task: str, unit: str, ordinal: int,
                input_hash: str, argv: Sequence[str], cwd: Path,
                outputs: Sequence[str], env: dict | None = None,
                failed_revision: str = "unknown") -> dict:
        """Return complete/skip_completed or a diagnosed failure without hiding it."""
        gate = ManualRecoveryGate(self.store)
        gate_state = gate.get(run_id, task, unit)
        if gate_state and gate_state["state"] == ManualRecoveryGate.REQUIRED:
            return {"status": "manual_repair_required",
                    "message": "Please repair manually",
                    "diagnosis": gate_state["diagnosis"]}
        should_run = self.store.begin(run_id, task, unit, ordinal, input_hash)
        if not should_run:
            # A verified checkpoint may be reused, but skipping it is not proof
            # that a submitted manual repair was executed. Only the successful
            # command-and-checkpoint path below may release the manual gate.
            return {"status": "skip_completed", "attempts": 0}

        last_diagnosis = None
        repair_count = 0
        for attempt in range(self.max_retries + 1):
            log_name = "-".join(self._safe_component(value) for value in (run_id, task, unit))
            log_path = self.log_dir / f"{log_name}-attempt-{attempt + 1}.log"
            try:
                exit_code = self._run_command(argv, cwd.resolve(), env, log_path)
            except OSError as exc:
                log_path.write_text(
                    f"Unable to start command: {type(exc).__name__}: {exc}\\n",
                    encoding="utf-8",
                )
                exit_code = 127
            if exit_code == 0:
                try:
                    self.store.checkpoint(run_id, task, unit, list(outputs))
                except Exception as exc:
                    with log_path.open("a", encoding="utf-8", errors="replace") as log:
                        log.write(
                            f"\\nCommand exited successfully but checkpoint validation failed: "
                            f"{type(exc).__name__}: {exc}\\n"
                        )
                    diagnosis = {
                        "classification": "checkpoint-validation",
                        "cause": "Command succeeded but its declared outputs could not be checkpointed",
                        "repair": "diagnose_only",
                        "confidence": 1.0,
                        "evidence": [str(exc)],
                        "exit_code": 0,
                    }
                    self._record(run_id, task, unit, attempt + 1, 0, diagnosis, log_path)
                    last_diagnosis = diagnosis
                    break
                if gate_state and gate_state["state"] == ManualRecoveryGate.SUBMITTED:
                    gate.mark_resumed(run_id, task, unit)
                return {"status": "complete", "attempts": attempt + 1,
                        "repairs": repair_count}

            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            diagnosis = ErrorAnalyzer.analyze(log_text, exit_code)
            self._record(run_id, task, unit, attempt + 1, exit_code, diagnosis, log_path)
            last_diagnosis = diagnosis

            if diagnosis["repair"] == "registered_repair":
                handler = self.repair_handlers.get(diagnosis["classification"])
                if handler is None or attempt >= self.max_retries:
                    break
                repair_key = digest_text(
                    f"{diagnosis['classification']}|{input_hash}|{' '.join(argv)}|registered-repair"
                )
                if self._already_attempted(run_id, task, unit, repair_key):
                    break
                context = {
                    "run_id": run_id, "task": task, "unit": unit,
                    "workspace": cwd.resolve(), "outputs": list(outputs),
                    "diagnosis": diagnosis, "log_path": log_path,
                }
                try:
                    handler(context)
                except Exception as exc:
                    self._record_attempt(
                        run_id, task, unit, repair_key, "repair_failed",
                        {"reason": diagnosis["cause"], "error": f"{type(exc).__name__}: {exc}"},
                    )
                    with log_path.open("a", encoding="utf-8", errors="replace") as log:
                        log.write(f"\nRegistered repair failed: {type(exc).__name__}: {exc}\n")
                    break
                self._record_attempt(
                    run_id, task, unit, repair_key, "repair_applied",
                    {"reason": diagnosis["cause"], "handler": diagnosis["classification"]},
                )
                repair_count += 1
                continue

            if diagnosis["repair"] != "bounded_retry":
                break
            repair_key = digest_text(
                f"{diagnosis['classification']}|{input_hash}|{' '.join(argv)}|retry-{attempt + 1}"
            )
            if self._already_attempted(run_id, task, unit, repair_key):
                break
            self._record_attempt(
                run_id, task, unit, repair_key, "retry_scheduled",
                {"reason": diagnosis["cause"], "attempt": attempt + 1},
            )
            if attempt >= self.max_retries:
                break
            delay = min(30.0, self.retry_base_seconds * (2 ** attempt))
            time.sleep(delay)

        error = json.dumps(last_diagnosis or {"cause": "Command failed"}, sort_keys=True)
        self.store.fail(run_id, task, unit, error)
        gate = ManualRecoveryGate(self.store)
        gate.require_manual_repair(
            run_id, task, unit, failed_revision,
            last_diagnosis or {"classification": "unknown", "cause": "Command failed"},
        )
        return {
            "status": "manual_repair_required",
            "message": "Please repair manually",
            "attempts": min(self.max_retries + 1, attempt + 1),
            "diagnosis": last_diagnosis,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="DarkLab recovery-aware unit runner")
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--log-dir", type=Path, default=Path(".darklab-resume/logs"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--ordinal", type=int, required=True)
    parser.add_argument("--input-hash", required=True)
    parser.add_argument("--output", action="append", required=True)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--failed-revision", default=os.environ.get("GITHUB_SHA", "unknown"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    argv = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not argv:
        parser.error("provide a command after --")

    store = ResumeStore(args.state_dir, args.workspace)
    try:
        runner = RecoveryOrchestrator(store, args.log_dir, args.max_retries)
        result = runner.execute(
            run_id=args.run_id, task=args.task, unit=args.unit,
            ordinal=args.ordinal, input_hash=args.input_hash, argv=argv,
            cwd=args.workspace, outputs=args.output, failed_revision=args.failed_revision,
        )
        print(json.dumps(result, indent=2))
        return 0 if result["status"] in ("complete", "skip_completed") else 1
    finally:
        store.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
