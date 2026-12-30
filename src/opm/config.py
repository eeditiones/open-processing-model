# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Project-level configuration loaded from ``opm.toml``.

All relative paths in the config (templates, CSS, documents, ODDs,
``pythonpath``) are resolved relative to the directory containing the
config file, so ``opm`` commands work regardless of the current working
directory.
"""

from __future__ import annotations

import re
import sys
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from opm.output_modes import CONFIG_SECTIONS, MODES
from opm.template_frontmatter import merge_deep

if TYPE_CHECKING:
    from opm.runtime.extensions import ExtensionModule

DEFAULT_WEBCOMPONENTS_URL = (
    'https://cdn.jsdelivr.net/npm/@teipublisher/pb-components'
    '@3.7.0/dist/pb-components-bundle.js'
)
"""Bundle loaded when web-component mode is on and the project names no URL.

Pinned here so the version is bumped in one place rather than in every
project; override it per project with ``[transform.web.context]``
``webcomponents_url``.
"""

CONFIG_FILENAME = 'opm.toml'


def _section_for(transform_type: str | None) -> str:
    """The ``[transform.<type>]`` table configuring *transform_type*.

    ``json-typst`` and the other JSON channels share ``[transform.json]``.
    """
    key = (transform_type or '').strip().lower()
    mode = MODES.get(key)
    return mode.section if mode is not None else key


def _parse_extensions(tp_modules: tuple[str, ...], raw: Any) -> tuple[ExtensionModule, ...]:
    """``xpath_extensions`` (``tp:`` modules) plus the ``[[transform.extensions]]`` tables."""
    from opm.runtime.extensions import ExtensionModule, valid_prefix  # noqa: PLC0415

    out = [ExtensionModule(module=m.strip()) for m in tp_modules if m.strip()]
    if raw is None:
        return tuple(out)
    if not isinstance(raw, list) or not all(isinstance(t, dict) for t in raw):
        raise ValueError(
            'opm.toml: transform.extensions must be an array of tables, '
            'e.g. [[transform.extensions]] with module = "..." and prefix = "..."',
        )
    bound: dict[str, str | None] = {}
    for table in raw:
        unknown = set(table) - {'module', 'prefix', 'namespace', 'output'}
        if unknown:
            raise ValueError(
                f'opm.toml: unknown key(s) in [[transform.extensions]]: {", ".join(sorted(unknown))}',
            )
        module = table.get('module')
        if not isinstance(module, str) or not module.strip():
            raise ValueError('opm.toml: [[transform.extensions]] needs module = "<dotted path>"')
        prefix = table.get('prefix', 'tp')
        if not isinstance(prefix, str) or not valid_prefix(prefix):
            raise ValueError(f'opm.toml: [[transform.extensions]] prefix {prefix!r} is not a valid prefix')
        namespace = table.get('namespace')
        if namespace is not None and (not isinstance(namespace, str) or not namespace.strip()):
            raise ValueError('opm.toml: [[transform.extensions]] namespace must be a URI string')
        if prefix == 'tp' and namespace is not None:
            raise ValueError('opm.toml: the tp prefix has a fixed namespace; drop namespace or pick another prefix')
        if prefix in bound and namespace and bound[prefix] and bound[prefix] != namespace:
            raise ValueError(
                f'opm.toml: prefix {prefix!r} is bound to two namespaces in [[transform.extensions]]',
            )
        bound[prefix] = namespace or bound.get(prefix)
        output = table.get('output', [])
        if isinstance(output, str):
            output = [output]
        if not isinstance(output, list) or not all(isinstance(o, str) for o in output):
            raise ValueError('opm.toml: [[transform.extensions]] output must be a list of output types')
        unknown_outputs = [o for o in output if o not in MODES]
        if unknown_outputs:
            raise ValueError(
                f'opm.toml: unknown output type(s) in [[transform.extensions]]: {", ".join(unknown_outputs)}',
            )
        out.append(ExtensionModule(
            module=module.strip(), prefix=prefix, namespace=namespace,
            outputs=tuple(output),
        ))
    return tuple(out)


def _section_table(value: Any) -> dict[str, Any]:
    """Return *value* if it is a TOML table, else an empty dict.

    Nested keys like ``[transform.docx]`` appear as dicts under ``transform``;
    scalar keys (``odd``, ``xpath_extensions``, …) must be ignored.
    """
    return value if isinstance(value, dict) else {}


def resolve_base_css(css_path: Path | None, project_root: Path) -> str:
    """Return the base stylesheet compiled into the ODD's generated CSS.

    ``[transform] css`` / ``--css`` replaces the packaged default wholesale — it
    is an override for the rules the runtime's markup needs, not an extra layer.
    Project design CSS belongs in ``[transform.web] assets`` instead, where it can
    sit beside the images and fonts it references.
    """
    from opm.odd_compiler.css_generator import default_base_css

    if css_path is not None:
        path = css_path if css_path.is_absolute() else project_root / css_path
        if not path.is_file():
            # Silently returning '' here would drop every base rule — the
            # popover and column-break styles included — for a typo.
            raise FileNotFoundError(f'Stylesheet not found: {path}')
        return path.read_text(encoding='utf-8')

    local = project_root / 'styles' / 'default-styles.css'
    if local.is_file():
        return local.read_text(encoding='utf-8')

    return default_base_css()


@dataclass(frozen=True)
class OddRule:
    """One ``[[transform.odd_rules]]`` entry: an ODD for the documents it matches.

    A rule matches a document when its ``when`` expression is true for the
    document root and its ``path`` pattern matches the file, whichever of the
    two are given. The first matching rule of a list wins:

    ```toml
    [[transform.odd_rules]]
    when = "head(//body/div/@type) = 'letter'"
    odd = "odd/letters.odd"

    [[transform.odd_rules]]
    path = "data/lectures/*.xml"
    odd = "odd/lectures.odd"
    ```
    """

    odd: Path
    """ODD to render a matching document with, compiled on demand."""
    when: str | None = None
    """XPath evaluated with the document root as context; its effective boolean
    value decides. It sees the project's namespaces, variables, extension
    functions and ``doc()`` roots, like the ODD's own expressions."""
    path: str | None = None
    """Glob matched against the absolute path of the input file, written
    relative to the config file's directory. ``*`` stays within one directory,
    ``**`` spans any number of them."""


#: The keys an odd rule may hold.
_ODD_RULE_KEYS = {'odd', 'when', 'path'}


def parse_odd_rules(tables: Any, base_dir: Path, where: str) -> tuple[OddRule, ...]:
    """``[[<where>.odd_rules]]`` tables as [`OddRule`][opm.config.OddRule]s, in order.

    *base_dir* resolves ``odd`` and ``path``; *where* names the table in error
    messages (``transform``, ``transform.web``, ``chunking``).
    """
    if tables is None:
        return ()
    if isinstance(tables, dict):
        tables = [tables]
    if not isinstance(tables, list) or not all(isinstance(t, dict) for t in tables):
        raise ValueError(f'opm.toml: {where}.odd_rules must be an array of tables ([[{where}.odd_rules]])')
    rules: list[OddRule] = []
    for position, entry in enumerate(tables, start=1):
        label = f'{where}.odd_rules[{position}]'
        unknown = sorted(set(entry) - _ODD_RULE_KEYS)
        if unknown:
            raise ValueError(f'opm.toml: {label} has unknown key(s): {", ".join(unknown)}')
        raw_odd = entry.get('odd')
        if not isinstance(raw_odd, str) or not raw_odd.strip():
            raise ValueError(f'opm.toml: {label} is missing "odd"')
        when = entry.get('when')
        raw_path = entry.get('path')
        for key, value in (('when', when), ('path', raw_path)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f'opm.toml: {label}.{key} must be a non-empty string')
        if when is None and raw_path is None:
            raise ValueError(f'opm.toml: {label} needs "when", "path" or both')
        rules.append(OddRule(
            odd=base_dir / raw_odd.strip(),
            when=when.strip() if when else None,
            path=_absolute_pattern(base_dir, raw_path.strip()) if raw_path else None,
        ))
    return tuple(rules)


