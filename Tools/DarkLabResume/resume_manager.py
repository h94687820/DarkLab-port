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
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

SCHEMA_VERSION = 1
CHUNK_SIZE = 8 * 1024 * 1024
FICLONE = 0x40049409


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
        self.workspace = workspace.resolve()
        self.objects = self.state_dir / "objects" / "sha256"
        self.objects.mkdir(parents=True, exist_ok=True)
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
            updated_at REAL NOT NULL,
            PRIMARY KEY (run_id, task, unit),
            FOREIGN KEY (run_id) REFERENCES runs(run_id)
        );
        CREATE INDEX IF NOT EXISTS units_order
            ON units(run_id, task, ordinal);
        """)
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
            "SELECT input_hash,status,outputs_json FROM units WHERE run_id=? AND task=? AND unit=?",
            (run_id, task, unit),
        ).fetchone()
        if row and row["input_hash"] != input_hash:
            raise RuntimeError("Unit inputs changed; refusing to reuse its checkpoint")
        if row and row["status"] == "complete":
            for item in json.loads(row["outputs_json"]):
                obj = (self.state_dir / item["object"]).resolve()
                if not obj.is_relative_to(self.state_dir) or not obj.is_file():
                    raise RuntimeError("Completed unit checkpoint object is missing or unsafe")
                if obj.stat().st_size != item["size"]:
                    raise RuntimeError("Completed unit checkpoint object has the wrong size")
            return False
        with self.db:
            self.db.execute(
                """INSERT INTO units
                   (run_id,task,unit,ordinal,input_hash,status,updated_at)
                   VALUES(?,?,?,?,?,'running',?)
                   ON CONFLICT(run_id,task,unit) DO UPDATE SET
                   ordinal=excluded.ordinal,status='running',error=NULL,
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

    def _store_object(self, source: Path) -> dict:
        digest, size = sha256_file(source)
        destination = self.objects / digest[:2] / digest
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            existing_hash, existing_size = sha256_file(destination)
            if existing_hash != digest or existing_size != size:
                raise RuntimeError("Content-addressed object is corrupt")
        else:
            fd, temporary = tempfile.mkstemp(prefix=".incoming-", dir=str(destination.parent))
            try:
                with source.open("rb") as src, os.fdopen(fd, "wb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK_SIZE)
                    dst.flush()
                    os.fsync(dst.fileno())
                copied_hash, copied_size = sha256_file(Path(temporary))
                if copied_hash != digest or copied_size != size:
                    raise RuntimeError("Source changed while checkpointing")
                os.replace(temporary, destination)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        return {"sha256": digest, "size": size, "object": str(destination.relative_to(self.state_dir))}

    def checkpoint(self, run_id: str, task: str, unit: str,
                   output_paths: list[str]) -> None:
        records = []
        for relative in output_paths:
            source = (self.workspace / relative).resolve()
            if not source.is_relative_to(self.workspace) or not source.is_file():
                raise RuntimeError(f"Output missing or outside workspace: {relative}")
            record = self._store_object(source)
            record["path"] = str(source.relative_to(self.workspace))
            records.append(record)
        with self.db:
            cursor = self.db.execute(
                """UPDATE units SET status='complete',progress=100,
                   outputs_json=?,error=NULL,updated_at=?
                   WHERE run_id=? AND task=? AND unit=?""",
                (json.dumps(records, sort_keys=True), time.time(), run_id, task, unit),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Cannot checkpoint an unknown unit")

    @staticmethod
    def _fast_copy(source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".restore-", dir=str(destination.parent))
        os.close(fd)
        try:
            copied = False
            try:
                import fcntl
                with source.open("rb") as src, open(temporary, "r+b") as dst:
                    fcntl.ioctl(dst.fileno(), FICLONE, src.fileno())
                    dst.flush()
                    os.fsync(dst.fileno())
                copied = True
            except (ImportError, OSError):
                shutil.copy2(source, temporary)
                copied = True
            if copied:
                os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def restore(self, run_id: str, task: str | None = None) -> int:
        query = "SELECT * FROM units WHERE run_id=? AND status='complete'"
        params: list[object] = [run_id]
        if task:
            query += " AND task=?"
            params.append(task)
        query += " ORDER BY task,ordinal"
        rows = self.db.execute(query, params).fetchall()
        restored = 0
        for row in rows:
            outputs = json.loads(row["outputs_json"])
            for item in outputs:
                source = (self.state_dir / item["object"]).resolve()
                target = (self.workspace / item["path"]).resolve()
                if not source.is_relative_to(self.state_dir) or not target.is_relative_to(self.workspace):
                    raise RuntimeError("Unsafe checkpoint path")
                digest, size = sha256_file(source)
                if digest != item["sha256"] or size != item["size"]:
                    raise RuntimeError(f"Checkpoint object failed verification: {item['object']}")
                self._fast_copy(source, target)
                restored += 1
        return restored

    def fail(self, run_id: str, task: str, unit: str, error: str) -> None:
        with self.db:
            self.db.execute(
                """UPDATE units SET status='failed',error=?,updated_at=?
                   WHERE run_id=? AND task=? AND unit=?""",
                (error[:8000], time.time(), run_id, task, unit),
            )

    def status(self, run_id: str) -> list[dict]:
        rows = self.db.execute(
            """SELECT task,unit,ordinal,status,progress,resume_state,error,updated_at
               FROM units WHERE run_id=? ORDER BY task,ordinal""", (run_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def verify(self, run_id: str) -> tuple[int, int]:
        rows = self.db.execute(
            "SELECT outputs_json FROM units WHERE run_id=? AND status='complete'",
            (run_id,),
        ).fetchall()
        checked = 0
        for row in rows:
            for item in json.loads(row["outputs_json"]):
                path = (self.state_dir / item["object"]).resolve()
                if not path.is_relative_to(self.state_dir):
                    raise RuntimeError("Unsafe checkpoint object path")
                digest, size = sha256_file(path)
                if digest != item["sha256"] or size != item["size"]:
                    raise RuntimeError(f"Invalid checkpoint object: {path}")
                checked += 1
        return checked, len(rows)

    def seal(self, run_id: str) -> dict:
        self.db.commit()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        units = self.status(run_id)
        objects = {}
        for row in self.db.execute(
            "SELECT outputs_json FROM units WHERE run_id=? AND status='complete'",
            (run_id,),
        ).fetchall():
            for item in json.loads(row["outputs_json"]):
                objects[item["sha256"]] = {
                    "sha256": item["sha256"],
                    "object": item["object"],
                    "size": item["size"],
                }
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "created_at": time.time(),
            "completed_units": sum(1 for unit in units if unit["status"] == "complete"),
            "units": units,
            "objects": list(objects.values()),
            "object_count": len(objects),
            "total_object_bytes": sum(item["size"] for item in objects.values()),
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

    restore = sub.add_parser("restore")
    restore.add_argument("--run-id", required=True)
    restore.add_argument("--task")

    fail = sub.add_parser("fail")
    fail.add_argument("--run-id", required=True)
    fail.add_argument("--task", required=True)
    fail.add_argument("--unit", required=True)
    fail.add_argument("--error", required=True)

    status = sub.add_parser("status")
    status.add_argument("--run-id", required=True)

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
        elif args.command == "restore":
            print(json.dumps({"restored_files": store.restore(args.run_id, args.task)}))
        elif args.command == "fail":
            store.fail(args.run_id, args.task, args.unit, args.error)
        elif args.command == "status":
            print(json.dumps(store.status(args.run_id), indent=2))
        elif args.command == "verify":
            checked, units = store.verify(args.run_id)
            print(json.dumps({"verified_objects": checked, "completed_units": units}))
        elif args.command == "seal":
            manifest = store.seal(args.run_id)
            print(json.dumps({
                "manifest": str(store.state_dir / "manifest.json"),
                "completed_units": manifest["completed_units"],
                "object_count": manifest["object_count"],
                "total_object_bytes": manifest["total_object_bytes"],
            }))
        return 0
    finally:
        store.db.close()


if __name__ == "__main__":
    sys.exit(main())
