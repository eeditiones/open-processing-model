# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Scaffold a local opm project from packaged resources."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from opm import jinks_templates as jinks
from opm.output_modes import RENDER_MODES

VOCABULARIES = ('tei', 'docbook', 'jats')
DEFAULT_OUTPUTS = frozenset(name for name, mode in RENDER_MODES.items() if mode.scaffold)

_TITLE_XPATH = {
    'tei': "(//teiHeader/fileDesc/titleStmt/title)[1]",
    'docbook': "(/article/info/title, /book/info/title)[1]",
    'jats': "(/article/front/article-meta/title-group)[1]",
}
#: The project ODD every vocabulary gets: it inherits the packaged base ODD
#: through ``schemaSpec/@source`` and holds only the project's own changes.
ODD_PATH = 'odd/custom.odd'
#: Per vocabulary: packaged base ODD, its stylesheet, ``schemaSpec/@start``,
#: ``schemaSpec/@ns`` (``None``: TEI, the default) and an element for the
#: commented-out override example. ``@ns`` is not inherited, so the project
#: ODD has to repeat it.
_BASE_ODD = {
    'tei': ('teipublisher.odd', 'tp.css', 'TEI teiCorpus', None, 'hi'),
    'docbook': ('docbook.odd', 'docbook.css', 'article book', 'http://docbook.org/ns/docbook', 'emphasis'),
    'jats': ('jats.odd', 'jats.css', 'article', '', 'italic'),
}
# JATS has no Typst-specific shell of its own; the generic one fits an article.
_TYPST_TEMPLATE = {
    'tei': 'templates/book.typ.tpl',
    'docbook': 'templates/docbook.typ.tpl',
    'jats': 'templates/book.typ.tpl',
}
# Which of the copied HTML shells `opm.toml` wires up. A journal article wants
# the journal surface; the rest read as books or documentation.
_HTML_TEMPLATE = {
    'tei': 'chapbook',
    'docbook': 'handbook',
    'jats': 'journal',
}
#: Reading shells ``--templates`` copies beside the one the project wires up.
#: Without the flag a project gets only the shell it actually uses, so the
#: templates/ directory says what the project is rather than what it could be.
_EXTRA_SHELLS = ('chapbook', 'journal', 'handbook')
#: The plain Typst shell opm falls back to when no template is configured, which
#: ``--templates`` also copies, beside the book shell the project wires up.
_TYPST_DEFAULT = ('templates/default_document.typ.tpl', 'templates/document.typ.tpl')
#: What ``--base`` copies: the packaged templates the shells extend, and the
#: base stylesheet. opm prefers a project's copy at the same relative path
#: (``templates/opm/…``, ``styles/default-styles.css``) over its own.
_BASE_COPIES = (
    ('templates/opm/base.html.tpl', 'templates/opm/base.html.tpl'),
    ('templates/opm/layout.html.tpl', 'templates/opm/layout.html.tpl'),
    ('templates/opm/opm-layout.css', 'templates/opm/opm-layout.css'),
    ('styles/default-styles.css', 'styles/default-styles.css'),
)
# Elements the commented-out [[index.fields]] examples point at, per vocabulary:
# (footnote-like element, person-name element).
_INDEX_FIELD_ELEMENTS = {
    'tei': ('note', 'persName'),
    'docbook': ('footnote', 'personname'),
    'jats': ('fn', 'name'),
}
_CHUNK_SELECTOR = {
    'tei': 'opm.navigation.tei_div_chunks',
    'docbook': 'opm.navigation.dbk_section_chunks',
    'jats': 'opm.navigation.jats_sec_chunks',
}
# jats.odd has no mode='breadcrumb' models, so asking for that fragment would
# render each chunk's whole content into the breadcrumb bar.
_BREADCRUMBS = {'tei', 'docbook'}


