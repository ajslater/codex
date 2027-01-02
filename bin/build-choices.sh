#!/usr/bin/env bash
# Build json choices and their types for frontend using special script.
set -euo pipefail
THIS_DIR="$(dirname "$0")/.."
cd "$THIS_DIR" || exit 1
# This checkout's codex first: the environment may have another one installed.
export PYTHONPATH=".${PYTHONPATH:+:$PYTHONPATH}"
CHOICES_DIR=frontend/src/choices
# rm -rf "${CHOICES_DIR:?}"/* # breaks vite build
export UV_NO_DEV=1
# Every Vite and vitest start runs this. Never sync an environment that exists:
# a git worktree's .venv can be a link to the main checkout's, and a sync would
# install the worktree's codex there.
if [[ -d .venv ]]; then
  export UV_NO_SYNC=1
fi
uv run codex/choices/choices_to_json.py "$CHOICES_DIR"
