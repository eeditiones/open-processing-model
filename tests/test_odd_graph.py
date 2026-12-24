"""Tests for ``opm odd graph`` — the map of an ODD's processing model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from opm.cli import main
from opm.odd_compiler.parse_odd import load_odd
from opm.odd_graph import OddGraph, build_static, collect_calls, render_html, selected_elements

TEI = 'http://www.tei-c.org/ns/1.0'


def _odd(tmp_path: Path, specs: str, *, name: str = 'tiny.odd', source: str = '') -> Path:
    """Write an ODD whose schemaSpec contains *specs* (no namespace)."""
    path = tmp_path / name
    attr = f' source="{source}"' if source else ''
    path.write_text(
        '<?xml version="1.0"?>\n'
        f'<TEI xmlns="{TEI}"><text><body>'
        f'<schemaSpec ident="tiny" ns=""{attr}>{specs}</schemaSpec>'
        '</body></text></TEI>',
        encoding='utf-8',
    )
    return path


def _isolate_cache(tmp_path: Path, monkeypatch) -> None:
    """Compile into the test's own directory, not the user cache."""
    cache = tmp_path / 'cache'
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: cache / 'modules')
    monkeypatch.setattr('opm.resources.user_opm_cache_dir', lambda: cache)


@pytest.mark.parametrize(('expr', 'names', 'context'), [
    ('tei:head', ['head'], False),
    ('.//tei:note[@place="foot"]', ['note'], False),
    ('ancestor::tei:div[1]', ['div'], False),
    ('(head, root($r)//titleStmt)[1]', ['head', 'titleStmt'], False),
    ('lem | rdg', ['lem', 'rdg'], False),
    ('.', [], True),
    ('node()', [], True),
    ('@xml:id', [], False),
    ('string(.)', [], False),
    ('count(ancestor::div)', [], False),
    ("concat('a/b', head)", [], False),
])
def test_selected_elements(expr: str, names: list[str], context: bool) -> None:
    assert selected_elements(expr) == (names, context)


def _spec_odd(tmp_path: Path) -> Path:
    return _odd(tmp_path, (
        '<elementSpec ident="div">'
        '<model behaviour="heading" predicate="@type=\'toc\'">'
        '<param name="content" value="head"/></model>'
        '<modelGrp output="web">'
        '<model behaviour="section"><desc>The fallback.</desc></model>'
        '<model behaviour="block"/>'
        '</modelGrp>'
        '</elementSpec>'
        '<elementSpec ident="head"><model behaviour="heading"/></elementSpec>'
        '<elementSpec ident="note"><model behaviour="omit"/></elementSpec>'
        '<elementSpec ident="list" mode="change"><desc>No rules.</desc></elementSpec>'
        '<elementSpec ident="item"><model output="print" behaviour="listItem"/></elementSpec>'
    ))


def test_static_structure(tmp_path: Path) -> None:
    graph = build_static(load_odd(_spec_odd(tmp_path)), 'web')

    assert set(graph.specs) == {'div', 'head', 'note'}
    div = graph.specs['div']
    assert div['local']
    first, group = div['items']
    assert first['key'] == 'tei-div1'
    assert first['children'] is False  # its content param selects head instead
    assert group['kind'] == 'modelGrp'
    section, block = group['items']
    assert section['desc'] == 'The fallback.'
    assert section['children'] is True
    assert block['unreachable']
    assert graph.selects == {('tei-div1', 'head', 'content'): 1}
    assert graph.specs['note']['items'][0]['children'] is False  # omit


def test_inherited_specs_are_marked(tmp_path: Path) -> None:
    parent = _odd(tmp_path, '<elementSpec ident="p"><model behaviour="paragraph"/></elementSpec>',
                  name='parent.odd')
    child = _odd(tmp_path, '<elementSpec ident="hi"><model behaviour="inline"/></elementSpec>',
                 name='child.odd', source=parent.name)

    graph = build_static(load_odd(child), 'web')
    assert graph.specs['hi']['local']
    assert not graph.specs['p']['local']
    assert graph.specs['p']['source'] == 'parent.odd'