@dataclass(frozen=True)
class ExampleProject:
    """Example project shipped with the package, offered by ``opm init``."""

    name: str
    title: str
    summary: str
    vocabulary: str
    #: Transform target shown in the "Next:" hint, relative to the project root.
    sample: str
    #: Chunk target shown first in the "Next:" hint, relative to the project
    #: root, for examples whose features (such as search) only work on a
    #: chunked site. Empty: the hint starts with a transform of `sample`.
    chunk: str = ''
    #: Write AGENTS.md / CLAUDE.md, whose guidance is about editions.
    agent_guidance: bool = True


#: Bundled example projects, in the order the picker lists them. Kept in step
#: with the directories under ``examples/`` by a test.
EXAMPLES: tuple[ExampleProject, ...] = (
    ExampleProject(
        name='jats',
        title='Journal article (JATS)',
        summary='Masthead, TOC rail, margin notes in print',
        vocabulary='jats',
        sample='data/article/hertziana-digital-editions.xml',
    ),
    ExampleProject(
        name='docbook',
        title='Software handbook (DocBook)',
        summary='Section chunking, global TOC, breadcrumbs, print and EPUB',
        vocabulary='docbook',
        sample='data/doc/quickstart.xml',
        chunk='data/doc',
    ),
    ExampleProject(
        name='serafin',
        title='Correspondence (TEI)',
        summary='Parallel transcription and translation, with person/place registers in chunked output',
        vocabulary='tei',
        sample='data/letters/serafin01.xml',
    ),
    ExampleProject(
        name='escher',
        title='Correspondence with facsimile (TEI)',
        summary='Switch between diplomatic transcription and edited text',
        vocabulary='tei',
        sample='data/letters/K_0096.xml',
        chunk='data/letters',
    ),
    ExampleProject(
        name='monograph',
        title='Monograph (TEI)',
        summary='Critical edition of a book chapter: original pagination in the margin, two note series, breadcrumbs',
        vocabulary='tei',
        sample='data/47009.xml',
    ),
    ExampleProject(
        name='shakespeare',
        title='Shakespeare Play (TEI)',
        summary='Chunked by page rather than division, with IIIF facsimiles',
        vocabulary='tei',
        sample='data/F-ado.xml',
    ),
    ExampleProject(
        name='odd',
        title='ODD documentation',
        summary='Guidelines and reference pages for an ODD, via `opm odd document`',
        vocabulary='tei',
        sample='',
        agent_guidance=False,
    ),
)

EXAMPLE_NAMES = tuple(example.name for example in EXAMPLES)

# Copied from an example only as project furniture; generated output and editor
# leavings never belong in a new project. The last three are what
# ``examples/odd`` writes (see .gitignore); a checkout that has been built
# must not hand them to ``opm init``.
_EXAMPLE_SKIP = frozenset({
    'chunks', 'site', '__pycache__', '.DS_Store',
    'schema.xml', 'docs.pdf', 'docs.typ',
})

# Lines between these markers describe the example's place in the repo clone
# ("cd examples/jats", links into ../../docs) and are dropped on copy.
_REPO_ONLY_OPEN = '<!-- opm:repo-only -->'
_REPO_ONLY_CLOSE = '<!-- /opm:repo-only -->'


@dataclass
class InitOptions:
    """Options for ``opm init``. Flags fill this today; a wizard can later."""

    directory: Path
    force: bool = False
    vocabulary: str = 'tei'
    html_template: str = ''  # empty: pick the shell that suits the vocabulary
    example: str | None = None  # copy a bundled example instead of scaffolding
    outputs: frozenset[str] = field(default_factory=lambda: frozenset(DEFAULT_OUTPUTS))
    chunking: str = 'div'
    chunk_depth: int = 2
    webcomponents: bool = False
    copy_base_odd: bool = False
    #: Also copy the alternative HTML shells, beside the one wired up (or, with
    #: ``example``, beside the ones the example ships).
    templates: bool = False
    #: Also copy the packaged templates the shells extend (``opm/base.html.tpl``,
    #: ``opm/layout.html.tpl`` and its stylesheet) and the base stylesheet.
    base: bool = False
    #: Skip README.md, AGENTS.md, CLAUDE.md and .gitignore, for projects that
    #: live inside a repository which already has its own.
    bare: bool = False
    #: Profiles to switch on in ``[project] profiles``, after any an example
    #: already uses.
    profiles: tuple[str, ...] = ()
    #: Project title for the README; empty: the directory's name.
    title: str = ''


