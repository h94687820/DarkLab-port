# DarkLab Automated Recovery, Resume Manager & Manual Fallback

**Status:** Implementation guide for the isolated recovery subsystem.
**Scope:** Python recovery core and isolated GitHub Actions tests. This does not claim that UBT, UAT/Cook or Gradle production workflows are already integrated.

## 1. Design goals

The subsystem has three layers:

1. **Resume Manager** — records verified work units and outputs.
2. **Recovery Engine** — captures a failed command, classifies supported log signatures and applies only bounded, pre-approved recovery actions.
3. **Manual Fallback Gate** — the final safety layer. If automated recovery cannot safely recover a unit, it records MANUAL_REPAIR_REQUIRED, stops progression, and exposes the exact failed unit for human repair.

A failed unit must never be represented as completed. A workflow must not advance to dependent units while the current unit is incomplete.

## 2. State model

### Resume unit states

- running: the current unit is executing.
- complete: the command succeeded and all declared outputs were verified and fingerprinted.
- failed: the command or checkpoint validation failed.

Only complete units with valid output records may be skipped in a later run. A changed input fingerprint rejects reuse.

### Manual gate states

- MANUAL_REPAIR_REQUIRED: automated recovery could not proceed safely. The workflow must stop and print exactly: Please repair manually.
- REPAIR_SUBMITTED: a repair candidate revision has been supplied and differs from the failed revision. This is not proof that the repair works.
- RESUMED: the failed unit has subsequently executed successfully and its outputs have been checkpointed.

The gate shares the Resume Manager SQLite database. It does not maintain a second progress database.

## 3. Recovery sequence

1. The adapter registers a run and calls ResumeStore.begin.
2. If the unit is already complete and its outputs remain valid, the adapter skips it.
3. Otherwise, the Recovery Engine runs the command and captures combined stdout/stderr to a per-attempt log.
4. The analyzer matches explicit known signatures and stores classification, evidence, confidence, exit code, log path and SHA-256.
5. Only known transient network/service failures receive bounded exponential retry. The engine does not edit C++ source, delete files, change toolchains or guess at compiler fixes.
6. If the command succeeds, the declared outputs are verified and checkpointed.
7. If recovery is exhausted or the error is unsupported, the unit remains incomplete and the manual gate is set to MANUAL_REPAIR_REQUIRED.
8. The workflow stops dependent work and emits Please repair manually.
9. A human repair is committed. The new revision is recorded as a repair candidate; merely changing the revision does not clear the gate.
10. The failed unit is executed again with the same run/task/unit identity and compatible input fingerprint. The gate changes to RESUMED only after the unit is complete and its outputs pass checkpoint validation.
11. Only then may dependent units continue. Previously completed units are reused only after output verification.

## 4. What resume really means

A saved percentage is not a resumable checkpoint. Resume is valid only when:
- the underlying tool exposes a real continuation token/state, or
- work is split into independent units with verified outputs, or
- the tool itself can safely detect and reuse completed actions.

For UE 4.19:
- UBT can reuse up-to-date completed actions, but a compiler process interrupted inside one translation unit is not assumed to resume mid-file.
- A single RunUAT BuildCookRun process is not an independently resumable per-asset job. Cook package-level continuation must be proven against exact UE 4.19 source and persisted metadata before being claimed.
- Gradle resumes at task/cache boundaries, not arbitrary points inside a task.
- GitHub-hosted runners are ephemeral. SQLite and output files must be uploaded as immutable artifacts and restored together. Artifact expiry and storage limits remain operational constraints.

## 5. Python components

### resume_manager.py

Core responsibilities:
- SQLite WAL and FULL synchronous commits.
- Run/task/unit identity and input fingerprints.
- Output inventory, SHA-256, size and filesystem metadata.
- begin, progress, checkpoint, verify-import, verify, seal, status and unit commands.
- Reject stale inputs and invalid or missing outputs.
- Prevent a late failure from overwriting a completed unit.

### recovery_engine.py

