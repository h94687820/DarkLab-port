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
    elif stage == "cook-package":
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
        staged_payload_bytes = sum(p.stat().st_size for p in staged_payload)
        if embedded_payload_bytes + staged_payload_bytes <= 1048576:
            raise RuntimeError("Cooked .pak/.obb payload is missing or smaller than 1 MiB")
        artifact_apk = workspace / "artifacts/DarkLab-Android-Development.apk"
        artifact_apk.parent.mkdir(parents=True, exist_ok=True)
        if apk.resolve() != artifact_apk.resolve():
            import shutil
            shutil.copy2(apk, artifact_apk)
        candidates = [artifact_apk] + staged_payload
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


def run_stage(stage: str, workspace: Path, state_dir: Path, log_dir: Path,
              command: list[str], max_retries: int) -> int:
    if not command:
        raise ValueError("A command is required after --")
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
    run.add_argument("--stage", choices=("compile", "cook-package"), required=True)
    run.add_argument("--workspace", type=Path, default=ROOT)
    run.add_argument("--state-dir", type=Path, default=ROOT / ".darklab-resume")
    run.add_argument("--log-dir", type=Path, default=ROOT / ".darklab-resume/logs")
    run.add_argument("--max-retries", type=int, default=2)
    manifest = sub.add_parser("manifest")
    manifest.add_argument("--stage", choices=("compile", "cook-package"), required=True)
    manifest.add_argument("--workspace", type=Path, default=ROOT)
    args, remainder = parser.parse_known_args()
    if args.mode == "manifest":
        collect_stage_manifest(args.stage, args.workspace.resolve())
        return 0
    command = remainder[1:] if remainder and remainder[0] == "--" else remainder
    return run_stage(args.stage, args.workspace.resolve(), args.state_dir.resolve(),
                     args.log_dir.resolve(), command, args.max_retries)


if __name__ == "__main__":
    raise SystemExit(main())
