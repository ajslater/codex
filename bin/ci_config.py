#!/usr/bin/env python3
"""
Read a project's CI settings from [tool.devenv.ci] in pyproject.toml.

The devenv-check gate runs this and passes what it prints on as its outputs.
bin/lint-ci.sh runs it with --check, so a mistake fails make lint, not a
release. Every key is optional; these are the defaults:

  [tool.devenv.ci]
  target = ""               # the CI image's Dockerfile stage; "" is the last
  container = true          # false runs the checks natively on the runner
  runner = "ubuntu-latest"  # the runner of the check jobs
  docker-release = false    # release the Dockerfile's last stage to ghcr.io

  # One parallel check job each. Without any: Lint, Test and Build Dist.
  [[tool.devenv.ci.check]]
  name = "Test"             # the job name
  make = "test"             # the make targets it runs
  junit = true              # publish test-results/pytest (default false)
  dist = false              # upload dist/ as python-dist; exactly one check

Prints ci-target=, container=, runner=, docker= and matrix= lines, the matrix
as one line of JSON. docker-release needs a target, or the release image would
be the CI image, and container = true.

Standard library only; Python 3.11 for tomllib. An invalid table exits 2.
"""

from __future__ import annotations

import json
import os
import sys
import tomllib
from argparse import ArgumentParser, RawDescriptionHelpFormatter
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

TABLE: Final = "tool.devenv.ci"
# What devenv-check did before the table existed.
DEFAULTS: Final = MappingProxyType(
    {
        "target": "",
        "container": True,
        "runner": "ubuntu-latest",
        "docker-release": False,
    }
)
DEFAULT_CHECKS: Final = (
    {"name": "Lint", "make": "lint", "junit": False, "dist": False},
    {"name": "Test", "make": "test", "junit": True, "dist": False},
    {"name": "Build Dist", "make": "build", "junit": False, "dist": True},
)
CHECK_STRINGS: Final = ("name", "make")
CHECK_FLAGS: Final = ("junit", "dist")
# A key that may be empty: "" builds the Dockerfile's last stage.
MAY_BE_EMPTY: Final = frozenset(("target",))
EXIT_CONTENT_ERROR: Final = 2


class CIConfigError(Exception):
    """[tool.devenv.ci] is not a valid table."""


def _expect(value: object, kind: type, where: str) -> Any:
    """Return value if it is exactly of kind, a one-line string if a string."""
    # type(), not isinstance(): no int stands in for a bool.
    if type(value) is not kind:
        expected = "a string" if kind is str else "true or false"
        reason = f"{where} must be {expected}"
        raise CIConfigError(reason)
    if isinstance(value, str) and ("\n" in value or "\r" in value):
        reason = f"{where} must be one line"
        raise CIConfigError(reason)
    return value


def _string(value: object, where: str, *, may_be_empty: bool = False) -> str:
    text = _expect(value, str, where)
    if not (may_be_empty or text.strip()):
        reason = f"{where} must not be empty"
        raise CIConfigError(reason)
    return text


def _unknown_key(table: Mapping[str, object], known: Sequence[str], where: str) -> None:
    unknown = sorted(set(table) - set(known))
    if unknown:
        reason = f"{where} has an unknown key: {unknown[0]}"
        raise CIConfigError(reason)


def _table(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return [tool.devenv.ci], or an empty table."""
    node: Any = document
    path = []
    for key in TABLE.split("."):
        path.append(key)
        node = node.get(key, {})
        if not isinstance(node, dict):
            reason = f"{'.'.join(path)} must be a table"
            raise CIConfigError(reason)
    return node


def _check(number: int, combo: object) -> dict[str, str | bool]:
    where = f"[[{TABLE}.check]] number {number}"
    if not isinstance(combo, dict):
        reason = f"{where} must be a table"
        raise CIConfigError(reason)
    _unknown_key(combo, (*CHECK_STRINGS, *CHECK_FLAGS), where)
    check: dict[str, str | bool] = {}
    for key in CHECK_STRINGS:
        if key not in combo:
            reason = f"{where} needs {key}"
            raise CIConfigError(reason)
        check[key] = _string(combo[key], f"{where}: {key}")
    for key in CHECK_FLAGS:
        check[key] = _expect(combo.get(key, False), bool, f"{where}: {key}")
    return check


def _checks(table: Mapping[str, Any]) -> list[dict[str, str | bool]]:
    if "check" not in table:
        return [dict(check) for check in DEFAULT_CHECKS]
    combos = table["check"]
    if not isinstance(combos, list):
        reason = f"{TABLE}.check must be an array of tables, [[{TABLE}.check]]"
        raise CIConfigError(reason)
    checks = [_check(number, combo) for number, combo in enumerate(combos, 1)]
    dists = sum(1 for check in checks if check["dist"])
    if dists != 1:
        reason = f"exactly one [[{TABLE}.check]] must have dist = true, not {dists}"
        raise CIConfigError(reason)
    return checks


def _settings(table: Mapping[str, Any]) -> dict[str, str | bool]:
    settings: dict[str, str | bool] = {}
    for key, default in DEFAULTS.items():
        where = f"{TABLE}.{key}"
        value = table.get(key, default)
        if isinstance(default, str):
            settings[key] = _string(value, where, may_be_empty=key in MAY_BE_EMPTY)
        else:
            settings[key] = _expect(value, bool, where)
    if settings["docker-release"]:
        if not settings["target"]:
            reason = (
                f"{TABLE}.docker-release needs a target, the CI stage: without"
                " one the release image would be the CI image"
            )
            raise CIConfigError(reason)
        if not settings["container"]:
            reason = f"{TABLE}.docker-release needs container = true"
            raise CIConfigError(reason)
    return settings


def _flag(value: object) -> str:
    return "true" if value else "false"


def read_config(document: Mapping[str, Any]) -> dict[str, str]:
    """Return the gate outputs a parsed pyproject.toml asks for."""
    table = _table(document)
    _unknown_key(table, (*DEFAULTS, "check"), TABLE)
    settings = _settings(table)
    checks = _checks(table)
    return {
        "ci-target": str(settings["target"]),
        "container": _flag(settings["container"]),
        "runner": str(settings["runner"]),
        "docker": _flag(settings["docker-release"]),
        "matrix": json.dumps(checks, separators=(",", ":")),
    }


def _write(outputs: Mapping[str, str], github_output: Path | None) -> None:
    lines = "".join(f"{key}={value}\n" for key, value in outputs.items())
    sys.stdout.write(lines)
    if github_output:
        with github_output.open("a", encoding="utf-8") as output:
            output.write(lines)


def _error(message: str) -> None:
    prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") == "true" else "ERROR: "
    sys.stderr.write(f"{prefix}{message}\n")


def build_parser() -> ArgumentParser:
    """Build the command line parser."""
    parser = ArgumentParser(
        description=__doc__, formatter_class=RawDescriptionHelpFormatter
    )
    parser.add_argument("--pyproject", type=Path, default=Path("pyproject.toml"))
    parser.add_argument(
        "--github-output", type=Path, help="also append the outputs to this file"
    )
    parser.add_argument(
        "--check", action="store_true", help="only validate the table; print nothing"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Print the gate outputs and return the exit status."""
    args = build_parser().parse_args(argv)
    try:
        with args.pyproject.open("rb") as pyproject:
            outputs = read_config(tomllib.load(pyproject))
    except (CIConfigError, OSError, tomllib.TOMLDecodeError) as exc:
        _error(f"{args.pyproject}: {exc}")
        return EXIT_CONTENT_ERROR
    if not args.check:
        _write(outputs, args.github_output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
