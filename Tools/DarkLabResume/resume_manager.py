#!/usr/bin/env python3
"""Durable, content-addressed checkpoint store for DarkLab build units.

This module records only verified outputs. A task adapter must call progress()
with a genuine tool-supported resume token; a percentage alone is not resumable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

SCHEMA_VERSION = 1
CHUNK_SIZE = 8 * 1024 * 1024


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            block = stream.read(CHUNK_SIZE)
            if not block:
                break
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class ResumeStore:
    def __init__(self, state_dir: Path, workspace: Path):
        self.state_dir = state_dir.resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = workspace.resolve()
        self.db_path = self.state_dir / "resume.sqlite3"
        self.db = sqlite3.connect(self.db_path, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=60000")
        self._schema()

    def _schema(self) -> None:
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS units (
            run_id TEXT NOT NULL,
            task TEXT NOT NULL,
            unit TEXT NOT NULL,
            ordinal INTEGER NOT NULL,
            input_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            progress REAL NOT NULL DEFAULT 0,
            resume_state TEXT,
            outputs_json TEXT NOT NULL DEFAULT '[]',
            error TEXT,
            verified_at REAL,
            updated_at REAL NOT NULL,
            PRIMARY KEY (run_id, task, unit),
            FOREIGN KEY (run_id) REFERENCES runs(run_id)
        );
        CREATE INDEX IF NOT EXISTS units_order
            ON units(run_id, task, ordinal);
        """)
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(units)")}
        if "verified_at" not in columns:
            self.db.execute("ALTER TABLE units ADD COLUMN verified_at REAL")
        current = self.db.execute(
            "SELECT value FROM metadata WHERE key='schema_version'"
        ).fetchone()
        if current and int(current["value"]) != SCHEMA_VERSION:
            raise RuntimeError("Unsupported resume database schema version")
        self.db.execute(
            "INSERT OR IGNORE INTO metadata(key,value) VALUES('schema_version',?)",
            (str(SCHEMA_VERSION),),
        )
        self.db.commit()

    def register_run(self, run_id: str, fingerprint: str) -> None:
        with self.db:
            row = self.db.execute(
                "SELECT fingerprint FROM runs WHERE run_id=?", (run_id,)
            ).fetchone()
            if row and row["fingerprint"] != fingerprint:
                raise RuntimeError("Run fingerprint mismatch; refusing stale checkpoints")
            self.db.execute(
                "INSERT OR IGNORE INTO runs VALUES(?,?,?)",
                (run_id, fingerprint, time.time()),
            )

    def begin(self, run_id: str, task: str, unit: str, ordinal: int,
              input_hash: str) -> bool:
        row = self.db.execute(
            "SELECT input_hash,status,outputs_json,verified_at FROM units WHERE run_id=? AND task=? AND unit=?",
            (run_id, task, unit),
        ).fetchone()
        if row and row["input_hash"] != input_hash and row["status"] == "complete":
            raise RuntimeError("Completed unit inputs changed; refusing to reuse its checkpoint")
        if row and row["input_hash"] != input_hash and row["status"] not in ("failed",):
            raise RuntimeError("Active unit inputs changed; refusing unsafe continuation")
        if row and row["status"] == "complete":
            records = json.loads(row["outputs_json"])
            if not records:
                raise RuntimeError("Completed unit has no declared outputs")
            metadata_matches = row["verified_at"] is not None and all(
                self._output_metadata_matches(item) for item in records
            )
            if not metadata_matches:
                records = self._verify_unit_outputs(row["outputs_json"])
                now = time.time()
                with self.db:
                    self.db.execute(
                        """UPDATE units SET outputs_json=?,verified_at=?,updated_at=?
                           WHERE run_id=? AND task=? AND unit=?""",
                        (json.dumps(records, sort_keys=True), now, now, run_id, task, unit),
                    )
            return False
        with self.db:
            self.db.execute(
                """INSERT INTO units
                   (run_id,task,unit,ordinal,input_hash,status,updated_at)
                   VALUES(?,?,?,?,?,'running',?)
                   ON CONFLICT(run_id,task,unit) DO UPDATE SET
                   ordinal=excluded.ordinal,input_hash=excluded.input_hash,
                   status='running',error=NULL,
                   updated_at=excluded.updated_at""",
                (run_id, task, unit, ordinal, input_hash, time.time()),
            )
        return True

    def progress(self, run_id: str, task: str, unit: str, percent: float,
                 resume_state: str | None) -> None:
        if not 0 <= percent <= 100:
            raise ValueError("progress must be between 0 and 100")
        with self.db:
            cursor = self.db.execute(
                """UPDATE units SET progress=?,resume_state=?,updated_at=?
                   WHERE run_id=? AND task=? AND unit=? AND status='running'""",
                (percent, resume_state, time.time(), run_id, task, unit),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Unit is not registered as running")

    @staticmethod
    def _stat_fields(path: Path) -> dict:
        info = path.stat()
        return {
            "mtime_ns": info.st_mtime_ns,
            "ctime_ns": info.st_ctime_ns,
            "inode": info.st_ino,
        }

    def _output_metadata_matches(self, item: dict) -> bool:
        output = (self.workspace / item["path"]).resolve()
        if not output.is_relative_to(self.workspace) or not output.is_file():
            return False
        info = output.stat()
        return (
            info.st_size == item["size"]
            and item.get("mtime_ns") == info.st_mtime_ns
            and item.get("ctime_ns") == info.st_ctime_ns
            and item.get("inode") == info.st_ino
        )

    def _describe_output(self, source: Path) -> dict:
        digest, size = sha256_file(source)
        return {
            "sha256": digest,
            "size": size,
            "path": str(source.relative_to(self.workspace)),
            **self._stat_fields(source),
        }

    def _verify_unit_outputs(self, outputs_json: str) -> list[dict]:
        verified = []
        for item in json.loads(outputs_json):
            output = (self.workspace / item["path"]).resolve()
            if not output.is_relative_to(self.workspace) or not output.is_file():
                raise RuntimeError(f"Checkpoint output is missing or unsafe: {item['path']}")
            digest, size = sha256_file(output)
            if digest != item["sha256"] or size != item["size"]:
                raise RuntimeError(f"Checkpoint output failed SHA-256 verification: {item['path']}")
            verified.append({
                "sha256": digest,
                "size": size,
                "path": item["path"],
                **self._stat_fields(output),
            })
        return verified

    def checkpoint(self, run_id: str, task: str, unit: str,
                   output_paths: list[str]) -> None:
        if not output_paths:
            raise ValueError("A completed unit must declare at least one output")
        records = []
        for relative in output_paths:
            source = (self.workspace / relative).resolve()
            if not source.is_relative_to(self.workspace) or not source.is_file():
                raise RuntimeError(f"Output missing or outside workspace: {relative}")
            records.append(self._describe_output(source))
        with self.db:
            cursor = self.db.execute(
                """UPDATE units SET status='complete',progress=100,
                   outputs_json=?,error=NULL,verified_at=?,updated_at=?
                   WHERE run_id=? AND task=? AND unit=?""",
                (json.dumps(records, sort_keys=True), time.time(), time.time(), run_id, task, unit),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Cannot checkpoint an unknown unit")

    def verify_import(self, run_id: str, task: str | None = None) -> int:
        query = "SELECT * FROM units WHERE run_id=? AND status='complete'"
        params: list[object] = [run_id]
        if task:
            query += " AND task=?"
            params.append(task)
        query += " ORDER BY task,ordinal"
        rows = self.db.execute(query, params).fetchall()
        verified = 0
        now = time.time()
        for row in rows:
            records = self._verify_unit_outputs(row["outputs_json"])
            if not records:
                raise RuntimeError(f"Completed unit has no declared outputs: {row['task']}/{row['unit']}")
            verified += len(records)
            with self.db:
                self.db.execute(
                    """UPDATE units SET outputs_json=?,verified_at=?,updated_at=?
                       WHERE run_id=? AND task=? AND unit=?""",
                    (json.dumps(records, sort_keys=True), now, now,
                     row["run_id"], row["task"], row["unit"]),
                )
        return verified

    def fail(self, run_id: str, task: str, unit: str, error: str) -> None:
        with self.db:
            cursor = self.db.execute(
                """UPDATE units SET status='failed',error=?,updated_at=?
                   WHERE run_id=? AND task=? AND unit=?
                     AND status IN ('running','analyzing','repairing','retrying')""",
                (error[:8000], time.time(), run_id, task, unit),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Only an active unit can be marked failed")

    def status(self, run_id: str) -> list[dict]:
        rows = self.db.execute(
            """SELECT task,unit,ordinal,status,progress,resume_state,error,verified_at,updated_at
               FROM units WHERE run_id=? ORDER BY task,ordinal""", (run_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def get_unit(self, run_id: str, task: str, unit: str) -> dict | None:
        row = self.db.execute(
            """SELECT task,unit,ordinal,input_hash,status,progress,resume_state,
                      outputs_json,error,verified_at,updated_at
               FROM units WHERE run_id=? AND task=? AND unit=?""",
            (run_id, task, unit),
        ).fetchone()
        return dict(row) if row else None

    def verify(self, run_id: str) -> tuple[int, int]:
        rows = self.db.execute(
            "SELECT outputs_json FROM units WHERE run_id=? AND status='complete'",
            (run_id,),
        ).fetchall()
        checked = 0
        for row in rows:
            for item in json.loads(row["outputs_json"]):
                path = (self.workspace / item["path"]).resolve()
                if not path.is_relative_to(self.workspace) or not path.is_file():
                    raise RuntimeError(f"Missing checkpoint output: {item['path']}")
                digest, size = sha256_file(path)
                if digest != item["sha256"] or size != item["size"]:
                    raise RuntimeError(f"Invalid checkpoint output: {path}")
                checked += 1
        return checked, len(rows)

    def seal(self, run_id: str) -> dict:
        if not self.db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone():
            raise RuntimeError(f"Unknown run: {run_id}")
        rows = self.db.execute(
            """SELECT run_id,task,unit,outputs_json,verified_at
               FROM units WHERE run_id=? AND status='complete'""",
            (run_id,),
        ).fetchall()
        now = time.time()
        for row in rows:
            records = json.loads(row["outputs_json"])
            if not records:
                raise RuntimeError(f"Cannot seal completed unit without outputs: {row['task']}/{row['unit']}")
            if row["verified_at"] is None or not all(
                self._output_metadata_matches(item) for item in records
            ):
                records = self._verify_unit_outputs(row["outputs_json"])
                with self.db:
                    self.db.execute(
                        """UPDATE units SET outputs_json=?,verified_at=?,updated_at=?
                           WHERE run_id=? AND task=? AND unit=?""",
                        (json.dumps(records, sort_keys=True), now, now,
                         row["run_id"], row["task"], row["unit"]),
                    )
        self.db.commit()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        units = self.status(run_id)
        files = {}
        for row in self.db.execute(
            "SELECT outputs_json FROM units WHERE run_id=? AND status='complete'",
            (run_id,),
        ).fetchall():
            for item in json.loads(row["outputs_json"]):
                previous = files.get(item["path"])
                if previous and previous["sha256"] != item["sha256"]:
                    raise RuntimeError(f"Conflicting checkpoints for output path: {item['path']}")
                files[item["path"]] = item
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "created_at": time.time(),
            "completed_units": sum(1 for unit in units if unit["status"] == "complete"),
            "units": units,
            "files": list(files.values()),
            "file_count": len(files),
            "total_file_bytes": sum(item["size"] for item in files.values()),
        }
        atomic_json(self.state_dir / "manifest.json", manifest)
        return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="DarkLab durable resume manager")
    parser.add_argument("--state-dir", type=Path, default=Path(".darklab-resume"))
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init")
    init.add_argument("--run-id", required=True)
    init.add_argument("--fingerprint", required=True)

    begin = sub.add_parser("begin")
    begin.add_argument("--run-id", required=True)
    begin.add_argument("--task", required=True)
    begin.add_argument("--unit", required=True)
    begin.add_argument("--ordinal", type=int, required=True)
    begin.add_argument("--input-hash", required=True)

    progress = sub.add_parser("progress")
    progress.add_argument("--run-id", required=True)
    progress.add_argument("--task", required=True)
    progress.add_argument("--unit", required=True)
    progress.add_argument("--percent", type=float, required=True)
    progress.add_argument("--resume-state")

    checkpoint = sub.add_parser("checkpoint")
    checkpoint.add_argument("--run-id", required=True)
    checkpoint.add_argument("--task", required=True)
    checkpoint.add_argument("--unit", required=True)
    checkpoint.add_argument("--output", action="append", required=True)

    verify_import = sub.add_parser("verify-import")
    verify_import.add_argument("--run-id", required=True)
    verify_import.add_argument("--task")

    fail = sub.add_parser("fail")
    fail.add_argument("--run-id", required=True)
    fail.add_argument("--task", required=True)
    fail.add_argument("--unit", required=True)
    fail.add_argument("--error", required=True)

    status = sub.add_parser("status")
    status.add_argument("--run-id", required=True)

    unit = sub.add_parser("unit")
    unit.add_argument("--run-id", required=True)
    unit.add_argument("--task", required=True)
    unit.add_argument("--unit", required=True)

    verify = sub.add_parser("verify")
    verify.add_argument("--run-id", required=True)

    seal = sub.add_parser("seal")
    seal.add_argument("--run-id", required=True)

    args = parser.parse_args()
    store = ResumeStore(args.state_dir, args.workspace)
    try:
        if args.command == "init":
            store.register_run(args.run_id, args.fingerprint)
        elif args.command == "begin":
            should_run = store.begin(args.run_id, args.task, args.unit, args.ordinal, args.input_hash)
            print(json.dumps({"action": "run" if should_run else "skip_completed"}))
        elif args.command == "progress":
            store.progress(args.run_id, args.task, args.unit, args.percent, args.resume_state)
        elif args.command == "checkpoint":
            store.checkpoint(args.run_id, args.task, args.unit, args.output)
        elif args.command == "verify-import":
            print(json.dumps({"verified_files": store.verify_import(args.run_id, args.task)}))
        elif args.command == "fail":
            store.fail(args.run_id, args.task, args.unit, args.error)
        elif args.command == "status":
            print(json.dumps(store.status(args.run_id), indent=2))
        elif args.command == "unit":
            print(json.dumps(store.get_unit(args.run_id, args.task, args.unit), indent=2))
        elif args.command == "verify":
            checked, units = store.verify(args.run_id)
            print(json.dumps({"verified_files": checked, "completed_units": units}))
        elif args.command == "seal":
            manifest = store.seal(args.run_id)
            print(json.dumps({
                "manifest": str(store.state_dir / "manifest.json"),
                "completed_units": manifest["completed_units"],
                "file_count": manifest["file_count"],
                "total_file_bytes": manifest["total_file_bytes"],
            }))
        return 0
    finally:
        store.db.close()


if __name__ == "__main__":
    sys.exit(main())