Core responsibilities:
- ErrorAnalyzer.analyze(log_text, exit_code): deterministic signature matching; unknown errors remain unknown.
- RecoveryOrchestrator.execute(...): begins or skips a unit, executes a command, captures logs, retries supported transient failures within a fixed limit, and checkpoints declared outputs.
- SQLite recovery_events: diagnostic evidence and log fingerprints.
- SQLite recovery_attempts: idempotency records for bounded recovery attempts.

Automatic action currently supported: retry known transient network/service failures only. Compiler, disk-space, permission, missing-input and unknown errors are diagnostic/manual cases. No general-purpose source-code auto-repair is implemented.

### manual_fallback.py

ManualRecoveryGate adds the last-resort state machine to the same SQLite connection:

- require_manual_repair(...) records the failed revision and diagnosis.
- submit_repair(...) requires a different revision and moves to REPAIR_SUBMITTED.
- mark_resumed(...) refuses to clear the gate until Resume Manager reports the failed unit as complete.

CLI examples:

```bash
python3 Tools/DarkLabResume/manual_fallback.py --state-dir .darklab-resume/cook require \
  --run-id RUN_ID --task cook --unit UNIT_ID --failed-revision FAILED_SHA \
  --diagnosis-json '{"classification":"unknown","cause":"manual review required"}'

python3 Tools/DarkLabResume/manual_fallback.py --state-dir .darklab-resume/cook submit-repair \
  --run-id RUN_ID --task cook --unit UNIT_ID --repair-revision NEW_COMMIT_SHA

# First rerun the failed unit through its adapter and checkpoint its verified outputs.
python3 Tools/DarkLabResume/manual_fallback.py --state-dir .darklab-resume/cook mark-resumed \
  --run-id RUN_ID --task cook --unit UNIT_ID

python3 Tools/DarkLabResume/manual_fallback.py --state-dir .darklab-resume/cook status \
  --run-id RUN_ID --task cook --unit UNIT_ID
```

The revision comparison is a guard, not proof of correctness. Successful execution plus output verification is the actual release condition.

## 6. Isolated testing

Run locally:

```bash
python3 -m unittest discover -s Tools/DarkLabResume -p 'test_*.py' -v
```

Or start the manual-only GitHub Actions workflow:
- Name: DarkLab recovery and manual fallback isolated tests.
- File: .github/workflows/darklab-recovery-isolated-tests.yml.
- Trigger: workflow_dispatch only.
- Runs Python tests in temporary directories.
- Does not clone Epic Unreal Engine, invoke UBT/UAT, run Gradle, or touch project build outputs.

The workflow must be run and its logs reviewed before claiming the suite passes.

## 7. GitHub Actions integration pattern

Do not leave a GitHub-hosted job waiting indefinitely. Jobs have finite execution limits and runners are ephemeral.

Production integration should use two bounded runs:

1. **Build/recovery run:** restore the relevant stage checkpoint, invoke the adapter, and if the manual gate is reached, upload a sealed state bundle and diagnostics. Print Please repair manually and stop before dependent jobs.
2. **Continuation run:** start after the manual fix is committed and explicitly identify the prior run/checkpoint. Restore the state bundle, verify the repair revision and imported outputs, submit the repair candidate, and rerun only the failed unit. Release the gate only after successful output checkpointing, then continue downstream units.

A workflow_dispatch continuation is the safest first implementation because it makes the source run and repair commit explicit. Automatic push detection can be added only after a durable, authenticated mapping from the new commit to the exact pending recovery record exists. A plain push trigger without that mapping could resume the wrong build or use stale state.

Never mark an incomplete build as a successful completed build merely to avoid a red Actions badge. The build's business state and the Actions run status are separate concepts. The user-facing message can be Please repair manually; the job should still use a truthful non-success status when it has not completed.

## 8. Security and integrity

