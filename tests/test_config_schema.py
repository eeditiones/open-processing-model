"""opm.schema.json, the JSON Schema of opm.toml that editors check and complete against.

These tests keep it in step with config.py: every key the loader reads must be
in the schema, and every opm.toml opm writes or ships must pass it.
"""

from __future__ import annotations

import ast
import json
import tomllib
from pathlib import Path

import jsonschema
import pytest

from opm.output_modes import CONFIG_SECTIONS, MODES

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'src' / 'opm'
SCHEMA_PATH = SRC / 'resources' / 'opm.schema.json'


@pytest.fixture(scope='module')
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding='utf-8'))


def _validator(schema: dict) -> jsonschema.Draft7Validator:
    jsonschema.Draft7Validator.check_schema(schema)
    return jsonschema.Draft7Validator(schema)


def _errors(schema: dict, data: dict) -> list[str]:
    return [
        f'{"/".join(map(str, e.absolute_path)) or "(top)"}: {e.message}'
        for e in _validator(schema).iter_errors(data)
    ]


def _property_names(node) -> set[str]:
    names: set[str] = set()
    if isinstance(node, dict):
        names.update((node.get('properties') or {}).keys())
        for value in node.values():
            names |= _property_names(value)
    elif isinstance(node, list):
        for value in node:
            names |= _property_names(value)
    return names


def test_schema_is_valid_draft7(schema: dict) -> None:
    jsonschema.Draft7Validator.check_schema(schema)


def test_schema_is_packaged() -> None:
    from importlib.resources import files

    assert files('opm').joinpath('resources/opm.schema.json').is_file()


def _shipped_configs() -> list[Path]:
    paths = [ROOT / 'opm.toml', SRC / 'resources' / 'document' / 'opm.toml']
    paths += sorted((ROOT / 'examples').glob('*/opm.toml'))
    return [p for p in paths if p.is_file()]


@pytest.mark.parametrize('path', _shipped_configs(), ids=lambda p: str(p.relative_to(ROOT)))
def test_shipped_configs_pass(schema: dict, path: Path) -> None:
    data = tomllib.loads(path.read_text(encoding='utf-8'))
    assert _errors(schema, data) == []


def _scaffolds():
    from opm.scaffold import EXAMPLES, VOCABULARIES, InitOptions

    for vocab in VOCABULARIES:
        yield f'init-{vocab}', lambda d, v=vocab: InitOptions(directory=d, vocabulary=v, bare=True)
    yield 'init-profiles', lambda d: InitOptions(
        directory=d, vocabulary='tei', bare=True,
        profiles=('edition-navigation', 'flexsearch', 'iiif', 'pagefind', 'registers'),
    )
    for example in EXAMPLES:
        yield f'example-{example.name}', lambda d, e=example.name: InitOptions(directory=d, example=e, bare=True)


@pytest.mark.parametrize('name,options', list(_scaffolds()), ids=lambda v: v if isinstance(v, str) else '')
def test_scaffolded_configs_pass(schema: dict, tmp_path: Path, name: str, options) -> None:
    from opm.scaffold import scaffold

    scaffold(options(tmp_path / name))
    data = tomllib.loads((tmp_path / name / 'opm.toml').read_text(encoding='utf-8'))
    assert _errors(schema, data) == []


def test_unknown_keys_are_reported(schema: dict) -> None:
    data = tomllib.loads('[transform]\nod = "x.odd"\n[chunking]\ndepht = 2\n[[pages]]\ntemplate = "a"\n')
    errors = _errors(schema, data)
    assert any("'od'" in e for e in errors)
    assert any("'depht'" in e for e in errors)
    assert any("'path' is a required property" in e for e in errors)


def _keys_read(path: Path) -> set[str]:
    """String keys a module reads from TOML tables: x.get('key'), x['key'] and key sets like _PAGE_KEYS."""
    keys: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get'
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            keys.add(node.args[0].value)
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            keys.add(node.slice.value)
        elif isinstance(node, ast.Set) and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
            keys.update(e.value for e in node.elts)
    return keys


def test_every_key_config_reads_is_in_schema(schema: dict) -> None:
    names = _property_names(schema)
    missing = sorted(_keys_read(SRC / 'config.py') - names)
    assert missing == [], f'opm.schema.json lacks keys config.py reads: {missing}'


def test_output_types_match_modes(schema: dict) -> None:
    assert schema['definitions']['outputType']['enum'] == list(MODES)
    sections = set(schema['definitions']['transform']['properties']) & set(CONFIG_SECTIONS)
    assert sections == set(CONFIG_SECTIONS)


def test_profile_names_match_packaged_profiles(schema: dict) -> None:
    from opm.profile import available_profiles

    packaged = sorted(p.name for p in available_profiles() if p.origin == 'packaged')
    assert schema['definitions']['profileName']['examples'] == packaged
