SHELL := /usr/bin/env bash

include cfg/codex.mk
include cfg/django.mk
include cfg/api_types.mk
include cfg/frontend.mk
include cfg/python.mk
include cfg/docker.mk
include cfg/ci.mk
include cfg/gha_std.mk
include cfg/docs.mk
include cfg/node.mk
include cfg/node_root.mk
include cfg/web.mk
include cfg/vue.mk
include cfg/common.mk
include cfg/help.mk

.PHONY: all
