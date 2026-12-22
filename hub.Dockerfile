###############################################################################
# docker.io/ajslater/codex: DEPRECATED mirror of the ghcr.io image.
#
# Identical layers to ghcr.io/ajslater/codex:<version>; only the image config
# differs (one ENV, three labels) so codex can tell admins to switch registries.
# No RUN steps, so no QEMU is needed to build both architectures.
# Built and pushed by the Docker Hub job of .github/workflows/ci.yml
# (devenv-docker-hub.yml), which annotates the index from these labels.
###############################################################################
ARG VERSION=dev
FROM ghcr.io/ajslater/codex:${VERSION}
ARG VERSION
LABEL org.opencontainers.image.base.name="ghcr.io/ajslater/codex:${VERSION}" \
    org.opencontainers.image.deprecated="true" \
    org.opencontainers.image.description="DEPRECATED: this image has moved to ghcr.io/ajslater/codex"
ENV DOCKER_IMAGE_DEPRECATED=1