def _absolute_pattern(base_dir: Path, pattern: str) -> str:
    """*pattern* made absolute against *base_dir*, with ``..`` folded away.

    Only the leading part without glob characters is resolved (so symlinked
    project folders compare equal); the rest is kept as written.
    """
    parts = Path(pattern).parts
    split = next(
        (i for i, part in enumerate(parts) if any(ch in part for ch in '*?[')),
        len(parts),
    )
    head = (base_dir / Path(*parts[:split])).resolve() if split else base_dir.resolve()
    return str(head.joinpath(*parts[split:]))


@dataclass
class FragmentConfig:
    name: str
    scope: str  # "global" or "per-chunk"
    xpath: str
    xpath_dynamic: str | None = None
    """The ``xpath`` the consuming ``pb-view`` sends, when it differs from *xpath*.

    Used only to build ``--format pb-view`` index keys. See
    [`ChunkingConfig.xpath_dynamic`][opm.config.ChunkingConfig.xpath_dynamic].
    """
    parameters: dict[str, Any] | None = None
    module: Path | None = None
    """Resolved compiled transform path (set after compile-on-demand, not from TOML)."""
    odd: Path | None = None
    """ODD to compile on demand for this fragment."""
    mode: str = 'web'
    """Output channel used when compiling ``odd`` (default: web)."""


@dataclass
class ChunkingConfig:
    """The ``[chunking]`` section: how ``opm chunk`` splits a document into pages.

    Relative paths are resolved against the config file's directory, except
    ``output_dir``, which is relative to the project root.

    One ``[chunking]`` table is one run. A ``[[chunking]]`` array declares
    several, executed in order over each document into one output directory
    (see [`ProjectConfig.chunking_runs`][opm.config.ProjectConfig.chunking_runs]).
    """

    xpath: str | None = None
    name: str | None = None
    """Optional label of a run, for ``[[chunking]]`` arrays: tags the run's
    entries in ``manifest.json`` and names it in progress and error messages."""
    xpath_dynamic: str | None = None
    """The ``xpath`` the consuming ``pb-view`` sends, when it differs from *xpath*.

    ``--format pb-view`` writes an ``index.json`` whose keys mirror
    ``createKey()`` in ``pb-view.js``, and pb-view looks itself up by the
    literal value of its own ``xpath`` attribute. That attribute names the
    *region a view displays* (``//text[@type = 'source']``), while *xpath* here
    selects *chunk roots* (``.//text[@type='source']/div``) — different
    expressions that are nonetheless compared as exact strings, so the lookup
    misses and pb-view requests a URL ending in ``undefined``. Set this to the
    attribute's exact value to register the key pb-view will ask for. Only the
    index key changes; chunk selection still uses *xpath*.
    """
    selector: str | None = None
    depth: int = 1
    output_dir: str = "chunks"
    template: Path | None = None
    index_template: Path | None = None
    """Optional page template for the collection index written when chunking a directory.

    Rendered to ``<output_dir>/index.html`` so ``opm serve`` shows a real
    landing page instead of the bare directory listing. When *None* the
    packaged ``default_index.html.tpl`` is used.
    """
    index_title: str | None = None
    """Heading for the generated collection index (default: the output directory name)."""
    assets: tuple[Path, ...] = ()
    """Files or directories copied into ``<output-root>/assets/``.

    Inherited from ``[transform.web] assets`` (see
    [`web_assets`][opm.config.ProjectConfig.web_assets]) when the run sets
    none; ``assets = []`` opts a run out.

    An entry may be a glob: ``iiif/*`` copies every directory under ``iiif/``,
    so a project that adds a document does not have to add a line here.

    Chunk output directories are wiped on every rebuild, so anything a template
    references — a stylesheet, an image, a font — has to be placed there by the
    build. Templates receive ``assets`` as a relative URL prefix
    (``assets`` from the index, ``../assets`` from a chunk page), and a
    stylesheet copied here can reference a sibling asset by plain filename,
    since its URLs resolve against its own location rather than the page's.
    """
    fragments: list[FragmentConfig] | None = None
    file_pattern: str | None = None
    """Optional filename template for chunk pages.

    Placeholders:
      ``{xml_id}`` – the chunk root's ``xml:id`` (or ``@id``)
      ``{ident}``  – ``@ident`` (ODD specs), falling back to ``{xml_id}``
      ``{index}``  – 1-based chunk index (``{index:03d}`` zero-pads)
      ``{stem}``   – ``{xml_id}`` or ``{ident}``, whichever is set

    When *None* (default) files are ``001.html``, ``002.html``, … as before.
    A chunk that has neither ``xml:id`` nor ``@ident`` still uses the numbered
    form, even when this pattern is set.

    ```toml
    file_pattern = "{xml_id}.html"       # AB.html, ref-p.html
    file_pattern = "{ident}.html"
    file_pattern = "{index:03d}.html"    # same as the default numbering
    ```
    """
    document_name: str | None = None
    """XPath that names the per-document output directory.

    By default that directory is the source file name (``K_0096.xml/``). Set
    this to derive a different name from the document instead, so URLs and the
    template variables ``document`` / ``documents`` use an identifier from the
    XML rather than the file name:

    ```toml
    document_name = "/TEI/@xml:id"                               # → K_0096/
    document_name = "'B' || substring-after(/TEI/@xml:id, 'K_')"  # → B0096/
    ```

    A ``/`` in the name nests the directory (``"slug/collation"`` →
    ``slug/collation/``); pages, shared assets and the index link accordingly.

    The expression is evaluated on the document root, in the project's XPath
    environment. An empty result, a name already used by another document
    in the run, or a directory inside another document's, is an error.

    With several ``[[chunking]]`` runs over the same input, the first run
    sets this for its documents, and later runs without a ``document_name``
    share those directories. A later run with a ``document_name`` of its own,
    or an ``input`` of its own, is written to the directories it names. Ignored for ``--format pb-view``, which
    addresses documents by file path.
    """
    link_pattern: str | None = None
    """Optional URL template for cross-chunk links.

    Placeholders:
      ``{file}``   – full filename, e.g. ``002.html``
      ``{stem}``   – stem without extension, e.g. ``002``
      ``{anchor}`` – the fragment identifier, e.g. ``Pers``
      ``{doc}``    – the document's own subdirectory, e.g. ``quickstart.xml``
                     (empty only when chunking with no ``link_doc``)

    When *None* (default) the rewriter falls back to the relative form
    ``{file}#{anchor}``.  Example values:

    ```toml
    link_pattern = "/{doc}/{file}"              # per-document absolute paths
    link_pattern = "/{doc}/{stem}/"             # clean URLs under the doc dir
    link_pattern = "/{stem}#{anchor}"           # site-root absolute (single doc)
    link_pattern = "http://localhost:8080/{stem}#{anchor}"
    ```
    """
    link_doc: str | None = None
    """Document path segment for ``{doc}`` in ``link_pattern`` (not from TOML).

    Set by the CLI when chunking a directory of XML files into per-document
    output subdirectories (e.g. ``quickstart.xml``).
    """
    module: Path | None = None
    """Resolved compiled transform path (set after compile-on-demand, not from TOML)."""
    odd: Path | None = None
    """ODD to compile on demand for chunking."""
    odd_rules: tuple[OddRule, ...] = ()
    """``[[chunking.odd_rules]]``: ODDs for the documents they match, tried
    before ``odd``.

    A run that sets neither ``odd`` nor ``odd_rules`` inherits
    ``[[transform.web.odd_rules]]`` and ``[[transform.odd_rules]]``, as it
    inherits ``[transform] odd``.
    """
    odd_modules: tuple[Path, ...] = ()
    """Compiled modules of ``odd_rules``, one per rule (set after compile-on-demand, not from TOML)."""
    view: str = "div"
    """View mode (``div``, ``page`` or ``single``) used in pb-view lookup keys."""
    map: str | None = None
    """Optional ``map`` parameter included in pb-view lookup keys."""
    parameters: dict[str, Any] | None = None
    """Optional user parameters for pb-view lookup keys.

    Each entry is emitted as ``user.<key>=<value>`` and must match the
    ``pb-param`` children declared on the consuming ``pb-view``.
    """
    doc_path: str | None = None
    """Document path subdirectory for ``--format pb-view`` output.

    pb-view resolves static data as ``${static}/${path}/...``; the data is
    written to ``<output_dir>/<doc_path>/`` (CSS stays shared at
    ``<output_dir>/css/``). Must match the ``path`` of the consuming
    ``pb-document``. When unset the data is written directly into ``output_dir``.
    """
    webcomponents: bool | None = None
    """Web-component mode for this run's HTML pages, e.g. for a facsimile view.

    Unset, the run follows ``[transform.web] webcomponents``; ``--webcomponents``
    / ``--no-webcomponents`` on the command line override every run.
    """
    input: str | None = None
    """The documents this run reads, instead of the input given on the command line.

    An XML file, a directory (the XML files directly inside it), or a glob
    pattern; ``**`` matches any number of subdirectories:

    ```toml
    input = "data/collation/**/*.col.xml"
    ```

    A relative path is resolved against the config file's directory.

    Every ``[[chunking]]`` run may set its own ``input``, and then reads only
    those files, into directories named by its own ``document_name``: several
    collections, each rendered with its own ODD and template, published side
    by side. A command-line input is ignored by such a run (``opm chunk``
    says so); the runs without an ``input`` read it together.
    """
    listed: bool = True
    """Whether this run's documents appear in the collection index.

    Set it to ``false`` for a second presentation of documents another run
    already lists, such as a diplomatic view beside an edited one. The pages
    are written as usual, but the generated ``index.html`` leaves them out,
    and the run's directories may lie inside another run's:

    ```toml
    [[chunking]]
    name = "diplomatic"
    document_name = "/TEI/@xml:id || '/diplomatic'"   # inside the edited run's K_0097/
    listed = false
    ```

    Site search is not affected either way: it indexes each source file once,
    under the first run that reads it.
    """
    context: dict[str, Any] | None = None
    """Template context for this run's pages, merged over the project's ``[context]``.

    Lets one run switch a profile's feature off, or pass its template a value
    of its own, without a template of its own:

    ```toml
    context = { features = { iiif = { enabled = false } } }
    ```
    """


