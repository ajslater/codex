"""
Codex's side of the contract with devenv's managed CI.

.github/workflows/ci.yml is devenv's managed copy and devenv tests it. Codex
supplies the settings in pyproject.toml's [tool.devenv.ci] and the Dockerfiles
those settings name: the check image is the Dockerfile stage named by target,
devenv-docker.yml builds the last stage with the build args VERSION and WHEEL,
and devenv-docker-hub.yml builds hub.Dockerfile with VERSION.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

_ROOT = Path(__file__).resolve().parent.parent
_FROM_RE = re.compile(r"^FROM\s+\S+(?:\s+AS\s+(?P<name>\S+))?", re.IGNORECASE)
_ARG_RE = re.compile(r"^ARG\s+(?P<name>[A-Za-z_]\w*)", re.IGNORECASE)
_BUILD_ARGS = ("VERSION", "WHEEL")


def _ci_settings() -> dict:
    with (_ROOT / "pyproject.toml").open("rb") as toml_file:
        return tomllib.load(toml_file)["tool"]["devenv"]["ci"]


@dataclass(slots=True)
class _Stage:
    """One Dockerfile stage: its name, declared args and body text."""

    name: str | None
    args: set[str] = field(default_factory=set)
    body: str = ""


def _stages(path: Path) -> list[_Stage]:
    """Return the Dockerfile's stages in order."""
    stages: list[_Stage] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := _FROM_RE.match(line):
            stages.append(_Stage(match["name"]))
        elif stages:
            if match := _ARG_RE.match(line):
                stages[-1].args.add(match["name"])
            stages[-1].body += line + "\n"
    return stages


def test_target_is_a_dockerfile_stage() -> None:
    """The CI image target names a stage of the Dockerfile."""
    names = {stage.name for stage in _stages(_ROOT / "Dockerfile")}
    assert _ci_settings()["target"] in names


def test_target_matches_compose() -> None:
    """Local CI (compose.yaml's ci service) builds the same stage as CI."""
    compose = yaml.safe_load((_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert compose["services"]["ci"]["build"]["target"] == _ci_settings()["target"]


def test_release_is_on() -> None:
    """The Docker release jobs run for codex."""
    assert _ci_settings()["docker-release"] is True


def test_last_stage_declares_version() -> None:
    """The image devenv-docker.yml builds, the last stage, takes VERSION."""
    assert "VERSION" in _stages(_ROOT / "Dockerfile")[-1].args


@pytest.mark.parametrize("arg", _BUILD_ARGS)
def test_build_arg_declared_where_used(arg: str) -> None:
    """Every stage that uses a build arg declares it, and one stage does."""
    users = [
        stage for stage in _stages(_ROOT / "Dockerfile") if f"${{{arg}}}" in stage.body
    ]
    assert users
    for stage in users:
        assert arg in stage.args, stage.name


def test_wheel_stage_declares_wheel() -> None:
    """The stage that installs the wheel takes WHEEL."""
    stages = {stage.name: stage for stage in _stages(_ROOT / "Dockerfile")}
    assert "WHEEL" in stages["wheel-installer"].args


def test_no_old_build_arg_names() -> None:
    """Nothing still uses the old CODEX_-prefixed build args."""
    for name in ("Dockerfile", "hub.Dockerfile"):
        text = (_ROOT / name).read_text(encoding="utf-8")
        assert "CODEX_VERSION" not in text, name
        assert "CODEX_WHEEL" not in text, name


def test_hub_from_uses_version() -> None:
    """The Docker Hub mirror is FROM the ghcr.io image of the same VERSION."""
    path = _ROOT / "hub.Dockerfile"
    lines = path.read_text(encoding="utf-8").splitlines()
    from_index = next(i for i, line in enumerate(lines) if _FROM_RE.match(line))
    assert lines[from_index].split()[1] == "ghcr.io/ajslater/codex:${VERSION}"
    assert any(_ARG_RE.match(line) for line in lines[:from_index])
    assert "VERSION" in _stages(path)[-1].args
