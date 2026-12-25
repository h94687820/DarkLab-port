# DarkLab Resume Manager — initial design and integration notes

## Purpose

The resume manager is intended to preserve progress at two levels:

1. Pipeline stages (compile, cook, stage, package).
2. Units inside each stage (for example, one compiler action, one cook batch, one download range, or one Gradle task).

A percentage is informational only. A unit is resumable from inside its execution only when the underlying tool exposes a real continuation token/state or when the work has been split into independently verifiable units. The manager must never convert a displayed percentage into a false claim of resumability.

## Current implementation

`Tools/DarkLabResume/resume_manager.py` is the initial state-store core.

- SQLite uses WAL mode and FULL synchronous commits.
- Each unit is keyed by run, task, and unit ID, with an ordinal and input fingerprint.
- Outputs are fingerprinted in place with SHA-256; the workflow artifact must upload those exact output paths together with the state database and manifest.
- A unit is marked complete only after all declared outputs exist and their hashes have been recorded. Empty output lists are rejected. Imported units receive a verification timestamp only after their SHA-256 hashes match.
- A completed unit with a different input fingerprint is rejected rather than reused. A completed unit cannot be skipped after import until its outputs have been verified; subsequent begin calls use the verification timestamp and size checks to avoid repeatedly hashing the same large files.
- A completed unit is reported as `skip_completed`; it must not be executed again.
- The verify-import command checks already-downloaded output files in place; it does not make a second copy. This avoids doubling disk I/O during artifact import.
- `seal` checkpoints SQLite WAL and writes a compact manifest for artifact inventory.

This core is not yet wired into any production workflow. Do not treat the existence of this file as proof that Cook, Compile, or Gradle can already resume internally.

## Command interface

All commands use the same state directory and workspace:

```bash
python3 Tools/DarkLabResume/resume_manager.py --state-dir .darklab-resume/cook init \
  --run-id darklab-path-a --fingerprint <pipeline-input-sha256>

python3 Tools/DarkLabResume/resume_manager.py --state-dir .darklab-resume/cook begin \
  --run-id darklab-path-a --task cook --unit map-testmap --ordinal 1 \
  --input-hash <unit-input-sha256>
```

The `begin` result is either `run` or `skip_completed`. A workflow adapter must honor that result. Use the `unit` command to retrieve a stored continuation token/state for an interrupted unit.

After a tool-supported checkpoint or a completed unit, the workflow uploads the listed output paths together with the stage state directory:

```bash
python3 Tools/DarkLabResume/resume_manager.py --state-dir .darklab-resume/cook checkpoint \
  --run-id darklab-path-a --task cook --unit map-testmap \
  --output Saved/Sandboxes/Cooked-Android/Game/Content/Maps/TestMap.uasset

python3 Tools/DarkLabResume/resume_manager.py --state-dir .darklab-resume/cook seal \
  --run-id darklab-path-a
```

For a process that provides a genuine resume token, the adapter can persist its token with `progress --resume-state`. Never store credentials, access tokens, or secrets in the resume database.

Download the matching stage artifact directly into the workspace first, then ask the manager to verify it. Restore only the state database for the stage that needs it:

```bash
python3 Tools/DarkLabResume/resume_manager.py --state-dir .darklab-resume/cook verify-import \
  --run-id darklab-path-a --task cook
```

## Fast-import design

The production workflow should not download one 12+ GB combined checkpoint for every stage.

1. Keep separate checkpoint artifacts/state directories for host editor, Android native outputs, Cook payload, and Gradle/package inputs.
2. Download only the artifact(s) required by the current stage.
3. Do not download Gradle state during Cook. Conversely, the package-only workflow consumes the generated Gradle project and its copied native `.so` libraries; it does not reference `Binaries/Android` or any other file from the 10.04 GB compile checkpoint, so that redundant compile artifact download has been removed from Package.
4. Use the sealed manifest to inventory files and avoid downloading unrelated task artifacts.
5. Use no/low compression for already-compressed or binary Unreal outputs; the current relevant workflows already use compression level 0, so do not change it without benchmark evidence.
6. Avoid a second copy after artifact extraction: verify files in their final workspace locations.
7. Keep large outputs split by stable stage/unit boundaries so a new run can fetch only missing artifact shards.
8. Preserve artifact SHA-256 metadata and verify restored files before they are reused.

The current Android compile artifact is about 10.04 GB and the Gradle artifact about 2.39 GB. The Cook checkpoint workflow has been statically adjusted not to download the Gradle artifact, avoiding an unnecessary ~2.39 GB transfer in that stage. The package-only workflow has also been adjusted not to download the 10.04 GB compile artifact because its Gradle checkpoint already contains the native libraries consumed by Gradle. The Android output inventory shows two very large shared libraries (about 0.94 GB ARM64 and 0.91 GB ARMv7). These figures show why selective artifacts are necessary; they do not yet prove which intermediate directories can safely be omitted. Do not strip symbols or discard Intermediate outputs until their consumers are identified and validated.

## Unreal-specific resume limits

