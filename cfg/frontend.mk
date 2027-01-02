DEVENV_FRONTEND := 1
export DEVENV_FRONTEND

# Dummy target for mbake linting
.PHONY: all
all:: ;

# These run the scripts of frontend/package.json. build and test:ci are
# required; clean and typecheck are optional, and dev is only for dev-frontend.

.PHONY: clean-frontend
## Clean frontend
## @category Clean
clean-frontend:
	bun run --cwd frontend --if-present clean

.PHONY: clean
## Clean frontend too
## @category Clean
clean:: clean-frontend

.PHONY: install-frontend
## Install frontend
## @category Install
install-frontend:
	cd frontend && bun install

.PHONY: install
## Install with all extras
## @category Install
install:: install-frontend

.PHONY: update-frontend
## Update deps for frontend
## @category Update
update-frontend:
	cd frontend && ../bin/update-deps-node.sh

.PHONY: update
## Update deps for frontend too
## @category Update
update:: update-frontend

# The root fix and lint run ESLint and Prettier on frontend/, so these two are
# not part of them.
.PHONY: fix-frontend
## Fix only frontend lint errors
## @category Fix
fix-frontend:
	bun run eslint_d --cache --fix frontend
	bun run prettier --write frontend

.PHONY: lint-frontend
## Lint only the frontend
## @category Lint
lint-frontend:
	bun run eslint_d --cache frontend
	bun run prettier --check frontend

.PHONY: typecheck-frontend
## Check the frontend's types
## @category Lint
typecheck-frontend:
	bun run --cwd frontend --if-present typecheck

.PHONY: lint
## Check the frontend's types too
## @category Lint
lint:: typecheck-frontend

.PHONY: test-frontend
## Run frontend tests
## @category Test
test-frontend::
	bun run --cwd frontend test:ci

.PHONY: test
## Run frontend tests too
## @category Test
test:: test-frontend

.PHONY: build-frontend
## Build frontend
## @category Build
build-frontend:
	bun run --cwd frontend build

.PHONY: build
## Build with frontend
## @category Build
build:: build-frontend

.PHONY: dev-frontend
## Run the frontend dev server
## @category Run
dev-frontend:
	bun run --cwd frontend dev
