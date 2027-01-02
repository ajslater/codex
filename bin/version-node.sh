#!/usr/bin/env bash
# Get or set the node version: ./package.json, and frontend/package.json too
# where there is one, so the two never differ.
set -euo pipefail
VERSION="${1:-}"
found=""
for dir in . frontend; do
  if [[ ! -f $dir/package.json ]]; then
    continue
  fi
  found=1
  if [[ $VERSION == "" ]]; then
    (cd "$dir" && bun pm pkg get name version)
  else
    # pkg set, unlike bun pm version, never commits or tags.
    (cd "$dir" && bun pm pkg set "version=$VERSION")
  fi
done
if [[ $found == "" ]]; then
  echo "ERROR: no package.json in $PWD" >&2
  exit 1
fi