- Never store tokens, passwords or secrets in SQLite, manifests, logs or artifacts.
- Keep state bundles scoped to a single repository, branch, run, stage and unit.
- Validate artifact provenance, run ID, commit SHA, toolchain and input fingerprints before reuse.
- Treat uploaded artifacts and logs as untrusted input.
- Do not automatically execute shell text extracted from logs.
- Use argument arrays rather than shell interpolation for adapter commands.
- Apply bounded retries, timeouts and repair budgets.
- Never delete or overwrite a last-known-good checkpoint during repair.
- If a repair changes a unit's inputs, invalidate that unit and all dependent checkpoints whose fingerprints include those inputs.

## 9. Current implementation boundary

Implemented in this branch:
- Resume Manager state and verified-output core.
- Conservative Recovery Engine and log evidence storage.
- Manual fallback state machine sharing the same SQLite database.
- Isolated tests for transient retry, unknown failure, completed-unit protection and manual-gate transitions.
- Manual-only isolated GitHub Actions test workflow.

Not yet implemented or proven:
- Production adapters for UBT, UAT/Cook and Gradle.
- Remote durable checkpoint publication and restoration across workflow runs.
- Automatic repair of compiler/source errors.
- Exact UE 4.19 package-level Cook continuation.
- Automatic push-triggered continuation from a manual repair commit.
- End-to-end production build recovery.

Do not describe any of those as complete until code, workflow integration and execution evidence exist.


## 10. Cross-workflow checkpoint demonstration

A two-run synthetic demonstration was added to prove that SQLite state and verified unit outputs can cross the GitHub Actions runner boundary:

- `Tools/DarkLabResume/checkpoint_e2e.py` has `prepare` and `continue` phases.
- `darklab-recovery-checkpoint-prepare.yml` creates six completed units, forces unit 7 into manual fallback, seals the SQLite database/manifest, and uploads the state directory, output files and logs as `darklab-recovery-checkpoint`.
- `darklab-recovery-checkpoint-continue.yml` accepts the source run ID, downloads that exact artifact, verifies the six prior outputs, submits a repair revision, reruns unit 7, then executes units 8-10.
- During continuation, units 1-6 are invoked with commands that would exit 99 if actually launched. Passing requires Resume Manager to skip them from their verified checkpoints.
- The final phase requires all ten units and all ten output files to verify and seals a new manifest.
- The ordinary isolated test workflow also compiles the modules and runs both phases in a temporary directory as a smoke test.

These are synthetic workflow tests, not production UE builds. The prepare/continue pair must be run separately to validate actual artifact transfer between different GitHub workflow runs. The continuation workflow must be given the exact source run ID and a repair revision identifier.

## 11. Production checkpoint boundary

The synthetic cross-run artifact pattern is now available as a tested design candidate, but the production Cook workflow has not yet been changed. Before wiring it into the 6-hour Cook job, review:
- the exact artifact root layout and source-run provenance,
- how to checkpoint UAT outputs only after atomic completion,
- which Cook outputs can be reused without falsely claiming package-level mid-process resume,
- the exact UAT retry budget and log classification policy,
- how manual repair commits map to the pending run and its input fingerprints,
- whether the runner has enough time and disk for restore plus recovery.

A single UAT invocation is still one opaque unit unless it is safely partitioned or UE 4.19 itself provides a proven continuation mechanism. The checkpoint must not claim it can resume halfway through an asset/package based only on elapsed percentage.


### Automatic continuation trigger after a repair commit

The E2E continuation workflow now supports two entry paths:

- Manual: dispatch it and enter the prepare run ID.
- Marker push: after making the repair on `ci/darklab-pipeline-audit`, add/update `.pipeline/manual-recovery-run` in the same commit. Its only content must be the numeric run ID printed by the prepare workflow. The push trigger reads that ID, downloads the checkpoint artifact from that exact run, and uses the pushed commit SHA as the repair revision.

Example marker content (replace with the actual prepare run ID):

```text
12345678901
```

The continuation script checks that the artifact's recorded run ID matches the selected source workflow run before it imports any state. This marker mechanism is currently for the synthetic E2E workflow only; do not use it to resume the real Cook workflow until production artifacts and unit adapters are integrated.