#: Sample document written into an empty project, relative to its root.
SAMPLE_PATH = 'data/sample.xml'


@dataclass
class ScaffoldResult:
    directory: Path
    written: list[Path]
    skipped: list[Path]
    title: str
    vocabulary: str
    #: Document the project's own commands transform, relative to its root.
    sample_path: str = SAMPLE_PATH
    #: Name of the example this project was copied from, if any.
    example: str | None = None


class ScaffoldError(Exception):
    """User-facing scaffold failure (existing project, bad vocabulary, …)."""


@dataclass(frozen=True)
class PlannedFile:
    """One file ``opm init`` writes, with the exact bytes it writes."""

    #: Path relative to the project root, with forward slashes.
    path: str
    data: bytes
    #: Never replace an existing file on ``opm init``, even with ``--force``.
    keep: bool = False
    #: The project's own configuration, which ``opm update`` never replaces.
    config: bool = False


@dataclass
class ScaffoldPlan:
    """Everything ``opm init`` would write for a set of [`InitOptions`][opm.scaffold.InitOptions].

    [`opm.update`][opm.update] computes the same plan again with a newer opm
    and compares it with what the project holds.
    """

    directory: Path
    title: str
    vocabulary: str
    sample_path: str = SAMPLE_PATH
    example: str | None = None
    files: list[PlannedFile] = field(default_factory=list)

    def add(self, path: str, data: bytes | str, *, keep: bool = False, config: bool = False) -> None:
        """Plan *data* for *path*, unless the plan already holds that path."""
        if any(f.path == path for f in self.files):
            return
        if isinstance(data, str):
            data = data.encode('utf-8')
        self.files.append(PlannedFile(path, data, keep=keep, config=config))

    def add_packaged(self, src_rel: str, path: str, *, keep: bool = False) -> None:
        """Plan the packaged resource *src_rel* (relative to ``opm/resources``) for *path*."""
        self.add(path, _read_packaged(src_rel), keep=keep)


def _resource_root():
    return resources.files('opm').joinpath('resources')


def _read_packaged(src_rel: str) -> bytes:
    packaged = _resource_root().joinpath(*src_rel.split('/'))
    if not packaged.is_file():
        raise FileNotFoundError(f'Packaged resource not found: {src_rel}')
    return packaged.read_bytes()


def shell_stylesheet(name: str) -> str:
    """Return the file name of the theme stylesheet for the HTML shell *name*.

    The packaged themes are named ``opm-theme-<shell>.css``, so in a project's
    ``assets/`` they stand apart from its own stylesheets.
    """
    return f'opm-theme-{name}.css'


def _shell_copies(names: tuple[str, ...]) -> list[tuple[str, str]]:
    """Return ``(packaged resource, project path)`` pairs for the HTML shells *names*.

    A shell is a ``.html.tpl`` plus its
    theme stylesheet ([`shell_stylesheet`][opm.scaffold.shell_stylesheet]),
    when it has one — linked as an asset through ``[transform.web] assets``.
    """
    copies: list[tuple[str, str]] = []
    for name in names:
        copies.append((f'scaffold/templates/{name}.html.tpl', f'templates/{name}.html.tpl'))
        css = shell_stylesheet(name)
        if _resource_root().joinpath('scaffold', 'templates', css).is_file():
            copies.append((f'scaffold/templates/{css}', f'templates/{css}'))
    return copies


def strip_repo_only(text: str) -> str:
    """Drop ``opm:repo-only`` blocks from an example README.

    Those passages explain how to run the example *inside the repo clone*, which
    is wrong once the tree is the reader's own project.
    """
    out: list[str] = []
    skipping = False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == _REPO_ONLY_OPEN:
            skipping = True
            continue
        if stripped == _REPO_ONLY_CLOSE:
            skipping = False
            continue
        if not skipping:
            out.append(line)
    # A block usually sits between blank lines; dropping it would otherwise
    # leave a gap where the paragraph used to be.
    return re.sub(r'\n{3,}', '\n\n', ''.join(out))