@dataclass
class PageConfig:
    """One ``[[pages]]`` entry: an auxiliary page of the site, beside the reading view.

    A page is rendered by ``opm chunk`` into the chunk output root, after the
    chunking runs. It differs from a chunk in its contract with the site: a
    fixed ``path`` (instead of a per-document subdirectory), no prev/next
    navigation, and no listing as a document in the collection index — though
    its ``menu`` label is listed there. With ``source`` and ``xpath`` it is
    rendered through the same ODD machinery as a chunk, one page per selected
    node when ``path`` holds a placeholder.
    """

    path: str
    """Output path relative to the chunk output root, e.g. ``about.html`` or
    ``places/{xml_id}.html``.

    A path without a placeholder names a single page (its ``xpath`` must then
    select exactly one node, or no ``source`` is given at all). A path with a
    placeholder — ``{xml_id}``, ``{ident}``, ``{stem}``, ``{index}``, the same
    vocabulary as [`ChunkingConfig.file_pattern`][opm.config.ChunkingConfig.file_pattern]
    — yields one page per node ``xpath`` selects from ``source``.
    """
    template: Path | None = None
    """Page template, resolved against the config file's (or profile's) directory.

    Without one, the first chunking run's template is used, as for chunk pages.
    """
    context: dict[str, Any] | None = None
    """Template context for this page only, merged over the project's
    ``[context]`` like template frontmatter: tables combine key by key. The
    registers profile's overviews read their title from ``page_title``."""
    source: Path | None = None
    """XML file (or directory) this page is generated from — independent of the
    source ``opm chunk`` is given. Without it the page is static: the template
    alone is rendered, through no ODD.

    Resolved against the project root for a profile's pages, so a profile can
    name a conventional location (``data/registers/places.xml``) the project
    overrides by declaring its own page with the same ``path``.
    """
    xpath: str | None = None
    """Selects the nodes rendered into this page's file(s), from ``source``."""
    selector: str | None = None
    """Dotted path of a chunk selector, an alternative to ``xpath``."""
    odd: Path | None = None
    """ODD to compile for this page; without one, the first chunking run's."""
    parameters: dict[str, Any] | None = None
    """XPath ``$parameters`` for this page's rendering, over ``[transform.parameters]``."""
    fragments: list[FragmentConfig] | None = None
    """``[[pages.fragments]]`` tables, rendered into the page like chunk fragments."""
    module: Path | None = None
    """Resolved compiled transform path (set after compile-on-demand, not from TOML)."""
    enabled: bool = True
    """``enabled = false`` switches the page off — how a project opts out of a
    profile-contributed page: declare a ``[[pages]]`` entry with the same
    ``path`` and ``enabled = false``."""
    from_profile: bool = False
    """Set when the entry came from a profile, not the project's own config.

    A profile ships defaults for projects that may not have the data, so a
    profile page whose ``source`` is missing is skipped silently; the same
    mistake in the project's own config is an error.
    """


#: The keys a ``[[pages]]`` entry may hold.
_PAGE_KEYS = {
    'path', 'template', 'context', 'source', 'xpath', 'selector',
    'odd', 'parameters', 'fragments', 'enabled',
}

#: Placeholders a page ``path`` may hold — the ``file_pattern`` vocabulary.
_PAGE_PATH_FIELDS = ('xml_id', 'ident', 'index', 'stem')

_PAGE_FIELD_RE = re.compile(r'\{(\w+)(?::[^}]*)?\}')


def parse_pages(
    tables: Any, base_dir: Path, source_base: Path | None = None, *,
    label: str = 'opm.toml',
) -> tuple[PageConfig, ...]:
    """``[[pages]]`` tables as configs.

    *base_dir* resolves ``template``, ``odd`` and fragment ODDs (the config
    file's directory for ``opm.toml``, the profile directory for a profile);
    *source_base* resolves ``source`` — the project root for a profile, so a
    profile can point at the project's data. *label* names the file in error
    messages.
    """
    source_base = source_base if source_base is not None else base_dir
    if tables is None:
        return ()
    if isinstance(tables, dict):
        tables = [tables]
    if not isinstance(tables, list) or not all(isinstance(t, dict) for t in tables):
        raise ValueError(f'{label}: pages must be an array of tables ([[pages]])')
    pages: list[PageConfig] = []
    seen: set[str] = set()
    for position, entry in enumerate(tables, start=1):
        where = f'pages[{position}]'
        unknown = sorted(set(entry) - _PAGE_KEYS)
        if unknown:
            raise ValueError(f'{label}: {where} has unknown key(s): {", ".join(unknown)}')
        raw_path = entry.get('path')
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError(f'{label}: {where} is missing "path"')
        path = raw_path.strip()
        if not path or path.startswith('/') or '..' in PurePosixPath(path).parts:
            raise ValueError(f'{label}: {where}.path must be relative and stay below the output root, got {raw_path!r}')
        path = path.strip('/')
        for field_name in _PAGE_FIELD_RE.findall(path):
            if field_name not in _PAGE_PATH_FIELDS:
                raise ValueError(
                    f'{label}: {where}.path placeholder {{{field_name}}} is unknown '
                    f'(known: {", ".join("{" + f + "}" for f in _PAGE_PATH_FIELDS)})'
                )
        if path in seen:
            raise ValueError(f'{label}: {where}.path {path!r} is declared twice')
        seen.add(path)
        if entry.get('xpath') and entry.get('selector'):
            raise ValueError(f'{label}: {where} cannot set both "xpath" and "selector"')
        raw_template = entry.get('template')
        raw_source = entry.get('source')
        raw_odd = entry.get('odd')
        context = entry.get('context')
        if context is not None and not isinstance(context, dict):
            raise ValueError(f'{label}: {where}.context must be a table')
        enabled = entry.get('enabled', True)
        if not isinstance(enabled, bool):
            raise ValueError(f'{label}: {where}.enabled must be a boolean')
        pages.append(
            PageConfig(
                path=path,
                template=base_dir / str(raw_template) if raw_template else None,
                context=context,
                source=source_base / str(raw_source) if raw_source else None,
                xpath=entry.get('xpath'),
                selector=entry.get('selector'),
                odd=base_dir / str(raw_odd) if raw_odd else None,
                parameters=entry.get('parameters'),
                fragments=parse_fragments(entry.get('fragments', []), base_dir) or None,
                enabled=enabled,
            )
        )
    return tuple(pages)