- **UBT/C++ compile:** preserve UBT intermediates and action outputs. UBT can skip up-to-date actions, but a C++ compiler invocation that was interrupted inside one translation unit is not assumed to resume mid-file. The safe checkpoint is the last completed action/object.
- **Cook:** Unreal supports iterative cooking in later documented UE4 versions, but the exact UE4.19 behavior and current UAT path must be confirmed against the 4.19 source and project settings. The current workflow does not pass `-iterate`. A single BuildCookRun invocation is not a per-asset durable checkpoint. Cook must be resumed from verified cooked package outputs or split into safe batches; map/asset dependency behavior must be proven first.
- **Gradle:** persist Gradle task outputs and caches with their input fingerprints. Gradle incremental execution is task-level, not an arbitrary mid-task continuation.
- **Downloads:** use byte-range resume only when the server supports Range and validators (ETag/Last-Modified) or a trusted checksum.
- **Packaging:** keep it separate from Compile/Cook. Repackaging should consume validated cooked payload and native libraries without rebuilding them.

## Persistence and failure model

GitHub-hosted runners are ephemeral. A local SQLite database is not durable across jobs unless it is uploaded or stored externally. Output files themselves are stored directly in the artifact rather than duplicated in a second object directory. Each production checkpoint boundary must therefore publish a sealed, immutable artifact shard. The workflow must restore those shards before asking the manager to skip completed units.

GitHub Actions artifacts have retention/size constraints and are not a permanent database. The chosen retention period and available storage quota must be checked before relying on them for long-running recovery. A hard runner loss between two remote checkpoint publications can still lose work after the last published checkpoint; the design must minimize that window and report it honestly.

## Safety gate

No workflow, action, build, or test may be started automatically as part of this preparation. The current branch is `ci/darklab-pipeline-audit`; do not edit `.pipeline/run-cook`, do not touch `master`, and do not merge PR #1. Before any execution, complete static review of every workflow trigger and every state transition, present the proposed workflow diff, and obtain explicit approval.


## Recovery engine integration (first implementation)

`Tools/DarkLabResume/recovery_engine.py` now uses the same `ResumeStore` instance and SQLite database as the resume manager. It is the first integrated recovery layer, not a production UAT/UBT adapter yet.

- The orchestrator calls `begin` before executing a unit. A verified completed unit returns `skip_completed` and its command is not launched.
- Failed commands are captured to per-attempt logs. The analyzer classifies only explicitly supported signatures and stores the diagnosis, confidence, evidence, log path, and log SHA-256 in `recovery_events`.
- The initial automatic action is intentionally narrow: bounded exponential retry for known transient network/service signatures. It does not rewrite source code, delete files, change toolchains, or guess at compiler fixes.
- Unknown failures and non-transient failures are marked for review rather than disguised as success. The caller receives a nonzero result.
- Each retry has a distinct idempotency key. Repeated recovery runs are bounded, and retry history is stored in `recovery_attempts`.
- A successful command must declare output paths; the manager hashes and checkpoints them before reporting the unit complete.
- The resume manager's `fail` transition now only applies to active units. A late failure cannot overwrite a unit already marked complete.
- The isolated integration tests are in `Tools/DarkLabResume/test_recovery_engine.py`. They cover a simulated transient failure followed by success, completed-unit skipping, unknown-error handling, and protection of completed units. They have been authored but not executed in this preparation.

### Current integration boundary

The recovery engine is callable as a unit runner and shares the resume database, but the existing Cook and Package GitHub Actions workflows have not yet been changed to invoke it. Before wiring those workflows, each stage needs a reviewed adapter that defines stable unit boundaries, input fingerprints, output declarations, command arguments, time budgets, and checkpoint artifact publication. In particular, a single UAT BuildCookRun process cannot safely be treated as independently resumable per asset until UE4.19's exact Cook behavior is verified.

The recovery engine currently auto-retries transient network/service failures only. Compiler, linker, missing-input, permission, disk-space, and unknown failures are diagnosed and retained for the next repair-rule implementation; no speculative mutation is allowed.


## Manual recovery fallback integration (2026-12-25)

The last-resort manual gate is implemented in `Tools/DarkLabResume/manual_fallback.py` and shares the Resume Manager SQLite database.

- Recovery exhaustion now records `MANUAL_REPAIR_REQUIRED` and returns the exact operator message `Please repair manually`.
- While the gate remains required, another RecoveryOrchestrator invocation is blocked from launching the failed unit.
- A repair candidate must identify a commit/revision different from the failed revision. This is a guard only; it is not accepted as proof of a valid repair.
- The failed unit is rerun only after `REPAIR_SUBMITTED`. A changed input fingerprint is permitted only when the prior unit is `failed`; completed checkpoints still reject changed inputs.
- The gate transitions to `RESUMED` only after the same unit successfully executes and its declared outputs are checkpointed.
- Added an isolated, manual-only workflow at `.github/workflows/darklab-recovery-isolated-tests.yml`. It runs Python tests only and does not invoke Unreal, UAT, UBT, Gradle, or the production build workflows.
- Added `Documentation/DARKLAB_AUTOMATED_RECOVERY_GUIDE.md` with component responsibilities, state transitions, CLI usage, limitations, and the future production adapter/continuation pattern.

The isolated workflow has been authored but has not yet been dispatched. Therefore the new tests have not yet passed in GitHub Actions. Production UBT/UAT/Gradle adapters, durable cross-run state-artifact handoff, and automatic push-triggered continuation remain unimplemented. GitHub Actions cannot keep a runner alive indefinitely; the production fallback must publish a durable state bundle and continue in a new run after manual repair. The Actions run must report a truthful non-success status while the build is incomplete.
