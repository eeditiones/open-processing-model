"""LaTeX output: escaping, the rendition macros, behaviours and the document shell."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from opm import cli
from opm.config import load_project_config
from opm.latex_compile import compile_pdf, latex_executable
from opm.odd_compiler.latex_generator import (
    css_color_to_latex,
    css_font_size_to_latex,
    latex_macro_base,
    renditions_to_latex,
)
from opm.project import Project
from opm.runtime.context import RenderContext
from opm.runtime.latex_output_functions import (
    _wrap,
    escape_latex_text,
    escape_latex_url,
    tidy_latex,
)

REPO = Path(__file__).resolve().parents[1]
TEI = 'xmlns="http://www.tei-c.org/ns/1.0"'


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: tmp_path / 'cache' / 'modules')


def _latex(tmp_path: Path, body: str, *, template: bool = False) -> str:
    xml = tmp_path / 'doc.xml'
    xml.write_text(
        f'<TEI {TEI}><teiHeader><fileDesc><titleStmt><title>Doc</title></titleStmt>'
        f'</fileDesc></teiHeader><text><body>{body}</body></text></TEI>',
        encoding='utf-8',
    )
    project = Project.load(None, root=tmp_path)
    out = project.transform(xml, mode='latex')
    assert isinstance(out, str)
    if template:
        return out
    return out[out.index('\\begin{document}') + len('\\begin{document}'):out.index('\\end{document}')]


# ── escaping ─────────────────────────────────────────────────────────────────

def test_special_characters_are_escaped_in_short_form() -> None:
    assert escape_latex_text('5% of $10 & #1_x') == r'5\% of \$10 \& \#1\_x'
    assert escape_latex_text('{a} \\ ^ ~') == (
        r'\{a\} \textbackslash{} \textasciicircum{} \textasciitilde{}'
    )


def test_unicode_and_quotes_stay_as_they_are() -> None:
    text = '„Gnade“ — Ἀρχή, ß, é'
    assert escape_latex_text(text) == text


def test_double_hyphen_does_not_become_a_dash() -> None:
    assert escape_latex_text('--force') == '-{}-force'


def test_url_escapes_only_what_href_needs() -> None:
    assert escape_latex_url('https://x.org/a_b?c=1%20#frag') == r'https://x.org/a_b?c=1\%20\#frag'


# ── rendition macros ─────────────────────────────────────────────────────────

def test_macro_names_are_readable_and_avoid_latex_commands() -> None:
    assert latex_macro_base('persName') == 'persName'
    assert latex_macro_base('add-span') == 'addSpan'
    assert latex_macro_base('tei:hi2') == 'teiHi'
    assert latex_macro_base('title') == 'teiTitle'
    assert latex_macro_base('l') == 'teiL'
    assert latex_macro_base('div') == 'teiDiv'


def test_css_maps_to_standard_commands() -> None:
    assert renditions_to_latex([('font-weight: bold', None)]) == r'\textbf{#1}'
    assert renditions_to_latex([('font-style: italic; font-variant: small-caps', None)]) == (
        r'\textsc{\textit{#1}}'
    )
    assert renditions_to_latex([("content: '['", 'before'), ("content: ']'", 'after')]) == '[#1]'


def test_untranslatable_css_gives_no_macro() -> None:
    assert renditions_to_latex([('display: block; margin-left: 2em', None)]) is None


def test_monospace() -> None:
    assert renditions_to_latex([('font-family: monospace', None)]) == r'\texttt{#1}'
    assert renditions_to_latex([('letter-spacing: 0.5em', None)]) is None


def test_text_align_applies_to_blocks_only() -> None:
    css = [('font-style: italic; text-align: center', None)]
    assert renditions_to_latex(css) == r'\textit{#1}'
    assert renditions_to_latex(css, aligned=True) == r'{\centering \textit{#1}\par}'
    assert renditions_to_latex([('text-align: justify', None)], aligned=True) is None


def test_alignment_goes_outside_other_macros_of_a_block() -> None:
    config = RenderContext(latex_macros={'tei-stage1@block': 'stage', 'simple_underline': 'rendU'})
    cls = ['tei-stage1', 'simple_underline']
    assert _wrap(config, cls, 'Exit', block=True) == r'\stage{\rendU{Exit}}'
    assert _wrap(config, cls, 'Exit') == r'\rendU{Exit}'


def test_colours_and_sizes() -> None:
    assert css_color_to_latex('grey') == '{gray}'
    assert css_color_to_latex('#c00') == '[HTML]{CC0000}'
    assert css_font_size_to_latex('small') == r'\small'
    assert css_font_size_to_latex('80%') == r'\fontsize{0.8em}{0.96em}\selectfont'


def test_wrap_uses_only_known_macros() -> None:
    config = RenderContext(latex_macros={'tei-persName1': 'persName'})
    assert _wrap(config, ['tei-persName', 'tei-persName1', 'r', 'custom'], 'Barth') == (
        r'\persName{Barth}'
    )
    assert _wrap(RenderContext(), ['tei-persName1', 'custom'], 'Barth') == 'Barth'


def test_wrap_goes_paragraph_by_paragraph() -> None:
    config = RenderContext(latex_macros={'tei-q1': 'q'})
    assert _wrap(config, ['tei-q1'], 'one\n\ntwo') == '\\q{one}\n\n\\q{two}'


def test_wrap_keeps_paragraphs_inside_a_footnote_together() -> None:
    config = RenderContext(latex_macros={'tei-div1': 'small'})
    text = 'Text\\footnote{Note:\n\n\\begin{quote}\nA\n\nB\n\\end{quote}\n\n}, more.\n\nNext.'
    assert _wrap(config, ['tei-div1'], text) == (
        '\\small{Text\\footnote{Note:\n\n\\begin{quote}\nA\n\nB\n\\end{quote}\n\n}, more.}'
        '\n\n\\small{Next.}'
    )


def test_wrap_leaves_a_whole_environment_alone() -> None:
    config = RenderContext(latex_macros={'tei-q1': 'q'})
    text = 'one\n\n\\begin{quote}\nA\n\nB\n\\end{quote}\n\ntwo'
    assert _wrap(config, ['tei-q1'], text) == (
        '\\q{one}\n\n\\begin{quote}\nA\n\nB\n\\end{quote}\n\n\\q{two}'
    )


def test_wrap_ignores_escaped_and_commented_braces() -> None:
    config = RenderContext(latex_macros={'tei-q1': 'q'})
    assert _wrap(config, ['tei-q1'], 'a \\{ b\n\nc % }\nd') == '\\q{a \\{ b}\n\n\\q{c % }\nd}'


def test_tidy_keeps_one_blank_line_and_drops_leading_newline() -> None:
    assert tidy_latex('a  \n\n\n\nb\n\n\\newline c') == 'a\n\nb\n\nc\n'


def test_tidy_drops_newline_after_leading_sourcepage() -> None:
    # pb then cb between two speeches: the page marker starts the paragraph.
    assert tidy_latex('a\n\n\\sourcepage{102}  \\newline\nb') == 'a\n\n\\sourcepage{102}  b\n'
    assert tidy_latex('a\n\n\\sourcepage{1}\n\nb') == 'a\n\n\\sourcepage{1}\n\nb\n'


# ── behaviours, through the packaged teipublisher.odd ────────────────────────

def test_headings_paragraphs_and_labels(tmp_path: Path) -> None:
    out = _latex(tmp_path, '<div xml:id="intro"><head>Einleitung</head><p>Text.</p></div>')
    assert '\\section{Einleitung}\\label{intro}\n\nText.\n' in out


def test_aligned_heading_keeps_alignment_out_of_the_contents(tmp_path: Path) -> None:
    out = _latex(tmp_path, '<div><head rend="simple_centre">Titel</head><p>Text.</p></div>')
    assert '\\section[{Titel}]{\\rendCentre{Titel}}' in out


def test_heading_keeps_notes_out_of_the_contents(tmp_path: Path) -> None:
    out = _latex(
        tmp_path,
        '<div><head>Titel<note place="foot">A {<hi rend="bold">b</hi></note>, Teil'
        '<note place="foot" n="a">Variante</note></head><p>Text.</p></div>',
    )
    assert '\\section[{Titel, Teil}]{Titel\\footnote{' in out


def test_footnotes_and_labelled_notes(tmp_path: Path) -> None:
    out = _latex(
        tmp_path,
        '<p>Gnade<note place="foot">Kommentar.</note> und<note place="foot" n="a">Variante.</note></p>',
    )
    assert 'Gnade\\footnote{Kommentar.}' in out
    assert '\\labellednote{a}{Variante.}' in out


def test_lists_are_indented(tmp_path: Path) -> None:
    out = _latex(tmp_path, '<list><item>eins</item><item>zwei</item></list>')
    assert '\\begin{itemize}\n  \\item eins\n  \\item zwei\n\\end{itemize}' in out


def test_full_document_has_preamble_and_title(tmp_path: Path) -> None:
    out = _latex(tmp_path, '<p>x</p>', template=True)
    assert out.startswith('% opm default LaTeX document')
    assert '\\usepackage{bigfoot}' in out
    assert '\\begin{document}' in out and out.rstrip().endswith('\\end{document}')


# ── compiling ────────────────────────────────────────────────────────────────

@pytest.mark.skipif(shutil.which('lualatex') is None, reason='lualatex is not installed')
def test_tei_test_compiles_to_pdf(tmp_path: Path) -> None:
    project = Project.load(None, root=tmp_path)
    source = project.transform(REPO / 'examples' / 'tei-test.xml', mode='latex')
    assert compile_pdf(str(source), root=REPO / 'examples').startswith(b'%PDF')


# ── images ───────────────────────────────────────────────────────────────────

@pytest.mark.skipif(shutil.which('lualatex') is None, reason='lualatex is not installed')
def test_an_image_wider_than_the_line_is_scaled_down_to_fit(tmp_path: Path) -> None:
    """A graphic wider than \\linewidth must not stick out over the page edge.

    The document shell scales such an image down to the line width (the ODD's
    max-width: 100%); without that, it is set at its natural size and overflows
    the page, which shows as an overfull hbox in the log.
    """
    import os
    import subprocess

    # 1024px wide, so about 14in at the 72dpi TeX assumes: far wider than the line.
    image = REPO / 'examples' / 'docbook' / 'data' / 'doc' / 'home-explore.png'
    xml = tmp_path / 'doc.xml'
    xml.write_text(
        f'<TEI {TEI}><teiHeader><fileDesc><titleStmt><title>Doc</title></titleStmt>'
        f'</fileDesc></teiHeader><text><body><p>Text</p>'
        f'<p><graphic url="{image}"/></p></body></text></TEI>',
        encoding='utf-8',
    )
    project = Project.load(None, root=tmp_path)
    source = project.transform(xml, mode='latex')
    assert r'\includegraphics' in source
    (tmp_path / 'document.tex').write_text(source, encoding='utf-8')
    env = dict(os.environ)
    env['TEXINPUTS'] = f'{tmp_path}{os.pathsep}{env.get("TEXINPUTS", "")}'
    result = subprocess.run(
        ['lualatex', '-interaction=nonstopmode', '-halt-on-error', 'document.tex'],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:]
    log = (tmp_path / 'document.log').read_text(encoding='utf-8', errors='replace')
    assert 'Overfull \\hbox' not in log


def test_docbook_imagedata_width_reaches_the_latex_output(tmp_path: Path) -> None:
    """The DocBook ODD's latex model for imagedata passes @width on, like its
    other models do: ``width="512px"`` becomes ``width=384pt``."""
    from opm.resources import packaged_odd

    toml = tmp_path / 'opm.toml'
    toml.write_text(f'[transform]\nodd = "{packaged_odd("docbook")}"\n', encoding='utf-8')
    xml = tmp_path / 'guide.xml'
    xml.write_text(
        '<article xmlns="http://docbook.org/ns/docbook" version="5.0">'
        '<info><title>Guide</title></info><section><title>One</title>'
        '<para>Text</para><figure><title>Fig</title><mediaobject><imageobject>'
        '<imagedata fileref="pic.png" width="512px"/>'
        '</imageobject></mediaobject></figure></section></article>',
        encoding='utf-8',
    )
    source = Project.load(toml).transform(xml, mode='latex')
    assert r'\includegraphics[width=384pt]{pic.png}' in source


@pytest.mark.skipif(shutil.which('lualatex') is None, reason='lualatex is not installed')
def test_tei_test_compiles_to_tagged_pdf(tmp_path: Path) -> None:
    toml = tmp_path / 'opm.toml'
    toml.write_text('[transform.latex.context.pdf]\nstandard = "ua-2"\n', encoding='utf-8')
    project = Project.load(toml)
    source = project.transform(REPO / 'examples' / 'tei-test.xml', mode='latex')
    assert r'\labellednote' in source  # a note series, set with manyfoot when tagged
    pdf = compile_pdf(str(source), root=REPO / 'examples')
    if not pdf.startswith(b'%PDF-2.0'):  # tagging asks for PDF 2.0
        pytest.skip('this LaTeX is older than 2025-06 and does not tag')


def _tagging_preamble(tmp_path: Path, toml: str) -> str:
    (tmp_path / 'opm.toml').write_text(toml, encoding='utf-8')
    source = Project.load(tmp_path / 'opm.toml').transform(REPO / 'examples' / 'tei-test.xml', mode='latex')
    return source.split('\n\\documentclass', 1)[0]


def test_tagging_is_off_by_default(tmp_path: Path) -> None:
    assert r'\DocumentMetadata{' not in _tagging_preamble(tmp_path, '')


def test_tagging_can_be_turned_on(tmp_path: Path) -> None:
    preamble = _tagging_preamble(tmp_path, '[transform.latex.context.pdf]\nstandard = "ua-2"\n')
    assert 'lang=en,' in preamble
    assert 'pdfversion=2.0,' in preamble
    assert 'pdfstandard=ua-2,' in preamble


def test_tagging_follows_the_context(tmp_path: Path) -> None:
    preamble = _tagging_preamble(
        tmp_path, '[context]\nlang = "de"\n[transform.latex.context.pdf]\nstandard = "ua-1"\n',
    )
    assert 'lang=de,' in preamble
    assert 'pdfversion=1.7,' in preamble
    assert 'pdfstandard=ua-1,' in preamble


@pytest.mark.parametrize('standard', ['"none"', '""', 'false'])
def test_tagging_can_be_turned_off(tmp_path: Path, standard: str) -> None:
    preamble = _tagging_preamble(tmp_path, f'[transform.latex.context.pdf]\nstandard = {standard}\n')
    assert r'\DocumentMetadata{' not in preamble


@pytest.mark.skipif(shutil.which('tectonic') is None, reason='tectonic is not installed')
def test_tei_test_compiles_with_tectonic(tmp_path: Path) -> None:
    project = Project.load(None, root=tmp_path)
    source = project.transform(REPO / 'examples' / 'tei-test.xml', mode='latex')
    pdf = compile_pdf(str(source), root=REPO / 'examples', engine='tectonic')
    assert pdf.startswith(b'%PDF')


def test_engine_comes_from_opm_toml(tmp_path: Path) -> None:
    toml = tmp_path / 'opm.toml'
    toml.write_text('[transform.latex]\nengine = "tectonic"\n', encoding='utf-8')
    assert load_project_config(toml).latex_engine == 'tectonic'


def test_cli_passes_the_engine_on(tmp_path: Path, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(cli, 'latex_pdf', lambda *a, **kw: calls.append(kw) or b'%PDF')
    toml = tmp_path / 'opm.toml'
    toml.write_text('[transform.latex]\nengine = "xelatex"\n', encoding='utf-8')
    *_, to_pdf, command = cli._pdf_compiler('latex', load_project_config(toml))
    to_pdf('x', root=tmp_path)
    assert calls == [{'root': tmp_path, 'engine': 'xelatex'}]
    assert command == 'xelatex'


def test_missing_engine_is_reported() -> None:
    with pytest.raises(FileNotFoundError, match='no-such-latex'):
        latex_executable('no-such-latex')


# ── readability ──────────────────────────────────────────────────────────────

EXPECTED = Path(__file__).parent / 'fixtures' / 'tei-test.expected.tex'


def test_tei_test_output_reads_as_expected(tmp_path: Path) -> None:
    """The whole LaTeX output for ``examples/tei-test.xml``, preamble included.

    A change here should be a deliberate one: review the diff of the expected
    file for readability, then regenerate it with
    ``OPM_UPDATE_EXPECTED=1 uv run --group dev pytest tests/test_latex_output.py``.
    """
    import os

    project = Project.load(None, root=tmp_path)
    out = project.transform(REPO / 'examples' / 'tei-test.xml', mode='latex')
    if os.environ.get('OPM_UPDATE_EXPECTED'):
        EXPECTED.write_text(out, encoding='utf-8')
    assert out == EXPECTED.read_text(encoding='utf-8')


@pytest.mark.parametrize('changes, expected_runs', [
    (1, 2),   # the aux file settles after the first run: the usual two runs
    (3, 4),   # a long table of contents moves the pages twice more
    (9, 4),   # never settles: stop after four
])
def test_tex_engine_reruns_until_aux_files_settle(
    tmp_path: Path, monkeypatch, changes: int, expected_runs: int,
) -> None:
    import subprocess

    from opm import latex_compile

    calls: list[int] = []

    def fake_run(command, cwd, **kwargs):
        calls.append(1)
        work = Path(cwd)
        # The aux file differs on each of the first *changes* runs, then stays.
        (work / 'document.aux').write_text(str(min(len(calls), changes)))
        (work / 'document.pdf').write_bytes(b'%PDF')
        return subprocess.CompletedProcess(command, 0, '', '')

    monkeypatch.setattr(latex_compile, 'latex_executable', lambda engine=None: '/usr/bin/lualatex')
    monkeypatch.setattr(latex_compile.subprocess, 'run', fake_run)
    assert compile_pdf('x', root=tmp_path) == b'%PDF'
    assert len(calls) == expected_runs