@dataclass
class DocumentConfig:
    """The ``[document]`` table: this project is an ``opm odd document`` site.

    ``opm init --example odd`` writes it. Run inside such a project,
    ``opm odd document`` builds with the project's ODD, runs, template, page
    assets and extension modules instead of the packaged ones, and takes what
    to document from here unless the command line says otherwise.
    """

    source: Path | None = None
    """The ODD, compiled spec document or Specs directory to document."""
    lang: str | None = None
    """``xml:lang`` to prefer on gloss/desc/remarks (``--lang``)."""


@dataclass
class IiifConfig:
    """The ``[iiif]`` table: how ``opm iiif`` builds the manifests of the facsimiles.

    *pages* is an XPath expression evaluated on the document, *image* and
    *label* on each page it selects, *title* and the values of *metadata* on
    the document again. Where one is ``None``, the default in
    [`opm.iiif`][opm.iiif] applies.
    """

    source: Path = Path('data')
    """The documents, and the directory manifest paths are relative to."""
    output_dir: Path = Path('iiif')
    image_base: str | None = None
    """Address of the IIIF image server, put before each image name."""
    base_uri: str | None = None
    """Web address the manifests are published under."""
    version: int = 3
    """Version of the IIIF Presentation API to write, 2 or 3."""
    language: str | None = None
    """Language code of the texts in a version 3 manifest."""
    pages: str | None = None
    image: str | None = None
    label: str | None = None
    title: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class CollectionConfig:
    """One ``fn:collection`` URI and the documents it contains.

    *uri* is matched against the argument of ``collection()`` after elementpath
    resolves it (``get_absolute_uri``). A URI with a scheme, or an absolute path
    such as ``/db/apps/serafin/data/registers``, is passed through verbatim, so
    the same string an eXist ``$config:register-root`` holds can be used here and
    will match from any source document. A relative URI would instead resolve
    against each document's own base URI, so it is rejected.
    """

    uri: str
    documents: tuple[Path, ...]


def _index_selector_lists(entry: dict, where: str) -> dict[str, list[str]]:
    selectors = {
        key: _string_list(entry.get(key, []), f'{where}.{key}')
        for key in ('behaviours', 'elements', 'models')
    }
    if not any(selectors.values()):
        raise ValueError(
            f'opm.toml: {where} selects nothing — give it '
            '"behaviours", "elements" or "models"',
        )
    return selectors


def _index_fields(index_data: dict) -> tuple:
    """Parse ``[[index.fields]]`` into [`opm.indexing.FieldSpec`][opm.indexing.FieldSpec]s.

    A field is either a JSON-record selector (`behaviours`, `elements`,
    `models`) or a `fragment` naming a [`FragmentConfig`][opm.config.FragmentConfig];
    see [`opm.indexing.FieldSpec`][opm.indexing.FieldSpec].
    """
    from opm.indexing import FieldSpec

    specs: list[FieldSpec] = []
    for entry, name, where in _index_named_tables(index_data, 'fields'):
        fragment = str(entry.get('fragment', '')).strip() or None
        inline = entry.get('inline')
        selectors = {
            key: _string_list(entry.get(key, []), f'{where}.{key}')
            for key in ('behaviours', 'elements', 'models')
        }
        if fragment:
            if any(selectors.values()):
                raise ValueError(
                    f'opm.toml: {where} cannot mix "fragment" with '
                    '"behaviours", "elements" or "models"',
                )
            if 'metadata' in entry and not bool(entry.get('metadata')):
                raise ValueError(
                    f'opm.toml: {where} copies a chunking fragment onto every '
                    'passage, so metadata cannot be false',
                )
            if inline is not None:
                raise ValueError(
                    f'opm.toml: {where} copies a chunking fragment; "inline" '
                    'applies only to JSON-record fields',
                )
        elif not any(selectors.values()):
            raise ValueError(
                f'opm.toml: {where} selects nothing — give it "fragment", '
                '"behaviours", "elements" or "models"',
            )
        specs.append(
            FieldSpec(
                name=name,
                behaviours=frozenset(selectors['behaviours']),
                elements=frozenset(selectors['elements']),
                models=frozenset(selectors['models']),
                fragment=fragment,
                metadata=bool(entry.get('metadata', True)),
                inline=None if inline is None else bool(inline),
            ),
        )
    return tuple(specs)


def _document_config(value: Any, config_path: Path) -> DocumentConfig | None:
    """``[document]``, with paths resolved against the config's directory."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError('opm.toml: [document] must be a table')
    source = value.get('source')
    lang = value.get('lang')
    return DocumentConfig(
        source=config_path.parent / str(source) if source else None,
        lang=str(lang) if lang else None,
    )


def _iiif_config(value: Any, base_dir: Path) -> IiifConfig:
    """``[iiif]``, with paths resolved against *base_dir*; the defaults without it."""
    table = {} if value is None else value
    if not isinstance(table, dict):
        raise ValueError('opm.toml: [iiif] must be a table')
    texts = {'image_base', 'base_uri', 'language', 'pages', 'image', 'label', 'title'}
    unknown = sorted(set(table) - texts - {'source', 'output_dir', 'version', 'metadata'})
    if unknown:
        raise ValueError(f'opm.toml: [iiif] has unknown key(s): {", ".join(unknown)}')
    for key in sorted(texts & set(table)):
        if not isinstance(table[key], str):
            raise ValueError(f'opm.toml: iiif.{key} must be a string')
    version = table.get('version', IiifConfig.version)
    if isinstance(version, bool) or version not in (2, 3):
        raise ValueError(f'opm.toml: iiif.version must be 2 or 3, got {version!r}')
    metadata = table.get('metadata', {})
    if not isinstance(metadata, dict) or not all(isinstance(v, str) for v in metadata.values()):
        raise ValueError('opm.toml: [iiif.metadata] must be a table of label = XPath expression')
    return IiifConfig(
        source=base_dir / str(table.get('source', 'data')),
        output_dir=base_dir / str(table.get('output_dir', 'iiif')),
        version=version,
        metadata=dict(metadata),
        **{key: table[key] or None for key in texts & set(table)},
    )


def _chunking_tables(value: Any) -> list[dict[str, Any]]:
    """The chunking runs as TOML tables: one for ``[chunking]``, several for ``[[chunking]]``.

    TOML itself keeps the forms apart — a table parses to a dict, an array of
    tables to a list of dicts — so a project written before arrays existed
    reads exactly as it did.
    """
    if value is None:
        return []
    if isinstance(value, dict):
        return [value] if value else []
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return list(value)
    raise ValueError(
        'opm.toml: chunking must be a [chunking] table or a [[chunking]] array of tables'
    )


def parse_fragments(tables: Any, base_dir: Path) -> list[FragmentConfig]:
    """``[[chunking.fragments]]`` tables as configs; a relative ``odd`` resolves against *base_dir*.

    Tables without a name or with an unknown scope are skipped.
    """
    fragments: list[FragmentConfig] = []
    for frag_data in tables or []:
        if not isinstance(frag_data, dict):
            continue
        raw_frag_odd = frag_data.get('odd')
        fragment = FragmentConfig(
            name=frag_data.get('name', ''),
            scope=frag_data.get('scope', 'per-chunk'),
            xpath=frag_data.get('xpath', '.'),
            xpath_dynamic=frag_data.get('xpath_dynamic'),
            parameters=frag_data.get('parameters'),
            odd=base_dir / str(raw_frag_odd) if raw_frag_odd else None,
            mode=str(frag_data.get('mode', 'web')).strip().lower() or 'web',
        )
        if fragment.name and fragment.scope in ('global', 'per-chunk'):
            fragments.append(fragment)
    return fragments


def _parse_chunking(data: dict[str, Any], config_path: Path) -> ChunkingConfig:
    """One chunking run from its ``[chunking]`` / ``[[chunking]]`` table."""
    fragments = parse_fragments(data.get('fragments', []), config_path.parent)

    template = data.get('template')
    index_template = data.get('index_template')
    raw_odd = data.get('odd')
    raw_name = data.get('name')
    return ChunkingConfig(
        xpath=data.get('xpath'),
        name=str(raw_name) if raw_name else None,
        xpath_dynamic=data.get('xpath_dynamic'),
        selector=data.get('selector'),
        depth=data.get('depth', 1),
        output_dir=data.get('output_dir', 'chunks'),
        template=config_path.parent / str(template) if template else None,
        index_template=(
            config_path.parent / str(index_template) if index_template else None
        ),
        index_title=data.get('index_title'),
        assets=tuple(
            config_path.parent / str(asset)
            for asset in (data.get('assets') or ())
        ),
        fragments=fragments if fragments else None,
        file_pattern=data.get('file_pattern'),
        document_name=data.get('document_name'),
        link_pattern=data.get('link_pattern'),
        odd=config_path.parent / str(raw_odd) if raw_odd else None,
        odd_rules=parse_odd_rules(data.get('odd_rules'), config_path.parent, 'chunking'),
        view=data.get('view', 'div'),
        map=data.get('map'),
        parameters=data.get('parameters'),
        doc_path=data.get('doc_path'),
        input=str(config_path.parent / str(data['input'])) if data.get('input') else None,
        webcomponents=data.get('webcomponents'),
        listed=bool(data.get('listed', True)),
        context=_run_context(data.get('context')),
    )


def _run_context(value: Any) -> dict[str, Any] | None:
    """A run's ``context`` table, or *None* when it sets none."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError('opm.toml: [[chunking]] context must be a table')
    return value or None


