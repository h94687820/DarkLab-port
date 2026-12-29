#!/usr/bin/env python3
"""Production-stage adapter for the UE 4.19 Android recovery workflow.

The UAT Cook+Package invocation is intentionally one opaque recovery unit:
UE 4.19 does not expose a proven safe mid-Cook continuation boundary here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from resume_manager import ResumeStore
from recovery_engine import RecoveryOrchestrator
from manual_fallback import ManualRecoveryGate

ROOT = Path(__file__).resolve().parents[2]


def digest_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
            size += len(block)
    return h.hexdigest(), size


def project_input_hash(workspace: Path, stage: str) -> str:
    if stage == "compile":
        candidates = [workspace / "DarkLab.uproject", workspace / "Config/DefaultEngine.ini"]
        for folder in ("Source", "Plugins"):
            root = workspace / folder
            if root.exists():
                candidates.extend(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts)
    elif stage == "cook-package":
        candidates = [workspace / "DarkLab.uproject"]
        for folder in ("Content", "Config", "Plugins"):
            root = workspace / folder
            if root.exists():
                candidates.extend(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts)
    else:
        raise ValueError(f"Unsupported production stage: {stage}")
    h = hashlib.sha256()
    for path in sorted(set(candidates)):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace).as_posix()
        digest, size = digest_file(path)
        h.update(f"{rel}\0{size}\0{digest}\n".encode())
    adapter = workspace / "Tools/DarkLabResume/ue419_stage_runner.py"
    if adapter.is_file():
        digest, size = digest_file(adapter)
        h.update(f"adapter|{size}|{digest}\n".encode())
    workflow = workspace / ".github/workflows/ue419-darklab-android-apk-recovery.yml"
    if workflow.is_file():
        digest, size = digest_file(workflow)
        h.update(f"workflow|{size}|{digest}\n".encode())
    h.update(os.environ.get("DARKLAB_ENGINE_COMMIT", "unknown").encode())
    h.update(b"UE4.19|Android|Development|API26|NDK-r12b")
    return h.hexdigest()


def collect_stage_manifest(stage: str, workspace: Path) -> Path:
    out_dir = workspace / "artifacts/checkpoints"
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    if stage == "compile":
        gradle = workspace / "Intermediate/Android/APK/gradle"
        if not (gradle / "gradlew").is_file() or not (gradle / "app").is_dir():
            raise RuntimeError("UE 4.19 did not generate the expected Android Gradle project")
        libs = sorted(p for p in gradle.rglob("*.so") if p.is_file() and p.stat().st_size > 0)
        if not libs:
            raise RuntimeError("Generated Gradle project contains no staged native .so libraries")
        android_bins = sorted(p for p in (workspace / "Binaries/Android").rglob("*")
                              if p.is_file() and p.stat().st_size > 0) if (workspace / "Binaries/Android").exists() else []
        if not android_bins:
            raise RuntimeError("Binaries/Android contains no non-empty compile outputs")
        gradle_files = [p for p in gradle.rglob("*") if p.is_file()
                        and p.name != "local.properties"
                        and not any(part in ("build", ".gradle", ".checkpoint") for part in p.parts)]
        candidates = libs + android_bins + gradle_files
    elif stage == "cook":
        cooked = workspace / "Saved/Cooked"
        candidates = [p for p in cooked.rglob("*") if p.is_file() and p.stat().st_size > 0] if cooked.exists() else []
        if not candidates:
            raise RuntimeError("Cook completed without non-empty Saved/Cooked outputs")
    elif stage == "stage":
        staged_root = workspace / "Saved/StagedBuilds"
        candidates = [p for p in staged_root.rglob("*") if p.is_file() and p.stat().st_size > 0] if staged_root.exists() else []
        if not candidates:
            raise RuntimeError("Stage completed without non-empty Saved/StagedBuilds outputs")
    elif stage == "pak":
        staged_root = workspace / "Saved/StagedBuilds"
        candidates = [p for p in staged_root.rglob("*.pak") if p.is_file() and p.stat().st_size > 0] if staged_root.exists() else []
        if not candidates:
            raise RuntimeError("Pak completed without a non-empty staged .pak file")
    elif stage in ("package", "cook-package"):
        gradle_outputs = workspace / "Intermediate/Android/APK/gradle/app/build/outputs"
        staged = workspace / "Saved/StagedBuilds"
        candidates_apk = []
        for root in (staged, gradle_outputs, workspace / "Binaries/Android"):
            if root.exists():
                candidates_apk.extend(p for p in root.rglob("*.apk") if p.is_file() and p.stat().st_size > 0)
        candidates_apk = sorted(set(candidates_apk), key=lambda p: (p.stat().st_mtime_ns, p.stat().st_size))
        if not candidates_apk:
            raise RuntimeError("UAT completed without producing an Android APK")
        apk = candidates_apk[-1]
        build_tools = Path(os.environ["ANDROID_HOME"]) / "build-tools/26.0.2"
        aapt = build_tools / "aapt"
        zipalign = build_tools / "zipalign"
        if not aapt.is_file() or not zipalign.is_file():
            raise RuntimeError("Android Build Tools 26.0.2 are missing")
        badging = subprocess.run([str(aapt), "dump", "badging", str(apk)],
                                 check=True, text=True, capture_output=True).stdout
        if "package: name='com.darklab.port'" not in badging:
            raise RuntimeError("APK package identifier is not com.darklab.port")
        subprocess.run([str(zipalign), "-c", "4", str(apk)], check=True,
                       text=True, capture_output=True)
        import zipfile
        with zipfile.ZipFile(apk) as archive:
            names = archive.namelist()
            if "lib/armeabi-v7a/libUE4.so" not in names:
                raise RuntimeError("APK is missing ARMv7 libUE4.so")
            if "lib/arm64-v8a/libUE4.so" not in names:
                raise RuntimeError("APK is missing ARM64 libUE4.so")
            embedded_payload = [
                (info.filename, info.file_size) for info in archive.infolist()
                if info.filename.lower().endswith((".pak", ".obb"))
            ]
        staged_payload = []
        if staged.exists():
            staged_payload = [p for p in staged.rglob("*")
                              if p.is_file() and p.stat().st_size > 0
                              and p.suffix.lower() in (".pak", ".obb")]
        embedded_payload_bytes = sum(size for _, size in embedded_payload)
        if embedded_payload_bytes <= 1048576:
            raise RuntimeError("The APK does not contain at least 1 MiB of embedded cooked .pak/.obb data; standalone APK requirement failed")
        artifact_apk = workspace / "artifacts/DarkLab-Android-Development.apk"
        artifact_apk.parent.mkdir(parents=True, exist_ok=True)
        if apk.resolve() != artifact_apk.resolve():
            import shutil
            shutil.copy2(apk, artifact_apk)
        candidates = [artifact_apk] + staged_payload
    elif stage in ("host-editor-build", "host-editor-smoke", "uat-preflight"):
        marker = workspace / "artifacts/checkpoints/markers" / f"{stage}.ok"
        if not marker.is_file() or marker.stat().st_size <= 0:
            raise RuntimeError(f"Host editor verification marker is missing: {marker}")
        candidates = [marker]
    else:
        raise ValueError(f"Unsupported stage: {stage}")

    for path in sorted(set(candidates)):
        if not path.is_file() or path.stat().st_size <= 0:
            continue
        digest, size = digest_file(path)
        records.append({
            "path": path.resolve().relative_to(workspace.resolve()).as_posix(),
            "size": size,
            "sha256": digest,
        })
    if not records:
        raise RuntimeError(f"No verified output records for stage {stage}")
    manifest = {
        "schema": 1,
        "stage": stage,
        "project_commit": os.environ.get("GITHUB_SHA", "unknown"),
        "engine_commit": os.environ.get("DARKLAB_ENGINE_COMMIT", "unknown"),
        "platform": "Android",
        "configuration": "Development",
        "outputs": records,
    }
    target = out_dir / f"{stage}.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    print(f"STAGE_MANIFEST={target.relative_to(workspace)}")
    print(f"STAGE_OUTPUT_COUNT={len(records)}")
    return target


def verify_existing_manifest(stage: str, workspace: Path) -> None:
    path = workspace / "artifacts/checkpoints" / f"{stage}.json"
    if not path.is_file():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("stage") != stage or not data.get("outputs"):
        raise RuntimeError(f"Invalid checkpoint manifest: {path}")
    for item in data["outputs"]:
        output = (workspace / item["path"]).resolve()
        if not output.is_relative_to(workspace.resolve()) or not output.is_file():
            raise RuntimeError(f"Checkpoint output missing or unsafe: {item['path']}")
        digest, size = digest_file(output)
        if digest != item["sha256"] or size != item["size"]:
            raise RuntimeError(f"Checkpoint output hash mismatch: {item['path']}")
    print(f"RESTORED_CHECKPOINT_OUTPUTS_VERIFIED={len(data['outputs'])}")



def run_stage_diagnostic(stage: str, workspace: Path, log_dir: Path, command: list[str]) -> int:
    """Capture the real result while returning success to Actions for continuation."""
    import time
    diagnostics = workspace / "artifacts/diagnostics"
    diagnostics.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{stage}-diagnostic.log"
    # A restored manifest must never make a failed diagnostic attempt look valid.
    manifest_path = workspace / "artifacts/checkpoints" / f"{stage}.json"
    if manifest_path.exists():
        manifest_path.unlink()
    started = time.time()
    try:
        with log_path.open("w", encoding="utf-8", errors="replace") as stream:
            stream.write("DARKLAB_DIAGNOSTIC_CONTINUATION=1\n")
            stream.write("COMMAND=" + shlex.join(command) + "\n")
            try:
                result = subprocess.run(command, cwd=workspace, env=os.environ.copy(),
                                        stdout=stream, stderr=subprocess.STDOUT, check=False)
                exit_code = result.returncode
            except OSError as exc:
                stream.write(f"\nCOMMAND_LAUNCH_ERROR={type(exc).__name__}: {exc}\n")
                exit_code = 127
        log_hash, log_size = digest_file(log_path)
        status = "full_success" if exit_code == 0 else "failed"
        validation_error = None
        if exit_code == 0:
            try:
                collect_stage_manifest(stage, workspace)
            except Exception as exc:
                status = "failed"
                validation_error = f"{type(exc).__name__}: {exc}"
        event = {
            "schema": 1, "stage": stage, "actual_status": status,
            "actual_exit_code": exit_code, "workflow_status": "continued",
            "started_at": started, "finished_at": time.time(),
            "command": command, "log_path": log_path.relative_to(workspace).as_posix(),
            "log_sha256": log_hash, "log_size": log_size,
            "validation_error": validation_error,
            "outputs_validated": status == "full_success",
        }
        with (diagnostics / "continuation-events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, sort_keys=True) + "\n")
        summary_path = diagnostics / "continuation-summary.json"
        previous = []
        if summary_path.is_file():
            try:
                previous = json.loads(summary_path.read_text(encoding="utf-8")).get("stages", [])
            except (OSError, ValueError, AttributeError):
                previous = []
        previous = [item for item in previous if item.get("stage") != stage] + [event]
        summary = {
            "schema": 1, "workflow_status": "diagnostic_continuation_completed",
            "build_status": "full_success" if all(
                item.get("actual_status") == "full_success" for item in previous
            ) else "failed",
            "stages": previous,
        }
        temporary = summary_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        temporary.replace(summary_path)
        print("DARKLAB_DIAGNOSTIC_STAGE=" + json.dumps(event, sort_keys=True))
    except Exception as exc:
        print(f"DARKLAB_DIAGNOSTIC_ADAPTER_ERROR={type(exc).__name__}: {exc}")
        fallback = {"schema": 1, "stage": stage, "actual_status": "failed",
                    "workflow_status": "continued", "adapter_error": f"{type(exc).__name__}: {exc}"}
        diagnostics.mkdir(parents=True, exist_ok=True)
        with (diagnostics / "continuation-events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(fallback, sort_keys=True) + "\n")
    return 0



def _verified_nonempty_path(workspace: Path, relative: str,
                            not_before_ns: int | None = None,
                            allowed_suffixes: list[str] | None = None) -> tuple[bool, str | None]:
    """Verify a declared partial output is inside the workspace and non-empty."""
    candidate = (workspace / relative).resolve()
    if not candidate.is_relative_to(workspace.resolve()):
        return False, "path escapes workspace"
    if not candidate.exists():
        return False, "path does not exist"
    suffixes = {suffix.lower() for suffix in allowed_suffixes} if allowed_suffixes else None
    if candidate.is_file():
        stat = candidate.stat()
        if stat.st_size <= 0:
            return False, "file is empty"
        if suffixes and candidate.suffix.lower() not in suffixes:
            return False, "file extension is not an allowed output type"
        if not_before_ns is not None and stat.st_mtime_ns < not_before_ns:
            return False, "file was not modified during this command"
        return True, None
    if candidate.is_dir():
        for child in candidate.rglob("*"):
            if not child.is_file():
                continue
            stat = child.stat()
            if stat.st_size <= 0:
                continue
            if suffixes and child.suffix.lower() not in suffixes:
                continue
            if not_before_ns is not None and stat.st_mtime_ns < not_before_ns:
                continue
            if not child.resolve().is_relative_to(workspace.resolve()):
                continue
            return True, None
        return False, "directory contains no non-empty matching output created during this command"
    return False, "path is neither a regular file nor directory"


def run_command_batch(stage: str, workspace: Path, log_dir: Path,
                      commands: list[dict]) -> int:
    """Run all eligible commands and preserve command-level partial success.

    A non-zero command may be PARTIAL_SUCCESS only when its explicitly declared
    partial_outputs are verified as non-empty workspace paths. Dependants may
    consume that result, but the enclosing stage is FAILED unless every command
    returned zero and the final stage manifest validates.
    """
    import time
    diagnostics = workspace / "artifacts/diagnostics"
    diagnostics.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = workspace / "artifacts/checkpoints" / f"{stage}.json"
    if manifest_path.exists():
        manifest_path.unlink()

    prior_stages = {}
    summary_path = diagnostics / "continuation-summary.json"
    if summary_path.is_file():
        try:
            prior_report = json.loads(summary_path.read_text(encoding="utf-8"))
            prior_stages = {
                entry.get("stage"): entry
                for entry in prior_report.get("stages", [])
                if isinstance(entry, dict) and entry.get("stage")
            }
        except (OSError, ValueError, AttributeError):
            prior_stages = {}

    events = []
    outcomes = {}
    ids = set()
    for index, item in enumerate(commands, 1):
        command_id = str(item.get("id", f"command-{index}"))
        if not command_id or command_id in ids:
            raise ValueError(f"Missing or duplicate command id: {command_id!r}")
        argv = item.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ValueError(f"Command {command_id} requires a non-empty argv string array")

        dependencies = item.get("depends_on", [])
        unknown_dependencies = [dep for dep in dependencies if dep not in ids]
        if unknown_dependencies:
            raise ValueError(
                f"Command {command_id} refers to dependencies not run earlier: {unknown_dependencies}"
            )
        ids.add(command_id)
        failed_dependencies = [
            dep for dep in dependencies
            if outcomes.get(dep, {}).get("status") not in ("success", "partial_success")
            or not outcomes.get(dep, {}).get("dependency_outputs_verified", False)
        ]
        stage_dependencies = item.get("depends_on_stage_commands", [])
        failed_stage_dependencies = []
        for reference in stage_dependencies:
            try:
                source_stage, source_command = reference.split("/", 1)
                source_record = prior_stages.get(source_stage, {})
                source_commands = source_record.get("commands", [])
                source_event = next(
                    (entry for entry in source_commands
                     if entry.get("command_id") == source_command),
                    None,
                )
                if (
                    source_event is None
                    or source_event.get("actual_status") not in ("success", "partial_success")
                    or not source_event.get("dependency_outputs_verified", False)
                ):
                    failed_stage_dependencies.append(reference)
            except (AttributeError, ValueError):
                failed_stage_dependencies.append(reference)
        required_paths = item.get("requires_paths", [])
        missing_paths = []
        for rel in required_paths:
            valid, reason = _verified_nonempty_path(workspace, rel)
            if not valid:
                missing_paths.append({"path": rel, "reason": reason})

        started = time.time()
        started_ns = time.time_ns()
        log_path = log_dir / f"{stage}-{command_id}.log"
        blocked_reason = None
        partial_checks = []
        success_checks = []
        if failed_dependencies or failed_stage_dependencies or missing_paths:
            status = "blocked"
            exit_code = None
            blocked_reason = {
                "failed_dependencies": failed_dependencies,
                "failed_stage_dependencies": failed_stage_dependencies,
                "missing_required_paths": missing_paths,
            }
            log_path.write_text(
                "COMMAND_BLOCKED=" + json.dumps(blocked_reason, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        else:
            command_cwd = (workspace / item.get("cwd", ".")).resolve()
            if not command_cwd.is_relative_to(workspace.resolve()):
                raise ValueError(f"Command {command_id} cwd escapes workspace")
            try:
                with log_path.open("w", encoding="utf-8", errors="replace") as stream:
                    stream.write("COMMAND_ID=" + command_id + "\n")
                    stream.write("COMMAND=" + shlex.join(argv) + "\n")
                    result = subprocess.run(
                        argv, cwd=command_cwd, env=os.environ.copy(),
                        stdout=stream, stderr=subprocess.STDOUT, check=False,
                    )
                    exit_code = result.returncode
            except OSError as exc:
                with log_path.open("a", encoding="utf-8") as stream:
                    stream.write(f"\nCOMMAND_LAUNCH_ERROR={type(exc).__name__}: {exc}\n")
                exit_code = 127

            declared_success_outputs = item.get("outputs", [])
            success_checks = []
            if exit_code == 0:
                for rel in declared_success_outputs:
                    valid, reason = _verified_nonempty_path(workspace, rel)
                    success_checks.append({"path": rel, "verified": valid, "reason": reason})
                status = (
                    "success"
                    if not success_checks or all(check["verified"] for check in success_checks)
                    else "failed"
                )
            else:
                declared_partial_outputs = item.get("partial_outputs", [])
                for rel in declared_partial_outputs:
                    valid, reason = _verified_nonempty_path(
                        workspace, rel, not_before_ns=started_ns,
                        allowed_suffixes=item.get("partial_output_suffixes"),
                    )
                    partial_checks.append({"path": rel, "verified": valid, "reason": reason})
                status = (
                    "partial_success"
                    if partial_checks and all(check["verified"] for check in partial_checks)
                    else "failed"
                )

        dependency_outputs_verified = (
            status == "success" and (not success_checks or all(check["verified"] for check in success_checks))
        ) or (
            status == "partial_success" and bool(partial_checks)
            and all(check["verified"] for check in partial_checks)
        )
        log_hash, log_size = digest_file(log_path)
        event = {
            "schema": 3,
            "stage": stage,
            "command_id": command_id,
            "actual_status": status,
            "actual_exit_code": exit_code,
            "workflow_status": "continued",
            "started_at": started,
            "finished_at": time.time(),
            "argv": argv,
            "depends_on": dependencies,
            "depends_on_stage_commands": stage_dependencies,
            "requires_paths": required_paths,
            "outputs": item.get("outputs", []),
            "output_checks": success_checks,
            "partial_outputs": item.get("partial_outputs", []),
            "partial_output_checks": partial_checks,
            "dependency_outputs_verified": dependency_outputs_verified,
            "blocked_reason": blocked_reason,
            "log_path": log_path.relative_to(workspace).as_posix(),
            "log_sha256": log_hash,
            "log_size": log_size,
        }
        events.append(event)
        outcomes[command_id] = {
            "status": status,
            "dependency_outputs_verified": dependency_outputs_verified,
        }
        with (diagnostics / "continuation-events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, sort_keys=True) + "\n")

    stage_validation_error = None
    all_commands_full_success = bool(events) and all(
        event["actual_status"] == "success" for event in events
    )
    if all_commands_full_success:
        try:
            collect_stage_manifest(stage, workspace)
        except Exception as exc:
            stage_validation_error = f"{type(exc).__name__}: {exc}"

    stage_status = (
        "success"
        if all_commands_full_success and stage_validation_error is None
        else "failed"
    )
    summary_path = diagnostics / "continuation-summary.json"
    previous = []
    if summary_path.is_file():
        try:
            previous = json.loads(summary_path.read_text(encoding="utf-8")).get("stages", [])
        except (OSError, ValueError, AttributeError):
            previous = []
    previous = [entry for entry in previous if entry.get("stage") != stage]
    previous.append({
        "schema": 3,
        "stage": stage,
        "actual_status": stage_status,
        "workflow_status": "continued",
        "commands": events,
        "validation_error": stage_validation_error,
        "outputs_validated": stage_status == "success",
    })
    summary = {
        "schema": 3,
        "workflow_status": "diagnostic_continuation_completed",
        "build_status": "success" if previous and all(
            entry.get("actual_status") == "success" for entry in previous
        ) else "failed",
        "stages": previous,
    }
    temporary = summary_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temporary.replace(summary_path)
    print("DARKLAB_COMMAND_BATCH=" + json.dumps(previous[-1], sort_keys=True))
    return 0

def run_stage(stage: str, workspace: Path, state_dir: Path, log_dir: Path,
              command: list[str], max_retries: int, diagnostic_continuation: bool = False) -> int:
    if not command:
        raise ValueError("A command is required after --")
    if diagnostic_continuation:
        return run_stage_diagnostic(stage, workspace, log_dir, command)
    state_dir.mkdir(parents=True, exist_ok=True)
    key_file = state_dir / "run-key.txt"
    if key_file.exists():
        run_id = key_file.read_text(encoding="utf-8").strip()
    else:
        run_id = f"darklab-{os.environ.get('GITHUB_RUN_ID', 'local')}"
        key_file.write_text(run_id + "\n", encoding="utf-8")
    fingerprint = "ue419-android-production-pipeline-v1"
    input_hash = project_input_hash(workspace, stage)
    store = ResumeStore(state_dir, workspace)
    try:
        store.register_run(run_id, fingerprint)
        gate = ManualRecoveryGate(store)
        pending = gate.get(run_id, "android", stage)
        if pending and pending["state"] == ManualRecoveryGate.REQUIRED:
            repair_revision = os.environ.get("GITHUB_SHA", "unknown")
            if repair_revision == pending["failed_revision"]:
                print("MANUAL_REPAIR_REQUIRED: the source revision has not changed")
                print(json.dumps(pending, indent=2))
                return 2
            gate.submit_repair(run_id, "android", stage, repair_revision)
            print(f"REPAIR_REVISION_SUBMITTED={repair_revision}")
        verify_existing_manifest(stage, workspace)
        unit_state = store.get_unit(run_id, "android", stage)
        if stage == "cook-package" and (not unit_state or unit_state["status"] != "complete"):
            # A failed UAT unit is rerun as a whole. Remove stale staged/package
            # outputs so an old APK or PAK cannot satisfy the new run's checks.
            import shutil
            for stale_root in (
                workspace / "Saved/StagedBuilds",
                workspace / "Intermediate/Android/APK/gradle/app/build/outputs",
            ):
                if stale_root.exists():
                    shutil.rmtree(stale_root)
            stale_apk = workspace / "artifacts/DarkLab-Android-Development.apk"
            if stale_apk.exists():
                stale_apk.unlink()
            android_bin_root = workspace / "Binaries/Android"
            if android_bin_root.exists():
                for stale_apk in android_bin_root.rglob("*.apk"):
                    stale_apk.unlink()
        manifest_rel = f"artifacts/checkpoints/{stage}.json"
        script = (
            "set -euo pipefail\n"
            + shlex.join(command) + "\n"
            + shlex.join([sys.executable, str(Path(__file__).resolve()), "manifest",
                          "--stage", stage, "--workspace", str(workspace)])
        )
        runner = RecoveryOrchestrator(store, log_dir, max_retries=max_retries)
        result = runner.execute(
            run_id=run_id, task="android", unit=stage,
            ordinal=1 if stage == "compile" else 2,
            input_hash=input_hash,
            argv=["bash", "-lc", script],
            cwd=workspace,
            outputs=[manifest_rel],
            env=os.environ.copy(),
            failed_revision=os.environ.get("GITHUB_SHA", "unknown"),
        )
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") in ("complete", "skip_completed") else 1
    finally:
        store.db.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("run")
    run.add_argument("--stage", choices=("compile", "cook", "stage", "pak", "package", "host-editor-build", "host-editor-smoke", "uat-preflight", "cook-package"), required=True)
    run.add_argument("--workspace", type=Path, default=ROOT)
    run.add_argument("--state-dir", type=Path, default=ROOT / ".darklab-resume")
    run.add_argument("--log-dir", type=Path, default=ROOT / ".darklab-resume/logs")
    run.add_argument("--max-retries", type=int, default=2)
    run.add_argument("--diagnostic-continuation", action="store_true")
    batch = sub.add_parser("batch")
    batch.add_argument("--stage", choices=("compile", "cook", "stage", "pak", "package", "host-editor-build", "host-editor-smoke", "uat-preflight", "cook-package"), required=True)
    batch.add_argument("--workspace", type=Path, default=ROOT)
    batch.add_argument("--log-dir", type=Path, default=ROOT / ".darklab-resume/logs")
    batch.add_argument("--command", action="append", required=True,
                       help="JSON object with id, argv, optional depends_on/requires_paths/cwd")
    manifest = sub.add_parser("manifest")
    manifest.add_argument("--stage", choices=("compile", "cook", "stage", "pak", "package", "host-editor-build", "host-editor-smoke", "uat-preflight", "cook-package"), required=True)
    manifest.add_argument("--workspace", type=Path, default=ROOT)
    args, remainder = parser.parse_known_args()
    if args.mode == "manifest":
        collect_stage_manifest(args.stage, args.workspace.resolve())
        return 0
    if args.mode == "batch":
        commands = [json.loads(value) for value in args.command]
        return run_command_batch(args.stage, args.workspace.resolve(),
                                 args.log_dir.resolve(), commands)
    command = remainder[1:] if remainder and remainder[0] == "--" else remainder
    return run_stage(args.stage, args.workspace.resolve(), args.state_dir.resolve(),
                     args.log_dir.resolve(), command, args.max_retries, args.diagnostic_continuation)


if __name__ == "__main__":
    raise SystemExit(main())
