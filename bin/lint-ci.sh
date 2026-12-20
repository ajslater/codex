#!/usr/bin/env bash
# Lint checks for ci
set -euxo pipefail

BIN_DIR=$(dirname "${BASH_SOURCE[0]}")
# shellcheck source=bin/_lib.sh
. "$BIN_DIR/_lib.sh"

# [tool.devenv.ci], which the CI gate reads, so a mistake fails here and not
# in a release. uv finds a Python with tomllib and leaves the venv alone.
if [[ -f pyproject.toml ]]; then
  uv run --no-project --python '>=3.11' "$BIN_DIR/ci_config.py" --check
fi

# Every workflow, so ci.yml's calls into the devenv-* workflows are checked.
# The files are named: bare actionlint finds them by a .git entry, and the CI
# image has none (.dockerignore). Given .git, named files are checked the same
# way, calls into local reusable workflows included; without it that one check
# is skipped.
shopt -s nullglob
files=(.github/workflows/*.yml .github/workflows/*.yaml)
if ((${#files[@]})) && need actionlint; then
  actionlint "${files[@]}"
fi
