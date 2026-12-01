"""``odd_rules`` — choosing the ODD per document from opm.toml."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from lxml import etree

from opm import Project
from opm.config import OddRule, load_project_config
from opm.odd_rules import path_matches, select_odd

_BASE = (
    '<elementSpec ident="doc"><model behaviour="document"/></elementSpec>'
    '<elementSpec ident="text"><model behaviour="block"/></elementSpec>'
    '<elementSpec ident="body"><model behaviour="block"/></elementSpec>'
    '<elementSpec ident="div"><model behaviour="block"/></elementSpec>'
)
#: Each ODD renders <p> with a class of its own, so the output shows which one ran.
_P = '<elementSpec ident="p"><model behaviour="inline" cssClass="{name}"/></elementSpec>'


def _odd(path: Path) -> Path:
    path.write_text(
        '<?xml version="1.0"?>\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0">'
        '<teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '<publicationStmt><p>p</p></publicationStmt>'
        '<sourceDesc><p>s</p></sourceDesc></fileDesc></teiHeader>'
        f'<text><body><schemaSpec ident="{path.stem}" ns="">'
        f'{_BASE}{_P.format(name=path.stem)}</schemaSpec></body></text>'
        '</TEI>',
        encoding='utf-8',
    )
    return path


def _doc(path: Path, kind: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'<doc><text><body><div type="{kind}" xml:id="d1"><p>Text of a {kind}.</p></div>'
        '</body></text></doc>',
        encoding='utf-8',
    )
    return path


def _project(tmp_path: Path, toml: str) -> Project:
    for name in ('base', 'letters', 'sermons', 'lectures'):
        _odd(tmp_path / f'{name}.odd')
    config = tmp_path / 'opm.toml'
    config.write_text(toml, encoding='utf-8')
    return Project.load(config)


_RULES = '''
[transform]
odd = "base.odd"

[[transform.odd_rules]]
when = "head(//body/div/@type) = 'letter'"
odd = "letters.odd"

[[transform.odd_rules]]
path = "data/lectures/*.xml"
odd = "lectures.odd"

[[transform.odd_rules]]
when = "//div[@type = 'sermon']"
odd = "sermons.odd"
'''


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: tmp_path / 'cache' / 'modules')
    monkeypatch.setattr(sys, 'path', list(sys.path))


# ── parsing ──────────────────────────────────────────────────────────────────

def test_rules_are_parsed_in_order(tmp_path: Path) -> None:
    project = _project(tmp_path, _RULES)
    rules = project.config.transform_odd_rules
    assert [rule.odd.name for rule in rules] == ['letters.odd', 'lectures.odd', 'sermons.odd']
    assert rules[1].path == str(tmp_path.resolve() / 'data' / 'lectures' / '*.xml')
    assert rules[0].when == "head(//body/div/@type) = 'letter'"


@pytest.mark.parametrize(('table', 'message'), [
    ('when = "true()"', 'missing "odd"'),
    ('odd = "x.odd"', 'needs "when", "path" or both'),
    ('odd = "x.odd"\nwhen = "true()"\nmode = "web"', 'unknown key(s): mode'),
    ('odd = "x.odd"\npath = ""', 'path must be a non-empty string'),
])
def test_invalid_rules_are_rejected(tmp_path: Path, table: str, message: str) -> None:
    config = tmp_path / 'opm.toml'
    config.write_text(f'[[transform.odd_rules]]\n{table}\n', encoding='utf-8')
    with pytest.raises(ValueError, match=re.escape(message)):
        load_project_config(config)


def test_chunking_inherits_rules_unless_it_sets_its_own_odd(tmp_path: Path) -> None:
    project = _project(tmp_path, _RULES + '''
[[transform.web.odd_rules]]
path = "data/web/*.xml"
odd = "lectures.odd"

[[chunking]]
name = "inherits"
xpath = "//body/div"

[[chunking]]
name = "own odd"
odd = "base.odd"

[[chunking]]
name = "own rules"
[[chunking.odd_rules]]
when = "true()"
odd = "sermons.odd"
''')
    inherits, own_odd, own_rules = project.config.chunking_runs
    assert [r.odd.name for r in inherits.odd_rules] == [
        'lectures.odd', 'letters.odd', 'lectures.odd', 'sermons.odd',
    ]
    assert inherits.odd is not None and inherits.odd.name == 'base.odd'
    assert own_odd.odd_rules == ()
    assert [r.odd.name for r in own_rules.odd_rules] == ['sermons.odd']
    assert own_rules.odd is not None and own_rules.odd.name == 'base.odd'


# ── matching ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(('pattern', 'path', 'expected'), [
    ('/a/vol-55/*.xml', '/a/vol-55/55001.xml', True),
    ('/a/vol-55/*.xml', '/a/vol-55/sub/55001.xml', False),
    ('/a/**/*.xml', '/a/b/c/d.xml', True),
    ('/a/**/d.xml', '/a/d.xml', True),
    ('/a/vol-[0-9]?/*.xml', '/a/vol-12/x.xml', True),
    ('/a/vol-[!0-9]?/*.xml', '/a/vol-12/x.xml', False),
])
def test_path_globs(pattern: str, path: str, expected: bool) -> None:
    assert path_matches(pattern, Path(path)) is expected


def test_levels_type_beats_shared_and_rules_beat_defaults(tmp_path: Path) -> None:
    root = etree.fromstring('<doc><body><div type="letter"/></body></doc>')
    shared = (OddRule(odd=Path('letters.odd'), when="//div[@type='letter']"),)
    typed = (OddRule(odd=Path('typed.odd'), when="//div[@type='sermon']"),)

    from opm.runtime.xpath_env import XPathEnvironment
    env = XPathEnvironment()
    # The type's own ODD decides before the shared rules are tried.
    assert select_odd([(typed, Path('type.odd')), (shared, Path('base.odd'))], root, None, env) == Path('type.odd')
    # Without one, a matching shared rule beats the shared default.
    assert select_odd([(typed, None), (shared, Path('base.odd'))], root, None, env) == Path('letters.odd')
    assert select_odd([((), None), ((), None)], root, None, env) is None


def test_transform_picks_the_odd_per_document(tmp_path: Path) -> None:
    project = _project(tmp_path, _RULES)
    letter = _doc(tmp_path / 'data' / 'letter.xml', 'letter')
    sermon = _doc(tmp_path / 'data' / 'sermon.xml', 'sermon')
    lecture = _doc(tmp_path / 'data' / 'lectures' / 'one.xml', 'paper')
    other = _doc(tmp_path / 'data' / 'other.xml', 'paper')

    assert ' letters">' in str(project.transform(letter))
    assert ' sermons">' in str(project.transform(sermon))
    assert ' lectures">' in str(project.transform(lecture))
    assert ' base">' in str(project.transform(other))
    # An explicit ODD wins over every rule.
    assert ' base">' in str(project.transform(letter, odd=tmp_path / 'base.odd'))
    assert project.odd_for_document(letter) == tmp_path / 'letters.odd'


def test_a_broken_when_expression_is_reported(tmp_path: Path) -> None:
    project = _project(tmp_path, '[[transform.odd_rules]]\nwhen = "//div[@type = "\nodd = "letters.odd"\n')
    doc = _doc(tmp_path / 'data' / 'a.xml', 'letter')
    with pytest.raises(ValueError, match='"when" expression'):
        project.transform(doc)


def test_chunk_renders_each_document_with_its_odd(tmp_path: Path) -> None:
    project = _project(tmp_path, _RULES + '''
[chunking]
xpath = "//body/div"
output_dir = "site"
''')
    _doc(tmp_path / 'data' / 'letter.xml', 'letter')
    _doc(tmp_path / 'data' / 'sermon.xml', 'sermon')
    _doc(tmp_path / 'data' / 'other.xml', 'paper')

    project.chunk(tmp_path / 'data', overwrite=True)
    site = tmp_path / 'site'

    def page(name: str) -> str:
        return '\n'.join(p.read_text(encoding='utf-8') for p in (site / name).glob('*.html'))

    assert ' letters">' in page('letter.xml')
    assert ' sermons">' in page('sermon.xml')
    assert ' base">' in page('other.xml')
    # Every ODD used wrote its stylesheet beside the others.
    assert {p.name for p in (site / 'css').glob('*.css')} >= {'letters.css', 'sermons.css', 'base.css'}


def test_chunk_odd_override_disables_rules(tmp_path: Path) -> None:
    project = _project(tmp_path, _RULES + '[chunking]\nxpath = "//body/div"\noutput_dir = "site"\n')
    _doc(tmp_path / 'data' / 'letter.xml', 'letter')
    project.chunk(tmp_path / 'data', overwrite=True, odd=tmp_path / 'sermons.odd')
    html = '\n'.join(p.read_text(encoding='utf-8') for p in (tmp_path / 'site' / 'letter.xml').glob('*.html'))
    assert ' sermons">' in html