def _check_run_output_dirs(
    runs: list[ChunkingConfig], tables: list[dict[str, Any]],
) -> None:
    """All runs write into one directory; a later run may repeat it but not move it.

    A run that leaves ``output_dir`` unset inherits the first run's, which is
    what makes a later run's pages siblings of the earlier ones and lets the
    links between them resolve.
    """
    if len(runs) < 2:
        return
    first = runs[0].output_dir
    for position, (run, table) in enumerate(zip(runs[1:], tables[1:]), start=2):
        if 'output_dir' in table and run.output_dir != first:
            label = f'"{run.name}"' if run.name else f'#{position}'
            raise ValueError(
                f'opm.toml: [[chunking]] run {label} sets output_dir = '
                f'"{run.output_dir}", but every run writes into the first run\'s '
                f'"{first}" — set output_dir on the first run only'
            )
    for position in range(1, len(runs)):
        runs[position] = replace(runs[position], output_dir=first)


def _check_index_fragment_fields(
    fields: tuple, runs: list[ChunkingConfig] | tuple[ChunkingConfig, ...],
) -> None:
    """A `fragment` field must name a ``[[chunking.fragments]]`` entry of some run."""
    wanted = [spec for spec in fields if spec.fragment]
    if not wanted:
        return
    available = {
        frag.name for run in runs for frag in (run.fragments or [])
    }
    for spec in wanted:
        if spec.fragment not in available:
            raise ValueError(
                f'opm.toml: index.fields["{spec.name}"] names fragment '
                f'{spec.fragment!r}, but [chunking.fragments] has no such entry',
            )


def _index_granularity(index_data: dict) -> str:
    """Read ``[index] granularity``, rejecting a value ``opm index`` would not know."""
    from opm.indexing import GRANULARITIES

    value = str(index_data.get('granularity', 'split'))
    if value not in GRANULARITIES:
        raise ValueError(
            f'[index] granularity must be one of {", ".join(GRANULARITIES)}, '
            f'not {value!r}',
        )
    return value


def _index_units(index_data: dict) -> tuple:
    """Parse ``[[index.units]]`` into [`opm.indexing.UnitSpec`][opm.indexing.UnitSpec]s.

    Declaring any unit replaces the default titled-division walk; see
    [`opm.indexing.UnitSpec`][opm.indexing.UnitSpec].
    """
    from opm.indexing import UnitSpec

    specs: list[UnitSpec] = []
    for entry, name, where in _index_named_tables(index_data, 'units'):
        selectors = _index_selector_lists(entry, where)
        raw_min = entry.get('min_chars')
        specs.append(
            UnitSpec(
                name=name,
                behaviours=frozenset(selectors['behaviours']),
                elements=frozenset(selectors['elements']),
                models=frozenset(selectors['models']),
                emit=bool(entry.get('emit', True)),
                min_chars=None if raw_min is None else int(raw_min),
            ),
        )
    return tuple(specs)


def _index_named_tables(index_data: dict, key: str):
    """Yield ``(entry, name, where)`` for each table in ``index.<key>``."""
    raw = index_data.get(key, [])
    if isinstance(raw, dict):
        raw = [raw]
    elif not isinstance(raw, list):
        raise ValueError(f'opm.toml: index.{key} must be an array of tables')
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError(f'opm.toml: each index.{key} entry must be a table')
        name = str(entry.get('name', '')).strip()
        if not name:
            raise ValueError(f'opm.toml: index.{key} entry is missing "name"')
        yield entry, name, f'index.{key}["{name}"]'