## 12. Registered automatic repair validation

The Recovery Engine now supports explicitly registered, code-defined repair handlers:

- An analyzer rule may classify a known failure as registered_repair.
- The stage adapter must provide a handler for that exact classification when constructing RecoveryOrchestrator.
- The handler receives a bounded context containing the run/task/unit identifiers, workspace, declared outputs, diagnosis and log path. It does not receive or execute shell text from the log.
- The handler is recorded as repair_applied or repair_failed in recovery_attempts. A repair key prevents the same registered repair from being applied repeatedly to the same unit/input/command.
- After a successful handler call, the same unit command is rerun within the same orchestrator invocation. Its declared outputs must still pass the normal checkpoint verification before the unit is marked complete.
- If no handler exists, the repair budget is exhausted, or the handler fails, the unit enters the existing manual fallback gate.

A synthetic rule (repairable-input-token) and handler exist only to validate this extension point. They are not an Unreal Engine repair rule and do not authorize arbitrary edits to project files.

New validation workflow:
- File: .github/workflows/darklab-recovery-auto-repair-validation.yml.
- Trigger: workflow_dispatch only.
- Runs the isolated Python integration tests and a synthetic 10-unit recovery scenario.
- The scenario completes units 1-6, forces a known unit-7 failure, applies the registered repair handler, reruns unit 7, completes units 8-10, then invokes units 1-6 with commands that exit 99 if launched. It requires those six units to be skipped from verified checkpoints and requires ten verified outputs in the final manifest.
- The test suite separately retains an unrecoverable/unknown-error case to verify that unsupported failures still enter MANUAL_REPAIR_REQUIRED.

This workflow has been authored but must not be described as passing until it is manually dispatched and its complete logs/artifact are inspected. It does not invoke Unreal, UBT, UAT/Cook, Gradle, or any production build workflow.

The CLI entry point currently has no generic way to load arbitrary repair handlers. Production stage adapters must register only narrowly scoped, reviewed handlers. The presence of this extension point does not mean compiler diagnostics, C++ source errors, or UE 4.19 Cook failures are automatically repairable.


## 13. UE 4.19 Android APK production adapter

The new manual-only workflow `.github/workflows/ue419-darklab-android-apk-recovery.yml` connects the Recovery Engine to two production stages:

1. Android target compile.
2. One combined UAT Cook/Stage/Pak/Package unit.

The adapter is `Tools/DarkLabResume/ue419_stage_runner.py`. It fingerprints the stage inputs, registers each unit in the existing SQLite ResumeStore, uses bounded recovery retries, writes SHA-256 output manifests, and routes unsupported failures through the manual-repair gate. A prior run can be restored using the workflow's `resume_run_id` input and the recovery-state, compile-binaries, and Gradle-project artifacts. The staged-payload artifact is preserved for diagnosis but is deliberately not restored into the new split pipeline, so old staged files cannot masquerade as fresh Stage/Pak/Package outputs.

The Cook+Package UAT call remains a single opaque unit. The workflow does not claim per-asset Cook continuation or arbitrary mid-Cook recovery. A failed UAT unit is rerun as a whole after a new revision. The Linux UE4Editor-Cmd host is rebuilt on continuation; it is not yet checkpointed across runs.

The APK is published only after checking the package ID, ZIP alignment, ARMv7/ARM64 native libraries, and at least 1 MiB of cooked PAK/OBB data embedded inside the APK, so the published APK is self-contained. This workflow is authored but must not be described as passing until manually dispatched and its logs and artifact are inspected. A real-device install and gameplay test remain necessary.


## 14. Diagnostic continuation mode — 2026-12-29

The manual production candidate workflow now has a diagnostic continuation path for its Compile and combined UAT Cook/Stage/Pak/Package stage adapters.

