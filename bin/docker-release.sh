#!/usr/bin/env bash
# Push a project's multi-arch Docker image indexes.
#
# Usage: bin/docker-release.sh [--dry-run] manifest|mirror
#
# devenv-docker.yml and devenv-docker-hub.yml run it after their builds.
#
#   manifest  Join $IMAGE:$VERSION-amd64 and $IMAGE:$VERSION-arm64 into the
#             index $IMAGE:$VERSION, and $IMAGE:latest for a final version.
#   mirror    Build hub.Dockerfile, which is FROM $IMAGE:$VERSION and takes
#             the build arg VERSION, for each platform, push each image by
#             digest to $HUB_IMAGE, then join them into the index
#             $HUB_IMAGE:$VERSION and $HUB_IMAGE:latest. Only a final version
#             is mirrored.
#
# Each index is annotated with every org.opencontainers.image.* label of its
# amd64 image, so the Dockerfile's labels are the one place that says them.
#
# A dry run reads the registries and writes nothing: manifest prints the index
# it would push, and mirror prints its builds.
#
# Environment:
#   IMAGE      the image, ghcr.io/<owner>/<repo> in CI
#   HUB_IMAGE  the mirror, docker.io/<owner>/<repo> in CI; mirror only
#   VERSION    the version in pyproject.toml
#   FINAL      true for a final X.Y.Z version; read from VERSION when unset
#   DOCKER_RELEASE_DRY_RUN  1 is the same as --dry-run
set -euo pipefail

DRY_RUN=${DOCKER_RELEASE_DRY_RUN:-0}
ARCHES=(amd64 arm64)
LABEL_PREFIX=org.opencontainers.image.
HUB_DOCKERFILE=hub.Dockerfile

usage() {
  echo "Usage: bin/docker-release.sh [--dry-run] manifest|mirror"
}

in_actions() {
  [ "${GITHUB_ACTIONS:-}" = true ]
}

die() {
  if in_actions; then
    echo "::error::$*" >&2
  else
    echo "ERROR: $*" >&2
  fi
  exit 1
}

warn() {
  if in_actions; then
    echo "::warning::$*" >&2
  else
    echo "WARNING: $*" >&2
  fi
}

summary() {
  if [ "${GITHUB_STEP_SUMMARY:-}" != "" ]; then
    echo "$*" >>"$GITHUB_STEP_SUMMARY"
  fi
}

# Print a command as it runs.
show() {
  printf '+'
  printf ' %q' "$@"
  printf '\n'
}

# Every registry write goes through run, so --dry-run can skip it.
run() {
  show "$@"
  if [ "$DRY_RUN" = 1 ]; then
    echo "  (dry run: not run)"
    return 0
  fi
  "$@"
}

###############################################################################
# Arguments
###############################################################################
CMD=""
while [ $# -gt 0 ]; do
  case "$1" in
  --dry-run) DRY_RUN=1 ;;
  -h | --help)
    usage
    exit 0
    ;;
  manifest | mirror)
    [ "$CMD" = "" ] || die "more than one subcommand given"
    CMD=$1
    ;;
  *)
    usage >&2
    die "unknown argument $1"
    ;;
  esac
  shift
done
if [ "$CMD" = "" ]; then
  usage >&2
  die "no subcommand given"
fi

[ "${IMAGE:-}" != "" ] || die "IMAGE is not set"
[ "${VERSION:-}" != "" ] || die "VERSION is not set"
if [ "${FINAL:-}" = "" ]; then
  # release_info.py's rule.
  if [[ $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    FINAL=true
  else
    FINAL=false
  fi
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

if [ "$DRY_RUN" = 1 ]; then
  echo "DRY RUN: registry writes are printed, not run."
fi

###############################################################################
# The index: the global array args holds docker's arguments
###############################################################################

# Start an imagetools create. Given --dry-run it prints the index instead of
# pushing it, so a dry run still reads every source.
start_index() {
  args=(buildx imagetools create)
  if [ "$DRY_RUN" = 1 ]; then
    args+=(--dry-run)
  fi
}

# Annotate the index with the image's OCI labels.
add_annotations() {
  local ref=$1 labels line count=0
  labels=$(docker buildx imagetools inspect "$ref" --format '{{json .Image.Config.Labels}}') ||
    die "could not read the labels of $ref"
  jq -r --arg prefix "$LABEL_PREFIX" '(. // {}) | to_entries | sort_by(.key)[]
    | select(.key | startswith($prefix)) | "index:\(.key)=\(.value)"' \
    <<<"$labels" >"$TMP/annotations" || die "could not parse the labels of $ref"
  while IFS= read -r line; do
    args+=(--annotation "$line")
    count=$((count + 1))
  done <"$TMP/annotations"
  if [ "$count" = 0 ]; then
    warn "$ref has no $LABEL_PREFIX* labels, so the index has no annotations"
  fi
}

add_tags() {
  local image=$1
  args+=(--tag "$image:$VERSION")
  if [ "$FINAL" = true ]; then
    args+=(--tag "$image:latest")
  fi
}

push_index() {
  local image=$1
  show docker "${args[@]}"
  docker "${args[@]}" || die "could not push the index $image:$VERSION"
  if [ "$DRY_RUN" != 1 ]; then
    summary "- Pushed \`$image:$VERSION\` (final: $FINAL)."
  fi
}

###############################################################################
# manifest
###############################################################################
cmd_manifest() {
  local arch
  start_index
  add_annotations "$IMAGE:$VERSION-${ARCHES[0]}"
  add_tags "$IMAGE"
  for arch in "${ARCHES[@]}"; do
    args+=("$IMAGE:$VERSION-$arch")
  done
  push_index "$IMAGE"
}

###############################################################################
# mirror
###############################################################################

# Build hub.Dockerfile for one platform and push it by digest, untagged.
# No RUN steps, so no QEMU: buildx writes a new image config over the same
# layers.
build_mirror() {
  local arch=$1 digest
  run docker buildx build --file "$HUB_DOCKERFILE" --platform "linux/$arch" \
    --build-arg "VERSION=$VERSION" --provenance=false --sbom=false \
    --output "type=image,name=$HUB_IMAGE,push-by-digest=true,name-canonical=true,push=true" \
    --metadata-file "$TMP/$arch.json" . ||
    die "could not build the $arch mirror image"
  if [ "$DRY_RUN" = 1 ]; then
    return 0
  fi
  digest=$(jq -r '."containerimage.digest" // empty' "$TMP/$arch.json") ||
    die "could not read the digest of the $arch mirror image"
  [ "$digest" != "" ] || die "the $arch mirror build reported no digest"
  sources+=("$HUB_IMAGE@$digest")
}

cmd_mirror() {
  local arch
  [ "$FINAL" = true ] || die "only a final version is mirrored, not $VERSION"
  [ "${HUB_IMAGE:-}" != "" ] || die "HUB_IMAGE is not set"
  [ -f "$HUB_DOCKERFILE" ] || die "no $HUB_DOCKERFILE to build the mirror from"
  sources=()
  for arch in "${ARCHES[@]}"; do
    build_mirror "$arch"
  done
  if [ "$DRY_RUN" = 1 ]; then
    echo "mirror: a dry run pushes no images, so it makes no index"
    return 0
  fi
  start_index
  add_annotations "${sources[0]}"
  add_tags "$HUB_IMAGE"
  args+=("${sources[@]}")
  push_index "$HUB_IMAGE"
}

###############################################################################
# Main
###############################################################################
case "$CMD" in
manifest) cmd_manifest ;;
mirror) cmd_mirror ;;
esac