def _scaffold_env() -> jinks.Environment:
    """The jinks environment for the project files ``opm init`` writes."""
    return jinks.Environment([Path(str(_resource_root().joinpath('scaffold')))])


def find_example(name: str) -> ExampleProject:
    """Return the catalogue entry for *name*."""
    for example in EXAMPLES:
        if example.name == name:
            return example
    raise ScaffoldError(
        f'Unknown example {name!r}. Choose: {", ".join(EXAMPLE_NAMES)}.'
    )


def _plan_agent_guidance(
    plan: ScaffoldPlan,
    env: jinks.Environment,
    *,
    vocabulary: str,
    odd_path: str,
    html_template: str,
    sample: str,
    extra_templates: bool,
) -> None:
    """Plan AGENTS.md / CLAUDE.md — never overwritten by ``opm init``, even with ``--force``."""
    context = {
        'vocabulary': vocabulary,
        'odd_path': odd_path,
        'sample': sample,
        'html_template': html_template,
        'extra_templates': extra_templates,
    }
    template = env.get_template('agent_guidance.md.tpl')
    for name, heading, intro in (
        (
            'AGENTS.md',
            'Agent guidance',
            'Guidance for AI coding agents working in this project.',
        ),
        (
            'CLAUDE.md',
            'CLAUDE.md',
            'This file provides guidance to Claude Code (claude.ai/code) when working with this project.',
        ),
    ):
        plan.add(name, template.render(heading=heading, intro=intro, **context), keep=True)


def _with_profiles(toml_text: str, profiles: tuple[str, ...]) -> str:
    """*toml_text* with *profiles* switched on after those it already names."""
    import tomllib

    from opm.profile import set_profiles_text

    if not profiles:
        return toml_text
    project = tomllib.loads(toml_text).get('project')
    raw = project.get('profiles', []) if isinstance(project, dict) else []
    current = [raw] if isinstance(raw, str) else [str(n) for n in raw]
    wanted = current + [name for name in dict.fromkeys(profiles) if name not in current]
    if wanted == current:
        return toml_text
    try:
        return set_profiles_text(toml_text, wanted)
    except ValueError as e:
        raise ScaffoldError(str(e)) from e


def plan_project(options: InitOptions) -> ScaffoldPlan:
    """Compute the files ``opm init`` writes for *options*, without writing any."""
    if options.example:
        return _plan_example(options)
    return _plan_empty(options)


def _plan_example(options: InitOptions) -> ScaffoldPlan:
    """Plan a copy of a bundled example project."""
    from opm.config import load_project_config
    from opm.resources import example_dir

    example = find_example((options.example or '').strip().lower())
    try:
        source = example_dir(example.name).resolve()
    except FileNotFoundError as e:
        raise ScaffoldError(str(e)) from e

    plan = ScaffoldPlan(
        directory=options.directory.expanduser().resolve(),
        title=example.title,
        vocabulary=example.vocabulary,
        sample_path=example.sample,
        example=example.name,
    )

    for src in sorted(source.rglob('*')):
        rel = src.relative_to(source)
        if not src.is_file() or _EXAMPLE_SKIP & set(rel.parts):
            continue
        rel_path = rel.as_posix()
        if rel_path == 'opm.toml':
            text = _with_profiles(src.read_text(encoding='utf-8'), options.profiles)
            plan.add(rel_path, text, config=True)
        elif src.name == 'README.md':
            if options.bare and rel_path == 'README.md':
                continue
            plan.add(rel_path, strip_repo_only(src.read_text(encoding='utf-8')))
        else:
            plan.add(rel_path, src.read_bytes())

    if not options.bare:
        plan.add_packaged('scaffold/gitignore', '.gitignore')

    # The plan holds the example's own files first, so a shell or base
    # template the example ships wins over the packaged one: the example's copy
    # may be customised (the Shakespeare chapbook carries a facsimile column
    # the packaged one knows nothing about). `keep` stops --force from
    # replacing a file a previous run left in the project.
    if options.templates:
        for src_rel, rel_path in [*_shell_copies(_EXTRA_SHELLS), _TYPST_DEFAULT]:
            plan.add_packaged(src_rel, rel_path, keep=True)
    if options.base:
        for src_rel, rel_path in _BASE_COPIES:
            plan.add_packaged(src_rel, rel_path, keep=True)

    if options.bare or not example.agent_guidance:
        return plan

    # The ODD and reading shell the example actually wires up, so its agent
    # guidance points at the right files.
    cfg = load_project_config(source / 'opm.toml')
    odd_path = (
        cfg.transform_odd.resolve().relative_to(source).as_posix()
        if cfg.transform_odd is not None and cfg.transform_odd.resolve().is_relative_to(source)
        else 'odd/'
    )
    html_template = (
        cfg.document_template.name.split('.')[0]
        if cfg.document_template is not None
        else _HTML_TEMPLATE.get(example.vocabulary, 'chapbook')
    )
    _plan_agent_guidance(
        plan,
        _scaffold_env(),
        vocabulary=example.vocabulary,
        odd_path=odd_path,
        html_template=html_template,
        # The example's own document — an example has no data/sample.xml, and
        # guidance that told an agent to transform one would simply be wrong.
        sample=example.sample,
        extra_templates=options.templates,
    )
    return plan