- The stage adapter captures the command's real exit code, stdout/stderr log, log SHA-256, and output-validation result.
- It deliberately returns exit code 0 to GitHub Actions after recording the real result. This is a control-flow signal only; it does not mark build output complete.
- A non-zero command or a command that exits zero but fails output validation is recorded as `failed` in this legacy stage-level mode; it is never labelled `partial_success`.
- Only a command that exits zero and passes output-manifest validation is recorded as `full_success`.
- Failed or unvalidated outputs are not checkpointed by this diagnostic path and cannot satisfy the validated-APK upload gate.
- Gradle rebind and Linux UE4Editor-Cmd preparation use `if: always()` plus `continue-on-error: true` so their failure does not suppress the later UAT diagnostic attempt. Their failures remain visible in Actions outcomes and logs.
- Diagnostic reports are written to `artifacts/diagnostics/continuation-events.jsonl` and `continuation-summary.json`.

Scope boundary: this is stage-level continuation. It does not continue inside a single opaque UBT or UAT process after that process aborts, and it does not provide per-asset or mid-Cook resume. It ensures a failed Compile stage does not automatically prevent later rebind/editor/UAT attempts. Missing prerequisites can still cause later stages to fail independently. Earlier toolchain acquisition and SDK setup steps remain strict prerequisites and can still stop the job.

No GitHub Actions workflow, build, UBT, UAT/Cook, Gradle, or APK test was dispatched or executed as part of this change. The synthetic tests are authored but not run.


## 15. Per-command diagnostic continuation — 2026-12-29

The production candidate workflow now has a command-batch adapter for the Compile and Cook/Package stages.

- Each declared command has a stable command_id, its own argv, real exit code, status, timestamps, log path, log SHA-256, and log size.
- A failed command does not stop later independent commands in the same batch.
- Each command has its own status: success, partial_success, failed, or blocked.
- A zero-exit command is success only when every declared outputs path is present and non-empty. A non-zero command is partial_success only when its declared partial_outputs are verified as non-empty files or directories created during that command inside the workspace.
- A dependent command may proceed after success or verified partial_success, provided its required paths are also present and non-empty.
- A dependent command is blocked after failed/blocked dependencies or missing/empty required paths.
- The adapter returns zero to GitHub Actions only as a continuation signal. The report retains each command's real exit code and result.
- The enclosing stage is success only when every command exits zero and the stage output manifest validates. Any failed, partial_success, or blocked command makes the stage failed; stages never use partial_success.
- The final workflow gate reports a failed build after diagnostics and artifact preservation if any required stage is not fully successful.
- The previous stage manifest is invalidated before a new diagnostic batch, preventing stale output evidence from being reused.
- Compile currently separates the Clang preflight from the Android target Build.sh invocation.
- UAT is split into a Cook invocation and a dependent Stage/Pak/Package invocation. Stage/Pak/Package is blocked when Cook fails without verified partial outputs; it may continue after Cook partial_success only when the declared cooked asset outputs pass freshness/type validation. Independent workflow work and diagnostics continue either way.

Important boundary:
- Build.sh remains one compiler command. If UBT/Build.sh internally aborts, this wrapper cannot continue individual translation units that UBT did not expose as independent invocations.
- Stage/Pak/Package remains one UAT command. This is intentionally not represented as three independently resumable commands because their internal dependencies and UE 4.19 output hand-off have not been proven safe.
- No per-asset Cook resume or arbitrary mid-process continuation is claimed.
- The workflow's earlier toolchain installation and engine dependency acquisition steps are still prerequisite steps; this command-batch change does not magically make a missing toolchain usable. Their failures must still be diagnosed from their own logs.
- The new synthetic tests are authored but have not been run. No GitHub Actions workflow or Unreal build was dispatched during this change.


## 16. Command partial success versus stage result — 2026-12-29

The command-batch contract was tightened to distinguish execution continuation from build success:

- success: command exit code is zero.
- partial_success: command exit code is non-zero, but every explicitly declared partial_outputs path exists, stays inside the workspace, and contains a non-empty file.
- failed: command exit code is non-zero and its declared partial outputs cannot be verified.
- blocked: a dependency did not produce success or verified partial success, or a required input path is missing/empty.

