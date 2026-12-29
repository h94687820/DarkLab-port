#!/usr/bin/env bash
# Source this file at the beginning of a GitHub Actions bash run block.
# It disables fail-fast, retains pipefail, records uncaught non-zero commands,
# lets later commands run, and returns a partial step result at shell exit.
set +e
set +u
set -o pipefail

DARKLAB_SHELL_FAILURE_COUNT=0
DARKLAB_SHELL_EVENT_LOG="$RUNNER_TEMP/darklab-shell-events-$GITHUB_RUN_ID.tsv"

darklab_record_shell_failure() {
  local rc="$1"
  local line="$2"
  local command="$3"
  local pipeline_first_status="$4"
  local escaped_command
  printf -v escaped_command '%q' "$command"
  DARKLAB_SHELL_FAILURE_COUNT=$((DARKLAB_SHELL_FAILURE_COUNT + 1))
  printf 'PARTIAL_SUCCESS\t%s\t%s\t%s\t%s\n' "$line" "$rc" "$pipeline_first_status" "$escaped_command" >> "$DARKLAB_SHELL_EVENT_LOG" 2>/dev/null || true
  printf 'DARKLAB_COMMAND_PARTIAL_SUCCESS line=%s exit_code=%s pipeline_first_status=%s command_context=%s\n' "$line" "$rc" "$pipeline_first_status" "$escaped_command" >&2
}

darklab_finish_shell_step() {
  local original_rc="$?"
  trap - EXIT ERR
  if [ "$DARKLAB_SHELL_FAILURE_COUNT" -gt 0 ]; then
    printf 'DARKLAB_SHELL_STEP_STATUS=PARTIAL_SUCCESS failures=%s\n' "$DARKLAB_SHELL_FAILURE_COUNT"
    exit 1
  fi
  if [ "$original_rc" -ne 0 ]; then
    printf 'DARKLAB_SHELL_STEP_STATUS=PARTIAL_SUCCESS exit_code=%s\n' "$original_rc"
    exit "$original_rc"
  fi
  printf 'DARKLAB_SHELL_STEP_STATUS=SUCCESS\n'
  exit 0
}

trap 'darklab_record_shell_failure "$?" "$LINENO" "$BASH_COMMAND" "$PIPESTATUS"' ERR
trap 'darklab_finish_shell_step' EXIT
