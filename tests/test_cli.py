"""Tests for ``cli`` helpers."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import opm.cli as cli
from opm.cli import _prepare_chunk_output_dir
from opm.config import resolve_base_css
from opm.cli import main
from opm.output_modes import output_mode
from tests.test_chunking import _write_chunking_fixture_xml


@pytest.mark.parametrize(('mode', 'shown_by'), [
    ('web', '_preview_html_in_browser'),
    ('print', '_preview_html_in_browser'),
    ('markdown', '_preview_markdown_terminal'),
    ('json-typst', '_preview_json_terminal'),
    ('typst', '_preview_plain_terminal'),
])
def test_preview_follows_the_output_mode(monkeypatch, mode: str, shown_by: str) -> None:
    shown: list[str] = []
    for name in ('_preview_html_in_browser', '_preview_markdown_terminal',
                 '_preview_json_terminal', '_preview_plain_terminal'):
        monkeypatch.setattr(cli, name, lambda text, *_, name=name: shown.append(name))
    cli._preview_output('output', output_mode(mode))
    assert shown == [shown_by]


@pytest.mark.parametrize(('args', 'tty', 'shown'), [
    (['transform', '--help'], True, True),
    (['-q', 'transform', '--help'], True, False),
    (['--quiet', 'transform', '--help'], True, False),
    (['transform', '--help'], False, False),  # piped or redirected
])
def test_logo_in_a_terminal_unless_quiet(monkeypatch, capsys, args, tty, shown) -> None:
    monkeypatch.setattr(sys.stderr, 'isatty', lambda: tty)
    main(args)
    captured = capsys.readouterr()
    assert ('Open Processing Model' in captured.err) is shown
    # The logo never reaches stdout, where the transform output goes.
    assert 'Open Processing Model 0' not in captured.out


def test_preview_opens_packages_in_the_default_app(monkeypatch) -> None:
    opened: list[tuple] = []
    monkeypatch.setattr(
        cli, '_preview_file_with_default_app',
        lambda data, suffix, label: opened.append((data, suffix, label)) or True,
    )
    cli._preview_output(b'PK', output_mode('epub'))
    assert opened == [(b'PK', '.epub', 'EPUB')]


def test_resolve_base_css_uses_local_styles_if_present(tmp_path: Path, monkeypatch) -> None:
    """A project's own styles/default-styles.css replaces the packaged base."""
    styles = tmp_path / 'styles'
    styles.mkdir()
    (styles / 'default-styles.css').write_text('.alternate { color: red; }', encoding='utf-8')
    monkeypatch.chdir(tmp_path)

    assert resolve_base_css(None, Path.cwd()) == '.alternate { color: red; }'


def test_resolve_base_css_falls_back_to_packaged(tmp_path: Path, monkeypatch) -> None:
    """With nothing configured, the packaged rules are the base."""
    from opm.odd_compiler.css_generator import default_base_css

    monkeypatch.chdir(tmp_path)
    assert resolve_base_css(None, Path.cwd()) == default_base_css()


def test_resolve_base_css_explicit_path_overrides_default(tmp_path: Path, monkeypatch) -> None:
    styles = tmp_path / 'styles'
    styles.mkdir()
    (styles / 'default-styles.css').write_text('default', encoding='utf-8')
    custom = tmp_path / 'custom.css'
    custom.write_text('custom', encoding='utf-8')
    monkeypatch.chdir(tmp_path)

    assert resolve_base_css(custom, Path.cwd()) == 'custom'


def _write_tiny_odd(path: Path, *, ident: str = 'teipublisher') -> Path:
    path.write_text(
        '<?xml version="1.0"?>\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0">'
        '<teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '<publicationStmt><p>p</p></publicationStmt>'
        '<sourceDesc><p>s</p></sourceDesc></fileDesc></teiHeader>'
        '<text><body>'
        f'<schemaSpec ident="{ident}" ns="">'
        '<elementSpec ident="doc"><model behaviour="document"/></elementSpec>'
        '<elementSpec ident="div"><model behaviour="block"/></elementSpec>'
        '<elementSpec ident="p"><model behaviour="paragraph"/></elementSpec>'
        '<elementSpec ident="ref"><model behaviour="link"/></elementSpec>'
        '<elementSpec ident="body"><model behaviour="block"/></elementSpec>'
        '<elementSpec ident="text"><model behaviour="block"/></elementSpec>'
        '<elementSpec ident="item"><model behaviour="inline"/></elementSpec>'
        '</schemaSpec>'
        '</body></text></TEI>',
        encoding='utf-8',
    )
    return path


def _config_with_odd(tmp_path: Path, odd_name: str = 'tiny.odd') -> Path:
    """Write a minimal opm.toml that selects *odd_name* for web transforms."""
    path = tmp_path / 'opm.toml'
    path.write_text(f'[transform.web]\nodd = "{odd_name}"\n', encoding='utf-8')
    return path


def test_transform_uses_packaged_default_template_for_full_html(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'tiny.odd')
    _config_with_odd(tmp_path)
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><p>content</p></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--output', str(out)])
    assert rc == 0
    rendered = out.read_text(encoding='utf-8')
    assert '<!-- opm-default-template -->' in rendered
    assert '<p' in rendered
    assert 'content' in rendered


def test_transform_uses_template_override_for_full_html(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'tiny.odd')
    _config_with_odd(tmp_path)
    template = tmp_path / 'custom.tpl'
    template.write_text(
        "<html><head><meta name='x' content='y'></head><body>[[ $content_html ]]</body></html>",
        encoding='utf-8',
    )
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><p>X</p></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'
    monkeypatch.chdir(tmp_path)

    rc = main(
        ['transform', str(xml), '-c', 'opm.toml', '--template', str(template), '--output', str(out)],
    )
    assert rc == 0
    rendered = out.read_text(encoding='utf-8')
    assert "name='x'" in rendered
    assert '<p' in rendered
    assert 'X' in rendered
    assert 'opm-default-template' not in rendered


def _project_with_web_assets(tmp_path: Path) -> Path:
    """A project whose [transform.web] template links its assets."""
    _write_tiny_odd(tmp_path / 'tiny.odd')
    (tmp_path / 'page.html.tpl').write_text(
        "<html><head>[% for $href in $asset_styles?* %]<link href='[[ $href ]]'>[% endfor %]"
        "</head><body>ASSETS=[[[ $assets ]]][[ $content_html ]]</body></html>",
        encoding='utf-8',
    )
    (tmp_path / 'edition.css').write_text('body { margin: 0 }', encoding='utf-8')
    (tmp_path / 'paper.jpg').write_bytes(b'\xff\xd8')
    (tmp_path / 'opm.toml').write_text(
        '[transform.web]\n'
        'odd = "tiny.odd"\n'
        'template = "page.html.tpl"\n'
        'assets = ["edition.css", "paper.jpg"]\n',
        encoding='utf-8',
    )
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><p>content</p></doc>', encoding='utf-8')
    return xml


def test_transform_output_copies_web_assets(tmp_path: Path, monkeypatch) -> None:
    xml = _project_with_web_assets(tmp_path)
    out = tmp_path / 'site' / 'out.html'
    out.parent.mkdir()
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--output', str(out)])
    assert rc == 0
    rendered = out.read_text(encoding='utf-8')
    assert "<link href='assets/edition.css'>" in rendered
    assert 'ASSETS=[assets]' in rendered
    assert (out.parent / 'assets' / 'edition.css').is_file()
    assert (out.parent / 'assets' / 'paper.jpg').is_file()


def _project_with_referenced_images(
    tmp_path: Path, toml: str = '[transform.web]\nodd = "tiny.odd"\n',
) -> Path:
    """A project whose document references images beside it and in images/."""
    (tmp_path / 'tiny.odd').write_text(
        '<?xml version="1.0"?>\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0">'
        '<teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>'
        '<publicationStmt><p>p</p></publicationStmt>'
        '<sourceDesc><p>s</p></sourceDesc></fileDesc></teiHeader>'
        '<text><body>'
        '<schemaSpec ident="teipublisher" ns="">'
        '<elementSpec ident="doc"><model behaviour="document"/></elementSpec>'
        '<elementSpec ident="p"><model behaviour="paragraph"/></elementSpec>'
        '<elementSpec ident="graphic"><model behaviour="graphic">'
        '<param name="url" value="@url"/>'
        '</model></elementSpec>'
        '</schemaSpec>'
        '</body></text></TEI>',
        encoding='utf-8',
    )
    (tmp_path / 'opm.toml').write_text(toml, encoding='utf-8')
    (tmp_path / 'pic.png').write_bytes(b'\x89PNG')
    (tmp_path / 'images').mkdir()
    (tmp_path / 'images' / 'fallback.png').write_bytes(b'fallback')
    xml = tmp_path / 'in.xml'
    xml.write_text(
        '<doc><p>content</p><graphic url="pic.png"/>'
        '<graphic url="fallback.png"/><graphic url="missing.png"/></doc>',
        encoding='utf-8',
    )
    return xml


def test_transform_output_copies_referenced_images(tmp_path: Path, monkeypatch) -> None:
    """Images the document references are copied beside the output, as `opm chunk` does."""
    xml = _project_with_referenced_images(tmp_path)
    out = tmp_path / 'site' / 'out.html'
    out.parent.mkdir()
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--output', str(out)])
    assert rc == 0
    assert '<img' in out.read_text(encoding='utf-8')
    assert (out.parent / 'pic.png').read_bytes() == b'\x89PNG'
    assert (out.parent / 'fallback.png').read_bytes() == b'fallback'
    assert not (out.parent / 'missing.png').exists()