A command with verified partial outputs is eligible to satisfy a dependency, including a dependency declared in a later batch/stage. The runner reads the prior diagnostic summary and accepts only a source command recorded as success or verified partial_success. This allows later work to continue from usable outputs without rewriting the command's real result as success.

Partial output verification also rejects stale files: at least one non-empty file under each declared partial output must have been modified during the current command. Optional suffix filters restrict accepted files to expected native or cooked asset types. A leftover directory from an earlier workflow run cannot by itself turn a failed command into partial_success.

The enclosing stage has only success or failed as its build result. It is success only when every required command has exit code zero and the stage's final output manifest validates. A single partial_success, failed, or blocked command makes the stage failed. The wrapper's zero exit code remains a continuation-only signal for GitHub Actions and must never be interpreted as a successful build.

The production workflow now declares:
- Android target compile partial output: Binaries/Android.
- UAT Cook partial output: Saved/Cooked, restricted to cooked asset file types.
- UAT Stage/Pak/Package partial output: Saved/StagedBuilds, restricted to APK/PAK/OBB payloads.

These are eligibility checks for downstream diagnostic continuation, not proof that the final APK is valid. The existing APK manifest validation and final workflow gate remain authoritative.

Synthetic tests cover:
- a non-zero command with verified partial output allowing its dependent command to run while the enclosing stage remains failed;
- a non-zero command without verified partial output blocking its dependent command;
- independent commands continuing after another command fails.

The updated tests have been authored but must be executed before this behavior is considered runtime-verified. The production workflow has not yet been dispatched.
## 17. Independent UE 4.19 Android production stages — 2026-12-29

The production candidate workflow now represents the packaging path as separate dependent diagnostic stages:

1. `compile`: Clang preflight followed by the Android target `Build.sh` invocation.
2. `uat-preflight`: runs this exact engine's `BuildCookRun -Help` and requires the independent stage switches before downstream work is allowed.
3. `cook`: UAT `BuildCookRun -cook`; validates non-empty `Saved/Cooked` outputs.
4. `stage`: UAT `BuildCookRun -skipcook -stage -skippackage`; validates non-empty `Saved/StagedBuilds` outputs. It deliberately does not pass `-skippak`, because that switch means to reuse an already-built pak.
5. `pak`: UAT `BuildCookRun -skipcook -skipstage -pak -skippackage`; validates that a non-empty `.pak` exists in the staged tree.
6. `package`: UAT `BuildCookRun -skipcook -skipstage -skippak -package`; validates the resulting APK's package ID, ZIP alignment, ARMv7 and ARM64 UE libraries, and embedded cooked payload before writing the final APK artifact.

The UAT preflight records the exact UE 4.19 help output and fails closed if a required switch is absent. Each stage is a separate command batch and writes its own checkpoint manifest and command event records. Downstream stages reference the exact upstream stage/command identifier. A verified partial result can permit downstream diagnostics to proceed, but the failed upstream stage remains failed and the final build gate remains red.

The stage split uses BuildCookRun's stage-selection/skip switches. It is a diagnostic decomposition, not a claim that Unreal's internal operations are resumable at arbitrary points. The exact behavior of the UE 4.19 AutomationTool build must still be confirmed by its own `BuildCookRun -Help` output and by a production run; a synthetic test cannot prove UAT's filesystem hand-off.

The final APK artifact gate now requires `artifacts/checkpoints/package.json`, not the retired combined `cook-package.json`.

Synthetic regression coverage was added for:
- rejecting a command's self-dependency;
- independent Cook, Stage and Pak output-manifest validation;
- the existing success/partial_success/failed/blocked dependency and continuation cases.

The tests and workflow have not been executed as part of this edit. Do not call the production workflow complete or passing until Python syntax checks, the full isolated unit suite, YAML validation, and a manually dispatched UE 4.19 run have been inspected. This edit did not dispatch GitHub Actions or invoke Unreal.