def _plan_empty(options: InitOptions) -> ScaffoldPlan:
    """Plan an empty project for *options.vocabulary*."""
    vocab = options.vocabulary.strip().lower()
    if vocab not in VOCABULARIES:
        raise ScaffoldError(
            f'Unknown vocabulary {options.vocabulary!r}. Choose: {", ".join(VOCABULARIES)}.'
        )

    dest_dir = options.directory.expanduser().resolve()
    title = options.title or dest_dir.name
    odd_path = ODD_PATH
    typst_template = _TYPST_TEMPLATE[vocab]
    chunk_selector = _CHUNK_SELECTOR[vocab]
    title_xpath = _TITLE_XPATH[vocab]
    html_template = options.html_template.strip() or _HTML_TEMPLATE[vocab]

    plan = ScaffoldPlan(directory=dest_dir, title=title, vocabulary=vocab)

    env = _scaffold_env()
    toml_text = env.get_template('opm.toml.tpl').render(
        odd_path=odd_path,
        webcomponents=options.webcomponents,
        outputs=sorted(options.outputs),
        typst_template=typst_template,
        chunk_selector=chunk_selector if options.chunking else '',
        chunk_depth=options.chunk_depth,
        title_xpath=title_xpath,
        breadcrumbs=vocab in _BREADCRUMBS,
        html_template=html_template,
        # The shell's stylesheet, wired up as an asset when it has one.
        html_css=(
            shell_stylesheet(html_template)
            if _resource_root().joinpath('scaffold', 'templates', shell_stylesheet(html_template)).is_file()
            else ''
        ),
        index_note_element=_INDEX_FIELD_ELEMENTS[vocab][0],
        index_name_element=_INDEX_FIELD_ELEMENTS[vocab][1],
    )
    plan.add('opm.toml', _with_profiles(toml_text, options.profiles), config=True)

    if not options.bare:
        plan.add(
            'README.md',
            env.get_template('README.md.tpl').render(
                title=title,
                vocabulary=vocab,
                odd_path=odd_path,
                base_odd=_BASE_ODD[vocab][0],
                sample=SAMPLE_PATH,
                html_template=html_template,
                extra_templates=options.templates,
            ),
        )
        _plan_agent_guidance(
            plan,
            env,
            vocabulary=vocab,
            odd_path=odd_path,
            html_template=html_template,
            sample=SAMPLE_PATH,
            extra_templates=options.templates,
        )
        plan.add_packaged('scaffold/gitignore', '.gitignore')

    plan.add(
        'extensions/__init__.py',
        # Scaffolded files are CC0 (LICENSING.md, Part A §4), so they say so
        # in the reader's own tree rather than only in ours. Fenced off because
        # this file is AGPL and REUSE would otherwise read the literal below as
        # a second licence declaration for scaffold.py itself.
        # REUSE-IgnoreStart
        '# SPDX-FileCopyrightText: 2026 e-editiones\n'
        '# SPDX-License-Identifier: CC0-1.0\n\n'
        # REUSE-IgnoreEnd
        '"""Project-local XPath extension modules (imported via [project] pythonpath)."""\n',
    )

    # The shell opm.toml wires up; --templates adds the alternatives beside it.
    shells: tuple[str, ...] = (html_template,)
    if options.templates:
        shells += tuple(name for name in _EXTRA_SHELLS if name != html_template)
    copies: list[tuple[str, str]] = _shell_copies(shells)
    if 'typst' in options.outputs:
        copies.append((f'scaffold/templates/{Path(typst_template).name}', typst_template))
        if options.templates:
            copies.append(_TYPST_DEFAULT)
    if 'docx' in options.outputs:
        copies.append(('templates/default.docx', 'templates/default.docx'))

    base_odd, base_css, start, ns, example_ident = _BASE_ODD[vocab]
    odd_context = {
        'base_odd': base_odd,
        'base_css': base_css,
        'start': start,
        'ns_attr': '' if ns is None else f' ns="{ns}"',
        'example_ident': example_ident,
    }
    plan.add(odd_path, env.get_template('odd/custom.odd.tpl').render(**odd_context))
    plan.add('odd/custom.css', env.get_template('odd/custom.css.tpl').render(**odd_context))
    if options.copy_base_odd:
        # A copy beside custom.odd wins over the packaged ODD of the same name
        # (see resolve_schema_source), so the project can edit its base too.
        copies.append((f'odd/{base_odd}', f'odd/{base_odd}'))
        copies.append((f'odd/{base_css}', f'odd/{base_css}'))
    copies.append((f'scaffold/sample/{vocab}.xml', SAMPLE_PATH))
    if options.base:
        copies.extend(_BASE_COPIES)

    for src_rel, rel_path in copies:
        plan.add_packaged(src_rel, rel_path)
    return plan