def _string_list(value, label: str) -> list[str]:
    """Accept a single string or a list of them for a config key."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    raise ValueError(f'opm.toml: {label} must be a string or list of strings')


@dataclass
class ProjectConfig:
    """The settings in ``opm.toml``, as [`load_project_config`][opm.config.load_project_config] reads them.

    Every field has a default, so ``ProjectConfig()`` is a project with no
    config file. Paths are already resolved against the config file's
    directory. To run anything with these settings, pass them to
    [`opm.project.Project`][opm.project.Project].
    """

    webcomponents_enabled: bool | None = None
    """Web-component mode, from ``[transform.web] webcomponents``.

    ``None`` means the project said nothing, leaving ``--webcomponents`` /
    ``--no-webcomponents`` to decide. The bundle URL is not configured here:
    it is an ordinary template value, ``webcomponents_url``, defaulted by
    [`context_for`][opm.config.ProjectConfig.context_for] and overridable in
    ``[transform.web.context]``.
    """
    template_context: dict[str, Any] = field(default_factory=dict)
    """Arbitrary values exposed to every page template as ``context`` (``[context]``).

    Unlike [`parameters`][opm.config.ProjectConfig.parameters], which is bound to XPath ``$parameters`` and so
    must be a flat map of strings, this keeps TOML types intact — booleans,
    numbers, arrays and nested tables all survive — because nothing but the
    template ever reads it. It is how a project drives its own template
    without a code change.
    """
    template_context_by_type: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Per-output-type context overlays from ``[transform.<type>.context]``.

    Merged over [`template_context`][opm.config.ProjectConfig.template_context] by [`context_for`][opm.config.ProjectConfig.context_for], so a value the
    web template needs never leaks into the Typst one.
    """
    document_template: Path | None = None
    """Page template for web output from ``[transform.web] template``.

    Chunking runs without a ``template`` of their own use it too.
    """
    web_pages: str | None = None
    """Dotted path of a page splitter, from ``[transform.web] pages``.

    When set, ``opm transform`` renders the document as a sequence of pages,
    each in its own ``<section class="opm-page">``, instead of one flow. It
    takes the same functions as ``[chunking] selector``, e.g.
    [`tei_pb_chunks`][opm.navigation.tei_pb_chunks].
    """
    web_assets: tuple[Path, ...] = ()
    """Files the web template references, from ``[transform.web] assets``.

    ``opm transform`` copies them into an ``assets/`` directory beside its
    output and ``opm chunk`` into ``<output-root>/assets/``; either way the
    template receives the stylesheets among them as ``asset_styles``. A
    chunking run with its own ``assets`` uses those instead.
    """
    document_css: Path | None = None
    """Base rules compiled into the ODD stylesheet, from ``[transform] css``.

    Replaces the packaged defaults for every output type.
    """
    document_docx_template: Path | None = None
    typst_template: Path | None = None
    latex_template: Path | None = None
    """LaTeX document template from ``[transform.latex] template``."""
    latex_engine: str | None = None
    """Command that typesets LaTeX output to PDF, from ``[transform.latex] engine``:
    ``lualatex``, ``xelatex``, ``tectonic`` or a path to one of them. ``None``
    tries ``lualatex``, then ``tectonic``.
    """
    print_template: Path | None = None
    """Page template for ``-t print`` from ``[transform.print] template``.

    Print does not fall back to [`document_template`][opm.config.ProjectConfig.document_template] — web shells usually
    include nav and web components that do not belong on a paged-media page.
    When unset, the packaged ``default_print.html.tpl`` is used.
    """
    epub_css: Path | None = None
    """Stylesheet appended to the EPUB package from ``[transform.epub] css``.

    Cascades last — after the packaged EPUB baseline and the ODD's own CSS — so
    it can restyle rules the reading view brought along.
    """
    epub_skip_title: bool = False
    """When true, omit the generated EPUB title page (``[transform.epub] skip_title``)."""
    epub_chunk_overrides: dict[str, Any] = field(default_factory=dict)
    """``xpath`` / ``selector`` / ``depth`` from ``[transform.epub]``.

    What belongs in the book is not always what the reading view pages through.
    A parallel-text edition shows the translation in a second panel and chunks
    only the source; an EPUB has no second panel, so selecting the same chunks
    would drop half the document. Empty means "use ``[chunking]`` unchanged".
    """
    extensions: tuple[ExtensionModule, ...] = ()
    """Extension modules (``[[transform.extensions]]``), as [`ExtensionModule`][opm.runtime.extensions.ExtensionModule]s.

    Entries of the older ``[transform] xpath_extensions`` list come first, as
    ``tp:`` modules, then the tables in the order they are written.
    """
    footnote_order: str | None = None
    """Dotted path of the callable that orders a run's footnotes (``[transform] footnote_order``).

    Resolved by [`load_callable`][opm.output_modes.load_callable] and set on
    [`RenderContext.footnote_order`][opm.runtime.context.RenderContext].
    [`opm.runtime.footnote_order`][opm.runtime.footnote_order] ships the common
    orderings. Only the output modes with
    [`collects_footnotes`][opm.output_modes.OutputMode] place
    footnotes themselves, so it has no effect on the others.
    """
    xpath_documents: tuple[Path, ...] = ()
    document_roots: tuple[Path, ...] = ()
    """Directories ``doc()`` may open any XML file in, loaded on first use.

    The project directory, plus ``[transform] document_roots``. Files listed
    in ``[transform] documents`` are loaded up front wherever they are.
    """
    xpath_collections: tuple[CollectionConfig, ...] = ()
    """Collections addressable from XPath via ``fn:collection`` (``[[transform.collections]]``)."""
    xpath_variables: dict[str, Any] = field(default_factory=dict)
    """XPath variables in Clark notation (``{ns}local``).

    From ``[transform.variables.<prefix>]``, where *prefix* is one declared in
    ``[transform.namespaces]``; a namespace URI may be used as the key instead.
    Scalars directly under ``[transform.variables]`` are in no namespace.
    """
    xpath_namespaces: dict[str, str] = field(default_factory=dict)
    """Prefix -> namespace URI for XPath in the ODD (``[transform.namespaces]``).

    Merged over the ODD root's own declarations, so a project can bind prefixes
    the ODD never declares — variables in particular, whose prefix is meaningful
    only to XPath and has no XML meaning inside an attribute value.
    """
    parameters: dict[str, str] = field(default_factory=dict)
    """User parameters bound to XPath ``$parameters`` (from ``[transform.parameters]``)."""
    chunking: ChunkingConfig | None = None
    """The first chunking run — for a ``[chunking]`` table, the only one.

    Kept as a single config so code written before ``[[chunking]]`` arrays sees
    exactly what it saw then. Code that chunks should use
    [`chunking_runs`][opm.config.ProjectConfig.chunking_runs].
    """
    chunking_runs: tuple[ChunkingConfig, ...] = ()
    """Every chunking run, in order: one per ``[[chunking]]`` entry, or the
    single ``[chunking]`` table. Later runs are handed the anchors of earlier
    ones, so links between their pages resolve."""
    pages: tuple[PageConfig, ...] = ()
    """Every ``[[pages]]`` entry, in order: auxiliary pages of the site (an
    "about" page, register browsers), rendered by ``opm chunk`` into the chunk
    output root after the chunking runs. Profiles contribute entries of their
    own; a project entry with the same ``path`` replaces the profile's."""
    document: DocumentConfig | None = None
    """``[document]``: set when the project is an ``opm odd document`` site."""
    iiif: IiifConfig = field(default_factory=IiifConfig)
    """``[iiif]``: how ``opm iiif`` builds the manifests of the facsimiles."""
    index_max_chars: int = 1500
    """``[index] max_chars`` — split a section longer than this for ``opm index``."""
    index_min_chars: int = 40
    """``[index] min_chars`` — drop units shorter than this; bare headings are noise."""
    index_overlap: int = 1
    """``[index] overlap`` — records of context carried into the next part on a split."""
    index_fields: tuple = ()
    """``[[index.fields]]`` — [`opm.indexing.FieldSpec`][opm.indexing.FieldSpec]s from a passage or a chunking fragment."""
    index_units: tuple = ()
    """``[[index.units]]`` — [`opm.indexing.UnitSpec`][opm.indexing.UnitSpec]s that open a passage."""
    index_granularity: str = 'split'
    """``[index] granularity`` — ``split`` (one record per unit) or ``page`` (one per published page)."""
    pythonpath: tuple[Path, ...] = ()
    transform_odd: Path | None = None
    """Default transform ODD from ``[transform].odd`` or ``[transform.web].odd``."""
    transform_odds: dict[str, Path] = field(default_factory=dict)
    """Map of transform type → ODD path (compiled on demand).

    Per-type ``[transform.<type>].odd`` entries override ``[transform].odd``.
    """
    transform_odd_rules: tuple[OddRule, ...] = ()
    """``[[transform.odd_rules]]``: ODDs for the documents they match, for every type."""
    transform_odd_rules_by_type: dict[str, tuple[OddRule, ...]] = field(default_factory=dict)
    """``[[transform.<type>.odd_rules]]``, by type section."""
    profiles: tuple[str, ...] = ()
    """Profile names to load, from ``[project] profiles``.

    Profiles are loaded from the project's ``profiles/`` directory or from
    standard profile locations. They provide reusable templates, assets, and
    configuration defaults.
    """

    def extend_sys_path(self) -> None:
        """Put the ``[project] pythonpath`` directories on ``sys.path``.

        Project modules named in the config (XPath extensions, chunk
        selectors) import from there. Each entry goes to the front, as
        ``PYTHONPATH`` would put it; entries already present are left alone,
        so calling this again is harmless.
        """
        for path in self.pythonpath:
            entry = str(path.resolve())
            if entry not in sys.path:
                sys.path.insert(0, entry)

    def context_for(
        self,
        transform_type: str | None = None,
        *,
        webcomponents: bool = False,
    ) -> dict[str, Any]:
        """Return the template ``context`` for *transform_type*.

        ``[context]`` supplies the base; ``[transform.<type>.context]`` is
        merged over it with [`merge_deep`][opm.jinks_templates.merge.merge_deep]:
        tables combine key by key, lists are joined. When *webcomponents* is on, ``webcomponents_url`` falls back to
        [`DEFAULT_WEBCOMPONENTS_URL`][opm.config.DEFAULT_WEBCOMPONENTS_URL] —
        unless the project set that key itself, which then wins.

        Whether the mode is on is a parameter rather than a config lookup
        because only the caller knows the effective mode for a run:
        ``--webcomponents`` overrides the config and the ``json``/``pb-view``
        formats force it on.
        """
        key = _section_for(transform_type)
        # Merged like template frontmatter, so [transform.web.context.theme.layout]
        # adds to [context.theme.layout] instead of replacing it.
        merged = merge_deep(
            self.template_context,
            self.template_context_by_type.get(key, {}) if key else None,
        )
        if webcomponents:
            merged.setdefault('webcomponents_url', DEFAULT_WEBCOMPONENTS_URL)
        return merged

    @property
    def epub_chunking(self) -> ChunkingConfig | None:
        """Chunking config the EPUB packager selects chapters with.

        With a ``[[chunking]]`` array, the first run: a book has one reading
        order, and further runs (reference pages, registers) are a website's
        concern rather than chapters.
        """
        if self.chunking is None or not self.epub_chunk_overrides:
            return self.chunking
        return replace(self.chunking, **self.epub_chunk_overrides)

    def odd_for_type(self, transform_type: str) -> Path | None:
        """Return the ODD for *transform_type*.

        Precedence: ``[transform.<type>].odd`` → ``[transform].odd`` → ``None``.
        The JSON channels (``json-typst``, …) read ``[transform.json]``.
        """
        return self.transform_odds.get(_section_for(transform_type)) or self.transform_odd

    def odd_levels(self, transform_type: str) -> tuple[tuple[tuple[OddRule, ...], Path | None], ...]:
        """The (rules, ODD) levels a document of *transform_type* is matched against.

        First ``[[transform.<type>.odd_rules]]`` then ``[transform.<type>] odd``,
        then ``[[transform.odd_rules]]`` then ``[transform] odd``: a type's own
        settings beat the shared ones, and at each level a matching rule beats
        the default.
        """
        section = _section_for(transform_type)
        return (
            (self.transform_odd_rules_by_type.get(section, ()), self.transform_odds.get(section)),
            (self.transform_odd_rules, self.transform_odd),
        )


