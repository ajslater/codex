#!/usr/bin/env python3
"""Django's command-line utility for administrative tasks."""

import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRUNE = frozenset({"build", "dist", "docs", "node_modules", "test", "tests"})


def _pyproject() -> dict:
    """Read the project's pyproject.toml, if it has one."""
    pyproject = ROOT / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    with pyproject.open("rb") as f:
        return tomllib.load(f)


def _module_root(config: dict) -> Path:
    """
    Find the directory that holds the project's packages.

    That is uv's module-root, which a project with its django code in a
    subdirectory such as backend/ already declares. Unset means the project
    root here, not uv's own default of src/.
    """
    build = config.get("tool", {}).get("uv", {}).get("build-backend", {})
    return ROOT / build.get("module-root", "")


def _from_pyproject(config: dict) -> str | None:
    """Read an explicitly configured settings module."""
    return config.get("tool", {}).get("devenv", {}).get("django-settings-module")


def _is_settings_package(pkg: Path) -> bool:
    """Test if a dir is a package that holds a settings module or package."""
    if (
        not pkg.is_dir()
        or pkg.name.startswith((".", "_"))
        or pkg.name in PRUNE
        or not (pkg / "__init__.py").is_file()
    ):
        return False
    return (pkg / "settings.py").is_file() or (
        pkg / "settings" / "__init__.py"
    ).is_file()


def _discover(module_root: Path) -> str:
    """Find the sole <package>/settings module or package in the module root."""
    candidates = sorted(
        pkg.name for pkg in module_root.iterdir() if _is_settings_package(pkg)
    )
    if len(candidates) == 1:
        return f"{candidates[0]}.settings"
    reason = (
        f"Found {len(candidates)} django settings modules in {module_root}: "
        f"{candidates}. "
        "Set [tool.devenv] django-settings-module in pyproject.toml."
    )
    raise RuntimeError(reason)


def main():
    """Run the server."""
    config = _pyproject()
    module_root = _module_root(config)
    # Python puts the script's own bin/ first on sys.path, not the packages'
    # directory, so the project would come from whatever copy the venv
    # installed (another worktree's editable install, say). Put that directory
    # first, as a manage.py beside the packages gets for free.
    sys.path.insert(0, str(module_root))
    # Not setdefault: its argument runs first, and _discover() raises in a
    # project with two settings modules even when the variable picks one.
    if not os.environ.get("DJANGO_SETTINGS_MODULE"):
        os.environ["DJANGO_SETTINGS_MODULE"] = _from_pyproject(config) or _discover(
            module_root
        )
    try:
        from django.core.management import (
            execute_from_command_line,
        )
    except ImportError as exc:
        reason = (
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        )
        raise ImportError(reason) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
