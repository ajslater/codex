"""
TypeScript declarations for the choices JSON.

TypeScript types every string in a JSON import as ``string``. A
``<name>.d.json.ts`` beside ``<name>.json`` replaces that with the types
written here, which are made from the JSON itself.

A *closed* value is typed as exactly what it holds: literals, in readonly
objects and tuples. An *open* table is one the frontend looks up by a string
the table may not hold, or whose rows are outside data, so its type does not
name its keys or rows.
"""

import json
import re
from collections.abc import Iterable, Sequence
from textwrap import indent

_HEADER = (
    "// Made by codex/choices/choices_to_json.py from the JSON beside it."
    " Do not edit.\n"
)
_PRIMITIVE_TYPES = {
    bool: "boolean",
    float: "number",
    int: "number",
    str: "string",
    type(None): "null",
}
_IDENTIFIER_RE = re.compile(r"[$A-Z_a-z][\w$]*", re.ASCII)
# The names a module cannot export a const by, so Vite does not either.
_RESERVED_RE = re.compile(
    r"""
    Infinity | NaN | arguments | await | break | case | catch | class |
    const | continue | debugger | default | delete | do | else | enum |
    eval | export | extends | false | finally | for | function | if |
    implements | import | in | instanceof | interface | let | new | null |
    package | private | protected | public | return | static | super |
    switch | this | throw | true | try | typeof | undefined | var | void |
    while | with | yield
    """,
    re.VERBOSE,
)


def _block(opener: str, members: Iterable[str], closer: str) -> str:
    """Lay out the members of an object or tuple type, one to a line."""
    body = "".join(f"{member},\n" for member in members)
    return f"{opener}\n{indent(body, '  ')}{closer}" if body else opener + closer


def _field(key: str, value_type: str, *, optional: bool = False) -> str:
    return f"readonly {json.dumps(key)}{'?' if optional else ''}: {value_type}"


def _dicts(values: Iterable) -> list[dict]:
    return [value for value in values if isinstance(value, dict)]


def _items(values: Iterable) -> list:
    return [item for value in values if isinstance(value, list) for item in value]


def _keys(rows: Iterable[dict]) -> Iterable[str]:
    return dict.fromkeys(key for row in rows for key in row)


def _column(rows: Iterable[dict], key: str) -> list:
    return [row[key] for row in rows if key in row]


def _closed_type(value, peers: Sequence) -> str:
    """
    Type a value as what it holds.

    ``peers`` are the values in the same place in every row of a list, this
    one included. A key only some rows have is declared on the others too, as
    absent, because TypeScript refuses to read a key a row does not declare.
    """
    if isinstance(value, dict):
        rows = _dicts(peers)
        fields = (
            _field(key, _closed_type(value[key], _column(rows, key)))
            if key in value
            else _field(key, "undefined", optional=True)
            for key in _keys(rows)
        )
        return _block("{", fields, "}")
    if isinstance(value, list):
        items = _items(peers)
        return _block("readonly [", (_closed_type(item, items) for item in value), "]")
    return json.dumps(value)


def _row_type(values: Sequence) -> str:
    """Type what every one of the values is, without saying which values."""
    types = []
    if rows := _dicts(values):
        fields = (
            _field(key, _row_type(column), optional=len(column) < len(rows))
            for key in _keys(rows)
            for column in (_column(rows, key),)
        )
        types.append(_block("{", fields, "}"))
    if any(isinstance(value, list) for value in values):
        types.append(f"readonly ({_row_type(_items(values))})[]")
    types += sorted(
        {
            _PRIMITIVE_TYPES[type(value)]
            for value in values
            if type(value) in _PRIMITIVE_TYPES
        }
    )
    return " | ".join(types) or "never"


def _open_type(data: dict | list) -> str:
    """Type a list as any number of rows, and a map as having any key."""
    if isinstance(data, list):
        return f"readonly ({_row_type(data)})[]"
    values = list(data.values())
    types = dict.fromkeys(_closed_type(value, values) for value in values)
    value_type = " | ".join([*types, "undefined"])
    return _block("{", [f"readonly [key: string]: {value_type}"], "}")


def _export_names(data: dict | list) -> list[str]:
    """Return the top-level keys that Vite also exports by name."""
    if isinstance(data, list):
        return []
    return [
        key
        for key in data
        if _IDENTIFIER_RE.fullmatch(key) and not _RESERVED_RE.fullmatch(key)
    ]


def declaration(json_text: str, *, is_open: bool) -> str:
    """Declare the module that Vite makes of a JSON file."""
    data = json.loads(json_text)
    data_type = _open_type(data) if is_open else _closed_type(data, [data])
    exports = "".join(
        f'export declare const {name}: (typeof _default)["{name}"];\n'
        for name in _export_names(data)
    )
    return (
        f"{_HEADER}declare const _default: {data_type};\n"
        f"export default _default;\n{exports}"
    )