def scaffold(options: InitOptions) -> ScaffoldResult:
    """Write a project tree from *options* and return what was created.

    The profiles in *options* are checked before anything is written. Beside
    the project files, ``.opm/init.json`` records what was written, so
    [`opm.update`][opm.update] can later bring the project up to date.
    """
    from opm.profile import available_profiles
    from opm.update import write_init_manifest

    dest_dir = options.directory.expanduser().resolve()
    profiles = {profile.name: profile for profile in available_profiles(dest_dir)}
    known = set(profiles)
    unknown = [name for name in options.profiles if name not in known]
    if unknown:
        raise ScaffoldError(
            f'Unknown profile {", ".join(map(repr, unknown))}. '
            f'Available: {", ".join(sorted(known)) or "none"}.'
        )
    vocabulary = (
        find_example(options.example.strip().lower()).vocabulary if options.example else options.vocabulary.strip().lower()
    )
    unsuited = [name for name in options.profiles if not profiles[name].supports(vocabulary)]
    if unsuited:
        raise ScaffoldError(
            f'Profile {", ".join(map(repr, unsuited))} does not work with {vocabulary} documents '
            f'(only {"; ".join(", ".join(profiles[n].vocabularies) for n in unsuited)}).'
        )

    plan = plan_project(options)

    config_path = dest_dir / 'opm.toml'
    if config_path.exists() and not options.force:
        raise ScaffoldError(
            f'{config_path} already exists. Pass --force to overwrite.'
        )

    written: list[Path] = []
    skipped: list[Path] = []
    for planned in plan.files:
        dest = dest_dir / planned.path
        if dest.exists() and (planned.keep or not options.force):
            skipped.append(dest)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(planned.data)
        written.append(dest)

    write_init_manifest(dest_dir, options, plan)

    return ScaffoldResult(
        directory=dest_dir,
        written=sorted(written),
        skipped=sorted(skipped),
        title=plan.title,
        vocabulary=plan.vocabulary,
        sample_path=plan.sample_path,
        example=plan.example,
    )