def test_calls_pass_through_records_without_a_model() -> None:
    graph = OddGraph(odd='x.odd', channel='web')
    records = [{
        'model': 'tei-div1', 'behaviour': 'section', 'element': 'div',
        'children': [
            {'model': 'tei-head1', 'behaviour': 'heading', 'element': 'head'},
            'text',
            {'model': None, 'behaviour': None, 'element': 'foo', 'children': [
                {'model': 'tei-p1', 'behaviour': 'paragraph', 'element': 'p'},
            ]},
            {'model': 'tei-head1', 'behaviour': 'heading', 'element': 'head'},
        ],
    }]
    collect_calls(records, graph)

    assert graph.calls == {
        ('tei-div1', 'tei-head1'): 2,
        ('tei-div1', 'unmatched:foo'): 1,
        ('tei-div1', 'tei-p1'): 1,
    }
    assert graph.unmatched == {'foo': 1}


def test_cli_with_corpus(tmp_path: Path, monkeypatch, capsys) -> None:
    _isolate_cache(tmp_path, monkeypatch)
    odd = _spec_odd(tmp_path)
    doc = tmp_path / 'doc.xml'
    doc.write_text(
        '<div><div><head>A</head><p>x</p></div>'
        '<div type="toc"><head>B</head></div></div>',
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    assert main(['odd', 'graph', str(doc), '--odd', str(odd), '--json']) == 0
    data = json.loads(capsys.readouterr().out)

    assert data['corpus']
    models = {m['key']: m for s in data['specs'] for m in _models(s['items'])}
    assert models['tei-div1']['hits'] == 1
    assert models['tei-div2']['hits'] == 2  # the outer div and the plain one
    assert models['tei-div3']['hits'] == 0
    assert {e['kind'] for e in data['edges']} == {'calls'}  # no guessed edges
    calls = {(e['from'], e['to']): e['count'] for e in data['edges']}
    assert calls[('tei-div2', 'tei-div1')] == 1
    assert calls[('tei-div2', 'tei-head1')] == 1
    assert calls[('tei-div1', 'tei-head1')] == 1
    assert data['unmatched'].get('p') == 1


def test_cli_writes_html_without_corpus(tmp_path: Path, monkeypatch) -> None:
    _isolate_cache(tmp_path, monkeypatch)
    odd = _spec_odd(tmp_path)
    monkeypatch.chdir(tmp_path)
    out = tmp_path / 'g.html'

    assert main(['odd', 'graph', '--odd', str(odd), '-o', str(out)]) == 0
    html = out.read_text(encoding='utf-8')
    assert 'cytoscape' in html
    assert '/*DATA*/null' not in html
    assert '"corpus": false' in html


def test_render_html_escapes_script_end() -> None:
    graph = OddGraph(odd='x.odd', channel='web')
    graph.specs['p'] = {'ident': 'p', 'local': True, 'source': None, 'items': [{
        'kind': 'model', 'key': 'tei-p1', 'predicate': '"</script>"', 'params': [],
    }]}
    assert '"</script>"' not in render_html(graph)


def _models(items):
    for item in items:
        if item['kind'] == 'model':
            yield item
        else:
            yield from _models(item['items'])


def test_params_naming_elements_replace_the_content(tmp_path: Path) -> None:
    odd = _odd(tmp_path, (
        '<elementSpec ident="choice"><model behaviour="alternate">'
        '<param name="default" value="corr"/><param name="alternate" value="sic"/>'
        '</model></elementSpec>'
    ))
    model = build_static(load_odd(odd), 'web').specs['choice']['items'][0]
    assert model['children'] is False


def test_cli_preview_without_output_uses_a_temp_file(tmp_path: Path, monkeypatch) -> None:
    _isolate_cache(tmp_path, monkeypatch)
    odd = _spec_odd(tmp_path)
    monkeypatch.chdir(tmp_path)
    shown: list[str] = []
    monkeypatch.setattr('opm.cli._preview_html_in_browser', lambda html, *a: shown.append(html))

    assert main(['odd', 'graph', '--odd', str(odd), '--no-corpus', '--preview']) == 0
    assert len(shown) == 1 and 'cytoscape' in shown[0]
    assert not (tmp_path / 'odd-graph.html').exists()