def test_transform_markdown_output_copies_referenced_images(tmp_path: Path, monkeypatch) -> None:
    """Markdown output references images too; the run's own collection covers it."""
    xml = _project_with_referenced_images(tmp_path, '[transform]\nodd = "tiny.odd"\n')
    out = tmp_path / 'site' / 'out.md'
    out.parent.mkdir()
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '-t', 'markdown', '--output', str(out)])
    assert rc == 0
    assert '![](pic.png)' in out.read_text(encoding='utf-8')
    assert (out.parent / 'pic.png').read_bytes() == b'\x89PNG'
    assert (out.parent / 'fallback.png').read_bytes() == b'fallback'
    assert not (out.parent / 'missing.png').exists()


def test_transform_typst_output_copies_referenced_images(tmp_path: Path, monkeypatch) -> None:
    """Typst output references images too; the run's own collection covers it."""
    xml = _project_with_referenced_images(tmp_path, '[transform]\nodd = "tiny.odd"\n')
    out = tmp_path / 'site' / 'out.typ'
    out.parent.mkdir()
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '-t', 'typst', '--output', str(out)])
    assert rc == 0
    assert 'image("pic.png")' in out.read_text(encoding='utf-8')
    assert (out.parent / 'pic.png').read_bytes() == b'\x89PNG'
    assert (out.parent / 'fallback.png').read_bytes() == b'fallback'
    assert not (out.parent / 'missing.png').exists()


def test_transform_preview_puts_referenced_images_beside_the_page(tmp_path: Path, monkeypatch) -> None:
    xml = _project_with_referenced_images(tmp_path)
    monkeypatch.chdir(tmp_path)
    opened: list[str] = []
    monkeypatch.setattr(cli.webbrowser, 'open', opened.append)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--preview'])
    assert rc == 0
    page = Path(urlsplit(opened[0]).path)
    assert (page.parent / 'pic.png').read_bytes() == b'\x89PNG'
    assert (page.parent / 'fallback.png').read_bytes() == b'fallback'


def test_transform_preview_puts_web_assets_beside_the_page(tmp_path: Path, monkeypatch) -> None:
    xml = _project_with_web_assets(tmp_path)
    monkeypatch.chdir(tmp_path)
    opened: list[str] = []
    monkeypatch.setattr(cli.webbrowser, 'open', opened.append)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--preview'])
    assert rc == 0
    page = Path(urlsplit(opened[0]).path)
    assert "<link href='assets/edition.css'>" in page.read_text(encoding='utf-8')
    assert (page.parent / 'assets' / 'edition.css').is_file()


def test_chunking_inherits_web_template_and_assets(tmp_path: Path) -> None:
    from opm.config import load_project_config

    for name in ('page.html.tpl', 'own.html.tpl', 'edition.css', 'other.css'):
        (tmp_path / name).write_text('', encoding='utf-8')
    config_file = tmp_path / 'opm.toml'
    config_file.write_text(
        '[transform.web]\n'
        'template = "page.html.tpl"\n'
        'assets = ["edition.css"]\n'
        '[[chunking]]\n'
        'output_dir = "a"\n'
        '[[chunking]]\n'
        'output_dir = "a"\n'
        'template = "own.html.tpl"\n'
        'assets = ["other.css"]\n'
        '[[chunking]]\n'
        'output_dir = "a"\n'
        'assets = []\n',
        encoding='utf-8',
    )
    config = load_project_config(config_file)
    inherited, own, opted_out = config.chunking_runs

    assert config.web_assets == (tmp_path / 'edition.css',)
    assert inherited.template == tmp_path / 'page.html.tpl'
    assert inherited.assets == (tmp_path / 'edition.css',)
    assert own.template == tmp_path / 'own.html.tpl'
    assert own.assets == (tmp_path / 'other.css',)
    assert opted_out.assets == ()


def test_transform_fragment_output_skips_template_shell(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'tiny.odd')
    _config_with_odd(tmp_path)
    template = tmp_path / 'custom.tpl'
    template.write_text("<html><body>WRAP [[ $content_html ]]</body></html>", encoding='utf-8')
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><item>ok</item></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'
    monkeypatch.chdir(tmp_path)

    rc = main(
        [
            'transform', str(xml), '-c', 'opm.toml',
            '--xpath', '/doc/item', '--template', str(template), '--output', str(out),
        ],
    )
    assert rc == 0
    rendered = out.read_text(encoding='utf-8')
    assert 'WRAP' not in rendered
    assert 'ok' in rendered
    assert rendered.startswith('<')


def test_load_project_config_reads_per_type_odds(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "web.odd"

[transform.docx]
odd = "docx.odd"
template = "style.docx"

[transform.typst]
odd = "typst.odd"
template = "book.typ.tpl"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.transform_odd == tmp_path / 'web.odd'
    assert cfg.odd_for_type('web') == tmp_path / 'web.odd'
    assert cfg.odd_for_type('docx') == tmp_path / 'docx.odd'
    assert cfg.odd_for_type('typst') == tmp_path / 'typst.odd'
    assert cfg.odd_for_type('markdown') == tmp_path / 'web.odd'  # falls back to web-as-default
    assert cfg.document_docx_template == tmp_path / 'style.docx'
    assert cfg.typst_template == tmp_path / 'book.typ.tpl'


def test_load_project_config_print_template(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform]
odd = "shared.odd"

[transform.print]
template = "templates/print.html.tpl"

[transform.web]
template = "templates/web.html.tpl"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.print_template == tmp_path / 'templates' / 'print.html.tpl'
    assert cfg.document_template == tmp_path / 'templates' / 'web.html.tpl'
    assert cfg.print_template != cfg.document_template


def test_load_project_config_shared_transform_odd(tmp_path: Path) -> None:
    """``[transform].odd`` is the default; per-type tables may override."""
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform]
odd = "shared.odd"

[transform.typst]
odd = "typst-only.odd"
template = "book.typ.tpl"

[chunking]
xpath = "//div"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.transform_odd == tmp_path / 'shared.odd'
    assert cfg.odd_for_type('web') == tmp_path / 'shared.odd'
    assert cfg.odd_for_type('docx') == tmp_path / 'shared.odd'
    assert cfg.odd_for_type('markdown') == tmp_path / 'shared.odd'
    assert cfg.odd_for_type('typst') == tmp_path / 'typst-only.odd'
    assert cfg.chunking is not None
    assert cfg.chunking.odd == tmp_path / 'shared.odd'


def test_load_project_config_resolves_document_and_chunking_paths(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform]
css = "styles/site.css"

[transform.web]
template = "templates/page.html.tpl"

[chunking]
template = "templates/chunk.html.tpl"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.document_template == tmp_path / 'templates' / 'page.html.tpl'
    assert cfg.document_css == tmp_path / 'styles' / 'site.css'
    assert cfg.chunking is not None
    assert cfg.chunking.template == tmp_path / 'templates' / 'chunk.html.tpl'


