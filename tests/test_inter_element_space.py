# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Whitespace with a line break between two sibling elements.

The text output modes drop it as pretty-print padding. Between two inline
elements, though, it separates words: ``</note>⏎   <hi>Frieden``. LaTeX keeps
it as a space, which TeX ignores between paragraphs, and so does DOCX, which
never makes a run of whitespace between paragraphs. Markdown and Typst keep it
as a space too, except at the start or end of a line, where it lies between
two blocks.
"""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from opm.project import Project
from opm.runtime.latex_output_functions import normalize_latex_xml_text
from opm.runtime.markdown_output_functions import (
    mark_inter_element_space,
    normalize_markdown_xml_text,
    resolve_inter_element_space,
)
from opm.runtime.output_functions import InterElementSpace, child_nodes, maybe_normalize_text

TEI = 'http://www.tei-c.org/ns/1.0'


def _el(xml: str) -> etree._Element:
    return etree.fromstring(xml)


def test_whitespace_between_two_elements_is_marked() -> None:
    nodes = child_nodes(_el('<p>\n  <hi>haben wir</hi><note>x</note>\n   <hi>Frieden</hi>\n</p>'))
    assert isinstance(nodes[3], InterElementSpace)
    # Leading and trailing padding is not between two elements.
    assert not isinstance(nodes[0], InterElementSpace)
    assert not isinstance(nodes[-1], InterElementSpace)


def test_a_plain_space_is_not_marked() -> None:
    nodes = child_nodes(_el('<p><hi>a</hi> <hi>b</hi></p>'))
    assert nodes[1] == ' ' and not isinstance(nodes[1], InterElementSpace)


def test_latex_keeps_it_as_a_space() -> None:
    space = child_nodes(_el('<p><hi>a</hi>\n  <hi>b</hi></p>'))[1]
    assert maybe_normalize_text(space, normalize_latex_xml_text) == ' '


def test_json_still_drops_it() -> None:
    space = child_nodes(_el('<p><hi>a</hi>\n  <hi>b</hi></p>'))[1]
    assert maybe_normalize_text(space, normalize_markdown_xml_text) == ''


def test_without_normalisation_the_text_is_unchanged() -> None:
    space = child_nodes(_el('<p><hi>a</hi>\n  <hi>b</hi></p>'))[1]
    assert maybe_normalize_text(space, None) == '\n  '


def test_latex_output_separates_the_words(tmp_path: Path) -> None:
    source = tmp_path / 'doc.xml'
    source.write_text(
        f'<TEI xmlns="{TEI}"><teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '</fileDesc></teiHeader><text><body><p>\n'
        '  <hi rend="bold">haben wir</hi>\n'
        '  <hi rend="italic">Frieden</hi>\n'
        '</p></body></text></TEI>',
        encoding='utf-8',
    )
    out = Project.load(None, root=tmp_path).transform(source, mode='latex')
    assert 'haben wir} \\' in out


def test_typst_keeps_it_between_words_only() -> None:
    space = child_nodes(_el('<p><hi>a</hi>\n  <hi>b</hi></p>'))[1]
    mark = maybe_normalize_text(space, mark_inter_element_space)
    assert resolve_inter_element_space(f'a{mark}b') == 'a b'
    # A leading space would nest a list item under the one before.
    assert resolve_inter_element_space(f'- a\n{mark}- b{mark}\n') == '- a\n- b\n'


def _collegen(tmp_path: Path) -> Path:
    source = tmp_path / 'doc.xml'
    source.write_text(
        f'<TEI xmlns="{TEI}"><teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '</fileDesc></teiHeader><text><body><p>\n'
        '  unseres <hi>Collegen</hi>\n'
        '  <persName>\n    <hi>Bischoff</hi>\n  </persName>\n'
        '</p></body></text></TEI>',
        encoding='utf-8',
    )
    return source


def test_markdown_output_separates_the_words(tmp_path: Path) -> None:
    out = Project.load(None, root=tmp_path).transform(_collegen(tmp_path), mode='markdown')
    assert '_Collegen_ _Bischoff_' in out
    assert '\ue000' not in out


def test_docx_output_separates_the_words(tmp_path: Path) -> None:
    import io
    import zipfile

    out = Project.load(None, root=tmp_path).transform(_collegen(tmp_path), mode='docx')
    xml = etree.fromstring(zipfile.ZipFile(io.BytesIO(out)).read('word/document.xml'))
    w = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    assert 'Collegen Bischoff' in ''.join(t.text or '' for t in xml.iter(f'{{{w}}}t'))


def test_typst_output_separates_the_words(tmp_path: Path) -> None:
    out = Project.load(None, root=tmp_path).transform(_collegen(tmp_path), mode='typst')
    assert 'Collegen Bischoff' in out
    assert '\ue000' not in out


def _docx_text(out: bytes) -> list[str]:
    import io
    import zipfile

    xml = etree.fromstring(zipfile.ZipFile(io.BytesIO(out)).read('word/document.xml'))
    w = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    return [''.join(t.text or '' for t in p.iter(f'{{{w}}}t')) for p in xml.iter(f'{{{w}}}p')]


def test_docx_paragraph_keeps_the_space_and_collapses_doubles(tmp_path: Path) -> None:
    # <p> as "paragraph" and <lb/> as a space, as in the Escher letters.
    (tmp_path / 'test.odd').write_text(
        f'<TEI xmlns="{TEI}"><teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '<publicationStmt><p/></publicationStmt><sourceDesc><p/></sourceDesc></fileDesc>'
        '</teiHeader><text><body><schemaSpec ident="test" start="TEI" source="teipublisher.odd">'
        '<elementSpec ident="p" mode="change"><model behaviour="paragraph"/></elementSpec>'
        '<elementSpec ident="lb" mode="change"><model behaviour="text">'
        '<param name="content" value="\' \'"/></model></elementSpec>'
        '</schemaSpec></body></text></TEI>',
        encoding='utf-8',
    )
    (tmp_path / 'opm.toml').write_text('[transform]\nodd = "test.odd"\n', encoding='utf-8')
    source = tmp_path / 'doc.xml'
    source.write_text(
        f'<TEI xmlns="{TEI}"><teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '</fileDesc></teiHeader><text><body><p>\n'
        '  <lb/>Dank für Ihr<lb/> schätzbares, unseres <hi>Collegen</hi>\n'
        '  <persName>\n    <hi>Bischoff</hi>\n  </persName>\n'
        '</p></body></text></TEI>',
        encoding='utf-8',
    )
    out = Project.load(tmp_path / 'opm.toml').transform(source, mode='docx')
    assert 'Dank für Ihr schätzbares, unseres Collegen Bischoff' in _docx_text(out)