def _resolve_type_section(
    transform: dict[str, Any],
    data: dict[str, Any],
    type_name: str,
) -> dict[str, Any]:
    """Return the config table for *type_name*.

    Prefer ``[transform.<type>]``; fall back to a legacy top-level ``[<type>]``
    section for backward compatibility.
    """
    nested = _section_table(transform.get(type_name))
    if nested:
        return nested
    return _section_table(data.get(type_name))


def load_project_config(path: Path | None = None) -> ProjectConfig:
    """Load ``opm.toml`` from *path* or CWD; return defaults if absent."""
    config_path = path if path is not None else Path(CONFIG_FILENAME)
    if not config_path.is_file():
        return ProjectConfig()

    with config_path.open('rb') as f:
        data = tomllib.load(f)

    transform = _section_table(data.get('transform'))
    chunking_tables = _chunking_tables(data.get('chunking'))
    index_data = _section_table(data.get('index'))
    project_data = _section_table(data.get('project'))
    raw_profiles = project_data.get('profiles', [])
    if isinstance(raw_profiles, str):
        profiles = (raw_profiles,)
    elif isinstance(raw_profiles, list):
        profiles = tuple(str(p) for p in raw_profiles)
    else:
        profiles = ()
    document_data = data.get('document')

    # Per-type tables: prefer [transform.<type>], accept legacy top-level [<type>].
    type_sections = {
        type_name: _resolve_type_section(transform, data, type_name)
        for type_name in CONFIG_SECTIONS
    }
    docx_data = type_sections['docx']
    typst_data = type_sections['typst']
    latex_data = type_sections['latex']
    print_data = type_sections['print']
    epub_data = type_sections['epub']
    web_data = type_sections['web']
    webcomponents_enabled = web_data.get('webcomponents')
    if webcomponents_enabled is not None and not isinstance(webcomponents_enabled, bool):
        raise ValueError('opm.toml: transform.web.webcomponents must be a boolean')

    raw_context = data.get('context', {})
    if not isinstance(raw_context, dict):
        raise ValueError('opm.toml: [context] must be a table')
    # Values are handed to the templates untouched: whatever TOML can express, a
    # template can read. No coercion, no key whitelist.
    template_context = dict(raw_context)
    template_context_by_type = {
        type_name: dict(_section_table(section.get('context')))
        for type_name, section in type_sections.items()
        if _section_table(section.get('context'))
    }

    # The HTML shell only wraps web output, so it lives with the other per-type
    # templates; the base CSS is compiled into every type's ODD stylesheet, so
    # it is shared.
    template = web_data.get('template')
    document_template = config_path.parent / str(template) if template else None
    web_pages = web_data.get('pages')
    if web_pages is not None and not isinstance(web_pages, str):
        raise ValueError('opm.toml: transform.web.pages must be a dotted Python path')
    web_assets = tuple(
        config_path.parent / str(asset) for asset in (web_data.get('assets') or ())
    )
    css_file = transform.get('css')
    if css_file is not None and not isinstance(css_file, str):
        raise ValueError('opm.toml: transform.css must be a path string')
    docx_template_file = docx_data.get('template')
    typst_template_file = typst_data.get('template')
    latex_template_file = latex_data.get('template')
    latex_engine = latex_data.get('engine')
    if latex_engine is not None and (not isinstance(latex_engine, str) or not latex_engine):
        raise ValueError('opm.toml: transform.latex.engine must be a command name or path')
    print_template_file = print_data.get('template')
    epub_css_file = epub_data.get('css')
    raw_xpath_extensions = transform.get('xpath_extensions')
    xpath_extensions: tuple[str, ...]
    if raw_xpath_extensions is None:
        xpath_extensions = ()
    elif isinstance(raw_xpath_extensions, str):
        xpath_extensions = (raw_xpath_extensions,)
    elif isinstance(raw_xpath_extensions, list):
        xpath_extensions = tuple(str(item) for item in raw_xpath_extensions)
    else:
        raise ValueError(
            'opm.toml: transform.xpath_extensions must be a string or list of strings',
        )
    extensions = _parse_extensions(xpath_extensions, transform.get('extensions'))

    footnote_order = transform.get('footnote_order')
    if footnote_order is not None and not isinstance(footnote_order, str):
        raise ValueError(
            'opm.toml: transform.footnote_order must be the dotted path of a callable, '
            'e.g. "opm.runtime.footnote_order.labelled_first"',
        )

    raw_xpath_documents = transform.get('documents', [])
    if isinstance(raw_xpath_documents, str):
        raw_xpath_documents = [raw_xpath_documents]
    elif not isinstance(raw_xpath_documents, list):
        raise ValueError(
            'opm.toml: transform.documents must be a string or list of strings',
        )
    xpath_documents = tuple(config_path.parent / str(path) for path in raw_xpath_documents)

    raw_document_roots = transform.get('document_roots', [])
    if isinstance(raw_document_roots, str):
        raw_document_roots = [raw_document_roots]
    elif not isinstance(raw_document_roots, list):
        raise ValueError(
            'opm.toml: transform.document_roots must be a string or list of strings',
        )
    document_roots = (
        config_path.parent,
        *(config_path.parent / str(path) for path in raw_document_roots),
    )

    raw_collections = transform.get('collections', [])
    if isinstance(raw_collections, dict):
        raw_collections = [raw_collections]
    elif not isinstance(raw_collections, list):
        raise ValueError(
            'opm.toml: transform.collections must be an array of tables',
        )
    collections: list[CollectionConfig] = []
    for entry in raw_collections:
        if not isinstance(entry, dict):
            raise ValueError('opm.toml: each transform.collections entry must be a table')
        uri = str(entry.get('uri', '')).strip()
        if not uri:
            raise ValueError('opm.toml: transform.collections entry is missing "uri"')
        parts = urlsplit(uri)
        if not parts.scheme and not parts.netloc and not parts.path.startswith('/'):
            raise ValueError(
                f'opm.toml: transform.collections uri {uri!r} must be absolute — a relative '
                'URI resolves against each source document, so it would not match reliably',
            )
        raw_members = entry.get('documents', [])
        if isinstance(raw_members, str):
            raw_members = [raw_members]
        elif not isinstance(raw_members, list):
            raise ValueError(
                f'opm.toml: transform.collections["{uri}"].documents must be a string or list',
            )
        members: list[Path] = []
        for raw in raw_members:
            pattern = str(raw)
            if any(ch in pattern for ch in '*?['):
                # A glob (`data/letters/*.xml`), in a stable order.
                members.extend(sorted(p for p in config_path.parent.glob(pattern) if p.is_file()))
            else:
                members.append(config_path.parent / pattern)
        collections.append(CollectionConfig(uri=uri, documents=tuple(members)))

    raw_namespaces = transform.get('namespaces', {})
    if not isinstance(raw_namespaces, dict):
        raise ValueError('opm.toml: transform.namespaces must be a table of prefix = uri')
    xpath_namespaces: dict[str, str] = {}
    for prefix, uri in raw_namespaces.items():
        if not isinstance(uri, str):
            raise ValueError(
                f'opm.toml: transform.namespaces["{prefix}"] must be a namespace URI string',
            )
        xpath_namespaces[str(prefix)] = uri

    raw_variables = transform.get('variables', {})
    if not isinstance(raw_variables, dict):
        raise ValueError('opm.toml: transform.variables must be a table')
    xpath_variables: dict[str, Any] = {}

    def _scalar(value: Any, where: str) -> Any:
        # Keep TOML scalars typed. Stringifying a boolean is actively wrong:
        # ``str(False)`` is 'False', a non-empty string, whose effective boolean
        # value in XPath is *true* — so ``if ($global:address-by-id)`` would take
        # the wrong branch for ``address-by-id = false``.
        if isinstance(value, (bool, int, float, str)):
            return value
        raise ValueError(f'opm.toml: {where} must be a string, number or boolean')

    for key, entries in raw_variables.items():
        if not isinstance(entries, dict):
            # A scalar straight under [transform.variables] is a variable in no
            # namespace, referenced as ``$name``.
            xpath_variables[str(key)] = _scalar(entries, f'transform.variables.{key}')
            continue
        # A sub-table groups variables by the namespace *prefix* declared in
        # [transform.namespaces], so the URI is written once. A key that is
        # itself a URI is still accepted, for a namespace used only here.
        if ':' in key or '/' in key:
            namespace = str(key)
        else:
            namespace = xpath_namespaces.get(str(key), '')
            if not namespace:
                known = ', '.join(sorted(xpath_namespaces)) or '(none declared)'
                raise ValueError(
                    f'opm.toml: transform.variables.{key} — prefix "{key}" is not declared in '
                    f'[transform.namespaces]. Declared prefixes: {known}',
                )
        for local_name, value in entries.items():
            where = f'transform.variables.{key}.{local_name}'
            # Clark notation: elementpath accepts it directly as a variable key.
            clark = f'{{{namespace}}}{local_name}' if namespace else str(local_name)
            xpath_variables[clark] = _scalar(value, where)

    raw_parameters = transform.get('parameters', {})
    if not isinstance(raw_parameters, dict):
        raise ValueError('opm.toml: transform.parameters must be a table')
    # Nested [transform.<type>] tables are also dict values; only keep scalar params.
    parameters = {
        str(key): str(value)
        for key, value in raw_parameters.items()
        if not isinstance(value, dict)
    }

    chunking_runs = [
        _parse_chunking(table, config_path) for table in chunking_tables
    ]
    _check_run_output_dirs(chunking_runs, chunking_tables)

    pages = parse_pages(data.get('pages'), config_path.parent)

    raw_pythonpath = project_data.get('pythonpath', [])
    if isinstance(raw_pythonpath, str):
        raw_pythonpath = [raw_pythonpath]
    pythonpath = tuple(config_path.parent / p for p in raw_pythonpath)

    raw_default_odd = transform.get('odd')
    transform_odd = (
        config_path.parent / str(raw_default_odd) if raw_default_odd else None
    )

    transform_odds: dict[str, Path] = {}
    transform_odd_rules_by_type: dict[str, tuple[OddRule, ...]] = {}
    for type_name, section in type_sections.items():
        raw_type_odd = section.get('odd')
        if raw_type_odd:
            transform_odds[type_name] = config_path.parent / str(raw_type_odd)
        type_rules = parse_odd_rules(
            section.get('odd_rules'), config_path.parent, f'transform.{type_name}',
        )
        if type_rules:
            transform_odd_rules_by_type[type_name] = type_rules
    transform_odd_rules = parse_odd_rules(
        transform.get('odd_rules'), config_path.parent, 'transform',
    )

    # Legacy convenience: [transform.web].odd alone still acts as the default
    # when [transform].odd is omitted (keeps transform_odd / chunking fallbacks).
    if transform_odd is None:
        transform_odd = transform_odds.get('web')

    # Chunking inherits the shared transform ODD when [chunking].odd is omitted,
    # and the web rules when it sets neither odd nor odd_rules.
    inherited_rules = (*transform_odd_rules_by_type.get('web', ()), *transform_odd_rules)
    chunking_runs = [
        replace(run, odd_rules=inherited_rules)
        if run.odd is None and not run.odd_rules else run
        for run in chunking_runs
    ]
    if transform_odd is not None:
        chunking_runs = [
            replace(run, odd=transform_odd) if run.odd is None else run
            for run in chunking_runs
        ]
    # Chunk pages are web pages: a run without its own template or assets
    # uses the [transform.web] ones.
    chunking_runs = [
        replace(
            run,
            template=run.template or document_template,
            assets=run.assets if 'assets' in table else web_assets,
        )
        for run, table in zip(chunking_runs, chunking_tables)
    ]
    chunking = chunking_runs[0] if chunking_runs else None

    index_fields = _index_fields(index_data)
    _check_index_fragment_fields(index_fields, chunking_runs)

    return ProjectConfig(
        webcomponents_enabled=webcomponents_enabled,
        template_context=template_context,
        template_context_by_type=template_context_by_type,
        document_template=document_template,
        web_assets=web_assets,
        web_pages=web_pages,
        document_css=config_path.parent / str(css_file) if css_file else None,
        document_docx_template=config_path.parent / docx_template_file if docx_template_file else None,
        typst_template=config_path.parent / typst_template_file if typst_template_file else None,
        latex_template=config_path.parent / latex_template_file if latex_template_file else None,
        latex_engine=latex_engine,
        print_template=(
            config_path.parent / str(print_template_file) if print_template_file else None
        ),
        epub_css=config_path.parent / str(epub_css_file) if epub_css_file else None,
        epub_skip_title=bool(epub_data.get('skip_title', False)),
        epub_chunk_overrides={
            key: epub_data[key]
            for key in ('xpath', 'selector', 'depth')
            if key in epub_data
        },
        extensions=extensions,
        footnote_order=footnote_order,
        xpath_documents=xpath_documents,
        document_roots=document_roots,
        xpath_collections=tuple(collections),
        xpath_variables=xpath_variables,
        xpath_namespaces=xpath_namespaces,
        parameters=parameters,
        chunking=chunking,
        chunking_runs=tuple(chunking_runs),
        pages=pages,
        document=_document_config(document_data, config_path),
        iiif=_iiif_config(data.get('iiif'), config_path.parent),
        index_max_chars=int(index_data.get('max_chars', 1500)),
        index_min_chars=int(index_data.get('min_chars', 40)),
        index_overlap=int(index_data.get('overlap', 1)),
        index_fields=index_fields,
        index_units=_index_units(index_data),
        index_granularity=_index_granularity(index_data),
        pythonpath=pythonpath,
        transform_odd=transform_odd,
        transform_odds=transform_odds,
        transform_odd_rules=transform_odd_rules,
        transform_odd_rules_by_type=transform_odd_rules_by_type,
        profiles=profiles,
    )