def test_transform_config_paths_resolve_relative_to_config_file(tmp_path: Path, monkeypatch) -> None:
    """Running from an unrelated CWD with -c must find template and CSS next to the config."""
    project = tmp_path / 'project'
    (project / 'templates').mkdir(parents=True)
    _write_tiny_odd(project / 'tiny.odd')
    # [transform] css is the base override, so it arrives compiled into odd_css.
    (project / 'templates' / 'custom.tpl').write_text(
        '<html><head><!-- config-relative-template -->[[ $head_html ]]'
        '<style>[[ $odd_css ]]</style></head>'
        '<body>[[ $content_html ]]</body></html>',
        encoding='utf-8',
    )
    (project / 'site.css').write_text('.site { color: green; }', encoding='utf-8')
    (project / 'opm.toml').write_text(
        """[transform]
css = "site.css"

[transform.web]
odd = "tiny.odd"
template = "templates/custom.tpl"
""",
        encoding='utf-8',
    )
    xml = project / 'in.xml'
    xml.write_text('<doc><p>X</p></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'

    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    rc = main(['transform', str(xml), '-c', str(project / 'opm.toml'), '--output', str(out)])
    assert rc == 0
    rendered = out.read_text(encoding='utf-8')
    assert 'config-relative-template' in rendered
    assert '.site { color: green; }' in rendered
    assert 'X' in rendered


def test_load_project_config_reads_webcomponents_under_transform_web(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "web.odd"
webcomponents = true
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.webcomponents_enabled is True


def test_load_project_config_reads_template_context(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[context]
site_name = "My Edition"
show_downloads = true
issues = 3
nav = [ { label = "Home", url = "/" } ]
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    # TOML types survive: templates read these, XPath never does.
    assert cfg.template_context == {
        'site_name': 'My Edition',
        'show_downloads': True,
        'issues': 3,
        'nav': [{'label': 'Home', 'url': '/'}],
    }
    assert cfg.context_for('web') == cfg.template_context


def test_context_for_overlays_the_per_type_table(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[context]
site_name = "My Edition"
show_downloads = true

[transform.typst.context]
site_name = "My Edition (print)"
paper = "a5"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.context_for('typst') == {
        'site_name': 'My Edition (print)',
        'show_downloads': True,
        'paper': 'a5',
    }
    # The overlay is scoped to its own output type.
    assert cfg.context_for('web') == {
        'site_name': 'My Edition',
        'show_downloads': True,
    }


def test_context_for_defaults_the_webcomponents_url(tmp_path: Path) -> None:
    from opm.config import DEFAULT_WEBCOMPONENTS_URL, load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
webcomponents = true
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert 'webcomponents_url' not in cfg.context_for('web')
    assert (
        cfg.context_for('web', webcomponents=True)['webcomponents_url']
        == DEFAULT_WEBCOMPONENTS_URL
    )


def test_explicit_context_wins_over_the_derived_webcomponents_url(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[context]
webcomponents_url = "/local/pb-components-bundle.js"

[transform.web]
webcomponents = true
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    ctx = cfg.context_for('web', webcomponents=True)
    assert ctx['webcomponents_url'] == '/local/pb-components-bundle.js'


def test_web_context_overlay_wins_over_the_default_webcomponents_url(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
webcomponents = true

[transform.web.context]
webcomponents_url = "https://example.test/pb.js"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    ctx = cfg.context_for('web', webcomponents=True)
    assert ctx['webcomponents_url'] == 'https://example.test/pb.js'


def test_load_project_config_rejects_a_non_boolean_webcomponents(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        '[transform.web]\nwebcomponents = "yes"\n',
        encoding='utf-8',
    )
    with pytest.raises(ValueError, match='transform.web.webcomponents must be a boolean'):
        load_project_config(tmp_path / 'opm.toml')


def test_load_project_config_reads_web_pages(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        '[transform.web]\npages = "opm.navigation.tei_pb_chunks"\n',
        encoding='utf-8',
    )
    assert load_project_config(tmp_path / 'opm.toml').web_pages == 'opm.navigation.tei_pb_chunks'

    (tmp_path / 'opm.toml').write_text('[transform.web]\npages = true\n', encoding='utf-8')
    with pytest.raises(ValueError, match='transform.web.pages must be a dotted Python path'):
        load_project_config(tmp_path / 'opm.toml')


def test_load_project_config_rejects_a_non_table_context(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text('context = "nope"\n', encoding='utf-8')
    with pytest.raises(ValueError, match=r'\[context\] must be a table'):
        load_project_config(tmp_path / 'opm.toml')


def test_load_project_config_ignores_legacy_top_level_webcomponents(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "web.odd"

[webcomponents]
enabled = true
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.webcomponents_enabled is None


def test_load_project_config_accepts_legacy_top_level_type_sections(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "web.odd"

[docx]
odd = "docx.odd"
template = "style.docx"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.odd_for_type('docx') == tmp_path / 'docx.odd'
    assert cfg.document_docx_template == tmp_path / 'style.docx'


def test_transform_type_selects_odd_from_config(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_tiny_odd(tmp_path / 'tiny.odd')
    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "tiny.odd"

[transform.typst]
odd = "tiny.odd"
""",
        encoding='utf-8',
    )
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><p>hi</p></doc>', encoding='utf-8')
    cache = tmp_path / 'cache'
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: cache / 'modules')
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '-t', 'typst', '-o', str(tmp_path / 'out.typ')])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'typst' in err

    rc = main(['transform', str(xml), '-c', 'opm.toml', '--type', 'web', '-o', str(tmp_path / 'out.html')])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'web' in err


def test_transform_type_missing_odd_uses_packaged_odd(tmp_path: Path, monkeypatch, capsys) -> None:
    """When --type has no config entry, fall back to the packaged stock ODD."""
    _write_tiny_odd(tmp_path / 'tiny.odd')
    (tmp_path / 'opm.toml').write_text('[transform.web]\nodd = "tiny.odd"\n', encoding='utf-8')
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc/>', encoding='utf-8')
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '-t', 'markdown', '-o', str(tmp_path / 'out.md')])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'Cached module:' in err or 'Compiled ' in err
    assert (tmp_path / 'out.md').is_file()


def test_transform_odd_compiles_into_cache(tmp_path: Path, monkeypatch, capsys) -> None:
    odd = tmp_path / 'tiny.odd'
    odd.write_text(
        '''<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <teiHeader><fileDesc><titleStmt><title>t</title></titleStmt>
  <publicationStmt><p/></publicationStmt>
  <sourceDesc><p/></sourceDesc></fileDesc></teiHeader>
  <text><body>
    <schemaSpec ident="tiny" start="doc">
      <elementSpec ident="doc">
        <model behaviour="document"/>
      </elementSpec>
      <elementSpec ident="p">
        <model behaviour="paragraph"/>
      </elementSpec>
    </schemaSpec>
  </body></text>
</TEI>
''',
        encoding='utf-8',
    )
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc xmlns="http://www.tei-c.org/ns/1.0"><p>hi</p></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'
    cache = tmp_path / 'cache'
    monkeypatch.setenv('XDG_CACHE_HOME', str(cache))
    # platformdirs on macOS ignores XDG_CACHE_HOME; redirect modules_cache_dir instead.
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: cache / 'modules')
    monkeypatch.setattr('opm.resources.user_opm_cache_dir', lambda: cache)
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-d', str(odd), '--output', str(out)])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'Compiled ' in err
    assert str(cache / 'modules') in err or 'tiny-web-' in err
    assert out.is_file()

    rc = main(['transform', str(xml), '-d', str(odd), '--output', str(out)])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'Cached module:' in err


def test_load_project_config_reads_odd_paths(tmp_path: Path) -> None:
    from opm.config import load_project_config

    (tmp_path / 'opm.toml').write_text(
        """[transform.web]
odd = "odd/web.odd"

[transform.docx]
odd = "odd/docx.odd"

[chunking]
odd = "odd/chunk.odd"

[[chunking.fragments]]
name = "notes"
scope = "per-chunk"
xpath = ".//note"
odd = "odd/notes.odd"
mode = "markdown"
""",
        encoding='utf-8',
    )
    cfg = load_project_config(tmp_path / 'opm.toml')
    assert cfg.transform_odd == tmp_path / 'odd' / 'web.odd'
    assert cfg.odd_for_type('docx') == tmp_path / 'odd' / 'docx.odd'
    assert cfg.chunking is not None
    assert cfg.chunking.odd == tmp_path / 'odd' / 'chunk.odd'
    assert cfg.chunking.fragments is not None
    assert cfg.chunking.fragments[0].odd == tmp_path / 'odd' / 'notes.odd'
    assert cfg.chunking.fragments[0].mode == 'markdown'
    assert cfg.chunking.module is None
    assert cfg.chunking.fragments[0].module is None


def test_transform_odd_overrides_config_odd(tmp_path: Path, monkeypatch, capsys) -> None:
    config_odd = tmp_path / 'config.odd'
    _write_tiny_odd(config_odd, ident='config-odd')
    cli_odd = tmp_path / 'cli.odd'
    _write_tiny_odd(cli_odd, ident='cli-odd')
    (tmp_path / 'opm.toml').write_text('[transform.web]\nodd = "config.odd"\n', encoding='utf-8')
    xml = tmp_path / 'in.xml'
    xml.write_text('<doc><p>hi</p></doc>', encoding='utf-8')
    out = tmp_path / 'out.html'
    cache = tmp_path / 'cache'
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: cache / 'modules')
    monkeypatch.chdir(tmp_path)

    rc = main(['transform', str(xml), '-c', 'opm.toml', '-d', str(cli_odd), '--output', str(out)])
    assert rc == 0
    err = capsys.readouterr().err
    assert 'Compiled ' in err or 'Cached module:' in err
    assert 'cli-odd' in err or 'cli-' in err
    assert out.is_file()


def test_chunk_directory_pb_view_appends_xml_filename_to_doc_path(tmp_path: Path, monkeypatch) -> None:
    # File stem becomes ODD_NAME → css/teipublisher.css and odd=teipublisher.odd keys.
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    docs = tmp_path / 'docs'
    docs.mkdir()
    _write_chunking_fixture_xml(docs / 'one.xml')
    _write_chunking_fixture_xml(docs / 'two.xml')
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "site"
view = "div"
doc_path = "letters"
""",
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'docs', '--format', 'pb-view', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'site'
    assert (site / 'letters' / 'one.xml' / 'index.json').is_file()
    assert (site / 'letters' / 'one.xml' / 'a.json').is_file()
    assert (site / 'letters' / 'two.xml' / 'index.json').is_file()
    assert (site / 'letters' / 'two.xml' / 'b.json').is_file()
    assert (site / 'css' / 'teipublisher.css').is_file()

    one_index = json.loads((site / 'letters' / 'one.xml' / 'index.json').read_text(encoding='utf-8'))
    two_index = json.loads((site / 'letters' / 'two.xml' / 'index.json').read_text(encoding='utf-8'))
    assert one_index['odd=teipublisher.odd&view=div'] == 'a.json'
    assert two_index['odd=teipublisher.odd&view=div'] == 'a.json'


def test_chunk_directory_json_writes_each_document_to_own_directory(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    docs = tmp_path / 'docs'
    docs.mkdir()
    _write_chunking_fixture_xml(docs / 'one.xml')
    _write_chunking_fixture_xml(docs / 'two.xml')
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "json-site"
""",
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'docs', '--format', 'json', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'json-site'
    assert (site / 'one.xml' / 'manifest.json').is_file()
    assert (site / 'one.xml' / '001.json').is_file()
    assert (site / 'two.xml' / 'manifest.json').is_file()
    assert (site / 'two.xml' / '002.json').is_file()

    one_chunk = json.loads((site / 'one.xml' / '001.json').read_text(encoding='utf-8'))
    two_manifest = json.loads((site / 'two.xml' / 'manifest.json').read_text(encoding='utf-8'))
    assert 'self' in one_chunk['content']
    assert two_manifest['anchors'] == {'a': '001.html', 'b': '002.html'}


def test_chunk_directory_html_writes_each_document_to_own_directory(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    docs = tmp_path / 'docs'
    docs.mkdir()
    _write_chunking_fixture_xml(docs / 'one.xml')
    _write_chunking_fixture_xml(docs / 'two.xml')
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "html-site"
""",
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'docs', '--format', 'html', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'html-site'
    assert (site / 'one.xml' / 'manifest.json').is_file()
    assert (site / 'one.xml' / '001.html').is_file()
    assert (site / 'two.xml' / 'manifest.json').is_file()
    assert (site / 'two.xml' / '002.html').is_file()

    one_html = (site / 'one.xml' / '001.html').read_text(encoding='utf-8')
    two_manifest = json.loads((site / 'two.xml' / 'manifest.json').read_text(encoding='utf-8'))
    assert 'self' in one_html
    assert two_manifest['anchors'] == {'a': '001.html', 'b': '002.html'}


def _write_glob_fixture(tmp_path: Path, extra_config: str = '') -> None:
    """Documents filed in subdirectories, with a sibling file the pattern must skip."""
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    for name in ('one', 'two'):
        folder = tmp_path / 'data' / name
        folder.mkdir(parents=True)
        _write_chunking_fixture_xml(folder / f'{name}.col.xml')
        _write_chunking_fixture_xml(folder / f'notes_{name}.xml')
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "html-site"
""" + extra_config,
        encoding='utf-8',
    )


def test_chunk_glob_pattern_reads_matching_files_in_subdirectories(tmp_path: Path, monkeypatch) -> None:
    _write_glob_fixture(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/**/*.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'html-site'
    documents = sorted(p.name for p in site.iterdir() if (p / 'manifest.json').is_file())
    assert documents == ['one.col.xml', 'two.col.xml']
    assert (site / 'index.html').is_file()


def test_chunk_uses_configured_input_relative_to_config(tmp_path: Path, monkeypatch) -> None:
    _write_glob_fixture(tmp_path, 'input = "data/**/*.col.xml"\n')
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    rc = main(['chunk', '-c', str(tmp_path / 'opm.toml')])

    assert rc == 0
    site = elsewhere / 'html-site'   # output_dir is relative to the working directory
    assert (site / 'one.col.xml' / 'manifest.json').is_file()
    assert (site / 'two.col.xml' / 'manifest.json').is_file()
    assert not (site / 'notes_one.xml').exists()


def test_chunk_glob_pattern_without_match_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_glob_fixture(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/**/*.missing.xml', '-c', 'opm.toml'])

    assert rc == 1
    assert 'no files match data/**/*.missing.xml' in capsys.readouterr().err


def test_chunk_glob_pattern_rejects_two_documents_with_one_name(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_glob_fixture(tmp_path)
    _write_chunking_fixture_xml(tmp_path / 'data' / 'two' / 'one.col.xml')
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/**/*.col.xml', '-c', 'opm.toml', '--force'])

    assert rc == 1
    assert 'document_name' in capsys.readouterr().err


def test_chunk_glob_pattern_with_document_name(tmp_path: Path, monkeypatch) -> None:
    _write_glob_fixture(tmp_path, 'document_name = "/doc/@xml:id"\n')
    monkeypatch.chdir(tmp_path)
    _set_doc_ids(tmp_path)

    rc = main(['chunk', 'data/**/*.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    assert (tmp_path / 'html-site' / 'one' / 'manifest.json').is_file()
    assert (tmp_path / 'html-site' / 'two' / 'manifest.json').is_file()


def _set_doc_ids(tmp_path: Path) -> None:
    for name in ('one', 'two'):
        path = tmp_path / 'data' / name / f'{name}.col.xml'
        path.write_text(
            path.read_text(encoding='utf-8').replace('<doc>', f'<doc xml:id="{name}">', 1),
            encoding='utf-8',
        )


def test_chunk_document_name_with_slash_nests_the_directory(tmp_path: Path, monkeypatch) -> None:
    _write_glob_fixture(
        tmp_path,
        'document_name = "/doc/@xml:id || \'/collation\'"\ntemplate = "page.html.tpl"\n',
    )
    (tmp_path / 'page.html.tpl').write_text(
        '<html><head><link rel="stylesheet" href="[[ $context?odd_css_url ]]"></head>'
        '<body><a href="[[ $context?site_root ]]index.html">home</a>[[ $context?content_html ]]</body></html>',
        encoding='utf-8',
    )
    _set_doc_ids(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/**/*.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'html-site'
    page = site / 'one' / 'collation' / '001.html'
    assert page.is_file()
    assert (site / 'two' / 'collation' / 'manifest.json').is_file()
    # Shared stylesheets stay at the output root, two levels up from a page.
    assert (site / 'css').is_dir()
    assert not (site / 'one' / 'css').exists()
    html = page.read_text(encoding='utf-8')
    assert 'href="../../css/' in html
    assert 'href="../../index.html"' in html
    index = (site / 'index.html').read_text(encoding='utf-8')
    assert 'one/collation/001.html' in index
    assert 'two/collation/001.html' in index


def test_chunk_document_name_rejects_a_directory_inside_another(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_glob_fixture(
        tmp_path,
        'document_name = "if (/doc/@xml:id = \'one\') then \'x\' else \'x/two\'"\n',
    )
    _set_doc_ids(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/**/*.col.xml', '-c', 'opm.toml'])

    assert rc == 1
    assert 'inside the directory' in capsys.readouterr().err


def test_chunk_later_run_with_its_own_input(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_glob_fixture(
        tmp_path,
        'name = "collation"\ndocument_name = "/doc/@xml:id || \'/collation\'"\n',
    )
    config = tmp_path / 'opm.toml'
    config.write_text(
        config.read_text(encoding='utf-8').replace('[chunking]', '[[chunking]]', 1)
        + """
[[chunking]]
name = "intro"
input = "data/*/notes_*.xml"
document_name = "substring-after(/doc/@xml:id, 'notes-') || '/intro'"
xpath = "/doc/body"
""",
        encoding='utf-8',
    )
    _set_doc_ids(tmp_path)
    for name in ('one', 'two'):
        path = tmp_path / 'data' / name / f'notes_{name}.xml'
        path.write_text(
            path.read_text(encoding='utf-8').replace('<doc>', f'<doc xml:id="notes-{name}">', 1),
            encoding='utf-8',
        )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/*/*.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    assert 'Chunking 4 XML files' in capsys.readouterr().out
    site = tmp_path / 'html-site'
    for name in ('one', 'two'):
        # The collation run splits its document; the intro run keeps one page.
        assert (site / name / 'collation' / '002.html').is_file()
        intro = json.loads((site / name / 'intro' / 'manifest.json').read_text(encoding='utf-8'))
        assert len(intro['chunks']) == 1
    index = (site / 'index.html').read_text(encoding='utf-8')
    assert 'one/intro/001.html' in index


def test_chunk_later_run_input_without_match_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    _write_glob_fixture(tmp_path)
    config = tmp_path / 'opm.toml'
    config.write_text(
        config.read_text(encoding='utf-8').replace('[chunking]', '[[chunking]]', 1)
        + '\n[[chunking]]\nname = "intro"\ninput = "data/*/missing_*.xml"\n',
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/*/*.col.xml', '-c', 'opm.toml'])

    assert rc == 1
    assert 'no files match' in capsys.readouterr().err


def _write_two_run_config(tmp_path: Path, first_input: str | None) -> None:
    """A collation run and an intro run; the intro run always has its own input."""
    _write_glob_fixture(tmp_path)
    first = f'input = "{first_input}"\n' if first_input else ''
    (tmp_path / 'opm.toml').write_text(
        f"""[[chunking]]
name = "collation"
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "html-site"
{first}document_name = "/doc/@xml:id || '/collation'"

[[chunking]]
name = "intro"
odd = "teipublisher.odd"
input = "data/*/notes_*.xml"
document_name = "substring-after(/doc/@xml:id, 'notes-') || '/intro'"
xpath = "/doc/body"
""",
        encoding='utf-8',
    )
    _set_doc_ids(tmp_path)
    for name in ('one', 'two'):
        path = tmp_path / 'data' / name / f'notes_{name}.xml'
        path.write_text(
            path.read_text(encoding='utf-8').replace('<doc>', f'<doc xml:id="notes-{name}">', 1),
            encoding='utf-8',
        )


def test_chunk_every_run_with_its_own_input_ignores_the_command_line(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    _write_two_run_config(tmp_path, 'data/*/*.col.xml')
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/one/one.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    captured = capsys.readouterr()
    assert 'data/one/one.col.xml is ignored' in captured.err
    # Both documents of the first run's own input were built, not just the one given.
    assert (tmp_path / 'html-site' / 'two' / 'collation' / '001.html').is_file()
    assert (tmp_path / 'html-site' / 'two' / 'intro' / '001.html').is_file()


def test_chunk_reports_runs_that_do_not_read_the_command_line_input(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    _write_two_run_config(tmp_path, None)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'data/*/*.col.xml', '-c', 'opm.toml'])

    assert rc == 0
    assert 'run "intro" reads the input set in opm.toml' in capsys.readouterr().err


def test_chunk_run_without_input_needs_one_on_the_command_line(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    _write_two_run_config(tmp_path, None)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', '-c', 'opm.toml'])

    assert rc == 1
    assert 'no input for [[chunking]] run "collation"' in capsys.readouterr().err


def test_chunk_two_runs_read_the_same_files_into_their_own_directories(
    tmp_path: Path, monkeypatch,
) -> None:
    """One presentation per run: the same documents, split and rendered differently."""
    _write_glob_fixture(tmp_path)
    (tmp_path / 'page.html.tpl').write_text(
        '<html><body data-wc="[[ $context?webcomponents_url ]]">'
        '[[ $context?content_html ]]</body></html>',
        encoding='utf-8',
    )
    (tmp_path / 'opm.toml').write_text(
        """[[chunking]]
name = "single"
odd = "teipublisher.odd"
input = "data/*/*.col.xml"
document_name = "/doc/@xml:id || '/single'"
template = "page.html.tpl"
output_dir = "html-site"
xpath = "/doc/body"

[[chunking]]
name = "pages"
odd = "teipublisher.odd"
input = "data/*/*.col.xml"
document_name = "/doc/@xml:id || '/pages'"
template = "page.html.tpl"
xpath = "//body/div[@type='chunk']"
webcomponents = true
""",
        encoding='utf-8',
    )
    _set_doc_ids(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', '-c', 'opm.toml'])

    assert rc == 0
    site = tmp_path / 'html-site'
    for name in ('one', 'two'):
        single = json.loads((site / name / 'single' / 'manifest.json').read_text(encoding='utf-8'))
        assert len(single['chunks']) == 1
        assert (site / name / 'pages' / '002.html').is_file()
    # Only the run that asks for web components gets them.
    assert 'data-wc=""' in (site / 'one' / 'single' / '001.html').read_text(encoding='utf-8')
    assert 'data-wc="http' in (site / 'one' / 'pages' / '001.html').read_text(encoding='utf-8')


def test_chunk_runs_reading_the_same_file_need_different_directories(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    _write_glob_fixture(tmp_path)
    (tmp_path / 'opm.toml').write_text(
        """[[chunking]]
odd = "teipublisher.odd"
input = "data/*/*.col.xml"
output_dir = "html-site"

[[chunking]]
odd = "teipublisher.odd"
input = "data/*/*.col.xml"
""",
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', '-c', 'opm.toml'])

    assert rc == 1
    assert 'would both be written to one.col.xml/' in capsys.readouterr().err


def test_chunk_page_at_index_html_replaces_the_collection_index(tmp_path: Path, monkeypatch) -> None:
    """A source-less page lists what collection() holds and links the documents built."""
    _write_glob_fixture(
        tmp_path,
        'input = "data/*/*.col.xml"\ndocument_name = "/doc/@xml:id || \'/collation\'"\n',
    )
    _set_doc_ids(tmp_path)
    (tmp_path / 'home.html.tpl').write_text(
        '<html><body><ul>'
        '[% for $d in collection(\'urn:notes\') %]'
        '[% let $slug = tokenize(document-uri($d), \'/\')[last() - 1] %]'
        '<li data-slug="[[ $slug ]]">[[ $context?site_documents?*[?name = $slug || \'/collation\']?href ]]</li>'
        '[% endlet %][% endfor %]'
        '</ul></body></html>',
        encoding='utf-8',
    )
    config = tmp_path / 'opm.toml'
    config.write_text(
        '[[transform.collections]]\nuri = "urn:notes"\ndocuments = ["data/*/notes_*.xml"]\n\n'
        + config.read_text(encoding='utf-8')
        + '\n[[pages]]\npath = "index.html"\ntemplate = "home.html.tpl"\n',
        encoding='utf-8',
    )
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', '-c', 'opm.toml'])

    assert rc == 0
    index = (tmp_path / 'html-site' / 'index.html').read_text(encoding='utf-8')
    assert '<li data-slug="one">one/collation/001.html</li>' in index
    assert '<li data-slug="two">two/collation/001.html</li>' in index
    # The generated collection index did not overwrite the page.
    assert 'opm-masthead' not in index


def test_prepare_chunk_output_dir_noop_if_missing(tmp_path: Path) -> None:
    out = tmp_path / 'chunks'
    _prepare_chunk_output_dir(out, force=False)
    assert not out.exists()


def test_prepare_chunk_output_dir_force_removes_tree(tmp_path: Path) -> None:
    out = tmp_path / 'chunks'
    nested = out / 'nested'
    nested.mkdir(parents=True)
    leftover = nested / 'stale.html'
    leftover.write_text('old', encoding='utf-8')
    _prepare_chunk_output_dir(out, force=True)
    assert not out.exists()


def test_prepare_chunk_output_dir_force_removes_file(tmp_path: Path) -> None:
    out = tmp_path / 'chunks'
    out.write_text('not a directory', encoding='utf-8')
    _prepare_chunk_output_dir(out, force=True)
    assert not out.exists()


def test_prepare_chunk_output_dir_errors_when_not_tty(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    out = tmp_path / 'chunks'
    out.mkdir()
    leftover = out / 'stale.html'
    leftover.write_text('old', encoding='utf-8')
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: False)
    with pytest.raises(SystemExit) as exc:
        _prepare_chunk_output_dir(out, force=False)
    assert exc.value.code == 1
    assert leftover.is_file()
    err = capsys.readouterr().err
    assert 'already exists' in err
    assert '--force' in err


def test_prepare_chunk_output_dir_confirm_yes_removes(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / 'chunks'
    out.mkdir()
    leftover = out / 'stale.html'
    leftover.write_text('old', encoding='utf-8')
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr('opm.cli.typer.confirm', lambda *a, **k: True)
    _prepare_chunk_output_dir(out, force=False)
    assert not out.exists()


def test_prepare_chunk_output_dir_confirm_no_keeps(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / 'chunks'
    out.mkdir()
    leftover = out / 'stale.html'
    leftover.write_text('old', encoding='utf-8')
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr('opm.cli.typer.confirm', lambda *a, **k: False)
    with pytest.raises(SystemExit) as exc:
        _prepare_chunk_output_dir(out, force=False)
    assert exc.value.code == 1
    assert leftover.is_file()


def test_chunk_force_removes_stale_files(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    xml = tmp_path / 'doc.xml'
    _write_chunking_fixture_xml(xml)
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "chunks"
""",
        encoding='utf-8',
    )
    stale = tmp_path / 'chunks'
    stale.mkdir()
    leftover = stale / 'stale.html'
    leftover.write_text('old', encoding='utf-8')
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: tmp_path / 'cache' / 'modules')
    monkeypatch.chdir(tmp_path)

    rc = main(['chunk', 'doc.xml', '--force', '-c', 'opm.toml'])

    assert rc == 0
    assert not leftover.exists()
    assert (tmp_path / 'chunks' / 'doc.xml' / 'manifest.json').is_file()


def test_chunk_preview_starts_serve(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    xml = tmp_path / 'doc.xml'
    _write_chunking_fixture_xml(xml)
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
output_dir = "chunks"
""",
        encoding='utf-8',
    )
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: tmp_path / 'cache' / 'modules')
    monkeypatch.chdir(tmp_path)

    called: list[tuple[Path, int, bool]] = []

    def _fake_serve(root: Path, port: int, *, open_browser: bool = False) -> None:
        called.append((root, port, open_browser))

    monkeypatch.setattr('opm.cli._serve_directory', _fake_serve)

    rc = main(['chunk', 'doc.xml', '--force', '--preview', '-p', '9090', '-c', 'opm.toml'])

    assert rc == 0
    assert len(called) == 1
    assert called[0][0] == (tmp_path / 'chunks')
    assert called[0][1] == 9090
    # HTML output has a page to land on, so --preview opens the browser too.
    assert called[0][2] is True
    assert (tmp_path / 'chunks' / 'doc.xml' / 'manifest.json').is_file()

    # pb-view output is fetched by another tool; nothing to open.
    called.clear()
    assert main([
        'chunk', 'doc.xml', '--force', '--preview', '-p', '9090',
        '-c', 'opm.toml', '--format', 'pb-view',
    ]) == 0
    assert called[0][2] is False


def test_preview_landing_url_prefers_index(tmp_path: Path) -> None:
    from opm.cli import _preview_landing_url

    # A single document writes numbered pages but no index; the first page
    # stands in for one, so the browser does not open on a file listing.
    (tmp_path / '001.html').write_text('a', encoding='utf-8')
    (tmp_path / '002.html').write_text('b', encoding='utf-8')
    (tmp_path / 'title.html').write_text('fragment', encoding='utf-8')
    assert _preview_landing_url(tmp_path, 8080) == 'http://localhost:8080/001.html'

    # A directory run does write one, and it belongs at the site root.
    (tmp_path / 'index.html').write_text('index', encoding='utf-8')
    assert _preview_landing_url(tmp_path, 8080) == 'http://localhost:8080/'

    assert _preview_landing_url(tmp_path / 'empty', 8080) == 'http://localhost:8080/'


def test_chunk_depth_overrides_config(tmp_path: Path, monkeypatch) -> None:
    _write_tiny_odd(tmp_path / 'teipublisher.odd')
    xml = tmp_path / 'doc.xml'
    _write_chunking_fixture_xml(xml)
    (tmp_path / 'opm.toml').write_text(
        """[chunking]
odd = "teipublisher.odd"
xpath = "//body/div[@type='chunk']"
depth = 2
output_dir = "chunks"
""",
        encoding='utf-8',
    )
    monkeypatch.setattr('opm.odd_cache.modules_cache_dir', lambda: tmp_path / 'cache' / 'modules')
    monkeypatch.chdir(tmp_path)

    seen: list[int] = []

    def _fake_chunk_document(**kwargs):
        seen.append(kwargs['config'].depth)
        out = Path.cwd() / kwargs['config'].output_dir
        out.mkdir(parents=True, exist_ok=True)
        (out / 'manifest.json').write_text('{"chunks":[]}', encoding='utf-8')

    monkeypatch.setattr('opm.project.chunk_document', _fake_chunk_document)

    rc = main(['chunk', 'doc.xml', '--depth', '1', '-c', 'opm.toml'])

    assert rc == 0
    assert seen == [1]


def test_bind_http_server_skips_busy_port() -> None:
    import http.server

    from opm.cli import _bind_http_server

    handler = http.server.SimpleHTTPRequestHandler
    occupied, occupied_port = _bind_http_server(handler, 0)
    try:
        httpd, chosen = _bind_http_server(handler, occupied_port)
        try:
            assert chosen != occupied_port
        finally:
            httpd.server_close()
    finally:
        occupied.server_close()


def test_serve_directory_stops_on_keyboard_interrupt(
    tmp_path: Path, monkeypatch,
) -> None:
    """Ctrl-C must shut the server down and release the port (Windows-safe path)."""
    import http.server
    import threading
    import time
    import urllib.error
    import urllib.request

    from opm.cli import _bind_http_server, _serve_directory

    (tmp_path / 'index.html').write_text('<p>ok</p>', encoding='utf-8')
    # Pick a free port, then release it so _serve_directory can bind the same one.
    probe, port = _bind_http_server(http.server.SimpleHTTPRequestHandler, 0)
    probe.server_close()

    ready = threading.Event()
    interrupted = False
    original_wait = threading.Event.wait

    def wait_then_interrupt(self, timeout=None):
        nonlocal interrupted
        # Untimed waits: Thread.start()'s _started and httpd.shutdown().
        if timeout is None or interrupted:
            return original_wait(self, timeout)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f'http://127.0.0.1:{port}/', timeout=0.2,
                ) as resp:
                    if resp.status == 200:
                        break
            except (urllib.error.URLError, TimeoutError, OSError):
                time.sleep(0.05)
        else:
            raise AssertionError('server did not become ready')
        interrupted = True
        ready.set()
        raise KeyboardInterrupt

    monkeypatch.setattr(threading.Event, 'wait', wait_then_interrupt)
    monkeypatch.setattr('rich.console.Console.print', lambda *a, **k: None)

    _serve_directory(tmp_path, port)

    assert ready.is_set()
    # Port must be free again after shutdown + server_close.
    rebound, chosen = _bind_http_server(
        http.server.SimpleHTTPRequestHandler, port,
    )
    try:
        assert chosen == port
    finally:
        rebound.server_close()


def test_init_tei_creates_project(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'edition'
    rc = main(['init', str(dest)])
    assert rc == 0
    assert (dest / 'opm.toml').is_file()
    assert (dest / 'odd' / 'custom.odd').is_file()
    assert (dest / 'odd' / 'custom.css').is_file()
    assert 'source="custom.css"' in (dest / 'odd' / 'custom.odd').read_text(encoding='utf-8')
    assert not (dest / 'odd' / 'teipublisher.odd').exists()
    assert (dest / 'templates' / 'chapbook.html.tpl').is_file()
    assert (dest / 'templates' / 'opm-theme-chapbook.css').is_file()
    # Only the shell opm.toml wires up: --templates asks for the alternatives.
    assert not (dest / 'templates' / 'journal.html.tpl').exists()
    assert not (dest / 'templates' / 'handbook.html.tpl').exists()
    assert (dest / 'templates' / 'book.typ.tpl').is_file()
    assert not (dest / 'templates' / 'document.typ.tpl').exists()
    assert (dest / 'templates' / 'default.docx').is_file()
    # The base rules ship inside the ODD stylesheet, so no copy is scaffolded.
    assert not (dest / 'styles' / 'default-styles.css').exists()
    assert (dest / 'data' / 'sample.xml').is_file()
    assert (dest / 'extensions' / '__init__.py').is_file()
    assert (dest / 'AGENTS.md').is_file()
    assert (dest / 'CLAUDE.md').is_file()
    agents = (dest / 'AGENTS.md').read_text(encoding='utf-8')
    assert 'opm transform' in agents
    assert 'odd/custom.odd' in agents
    assert 'Claude Code' in (dest / 'CLAUDE.md').read_text(encoding='utf-8')
    cfg = load_project_config(dest / 'opm.toml')
    assert cfg.document_template is not None
    assert cfg.document_template.name == 'chapbook.html.tpl'
    assert cfg.chunking is not None
    assert cfg.chunking.selector == 'opm.navigation.tei_div_chunks'
    assert cfg.transform_odd is not None
    assert cfg.transform_odd.name == 'custom.odd'
    assert cfg.document_docx_template is not None
    assert cfg.typst_template is not None
    # The README is headed with the project directory's name.
    assert '# edition' in (dest / 'README.md').read_text(encoding='utf-8')


def test_init_templates_copies_alternative_shells(tmp_path: Path) -> None:
    """--templates adds the shells the project does not wire up."""
    dest = tmp_path / 'edition'
    assert main(['init', str(dest), '--templates']) == 0
    for name in ('chapbook', 'journal', 'handbook'):
        assert (dest / 'templates' / f'{name}.html.tpl').is_file()
        assert (dest / 'templates' / f'opm-theme-{name}.css').is_file()
    # The plain Typst shell opm falls back to, beside the book shell opm.toml names.
    assert (dest / 'templates' / 'document.typ.tpl').is_file()
    assert 'template = "templates/book.typ.tpl"' in (dest / 'opm.toml').read_text(encoding='utf-8')


def test_init_example_templates_keep_the_examples_own_shell(tmp_path: Path) -> None:
    """--templates adds shells beside an example's own, never over them."""
    dest = tmp_path / 'folio'
    assert main(['init', str(dest), '--example', 'shakespeare', '--templates']) == 0
    # The example's chapbook is customised — it adds the iiif profile's
    # facsimile column to the packaged shell — so it must survive untouched.
    shell = (dest / 'templates' / 'chapbook.html.tpl').read_text(encoding='utf-8')
    assert 'iiif profile' in shell
    assert (dest / 'templates' / 'journal.html.tpl').is_file()
    assert (dest / 'templates' / 'handbook.html.tpl').is_file()
    assert (dest / 'templates' / 'document.typ.tpl').is_file()


def test_init_preserves_existing_agent_files(tmp_path: Path) -> None:
    dest = tmp_path / 'edition'
    dest.mkdir()
    (dest / 'AGENTS.md').write_text('custom-agents', encoding='utf-8')
    (dest / 'CLAUDE.md').write_text('custom-claude', encoding='utf-8')
    assert main(['init', str(dest)]) == 0
    assert (dest / 'AGENTS.md').read_text(encoding='utf-8') == 'custom-agents'
    assert (dest / 'CLAUDE.md').read_text(encoding='utf-8') == 'custom-claude'
    # --force still must not overwrite agent guidance
    assert main(['init', str(dest), '--force']) == 0
    assert (dest / 'AGENTS.md').read_text(encoding='utf-8') == 'custom-agents'
    assert (dest / 'CLAUDE.md').read_text(encoding='utf-8') == 'custom-claude'


def test_init_bare_skips_project_furniture(tmp_path: Path) -> None:
    for args, name in ((['--vocabulary', 'tei'], 'plain'), (['--example', 'jats'], 'ex')):
        dest = tmp_path / name
        assert main(['init', str(dest), '--bare', *args]) == 0
        assert (dest / 'opm.toml').is_file()
        for f in ('README.md', 'AGENTS.md', 'CLAUDE.md', '.gitignore'):
            assert not (dest / f).exists()


def test_init_profile_switches_profiles_on(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'edition'
    assert main(['init', str(dest), '--profile', 'registers', '-p', 'pagefind']) == 0
    assert load_project_config(dest / 'opm.toml').profiles == ('registers', 'pagefind')
    # The commented-out hint became the setting: no second `profiles` line.
    text = (dest / 'opm.toml').read_text(encoding='utf-8')
    assert text.count('profiles =') == 1


def test_init_profile_adds_to_an_examples_own_profiles(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'ex'
    assert main(['init', str(dest), '-e', 'serafin', '-p', 'pagefind', '-p', 'registers']) == 0
    assert load_project_config(dest / 'opm.toml').profiles == (
        'edition-navigation', 'registers', 'pagefind',
    )


def test_init_unknown_profile_writes_nothing(tmp_path: Path) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest), '-p', 'no-such-profile']) == 1
    assert not (dest / 'opm.toml').exists()


def test_profile_add_and_remove_edit_opm_toml(tmp_path: Path, monkeypatch) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    monkeypatch.chdir(dest)
    assert main(['profile', 'add', 'registers', 'iiif']) == 0
    assert load_project_config(dest / 'opm.toml').profiles == ('registers', 'iiif')
    assert main(['profile', 'add', 'no-such-profile']) == 1
    assert main(['profile', 'remove', 'registers']) == 0
    assert load_project_config(dest / 'opm.toml').profiles == ('iiif',)
    # Comments elsewhere in the file survive the edits.
    assert '# Profiles add ready-made features' in (dest / 'opm.toml').read_text(encoding='utf-8')


def test_profile_add_prints_what_to_prepare(tmp_path: Path, monkeypatch, capsys) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    monkeypatch.chdir(dest)
    capsys.readouterr()
    assert main(['profile', 'add', 'registers']) == 0
    out = capsys.readouterr().out
    assert 'Before you start' in out and 'data/registers/persons.xml' in out
    assert 'opm profile show registers' in out


def test_profile_show_prints_the_readme(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(['profile', 'show', 'iiif']) == 0
    out = capsys.readouterr().out
    assert 'facsimile viewer' in out and 'Settings' in out
    assert main(['profile', 'show', 'no-such-profile']) == 1


def test_profile_list_marks_the_projects_profiles(tmp_path: Path, monkeypatch, capsys) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest), '-p', 'registers']) == 0
    monkeypatch.chdir(dest)
    capsys.readouterr()
    assert main(['profile', 'list']) == 0
    out = capsys.readouterr().out
    assert 'registers' in out and 'pagefind' in out and '✓' in out


def test_init_refuses_existing_config_without_force(tmp_path: Path) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    marker = dest / 'odd' / 'custom.odd'
    marker.write_text('keep-me', encoding='utf-8')
    rc = main(['init', str(dest)])
    assert rc == 1
    assert marker.read_text(encoding='utf-8') == 'keep-me'


def test_init_force_overwrites(tmp_path: Path) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    (dest / 'odd' / 'custom.odd').write_text('stale', encoding='utf-8')
    rc = main(['init', str(dest), '--force'])
    assert rc == 0
    text = (dest / 'odd' / 'custom.odd').read_text(encoding='utf-8')
    assert 'stale' not in text
    assert 'source="teipublisher.odd"' in text


def test_init_invalid_vocabulary(tmp_path: Path) -> None:
    rc = main(['init', str(tmp_path / 'x'), '--vocabulary', 'nroff'])
    assert rc == 1
    assert not (tmp_path / 'x' / 'opm.toml').exists()


def test_init_docbook_extends_stock_odd(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'dbk'
    rc = main(['init', str(dest), '--vocabulary', 'docbook'])
    assert rc == 0
    # A project ODD that inherits the packaged one, as for TEI, not a copy of it.
    assert not (dest / 'odd' / 'docbook.odd').exists()
    assert (dest / 'odd' / 'custom.css').is_file()
    custom = (dest / 'odd' / 'custom.odd').read_text(encoding='utf-8')
    assert 'source="docbook.odd"' in custom
    assert 'ns="http://docbook.org/ns/docbook"' in custom
    assert 'source="custom.css"' in custom
    sample = (dest / 'data' / 'sample.xml').read_text(encoding='utf-8')
    assert 'docbook.org/ns/docbook' in sample
    cfg = load_project_config(dest / 'opm.toml')
    assert cfg.chunking is not None
    assert cfg.chunking.selector == 'opm.navigation.dbk_section_chunks'
    assert cfg.transform_odd is not None
    assert cfg.transform_odd.name == 'custom.odd'
    assert (dest / 'templates' / 'docbook.typ.tpl').is_file()


def test_init_jats_extends_stock_odd(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'jats'
    rc = main(['init', str(dest), '--vocabulary', 'jats'])
    assert rc == 0
    # A project ODD that inherits the packaged one, as for TEI, not a copy of it.
    assert not (dest / 'odd' / 'jats.odd').exists()
    assert (dest / 'odd' / 'custom.css').is_file()
    custom = (dest / 'odd' / 'custom.odd').read_text(encoding='utf-8')
    assert 'source="jats.odd"' in custom
    assert 'ns=""' in custom
    assert 'source="custom.css"' in custom
    sample = (dest / 'data' / 'sample.xml').read_text(encoding='utf-8')
    assert '<article-title>' in sample
    cfg = load_project_config(dest / 'opm.toml')
    assert cfg.chunking is not None
    assert cfg.chunking.selector == 'opm.navigation.jats_sec_chunks'
    assert cfg.transform_odd is not None
    assert cfg.transform_odd.name == 'custom.odd'
    # jats.odd has no mode='breadcrumb' models, so that fragment is not declared.
    assert [f.name for f in cfg.chunking.fragments] == ['title']


def test_init_jats_wires_journal_shell(tmp_path: Path) -> None:
    """A JATS project reads as a journal article, so it gets the journal shell."""
    from opm.config import load_project_config

    dest = tmp_path / 'jats'
    assert main(['init', str(dest), '--vocabulary', 'jats']) == 0
    cfg = load_project_config(dest / 'opm.toml')
    assert cfg.document_template is not None
    assert cfg.document_template.name == 'journal.html.tpl'
    assert cfg.chunking is not None
    assert cfg.chunking.template is not None
    assert cfg.chunking.template.name == 'journal.html.tpl'
    # The wired shell travels with its stylesheet; the alternatives are only
    # copied on --templates.
    assert (dest / 'templates' / 'opm-theme-journal.css').is_file()
    assert not (dest / 'templates' / 'chapbook.html.tpl').exists()
    # ...and is linked as an asset, for single pages and chunks alike.
    assert cfg.web_assets == (dest / 'templates' / 'opm-theme-journal.css',)
    assert cfg.chunking.assets == cfg.web_assets


def test_init_tei_sample_has_inline_markup(tmp_path: Path, monkeypatch) -> None:
    """The TEI sample shows names, a revision and an abbreviation in every output."""
    dest = tmp_path / 'tei'
    assert main(['init', str(dest), '--vocabulary', 'tei']) == 0
    monkeypatch.chdir(dest)
    source = (dest / 'data' / 'sample.xml').read_text(encoding='utf-8')
    # OPM Studio's tutorial has the reader mark up this name.
    assert 'belonged to Helene Moser,' in source
    outputs = {}
    for mode in ('web', 'print', 'epub', 'markdown', 'typst', 'docx'):
        out = dest / f'out.{mode}'
        assert main(['transform', 'data/sample.xml', '-t', mode, '-o', str(out)]) == 0
        assert out.stat().st_size > 0
        if mode not in ('epub', 'docx'):  # both are zip archives
            outputs[mode] = out.read_text(encoding='utf-8')
    assert re.search(r'<span class="tei-persName[^"]*">Emil Brandt</span>', outputs['web'])
    assert re.search(r'<span class="tei-placeName[^"]*">Trieste</span>', outputs['web'])
    assert re.search(r'<span class="tei-del[^"]*">damp</span>', outputs['web'])
    # The expansion stands in the text, and the revision keeps its spaces.
    assert 'Doctor Emil Brandt awaited me' in outputs['markdown']
    assert '~~damp~~ still wet.' in outputs['markdown']
    assert main(['chunk', 'data/sample.xml', '--force']) == 0
    assert len(sorted(next((dest / 'chunks').glob('*.xml')).glob('[0-9]*.html'))) == 2


def test_init_jats_transform_and_chunk(tmp_path: Path, monkeypatch) -> None:
    dest = tmp_path / 'jats'
    assert main(['init', str(dest), '--vocabulary', 'jats']) == 0
    monkeypatch.chdir(dest)
    html = dest / 'out.html'
    assert main(['transform', 'data/sample.xml', '-o', str(html)]) == 0
    text = html.read_text(encoding='utf-8')
    assert '<html' in text.lower()
    assert 'Sample article' in text
    # The journal shell wraps the article; without a `journal` fragment the
    # masthead stays out and journal-meta keeps its place in the flow.
    body_tag = re.search(r'<body[^>]*>', text).group(0)
    assert 'jr' in body_tag
    assert 'jr--journal-meta' not in body_tag
    assert '<header class="jr-masthead">' not in text
    # A pb:template inside a no-namespace ODD must keep the markup it builds.
    assert '<li id="ref1">' in text
    # The shell's stylesheet is copied beside the page and linked, not inlined.
    assert '<link rel="stylesheet" href="assets/opm-theme-journal.css">' in text
    assert (dest / 'assets' / 'opm-theme-journal.css').is_file()
    assert main(['transform', 'data/sample.xml', '-t', 'markdown', '-o', str(dest / 'out.md')]) == 0
    typ = dest / 'out.typ'
    assert main(['transform', 'data/sample.xml', '-t', 'typst', '-o', str(typ)]) == 0
    # Front matter feeds the Typst title block rather than the body.
    assert 'title: [Sample article]' in typ.read_text(encoding='utf-8')
    assert main(['transform', 'data/sample.xml', '-t', 'docx', '-o', str(dest / 'out.docx')]) == 0
    assert (dest / 'out.docx').stat().st_size > 0
    assert main(['chunk', 'data/sample.xml', '--force']) == 0
    # Pages live under <output>/<document>.xml/, one directory per document.
    chunks = sorted(next((dest / 'chunks').glob('*.xml')).glob('[0-9]*.html'))
    # front + two sections + back
    assert len(chunks) == 4
    # @id anchors resolve across chunks even though JATS has no xml:id.
    assert 'href="004.html#ref1"' in chunks[2].read_text(encoding='utf-8')
    assert (dest / 'chunks' / 'assets' / 'opm-theme-journal.css').is_file()
    assert 'href="../assets/opm-theme-journal.css"' in chunks[0].read_text(encoding='utf-8')


def test_init_from_example_copies_project(tmp_path: Path) -> None:
    from opm.config import load_project_config

    dest = tmp_path / 'article'
    assert main(['init', str(dest), '--example', 'jats']) == 0
    assert (dest / 'opm.toml').is_file()
    assert (dest / 'odd' / 'custom.odd').is_file()
    assert not (dest / 'odd' / 'jats.odd').exists()
    assert (dest / 'templates' / 'journal.html.tpl').is_file()
    assert (dest / 'data' / 'article' / 'hertziana-digital-editions.xml').is_file()
    # Furniture the example tree does not carry itself.
    assert (dest / '.gitignore').is_file()
    assert (dest / 'AGENTS.md').is_file()
    assert (dest / 'CLAUDE.md').is_file()
    # Generated output is never copied into a new project.
    assert not (dest / 'chunks').exists()
    cfg = load_project_config(dest / 'opm.toml')
    assert cfg.transform_odd is not None
    assert cfg.transform_odd.name == 'custom.odd'


def test_init_from_example_strips_repo_only_readme(tmp_path: Path) -> None:
    dest = tmp_path / 'article'
    assert main(['init', str(dest), '--example', 'jats']) == 0
    readme = (dest / 'README.md').read_text(encoding='utf-8')
    # The passage about running the example from a clone has no place here.
    assert 'cd examples/' not in readme
    assert 'opm:repo-only' not in readme
    # …but the rest of the example's own documentation survives.
    assert '# JATS journal article' in readme
    assert '## The ODD' in readme


def test_init_unknown_example_lists_choices(tmp_path: Path, capsys) -> None:
    rc = main(['init', str(tmp_path / 'x'), '--example', 'nonesuch'])
    assert rc == 1
    err = capsys.readouterr().err
    assert 'nonesuch' in err
    assert 'jats' in err
    assert not (tmp_path / 'x' / 'opm.toml').exists()


def test_init_example_and_vocabulary_conflict(tmp_path: Path, capsys) -> None:
    rc = main(['init', str(tmp_path / 'x'), '--example', 'jats', '--vocabulary', 'tei'])
    assert rc == 1
    assert 'one' in capsys.readouterr().err
    assert not (tmp_path / 'x' / 'opm.toml').exists()


def test_init_example_transform_and_chunk(tmp_path: Path, monkeypatch) -> None:
    """A copied example runs on its own, with no repo around it."""
    from opm.scaffold import find_example

    dest = tmp_path / 'article'
    assert main(['init', str(dest), '--example', 'jats']) == 0
    monkeypatch.chdir(dest)
    sample = find_example('jats').sample
    assert (dest / sample).is_file()
    html = dest / 'out.html'
    assert main(['transform', sample, '-o', str(html)]) == 0
    assert 'Digital Editions at Bibliotheca Hertziana' in html.read_text(encoding='utf-8')
    assert main(['chunk', sample, '--force']) == 0
    assert next((dest / 'chunks').glob('*.xml')).joinpath('manifest.json').is_file()


def test_example_catalogue_matches_shipped_directories() -> None:
    """The picker's catalogue and the bundled trees must not drift apart."""
    from opm.resources import example_dir, example_names
    from opm.scaffold import EXAMPLES

    assert sorted(e.name for e in EXAMPLES) == example_names()
    for example in EXAMPLES:
        root = example_dir(example.name)
        assert (root / 'opm.toml').is_file()
        # The "Next:" hint has to name a document that is actually there
        # (the ODD documentation example documents the Guidelines by default).
        assert not example.sample or (root / example.sample).is_file()


def test_examples_are_packaged_by_the_build_hook() -> None:
    """Every tracked example file must reach the wheel (see hatch_build.py)."""
    import subprocess
    import tomllib

    pytest.importorskip('hatchling', reason='build backend not installed')
    repo = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((repo / 'pyproject.toml').read_text(encoding='utf-8'))
    hooks = pyproject['tool']['hatch']['build']['targets']['wheel']['hooks']
    assert hooks['custom']['path'] == 'hatch_build.py'

    try:
        tracked = subprocess.run(
            ['git', 'ls-files', 'examples'],
            cwd=repo, capture_output=True, text=True, check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip('git not available')

    from hatch_build import ExamplesBuildHook

    build_data: dict = {}
    ExamplesBuildHook(str(repo), {}, {}, None, '', '').initialize('standard', build_data)
    included = set(build_data['force_include'])
    missing = [p for p in tracked if str(repo / p) not in included]
    assert not missing, f'not packaged: {missing}'
    assert not [p for p in included if '/chunks/' in p]
    assert not [p for p in included if p.endswith('/schema.xml')]


def test_init_picker_only_prompts_on_a_terminal(tmp_path: Path, monkeypatch) -> None:
    from opm import cli

    # Piped/scripted runs keep the old behaviour: an empty TEI project, and
    # nothing asked about the alternative shells either.
    monkeypatch.setattr('sys.stdin.isatty', lambda: False)
    assert main(['init', str(tmp_path / 'piped')]) == 0
    assert (tmp_path / 'piped' / 'odd' / 'custom.odd').is_file()
    assert not (tmp_path / 'piped' / 'templates' / 'journal.html.tpl').exists()

    # On a terminal, the answer selects the row.
    monkeypatch.setattr('sys.stdin.isatty', lambda: True)
    monkeypatch.setattr(cli, '_choose_start', lambda: (None, 'jats'))
    assert main(['init', str(tmp_path / 'picked')]) == 0
    assert (tmp_path / 'picked' / 'templates' / 'journal.html.tpl').is_file()
    assert (tmp_path / 'picked' / 'data' / 'article').is_dir()


def test_init_picker_does_not_ask_about_templates(tmp_path: Path, monkeypatch) -> None:
    """An interactive init copies only the shell it wires up; --templates adds the rest."""
    from opm import cli

    monkeypatch.setattr('sys.stdin.isatty', lambda: True)
    monkeypatch.setattr(cli, '_choose_start', lambda: ('tei', None))
    monkeypatch.setattr(cli, '_ask_profiles', lambda: [])
    dest = tmp_path / 'asked'
    assert main(['init', str(dest)]) == 0
    assert (dest / 'templates' / 'chapbook.html.tpl').is_file()
    assert not (dest / 'templates' / 'journal.html.tpl').exists()


def test_init_picker_asks_about_profiles(tmp_path: Path, monkeypatch) -> None:
    """An empty project's interactive init offers the profiles; --profile skips that."""
    from opm import cli
    from opm.config import load_project_config

    monkeypatch.setattr('sys.stdin.isatty', lambda: True)
    monkeypatch.setattr(cli, '_choose_start', lambda: ('tei', None))
    monkeypatch.setattr(cli, '_ask_profiles', lambda: ['registers'])
    dest = tmp_path / 'asked'
    assert main(['init', str(dest)]) == 0
    assert load_project_config(dest / 'opm.toml').profiles == ('registers',)

    def _refuse() -> list[str]:
        raise AssertionError('should not ask when --profile was passed')

    monkeypatch.setattr(cli, '_ask_profiles', _refuse)
    dest = tmp_path / 'flagged'
    assert main(['init', str(dest), '-p', 'pagefind']) == 0
    assert load_project_config(dest / 'opm.toml').profiles == ('pagefind',)


def test_init_copy_base_odd_tei(tmp_path: Path) -> None:
    dest = tmp_path / 'with-base'
    rc = main(['init', str(dest), '--copy-base-odd'])
    assert rc == 0
    assert (dest / 'odd' / 'teipublisher.odd').is_file()
    assert (dest / 'odd' / 'tp.css').is_file()


def test_init_copy_base_odd_docbook(tmp_path: Path) -> None:
    dest = tmp_path / 'with-base'
    assert main(['init', str(dest), '--vocabulary', 'docbook', '--copy-base-odd']) == 0
    assert (dest / 'odd' / 'docbook.odd').is_file()
    assert (dest / 'odd' / 'docbook.css').is_file()
    assert 'source="docbook.odd"' in (dest / 'odd' / 'custom.odd').read_text(encoding='utf-8')


def test_init_base_copies_inherited_templates(tmp_path: Path, monkeypatch) -> None:
    """--base copies the templates the shells extend, and the base stylesheet."""
    dest = tmp_path / 'edition'
    assert main(['init', str(dest), '--base']) == 0
    for name in ('base.html.tpl', 'layout.html.tpl', 'opm-layout.css'):
        assert (dest / 'templates' / 'opm' / name).is_file()
    assert (dest / 'styles' / 'default-styles.css').is_file()
    # The project's copies are the ones used, by chunking too.
    layout_css = dest / 'templates' / 'opm' / 'opm-layout.css'
    layout_css.write_text('/* local layout */\n', encoding='utf-8')
    monkeypatch.chdir(dest)
    assert main(['chunk', 'data/sample.xml', '--force']) == 0
    written = next((dest / 'chunks').rglob('opm-layout.css'))
    assert written.read_text(encoding='utf-8') == '/* local layout */\n'


def test_init_without_base_copies_no_inherited_templates(tmp_path: Path) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    assert not (dest / 'templates' / 'opm').exists()
    assert not (dest / 'styles').exists()


def test_init_tei_transform_and_chunk(tmp_path: Path, monkeypatch) -> None:
    dest = tmp_path / 'edition'
    assert main(['init', str(dest)]) == 0
    monkeypatch.chdir(dest)
    html = dest / 'out.html'
    assert main(['transform', 'data/sample.xml', '-o', str(html)]) == 0
    assert '<html' in html.read_text(encoding='utf-8').lower()
    assert main(['transform', 'data/sample.xml', '-t', 'markdown', '-o', str(dest / 'out.md')]) == 0
    assert (dest / 'out.md').read_text(encoding='utf-8').strip()
    assert main(['transform', 'data/sample.xml', '-t', 'typst', '-o', str(dest / 'out.typ')]) == 0
    assert (dest / 'out.typ').read_text(encoding='utf-8').strip()
    assert main(['transform', 'data/sample.xml', '-t', 'docx', '-o', str(dest / 'out.docx')]) == 0
    assert (dest / 'out.docx').stat().st_size > 0
    assert main(['chunk', 'data/sample.xml', '--force']) == 0
    chunk_files = list(next((dest / 'chunks').glob('*.xml')).glob('*.html'))
    assert len(chunk_files) >= 2


def test_init_docbook_transform_and_chunk(tmp_path: Path, monkeypatch) -> None:
    dest = tmp_path / 'dbk'
    assert main(['init', str(dest), '--vocabulary', 'docbook']) == 0
    monkeypatch.chdir(dest)
    html = dest / 'out.html'
    assert main(['transform', 'data/sample.xml', '-o', str(html)]) == 0
    assert '<html' in html.read_text(encoding='utf-8').lower()
    assert main(['transform', 'data/sample.xml', '-t', 'markdown', '-o', str(dest / 'out.md')]) == 0
    assert main(['transform', 'data/sample.xml', '-t', 'typst', '-o', str(dest / 'out.typ')]) == 0
    assert main(['transform', 'data/sample.xml', '-t', 'docx', '-o', str(dest / 'out.docx')]) == 0
    assert (dest / 'out.docx').stat().st_size > 0
    assert main(['chunk', 'data/sample.xml', '--force']) == 0
    assert list(next((dest / 'chunks').glob('*.xml')).glob('*.html'))
