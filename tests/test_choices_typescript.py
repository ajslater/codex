"""
The TypeScript declarations written beside the choices JSON.

The frontend's type check cannot find a mistake inside one of them:
``skipLibCheck`` hides it. So the generator is tested here.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from codex.choices import choices_to_json
from codex.choices.choices_to_json import _DUMPS, _MAP_DUMPS, _OPEN_TABLES
from codex.choices.typescript import declaration

_REPO_ROOT = Path(__file__).parent.parent


def _declare(data, *, is_open: bool = False) -> str:
    """Return a declaration without its header, on one line."""
    text = declaration(json.dumps(data), is_open=is_open)
    return " ".join(text.split("\n", 1)[1].split())


def _generate(path: Path, hash_seed: str) -> dict[str, bytes]:
    """Run the generator as the build does, and return the files it writes."""
    env = {
        **os.environ,
        "PYTHONHASHSEED": hash_seed,
        "PYTHONPATH": str(_REPO_ROOT),
    }
    subprocess.run(  # noqa: S603
        [sys.executable, choices_to_json.__file__, str(path)],
        check=True,
        cwd=_REPO_ROOT,
        env=env,
    )
    return {child.name: child.read_bytes() for child in path.iterdir()}


class GeneratedFilesTestCase(TestCase):
    """The files of a real run."""

    def test_every_file_has_a_declaration_and_runs_agree(self) -> None:
        """A new choices file gets its types with no other step."""
        with TemporaryDirectory() as tmp_dir:
            paths = (Path(tmp_dir) / "1", Path(tmp_dir) / "2")
            # Another hash seed gives every set another order.
            first, second = (
                _generate(path, seed) for path, seed in zip(paths, "12", strict=True)
            )

        assert first == second
        json_names = {name for name in first if name.endswith(".json")}
        assert json_names == {
            *_DUMPS,
            *_MAP_DUMPS,
            "websocket-messages.json",
        }
        assert set(first) - json_names == {
            f"{name.removesuffix('.json')}.d.json.ts" for name in json_names
        }
        for name in json_names:
            is_open = name in _OPEN_TABLES
            expected = declaration(first[name].decode(), is_open=is_open)
            stem = name.removesuffix(".json")
            assert first[f"{stem}.d.json.ts"].decode() == expected

    def test_every_open_table_is_a_dumped_file(self) -> None:
        """A renamed file must not silently become closed."""
        dumped = {*_DUMPS, *_MAP_DUMPS}
        assert dumped >= _OPEN_TABLES


class ClosedDeclarationTestCase(TestCase):
    """A closed file is typed as what it holds."""

    def test_literals_nesting_and_awkward_keys(self) -> None:
        """Every JSON value, an empty string, and keys that need quotes."""
        data = {"map": {"": "", "a-b": 'say "é"'}, "pair": [1, -2.5], "off": False}
        assert _declare(data).startswith(
            'declare const _default: { readonly "map": { readonly "": "", '
            r'readonly "a-b": "say \"\u00e9\"", }, '
            'readonly "pair": readonly [ 1, -2.5, ], readonly "off": false, };'
        )
        assert _declare({"none": None, "rows": [], "map": {}}).startswith(
            'declare const _default: { readonly "none": null, '
            'readonly "rows": readonly [], readonly "map": {}, };'
        )

    def test_rows_declare_the_keys_only_other_rows_have(self) -> None:
        """Else TypeScript refuses ``row.default`` on a list of rows."""
        assert (
            'readonly [ { readonly "value": "a", readonly "default"?: undefined, }, '
            '{ readonly "value": "b", readonly "default": true, }, ]'
        ) in _declare({"rows": [{"value": "a"}, {"value": "b", "default": True}]})

    def test_rows_of_sibling_lists_declare_the_same_keys(self) -> None:
        """As the jobs of every group in admin-jobs.json."""
        groups = [{"jobs": [{"value": "a"}]}, {"jobs": [{"abort": "b"}]}]
        text = _declare({"groups": groups})
        assert '{ readonly "value": "a", readonly "abort"?: undefined, }' in text
        assert '{ readonly "value"?: undefined, readonly "abort": "b", }' in text


class OpenDeclarationTestCase(TestCase):
    """An open table does not name its keys or rows."""

    def test_a_map_takes_any_key_and_may_miss(self) -> None:
        """Its values stay a union of what it holds, each once."""
        data = {"a": "high", "b": "medium", "c": "high"}
        assert _declare(data, is_open=True).startswith(
            'declare const _default: { readonly [key: string]: "high" | "medium" '
            "| undefined, };"
        )

    def test_a_list_is_any_number_of_rows(self) -> None:
        """Its rows are typed by their fields, not by their values."""
        data = [{"title": "A", "n": 1, "tags": ["x"]}, {"title": "B", "n": None}]
        assert _declare(data, is_open=True) == (
            'declare const _default: readonly ({ readonly "title": string, '
            'readonly "n": null | number, readonly "tags"?: readonly (string)[], '
            "})[]; export default _default;"
        )


class ExportsTestCase(TestCase):
    """The exports are those Vite gives a JSON module."""

    def test_named_exports(self) -> None:
        """Keys a module cannot export as a const have no named export."""
        text = _declare({"OK": 1, "$a_1": 1, "a-b": 1, "1a": 1, "class": 1, "": 1})
        assert text.partition("export default ")[2] == (
            "_default; "
            'export declare const OK: (typeof _default)["OK"]; '
            'export declare const $a_1: (typeof _default)["$a_1"];'
        )

    def test_a_list_has_only_a_default_export(self) -> None:
        """Vite exports nothing else for an array."""
        assert _declare(["a"]).endswith("export default _default;")
