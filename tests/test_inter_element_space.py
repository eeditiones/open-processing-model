# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Whitespace with a line break between two sibling elements.

The text output modes drop it as pretty-print padding. Between two inline
elements, though, it separates words: ``</note>⏎   <hi>Frieden``. LaTeX keeps
it as a space, which TeX ignores between paragraphs.
"""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from opm.project import Project
from opm.runtime.latex_output_functions import normalize_latex_xml_text
from opm.runtime.markdown_output_functions import normalize_markdown_xml_text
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


def test_other_text_modes_still_drop_it() -> None:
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
