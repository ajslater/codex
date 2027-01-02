DEVENV_API_TYPES := 1
export DEVENV_API_TYPES

# Dummy target for mbake linting
.PHONY: all
all:: ;

.PHONY: build-api-types
## Write the frontend's API types from the backend's schema
## @category Build
build-api-types:
	uv run bin/build-api-types.py

.PHONY: lint-api-types
## Check that the frontend's API types are current
## @category Lint
lint-api-types:
	uv run bin/build-api-types.py --check

.PHONY: lint
## Check the frontend's API types too
## @category Lint
lint:: lint-api-types

# The types are current before anything reads them. These have their recipes in
# frontend.mk, which must be included after this file: test-frontend is a ::
# target, and its rules run in include order.
.PHONY: typecheck-frontend
typecheck-frontend: lint-api-types

.PHONY: test-frontend
test-frontend:: lint-api-types

.PHONY: build-frontend
build-frontend: lint-api-types
