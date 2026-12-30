"""
The README's supported browsers against the floor in .browserslistrc.

devenv owns .browserslistrc, so the floor moves with a `make update-devenv`.
This test then fails until the README's table moves with it.
"""

from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def test_readme_lists_the_floor() -> None:
    """The README's table has every browser of the floor at its version."""
    lines = (_ROOT / ".browserslistrc").read_text(encoding="utf-8").splitlines()
    floor = {
        line.strip().replace(" >= ", " ")
        for line in lines
        if line.strip() and not line.startswith("#")
    }
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.partition("### Supported Browsers\n")[2].partition("\n### ")[0]
    cells = {cell.strip() for cell in section.split("|")}
    assert floor
    assert floor <= cells
