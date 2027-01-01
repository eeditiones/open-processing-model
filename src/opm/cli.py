# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unified CLI: ``opm init``, ``opm transform``, ``opm chunk``, ``opm index``,
``opm odd`` (``document``, ``coverage``), and ``opm serve``.

ODDs are compiled on demand into the user cache (``platformdirs``); there is no
separate ``compile`` command.
"""

from __future__ import annotations

import functools
import shutil
import sys
import tempfile
import webbrowser
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any, Callable, NoReturn, Optional, TYPE_CHECKING

import typer
from typer.main import get_command

if TYPE_CHECKING:  # rich is imported lazily: it costs ~30ms of startup
    from rich.progress import Progress
    from rich.style import Style

try:
    from typer._click.exceptions import NoArgsIsHelpError, UsageError
except ImportError:  # typer < 0.27 still depends on the click package
    from click.exceptions import NoArgsIsHelpError, UsageError


from opm.config import ProjectConfig, load_project_config
from opm.odd_cache import ResolvedTransform
from opm.output_modes import CONFIG_SECTIONS, RENDER_MODES, OutputMode, module_mode, output_mode
# The compilers' functions are also reached by name through _PDF_COMPILERS.
from opm.latex_compile import compile_pdf as latex_pdf, latex_available, latex_executable  # noqa: F401
from opm.typst_compile import compile_pdf, typst_available, typst_executable  # noqa: F401
from opm.resources import opm_version
from opm.scaffold import (
    EXAMPLE_NAMES,
    EXAMPLES,
    InitOptions,
    ScaffoldError,
    VOCABULARIES,
    find_example,
    scaffold,
)
from opm.project import (
    CHUNK_FORMATS,
    Project,
    chunk_inputs,
    is_multi_document,
    runs_ignoring_source,
    select_runs,
)
from opm.assets import copy_assets, copy_images
from opm.transform import load_transform_module, template_assets
from opm.runtime.xpath_diagnostics import XPathErrorLog, collect_xpath_errors

app = typer.Typer(
    name='opm',
    help=(
        'Open Processing Model: transform XML via ODD processing models '
        '(ODDs compile on demand into the user cache).'
    ),
    no_args_is_help=True,
    context_settings={'help_option_names': ['-h', '--help']},
)

profile_app = typer.Typer(
    name='profile',
    help='List the profiles a project can use, and switch them on or off.',
    no_args_is_help=True,
    context_settings={'help_option_names': ['-h', '--help']},
)

templates_app = typer.Typer(
    name='templates',
    help=(
        "Lists or displays the default templates of opm without copying them into the project (opm's base layout, "
        "its defaults and stylesheet, profile templates). Useful for checking what layout areas are defined and what variables are handled by the template."
    ),
    no_args_is_help=True,
    context_settings={'help_option_names': ['-h', '--help']},
)

odd_app = typer.Typer(
    name='odd',
    help='Inspect or document an ODD: corpus coverage, static schema reference sites.',
    no_args_is_help=True,
    context_settings={'help_option_names': ['-h', '--help']},
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f'opm {opm_version()}')
        raise typer.Exit()


def _print_logo() -> None:
    """Print the OPM logo on stderr, so it never mixes with output on stdout.

    Only in an interactive terminal: piped or redirected runs stay as they were.
    """
    if not sys.stderr.isatty():
        return
    # Imported lazily, like rich: only the logo needs them.
    from rich.console import Console
    from rich.text import Text
    from rich_pyfiglet import RichFiglet

    console = Console(stderr=True)
    # The orange of the OPM logo (docs/assets/logo.svg).
    console.print(RichFiglet('OPM', font='slant', colors=['#F5A623']))
    console.print(Text(f'Open Processing Model {opm_version()}\n', style='dim'))


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            '--version',
            '-V',
            help='Show the installed version and exit.',
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option('--quiet', '-q', help='Do not print the OPM logo.'),
    ] = False,
) -> None:
    # No docstring: Typer would use it as the group help, replacing ``app.help``.
    if not quiet:
        _print_logo()


@app.command('init')
def init_cmd(
    directory: Annotated[
        Path,
        typer.Argument(help='Project directory (default: current directory).'),
    ] = Path('.'),
    force: Annotated[
        bool,
        typer.Option('--force', help='Overwrite existing generated files.'),
    ] = False,
    vocabulary: Annotated[
        Optional[str],
        typer.Option(
            '--vocabulary',
            help=(
                f'Empty project for this vocabulary: {", ".join(VOCABULARIES)} '
                '(default: tei).'
            ),
        ),
    ] = None,
    example: Annotated[
        Optional[str],
        typer.Option(
            '--example',
            '-e',
            help=(
                'Start from a bundled example project instead of an empty one: '
                f'{", ".join(EXAMPLE_NAMES)}.'
            ),
        ),
    ] = None,
    list_examples: Annotated[
        bool,
        typer.Option(
            '--list-examples',
            help='List the bundled example projects and exit.',
        ),
    ] = False,
    copy_base_odd: Annotated[
        bool,
        typer.Option(
            '--copy-base-odd',
            help='Also copy the packaged base ODD custom.odd inherits (teipublisher.odd, docbook.odd or jats.odd) and its stylesheet into odd/.',
        ),
    ] = False,
    templates: Annotated[
        bool,
        typer.Option(
            '--templates',
            help=(
                'Also copy the alternative HTML templates (chapbook, journal, '
                'handbook) beside the one the project uses, '
                "and opm's plain default Typst template as "
                '`templates/document.typ.tpl`.'
            ),
        ),
    ] = False,
    base: Annotated[
        bool,
        typer.Option(
            '--base',
            help=(
                'Also copy the templates the HTML templates inherit from '
                '(`templates/opm/`) and the base stylesheet '
                '(`styles/default-styles.css`), to edit them in the project.'
            ),
        ),
    ] = False,
    bare: Annotated[
        bool,
        typer.Option(
            '--bare',
            help='Skip README.md, AGENTS.md, CLAUDE.md and .gitignore.',
        ),
    ] = False,
    profile: Annotated[
        Optional[list[str]],
        typer.Option(
            '--profile',
            '-p',
            help=(
                'Switch on a profile in the new project; repeat for several. '
                'See `opm profile list`.'
            ),
        ),
    ] = None,
) -> None:
    """Create a local project: an empty one or a copy of a bundled example."""
    if list_examples:
        _print_examples()
        return

    if vocabulary is not None and example is not None:
        _die('--vocabulary and --example both choose a starting point; pass one.')

    if vocabulary is None and example is None:
        vocabulary, example = _choose_start()
        # An empty project has no profiles yet; an example comes with its own.
        if example is None and not profile:
            profile = _ask_profiles()

    if example is not None and copy_base_odd:
        _note('--copy-base-odd does not apply to --example; ignoring it.')

    vocab = (vocabulary or 'tei').strip().lower()
    try:
        result = scaffold(
            InitOptions(
                directory=directory,
                force=force,
                vocabulary=vocab,
                example=example,
                templates=templates,
                base=base,
                bare=bare,
                copy_base_odd=copy_base_odd and example is None,
                profiles=tuple(profile or ()),
            )
        )
    except ScaffoldError as e:
        _die(str(e), cause=e)

    _print_path_tree(
        result.directory,
        result.written,
        f'Created project in {result.directory}',
    )
    if result.skipped:
        _print_path_tree(
            result.directory,
            result.skipped,
            'Skipped existing files (pass --force to overwrite; '
            'AGENTS.md / CLAUDE.md are never overwritten):',
            stderr=True,
        )

    sample = result.sample_path
    typer.echo('')
    typer.echo('Next:')
    if result.example == 'odd':
        typer.echo(f'  cd {result.directory}')
        typer.echo('  opm odd document --force --preview')
        return
    chunk = find_example(result.example).chunk if result.example else ''
    if chunk:
        # Search and other site features only exist on a chunked site.
        typer.echo(f'  opm chunk {chunk} --force --preview')
    typer.echo(f'  opm transform {sample} --preview')
    if result.example is None:
        typer.echo(f'  opm chunk {sample} --force --preview')
    else:
        # Chunk targets differ per example (serafin chunks a whole directory),
        # and each README walks through what its project demonstrates.
        typer.echo('  see README.md for what this project shows')


@app.command('update')
def update_cmd(
    directory: Annotated[
        Path,
        typer.Argument(help='Project directory (default: current directory).'),
    ] = Path('.'),
    apply: Annotated[
        bool,
        typer.Option('--apply', help='Write the changes; without it, only show what would change.'),
    ] = False,
    theirs: Annotated[
        bool,
        typer.Option(
            '--theirs',
            help=(
                "Replace files changed both in the project and in opm with opm's "
                'version, instead of writing it beside them as .opm-new. '
                'Never applies to opm.toml.'
            ),
        ),
    ] = False,
    resolve: Annotated[
        Optional[list[str]],
        typer.Option(
            '--resolve',
            help=(
                'Mark a conflicting file as merged by hand: remove its .opm-new '
                'file and accept the current version. Repeat for several.'
            ),
        ),
    ] = None,
) -> None:
    """Update the project's files to match the current version of opm."""
    from opm.update import CONFLICT_SUFFIX, UpdateError, update_project

    try:
        report = update_project(directory, apply=apply, theirs=theirs, resolve=tuple(resolve or ()))
    except UpdateError as e:
        _die(str(e), cause=e)

    root = report.directory
    if resolve:
        verb = 'Marked as merged' if apply else 'Would mark as merged'
        _print_path_tree(root, [root / c.path for c in report.files], f'{verb}:')
        if not apply:
            typer.echo('\nRun again with --apply to record this.')
        return

    if report.recorded_opm != report.opm:
        typer.echo(f'Project files from opm {report.recorded_opm or "?"}; this is opm {report.opm}.\n')

    sections = (
        ('added', 'New files', 'Would add'),
        ('updated', 'Updated', 'Would update'),
        ('replaced', 'Replaced (--theirs)', 'Would replace (--theirs)'),
        ('conflict', f'Changed here and in opm; new version written beside them as {CONFLICT_SUFFIX}',
         f'Changed here and in opm; would write the new version beside them as {CONFLICT_SUFFIX}'),
        ('deleted', 'Changed in opm but deleted here; left out', 'Changed in opm but deleted here; would leave out'),
        ('removed', 'No longer shipped by opm; kept', 'No longer shipped by opm; would keep'),
    )
    for action, done, planned in sections:
        changes = report.by_action(action)
        if changes:
            _print_path_tree(root, [root / c.path for c in changes], done if apply else planned)
            typer.echo('')

    for p in report.profiles:
        if p.recorded is None:
            line = f'Profile {p.name}: version {p.available or "?"}'
        elif p.recorded != p.available:
            line = f'Profile {p.name}: {p.recorded} → {p.available or "not found"}'
        else:
            line = f'Profile {p.name}: {p.available}'
        if p.breaking:
            line += ' (new major version: check `opm profile show ' + p.name + '` for what changed)'
        if p.shadowed:
            line += f'; your own copy shadows the packaged version {p.shadowed}'
        typer.echo(line)
    if report.profiles:
        typer.echo('')

    if not report.files and not report.profiles:
        typer.echo('Up to date.')
        return
    if not apply:
        typer.echo('Nothing written. Run again with --apply to make these changes.')
    elif report.by_action('conflict'):
        typer.echo(
            f'Merge each {CONFLICT_SUFFIX} file into its original, then run '
            '`opm update --resolve <file> --apply`.'
        )


#: How the vocabularies are spelled in the picker.
_VOCABULARY_LABELS = {'tei': 'TEI', 'docbook': 'DocBook', 'jats': 'JATS'}


def _print_examples() -> None:
    """List the bundled example projects."""
    from rich.console import Console
    from rich.table import Table

    table = Table(title='Bundled example projects', title_justify='left', box=None)
    table.add_column('name', style='bold')
    table.add_column('project')
    table.add_column('shows')
    for example in EXAMPLES:
        table.add_row(example.name, example.title, example.summary)
    console = Console()
    console.print(table)
    console.print('\nStart from one with: opm init <dir> --example <name>')


#: Rows offered by the ``opm init`` picker: (label, summary, (vocabulary, example)).
def _start_rows() -> list[tuple[str, str, tuple[str | None, str | None]]]:
    rows: list[tuple[str, str, tuple[str | None, str | None]]] = [
        (
            f'Empty project — {_VOCABULARY_LABELS.get(vocab, vocab)}',
            'stub ODD, templates, sample document',
            (vocab, None),
        )
        for vocab in VOCABULARIES
    ]
    rows += [
        (example.title, example.summary, (None, example.name))
        for example in EXAMPLES
    ]
    return rows


def _fit(text: str, room: int) -> str:
    """Shorten *text* to *room* columns, ending in an ellipsis when cut."""
    if len(text) <= room:
        return text
    return text[: max(1, room - 1)].rstrip() + '…'


def _select_from_menu(
    rows: list[tuple[str, str, tuple[str | None, str | None]]],
) -> tuple[str | None, str | None] | None:
    """Arrow-key menu. Returns ``None`` when this terminal cannot host one."""
    try:
        import questionary
        from questionary import Choice, Style
    except ImportError:
        # Editable installs whose dependencies were resolved before questionary
        # was added still have to reach the numbered prompt, not a traceback.
        return None

    # Labels padded to a common width so the dim summaries line up. A menu row
    # cannot wrap — prompt_toolkit clips it at the edge — so the summary is
    # truncated to what is left, and dropped when that is not worth reading.
    width = max(len(label) for label, _, _ in rows)
    room = shutil.get_terminal_size((80, 24)).columns - width - 6
    choices = [
        Choice(
            title=(
                [('class:label', label.ljust(width)), ('class:summary', f'  {_fit(summary, room)}')]
                if room >= 20
                else [('class:label', label)]
            ),
            value=value,
        )
        for label, summary, value in rows
    ]
    try:
        return questionary.select(
            'Start from:',
            choices=choices,
            qmark='',
            pointer='▸',
            instruction='(↑/↓, Enter)',
            style=Style([
                ('question', 'bold'),
                ('pointer', 'fg:cyan bold'),
                ('highlighted', 'fg:cyan bold'),
                ('selected', 'fg:cyan'),
                ('answer', 'fg:green bold'),
                ('label', ''),
                ('summary', 'fg:#8a8a8a'),
            ]),
        ).unsafe_ask()
    except KeyboardInterrupt:
        _die('cancelled.')
    except Exception:
        # prompt_toolkit needs a full-screen capable terminal; a dumb TERM or an
        # emulated console raises rather than degrading. Fall back to numbers.
        return None


def _choose_start() -> tuple[str | None, str | None]:
    """Ask what to start from, returning ``(vocabulary, example)``.

    Only prompts on a terminal: a piped or scripted ``opm init`` keeps its old
    behaviour and gets an empty TEI project.
    """
    if not sys.stdin.isatty():
        return None, None

    rows = _start_rows()
    picked = _select_from_menu(rows)
    if picked is not None:
        return picked

    from rich.console import Console
    from rich.prompt import Prompt
    from rich.table import Table

    table = Table(box=None, padding=(0, 2, 0, 0), show_header=False)
    table.add_column('', style='bold')
    table.add_column('')
    table.add_column('', style='dim')
    for number, (label, summary, _) in enumerate(rows, 1):
        table.add_row(str(number), label, summary)

    console = Console()
    console.print('Start from:')
    console.print(table)
    try:
        answer = Prompt.ask(
            'Choice',
            choices=[str(i) for i in range(1, len(rows) + 1)],
            default='1',
            show_choices=False,
            console=console,
        )
    except EOFError:
        _die('cancelled.')
    return rows[int(answer) - 1][2]


def _ask_profiles() -> list[str]:
    """Ask which profiles a new empty project should use.

    Only prompts on a terminal, like the other questions of ``opm init``;
    elsewhere a project starts without profiles and ``--profile`` adds them.
    """
    if not sys.stdin.isatty():
        return []
    from opm.profile import available_profiles

    profiles = available_profiles()
    if not profiles:
        return []
    question = 'Add profiles (ready-made features you can also add later)?'
    try:
        import questionary
        from questionary import Choice
    except ImportError:
        pass
    else:
        try:
            picked = questionary.checkbox(
                question,
                choices=[
                    Choice(title=f'{p.name} — {_fit(p.description, 70)}', value=p.name)
                    for p in profiles
                ],
                qmark='',
                instruction='(space to select, enter to confirm)',
            ).unsafe_ask()
            return list(picked or [])
        except KeyboardInterrupt:
            _die('cancelled.')
        except Exception:
            # No full-screen terminal: fall through to the plain prompt.
            pass

    from rich.console import Console
    from rich.prompt import Prompt

    console = Console()
    console.print(question)
    for number, p in enumerate(profiles, 1):
        console.print(f'  [bold]{number}[/bold]  {p.name}  [dim]{p.description}[/dim]')
    try:
        answer = Prompt.ask('Numbers, separated by spaces (enter for none)', default='')
    except (EOFError, KeyboardInterrupt):
        _die('cancelled.')
    chosen = []
    for token in answer.replace(',', ' ').split():
        if token.isdigit() and 1 <= int(token) <= len(profiles):
            chosen.append(profiles[int(token) - 1].name)
    return list(dict.fromkeys(chosen))


def _stderr_message(prefix: str, style: str, message: str) -> None:
    """Write ``opm: <prefix>: <message>`` to stderr, prefix styled.

    The message is assembled as a ``Text``, never parsed as rich markup: it
    routinely carries paths and quoted values, and ``[…]`` in one of those would
    be read as a style tag and swallowed. ``soft_wrap`` keeps rich from folding
    a line at 80 columns when stderr is redirected, so a script reading the
    output still sees whole messages.
    """
    from rich.console import Console
    from rich.text import Text

    Console(stderr=True).print(
        Text.assemble((f'opm: {prefix}:', style), ' ', message),
        soft_wrap=True,
        highlight=False,
    )


def _link_style(target: str) -> Style:
    """Style for a path or URL the terminal can open (OSC-8 hyperlink).

    Terminals that do not support hyperlinks simply show the styled text, so
    the label always has to stay readable on its own.
    """
    from rich.style import Style

    return Style(color='green', bold=True, link=target)


def _print_path_tree(
    root: Path, paths: list[Path], label: str, *, stderr: bool = False
) -> None:
    """Print *label*, then *paths* as a tree of *root*, nested by directory.

    The heading is printed separately because a ``Tree`` crops its own label to
    the console width — an absolute path would lose its tail. Leaves are
    ``Text``, not markup: a file name is data, and one containing ``[…]`` would
    otherwise be read as a style tag.
    """
    from rich.console import Console
    from rich.text import Text
    from rich.tree import Tree

    tree = Tree(Text(f'{root.name}/', style='bold'))
    branches: dict[Path, Tree] = {Path('.'): tree}
    for path in sorted(paths):
        try:
            rel = path.relative_to(root)
        except ValueError:
            # Written outside the project directory: show the path whole.
            tree.add(Text(str(path)))
            continue
        parent = Path('.')
        for part in rel.parts[:-1]:
            key = parent / part
            if key not in branches:
                branches[key] = branches[parent].add(Text(f'{part}/', style='bold'))
            parent = key
        branches[parent].add(Text(rel.name))
    console = Console(stderr=stderr)
    console.print(Text(label), soft_wrap=True)
    console.print(tree)


def _die(message: str, *, cause: BaseException | None = None) -> NoReturn:
    """Report a fatal error and exit non-zero."""
    _stderr_message('error', 'bold red', message)
    raise SystemExit(1) from cause


def _note(message: str) -> None:
    """Report something the user should know about, without failing."""
    _stderr_message('note', 'bold yellow', message)


def _load_project(path: Path | None) -> Project:
    """Load the project in ``opm.toml``, rooted at the working directory.

    The chunk output directory and ``styles/default-styles.css`` are found
    from where opm runs, not from where the config file is.
    """
    return Project.load(path, root=Path.cwd())


def _preview_output(
    out: str | bytes, mode: OutputMode, assets: tuple[Path, ...] = (),
    source_dir: Path | None = None, images: Sequence[str] = (),
) -> None:
    """Show *out* the way ``--preview`` does for *mode* (see ``OutputMode.preview``).

    *assets* are copied beside a browser preview, where its template links them,
    and so are the images the run emitted (*images*, found relative to
    *source_dir*, the directory of the source document).
    """
    if mode.preview == 'app':
        label = mode.name.upper()
        data = out if isinstance(out, bytes) else out.encode('utf-8')
        if not _preview_file_with_default_app(data, mode.extension, label):
            typer.echo(
                f'{label} output cannot be previewed in the terminal and no '
                f'application is registered for {mode.extension} files. '
                f'Use --output to write a {mode.extension} file.',
            )
        return
    text = out.decode('utf-8') if isinstance(out, bytes) else out
    if mode.preview == 'browser':
        _preview_html_in_browser(text, assets, source_dir, images)
    elif mode.preview == 'markdown':
        _preview_markdown_terminal(text)
    elif mode.preview == 'json':
        _preview_json_terminal(text)
    else:
        _preview_plain_terminal(text)


#: [`OutputMode.compiler`][opm.output_modes.OutputMode.compiler] → names of the
#: functions telling whether it is installed, finding it, and compiling to PDF;
#: then the command's name.
_PDF_COMPILERS = {
    'typst': ('typst_available', 'typst_executable', 'compile_pdf', 'typst'),
    'latex': ('latex_available', 'latex_executable', 'latex_pdf', 'lualatex or tectonic'),
}


def _pdf_compiler(
    name: str, config: ProjectConfig | None = None,
) -> tuple[Callable, Callable, Callable, str]:
    """The functions for compiler *name*, looked up when called (tests replace them).

    For LaTeX, they use the engine from ``[transform.latex] engine`` in *config*.
    """
    available, executable, compile_, command = _PDF_COMPILERS[name]
    found = globals()
    funcs = found[available], found[executable], found[compile_]
    engine = config.latex_engine if config is not None and name == 'latex' else None
    if engine:
        funcs = tuple(functools.partial(f, engine=engine) for f in funcs)
        command = engine
    return *funcs, command


def _pdf_request(
    mode: OutputMode, output: Path | None, preview: bool, config: ProjectConfig | None = None,
) -> tuple[bool, bool]:
    """``(pdf, view)``: whether to compile the output to PDF, and whether to open it.

    Typst and LaTeX output become a PDF when ``--output`` names a ``.pdf``
    file, or for ``--preview`` when the compiler is installed; the PDF is then
    opened. Otherwise the output stays source. ``--output`` wins over
    ``--preview``, as for every other type.
    """
    if mode.compiler is None:
        return False, False
    if output is not None:
        return output.suffix.lower() == '.pdf', False
    if not preview:
        return False, False
    available, _executable, _compile, command = _pdf_compiler(mode.compiler, config)
    if available():
        return True, True
    _note(f'the {command} command is not on PATH; showing the source instead of the PDF.')
    return False, False


def _preview_html_in_browser(
    html: str, assets: tuple[Path, ...] = (), source_dir: Path | None = None,
    images: Sequence[str] = (),
) -> None:
    # A directory of its own, so the page finds its assets and images beside it.
    directory = Path(tempfile.mkdtemp(prefix='opm-preview-'))
    copy_assets(Path.cwd(), assets, directory)
    copy_images(images, source_dir, directory)
    path = directory / 'index.html'
    path.write_text(html, encoding='utf-8')
    webbrowser.open(path.as_uri())


def _preview_file_with_default_app(data: bytes, suffix: str, label: str) -> bool:
    """Write *data* to a temp file and open it in the platform's default app.

    Used for formats that cannot be rendered in a terminal or browser (docx,
    epub).  Returns ``False`` when no handler could be launched, so the caller
    can fall back to telling the user to pass ``--output``.
    """
    import click  # noqa: PLC0415

    with tempfile.NamedTemporaryFile(
        suffix=suffix,
        delete=False,
        prefix='opm-preview-',
    ) as f:
        f.write(data)
        path = Path(f.name)
    try:
        if click.launch(str(path)) != 0:
            return False
    except OSError:
        return False
    from rich.console import Console
    from rich.text import Text

    Console(stderr=True).print(
        Text.assemble(f'Opened {label} preview: ', (str(path), _link_style(path.as_uri()))),
        soft_wrap=True,
        highlight=False,
    )
    return True


def _preview_markdown_terminal(md: str) -> None:
    from rich.console import Console
    from rich.markdown import Markdown

    console = Console()
    # Rich's pager keeps ANSI styles (bold/italic) when handing off to the system pager
    # (e.g. less). Piping plain output to `less` drops a TTY and strips styling unless
    # FORCE_COLOR is set; using pager(styles=True) avoids that for interactive preview.
    if sys.stdout.isatty():
        with console.pager(styles=True):
            console.print(Markdown(md))
    else:
        console.print(Markdown(md))


def _preview_plain_terminal(text: str) -> None:
    """Print source output (Typst, unrecognised channels) to the terminal.

    Rich reads ``[...]`` as style tags and Typst content blocks are square
    brackets, so markup has to be off — with it on, ``[transform.typst]`` in a
    comment came out as an empty gap. Highlighting guesses at Python-ish tokens
    in what is not Python, and ``soft_wrap`` leaves long lines to the terminal
    rather than hard-wrapping source at the console width.
    """
    from rich.console import Console

    Console().print(text, markup=False, highlight=False, soft_wrap=True)


def _preview_json_terminal(text: str) -> None:
    """Print JSON output with syntax highlighting."""
    from rich.console import Console
    from rich.json import JSON

    console = Console()
    try:
        console.print(JSON(text))
    except ValueError:
        # Malformed JSON is worth seeing verbatim rather than swallowing.
        _preview_plain_terminal(text)


def _parameters_from_cli(param_list: list[str] | None) -> dict[str, str]:
    """Parse ``KEY=VALUE`` strings into a parameters dict (XPath ``$parameters``)."""
    if not param_list:
        return {}
    out: dict[str, str] = {}
    for raw in param_list:
        if '=' not in raw:
            raise ValueError(f'--param must be KEY=VALUE, got {raw!r}')
        key, _, value = raw.partition('=')
        key = key.strip()
        if not key:
            raise ValueError(f'--param must be KEY=VALUE, got {raw!r}')
        out[key] = value
    return out


def _report_resolved_module(resolved: ResolvedTransform) -> None:
    """Print the cache path when the module was produced from an ODD."""
    if resolved.source_odd is None:
        return
    from rich.console import Console
    from rich.text import Text

    module = (str(resolved.module_path), _link_style(resolved.module_path.as_uri()))
    line = (
        Text.assemble(f'Compiled {resolved.source_odd} → ', module)
        if resolved.freshly_compiled
        else Text.assemble('Cached module: ', module)
    )
    Console(stderr=True).print(line, soft_wrap=True, highlight=False)
    if resolved.freshly_compiled and resolved.unsupported:
        count = len(resolved.unsupported)
        plural = count != 1
        _note(
            f'{count} ODD expression{"s" if plural else ""} use{"" if plural else "s"} '
            'features opm does not support (probably for TEI Publisher compatibility) and '
            f'{"are" if plural else "is"} skipped; opm odd coverage lists them.'
        )


#: Run-time failures listed in full; the rest are only counted.
_XPATH_FAILURES_SHOWN = 10

_STRICT_HELP = (
    'Exit with an error when an XPath expression fails at run time, instead of '
    'treating it as false or empty. Expressions opm cannot run at all (eXist '
    'functions, XQuery syntax) are reported when the ODD is compiled and do not count.'
)


def _report_xpath_errors(log: XPathErrorLog, *, strict: bool = False) -> None:
    """Report the run's XPath errors on stderr; with *strict*, fail on them.

    Hints name configuration the project is missing and never fail a run.
    Failures are listed once per expression, the most frequent first: each one
    counted as false (a predicate) or empty (a param), so the output is complete
    but lacks whatever those expressions would have contributed.
    """
    for hint in log.hints.values():
        _note(hint)
    failures = log.ordered_failures()
    if not failures:
        return
    from rich.console import Console
    from rich.text import Text

    count = len(failures)
    plural = count != 1
    _stderr_message(
        'warning', 'bold yellow',
        f'{count} XPath expression{"s" if plural else ""} failed at run time and '
        f'{"were" if plural else "was"} treated as false or empty:',
    )
    console = Console(stderr=True)
    for failure in failures[:_XPATH_FAILURES_SHOWN]:
        where = [f'{failure.count}×']
        if failure.element:
            first = f'first at <{failure.element}>'
            if failure.document:
                first += f' {_relative_path(Path(failure.document))}'
                if failure.line:
                    first += f':{failure.line}'
            where.append(first)
        error = f'{failure.code}: {failure.message}' if failure.code else failure.message
        for text in (
            Text.assemble('  ', (' '.join(failure.expression.split()), 'bold')),
            Text(f'    {error}'),
            Text(f'    {", ".join(where)}', style='dim'),
        ):
            console.print(text, soft_wrap=True, highlight=False)
    if count > _XPATH_FAILURES_SHOWN:
        console.print(
            Text(f'  … and {count - _XPATH_FAILURES_SHOWN} more', style='dim'),
            soft_wrap=True, highlight=False,
        )
    if strict:
        _die(f'--strict: {count} XPath expression{"s" if plural else ""} failed at run time.')


def _apply_json_channel(transform_type: str | None, channel: str | None) -> str | None:
    """Fold ``--channel`` into the compile mode, giving ``json-<channel>``.

    JSON output records what some other channel decided, so which channel it
    inspects is part of the compile: the models that participate, and therefore
    the cached module, differ per channel.
    """
    if channel is None:
        return transform_type
    if not output_mode(transform_type).records:
        _die('--channel applies to -t json only.')
    picked = channel.strip().lower()
    if picked not in RENDER_MODES:
        _die(
            f'--channel must be one of {", ".join(RENDER_MODES)}, got {channel!r}.',
        )
    return f'json-{picked}'


def _corpus_files(input_path: Path | None) -> list[Path]:
    """XML files for a corpus-wide command (``opm index``, ``opm odd coverage``).

    Three things ``opm chunk`` does not do, because chunking publishes a given
    set of pages while these commands read a body of material:

    * ``./data`` is the default when no path is given — the layout ``opm init``
      scaffolds and every bundled example uses.
    * Directories are searched recursively: corpora are routinely filed in
      subdirectories (``data/article/…``), and silently reading none of them
      would understate an index or a coverage report.
    * An empty or missing corpus is an error, not an empty result.
    """
    source = input_path if input_path is not None else Path('data')
    if input_path is None and not source.is_dir():
        _die('input XML file or directory is required (no ./data directory to fall back on).')
    if not source.exists():
        _die(f'no such file or directory: {source}')
    if not source.is_dir():
        return [source]
    files = sorted(path for path in source.rglob('*.xml') if path.is_file())
    if not files:
        _die(f'no XML files found in directory {source}.')
    return files


def _chunk_progress() -> Progress:
    """Progress display for ``opm chunk``: description, bar, count, ETA.

    Disabled whenever stdout is not a terminal. The bar is decoration, never
    output — a piped or redirected run must see only what the command echoes,
    and rich would otherwise print one final frame when the display stops.
    """
    from rich.console import Console
    from rich.progress import (
        BarColumn,
        MofNCompleteColumn,
        Progress,
        TextColumn,
        TimeRemainingColumn,
    )

    console = Console()
    return Progress(
        TextColumn('{task.description}'),
        BarColumn(complete_style='cyan', finished_style='cyan'),
        MofNCompleteColumn(),
        TimeRemainingColumn(),
        console=console,
        disable=not console.is_terminal,
    )


def _documentation_project():
    """``(opm.toml, config)`` when the current directory is a documentation
    project — its config has a ``[document]`` table — else ``(None, None)``."""
    from opm.config import load_project_config

    config_file = Path.cwd() / 'opm.toml'
    if not config_file.is_file():
        return None, None
    try:
        config = load_project_config(config_file)
    except ValueError as exc:
        _die(str(exc), cause=exc)
    if config.document is None:
        return None, None
    return config_file, config


def _document_output_dir(compiled, output_dir: Path | None) -> Path:
    """``-o``, else ``odd/<schemaSpec @ident>`` under the current directory."""
    if output_dir is not None:
        return output_dir.resolve()
    ident = Path(getattr(compiled, 'ident', '') or 'schema').name
    if ident in {'', '.', '..'}:
        ident = 'schema'
    return (Path('odd') / ident).resolve()


def _prepare_chunk_output_dir(out_dir: Path, *, force: bool) -> None:
    """Remove *out_dir* if it already exists.

    With ``--force``, the directory (or file) is deleted immediately. Otherwise
    an interactive terminal is prompted; non-interactive runs error so scripts
    must pass ``--force``.
    """
    if not out_dir.exists():
        return
    if not force:
        prompt = f'Output directory {out_dir} already exists. Remove it and continue?'
        if sys.stdin.isatty():
            if not typer.confirm(prompt, default=False):
                raise SystemExit(1)
        else:
            _die(
                f'output directory {out_dir} already exists. '
                'Use --force to replace it.'
            )
    if out_dir.is_dir():
        shutil.rmtree(out_dir)
    else:
        out_dir.unlink()


@app.command('transform')
def transform_cmd(
    input_xml: Annotated[Optional[Path], typer.Argument(help='Input XML file')] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help=(
                'ODD file to compile on demand into the user cache. '
                'Overrides transform.<type>.odd in config.'
            ),
        ),
    ] = None,
    transform_type: Annotated[
        Optional[str],
        typer.Option(
            '--type',
            '-t',
            metavar='TYPE',
            help=(
                f'Transform type / ODD output channel ({", ".join(CONFIG_SECTIONS)}). '
                'Selects transform.<type>.odd from config when --odd '
                'is omitted; also sets the compile mode for --odd.'
            ),
        ),
    ] = None,
    channel: Annotated[
        Optional[str],
        typer.Option(
            '--channel',
            metavar='CHANNEL',
            help=(
                'With -t json only: which ODD output channel to record decisions '
                f'for ({", ".join(RENDER_MODES)}). Default: web.'
            ),
        ),
    ] = None,
    output: Annotated[
        Optional[Path],
        typer.Option(
            '--output',
            '-o',
            help=(
                'Write transform output to this file (default: stdout unless --preview). '
                'With -t typst or -t latex, a .pdf file name compiles the output with the typst '
                'or lualatex command.'
            ),
        ),
    ] = None,
    preview: Annotated[
        bool,
        typer.Option(
            '--preview',
            '-v',
            help=(
                'Preview output: channel web/print → browser, markdown → Rich (paged in a TTY so '
                'bold/italic survive), docx/epub → the platform default application, typst → '
                'the compiled PDF, opened by typst (typst compile --open) when the typst command '
                'is installed; latex → the PDF compiled by lualatex, xelatex or tectonic, when installed; other '
                'channels → plain text in the terminal.'
            ),
        ),
    ] = False,
    param: Annotated[
        list[str],
        typer.Option(
            '--param',
            '-p',
            metavar='KEY=VALUE',
            help='Runtime parameter for XPath $parameters (repeatable), e.g. -p mode=toc -p display=browse',
        ),
    ] = [],
    css: Annotated[
        Optional[Path],
        typer.Option(
            '--css',
            help=(
                'CSS file replacing the packaged base rules compiled into the ODD stylesheet. '
                'Falls back to transform.css in the project config.'
            ),
        ),
    ] = None,
    template: Annotated[
        Optional[Path],
        typer.Option(
            '--template',
            help='Template path: a jinks page template (.tpl) for HTML/print/Typst output, or .docx for DOCX output.',
        ),
    ] = None,
    xpath: Annotated[
        Optional[str],
        typer.Option(
            '--xpath',
            '-x',
            metavar='EXPR',
            help=(
                'XPath 3.1 expression evaluated with the document root as the context item; '
                'the single selected element becomes the transform root. Unprefixed names use '
                'the same default element namespace as the document root. $parameters is bound '
                'from --param.'
            ),
        ),
    ] = None,
    footnote_order: Annotated[
        Optional[str],
        typer.Option(
            '--footnote-order',
            help=(
                'Dotted import path of a callable that orders each run\'s footnotes before '
                'they are placed, e.g. --footnote-order '
                'opm.runtime.footnote_order.labelled_first (lettered apparatus before '
                'numbered commentary). Applies to the output modes that place footnotes '
                'themselves (web, markdown). Falls back to transform.footnote_order in '
                'opm.toml. Importing the module runs top-level code: only use trusted code.'
            ),
        ),
    ] = None,
    webcomponents: Annotated[
        Optional[bool],
        typer.Option(
            '--webcomponents/--no-webcomponents',
            help=(
                'Enable/disable tei-publisher web components mode: alternate behaviours emit '
                '<pb-alternate> and the document template loads tei-publisher-components. '
                'Falls back to transform.web.webcomponents in the project config.'
            ),
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option('--strict', help=_STRICT_HELP),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option(
            '--config',
            '-c',
            help='Path to a TOML configuration file (default: opm.toml in the current directory).',
        ),
    ] = None,
) -> None:
    """Transform an XML document via an ODD with processing instructions and return the result (HTML, markdown, …)."""
    try:
        project = _load_project(config)

        if input_xml is None:
            _die('input XML file is required.')

        # --css / [transform] css replaces the packaged base rules, which are
        # compiled into the ODD stylesheet — so it has to be known before the
        # ODD is compiled, and it is part of the cache key.
        if css is not None:
            project = project.with_config(document_css=css)
        if footnote_order is not None:
            project = project.with_config(footnote_order=footnote_order)
        effective_type = _apply_json_channel(transform_type, channel)
        if odd is None:
            # [[transform.odd_rules]] may pick an ODD for this document.
            odd = project.odd_for_document(input_xml, effective_type)
        _report_resolved_module(project.compile(effective_type, odd))

        mode = module_mode(project.module(effective_type, odd))
        pdf, view = _pdf_request(mode, output, preview, project.config)
        if pdf:
            # Fail before transforming rather than after.
            _pdf_compiler(mode.compiler, project.config)[1]()
        with collect_xpath_errors() as xpath_log:
            images: list[str] = []
            out = project.transform(
                input_xml,
                mode=effective_type,
                odd=odd,
                xpath=xpath,
                # -p overrides [transform.parameters].
                parameters=_parameters_from_cli(param or None),
                webcomponents=webcomponents,
                template=template,
                images=images,
            )
        if pdf:
            # Image paths in the output are the XML's own, relative to its directory.
            to_pdf = _pdf_compiler(mode.compiler, project.config)[2]
            out = to_pdf(str(out), root=input_xml.resolve().parent, open_viewer=view)

        # The files the template links from assets/, e.g. [transform.web] assets.
        assets = template_assets(mode, project.config)
        if output:
            if isinstance(out, bytes):
                output.write_bytes(out)
            else:
                output.write_text(out, encoding='utf-8')
                copy_assets(project.root, assets, output.parent)
                # Images the run emitted, as `opm chunk` copies them: next to
                # the output, at the path the output points to. Collected from
                # the run itself, so markdown and typst output is covered too.
                copy_images(images, input_xml.resolve().parent, output.parent)
        elif view:
            # The compiler has already opened the PDF; nothing goes to stdout.
            pass
        elif preview:
            _preview_output(out, mode, assets, input_xml.resolve().parent, images)
        elif isinstance(out, bytes):
            sys.stdout.buffer.write(out)
        else:
            print(out)
        _report_xpath_errors(xpath_log, strict=strict)
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


@app.command()
def chunk(
    input_xml: Annotated[
        Optional[str],
        typer.Argument(
            help=(
                'XML file to transform and chunk, a directory of XML files, or a '
                'quoted glob pattern such as "data/**/*.xml" (** matches any '
                'number of subdirectories). Read by the [[chunking]] runs without an '
                'input of their own in opm.toml; ignored, with a note, by the others.'
            ),
        ),
    ] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help='ODD file to compile on demand for chunking (overrides chunking.odd in config).',
        ),
    ] = None,
    output_dir: Annotated[
        Optional[Path],
        typer.Option(
            '--output-dir',
            '-o',
            help='Directory to write chunked files (overrides chunking.output_dir in config).',
        ),
    ] = None,
    template: Annotated[
        Optional[Path],
        typer.Option(
            '--template',
            '-t',
            exists=True,
            dir_okay=False,
            help='Jinks page template (.tpl) for chunk pages (overrides chunking.template in config).',
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            '--force',
            '-f',
            help='Remove the existing output directory without prompting.',
        ),
    ] = False,
    depth: Annotated[
        Optional[int],
        typer.Option(
            '--depth',
            help='Maximum division/section depth for chunk splitting (overrides chunking.depth in config).',
        ),
    ] = None,
    webcomponents: Annotated[
        Optional[bool],
        typer.Option(
            '--webcomponents/--no-webcomponents',
            help=(
                'Enable/disable tei-publisher web components mode. '
                'Falls back to transform.web.webcomponents in the project config.'
            ),
        ),
    ] = None,
    footnote_order: Annotated[
        Optional[str],
        typer.Option(
            '--footnote-order',
            help=(
                'Dotted import path of a callable that orders each run\'s footnotes before '
                'they are placed, e.g. --footnote-order '
                'opm.runtime.footnote_order.labelled_first (lettered apparatus before '
                'numbered commentary). Applies to the output modes that place footnotes '
                'themselves (web, markdown). Falls back to transform.footnote_order in '
                'opm.toml. Importing the module runs top-level code: only use trusted code.'
            ),
        ),
    ] = None,
    output_format: Annotated[
        str,
        typer.Option(
            '--format',
            help=(
                'Output format for chunk files: "html" (default, rendered via the page template), '
                '"json" (one JSON file per chunk containing content, head, odd_css, and '
                'fragments — suitable for static site generators such as Eleventy), or '
                '"pb-view" (index.json lookup table plus one part file per chunk, consumable '
                'by the dynamic pb-view web component in static mode).'
            ),
        ),
    ] = 'html',
    doc_path: Annotated[
        Optional[str],
        typer.Option(
            '--doc-path',
            help=(
                'For --format pb-view: document path subdirectory. Data is written to '
                '<output-dir>/<doc-path>/ and must match the pb-document @path; CSS stays '
                'shared at <output-dir>/css/. Falls back to chunking.doc_path in config.'
            ),
        ),
    ] = None,
    no_pages: Annotated[
        bool,
        typer.Option(
            '--no-pages',
            help=(
                'Skip the auxiliary pages declared in [[pages]] (HTML output only); '
                'build the chunking runs alone.'
            ),
        ),
    ] = False,
    page: Annotated[
        Optional[str],
        typer.Option(
            '--page',
            help=(
                'Build only the auxiliary pages whose path starts with this prefix, '
                'e.g. --page places. HTML output only.'
            ),
        ),
    ] = None,
    run_names: Annotated[
        Optional[list[str]],
        typer.Option(
            '--run',
            '-r',
            help=(
                'Rebuild only the [[chunking]] run with this name (repeatable), keeping '
                'the rest of the existing output. Skips the [[pages]] unless --page '
                'is given. Build every run once first; not for --format pb-view.'
            ),
        ),
    ] = None,
    preview: Annotated[
        bool,
        typer.Option(
            '--preview',
            '-v',
            help=(
                'After chunking, start a local HTTP server rooted at the output '
                'directory and open the first page in a browser (HTML output only).'
            ),
        ),
    ] = False,
    port: Annotated[
        int,
        typer.Option(
            '--port',
            '-p',
            help='Port for --preview (default: 8080).',
        ),
    ] = 8080,
    strict: Annotated[
        bool,
        typer.Option('--strict', help=_STRICT_HELP),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option(
            '--config',
            '-c',
            help='Path to a TOML configuration file (default: opm.toml in the current directory).',
        ),
    ] = None,
) -> None:
    """Chunk a large XML document into smaller HTML pages or JSON data files."""
    try:
        project = _load_project(config)
        if footnote_order is not None:
            project = project.with_config(footnote_order=footnote_order)

        chunking = project.config.chunking
        if not chunking:
            _die('no [chunking] section found in config.')

        if output_format not in CHUNK_FORMATS:
            _die(
                '--format must be "html", "json" or "pb-view", '
                f'got {output_format!r}'
            )

        modules = project.chunk_modules(odd)
        for resolved in modules:
            _report_resolved_module(resolved)

        # A run with an input of its own reads it; the others share the
        # command-line input.
        runs = project.config.chunking_runs or (chunking,)
        ignoring = runs_ignoring_source(runs)
        if input_xml is not None and ignoring:
            if len(ignoring) == len(runs):
                _note(
                    f'the input {input_xml} is ignored: every [[chunking]] run '
                    'reads the input set in opm.toml.'
                )
            else:
                _note(
                    f'[[chunking]] run {", ".join(ignoring)} reads the input set in '
                    f'opm.toml, not {input_xml}.'
                )
        inputs = chunk_inputs(runs, input_xml)
        multi_document = len(inputs) > 1 or is_multi_document(inputs[0].source)
        if run_names:
            select_runs(runs, run_names)  # an unknown name fails before any work
            # Only the documents of the rebuilt runs are counted.
            inputs = [
                item for item in inputs if any(run.name in run_names for run in item.runs)
            ]
        input_files = [xml_file for item in inputs for xml_file in item.files]

        out_dir = project.chunk_output_dir(output_dir)
        if not run_names:
            # Asked here rather than left to Project.chunk, so the prompt comes
            # before the progress display starts.
            _prepare_chunk_output_dir(out_dir, force=force)

        module_path = modules[0].module_path
        if run_names:
            typer.echo(
                f'Rebuilding run {", ".join(run_names)} ({len(input_files)} XML '
                f'file{"s" if len(input_files) != 1 else ""})...'
            )
        elif len(inputs) > 1:
            # Runs may read the same files into directories of their own:
            # each file and source is named once.
            sources = dict.fromkeys(str(item.source) for item in inputs)
            typer.echo(
                f'Chunking {len(set(input_files))} XML files from '
                f'{", ".join(sources)}...'
            )
        elif multi_document:
            typer.echo(
                f'Chunking {len(input_files)} XML files from {inputs[0].source} '
                f'using {module_path}...'
            )
        else:
            typer.echo(f'Chunking {inputs[0].source} using {module_path}...')
        # ``on_progress`` counts chunks *within one document*, so a directory run
        # gets a second task counting files — one bar per unit, rather than
        # trading chunk-level detail for a file count.
        per_file = len(input_files) > 1
        with _chunk_progress() as progress, collect_xpath_errors() as xpath_log:
            file_task = (
                progress.add_task('Files', total=len(input_files)) if per_file else None
            )
            # Total arrives with the first callback: only the chunker knows how
            # many chunks a document splits into. Until then the bar pulses.
            chunk_task = progress.add_task('Processing chunks', total=None)
            # The task on_progress feeds: the chunks, then each later step.
            current = [chunk_task]

            def _finish(task_id) -> None:
                # A step without a count (the index, a hook) shows as done.
                task = next(t for t in progress.tasks if t.id == task_id)
                done = task.total if task.total is not None else max(task.completed, 1)
                progress.update(task_id, total=done, completed=done)

            def _on_step(label: str) -> None:
                # Every document is chunked once the later steps begin.
                if file_task is not None:
                    progress.update(file_task, completed=len(input_files))
                _finish(current[0])
                current[0] = progress.add_task(label, total=None)

            def _on_document(position: int, xml_file: Path) -> None:
                if file_task is None:
                    return
                progress.update(file_task, completed=position)
                # `update` cannot clear a total, so the next document's first
                # callback replaces it; zero the count so the bar restarts.
                progress.update(
                    chunk_task, completed=0, description=f'Chunking {xml_file.name}'
                )

            def _on_progress(done: int, total: int) -> None:
                progress.update(current[0], completed=done, total=total)

            run = project.chunk(
                input_xml,
                format=output_format,
                output_dir=output_dir,
                # Unlike the configured one, a --template path is relative to
                # the working directory.
                template=template,
                depth=depth,
                odd=odd,
                doc_path=doc_path,
                webcomponents=webcomponents,
                overwrite=True,
                on_document=_on_document,
                on_progress=_on_progress,
                on_step=_on_step,
                pages=False if no_pages else page,
                runs=run_names or None,
            )
            _finish(current[0])
            if file_task is not None:
                progress.update(file_task, completed=len(input_files))

        typer.echo(f'Chunks written to {out_dir}/')
        chunk_doc_path = doc_path or chunking.doc_path
        if output_format == 'pb-view':
            if multi_document:
                data_subdir = f'{(chunk_doc_path or "").rstrip("/")}/<document>.xml/'
                if data_subdir.startswith('/'):
                    data_subdir = data_subdir[1:]
            else:
                data_subdir = f'{chunk_doc_path}/' if chunk_doc_path else ''
            typer.echo(f'  - {data_subdir}index.json: pb-view lookup table')
            typer.echo(f'  - {data_subdir}<xml:id>.json: part files')
            odd_name = getattr(load_transform_module(module_path), 'ODD_NAME', '')
            typer.echo(f'  - css/{odd_name}.css: ODD stylesheet')
        else:
            ext = 'json' if output_format == 'json' else 'html'
            typer.echo('  - <document>.xml/manifest.json: metadata for page navigation and linking')
            typer.echo(f'  - <document>.xml/*.{ext}: chunk files')
            if run.index_file is not None:
                typer.echo('  - index.html: collection index served at the site root')
        if run.pages:
            typer.echo('  - auxiliary pages ([[pages]]):')
            for page_file in run.pages:
                typer.echo(f'    - {page_file.relative_to(out_dir).as_posix()}')

        _report_xpath_errors(xpath_log, strict=strict)

        if preview:
            # Only HTML has a page to land on; json/pb-view output is served for
            # another tool to fetch, so the browser would show a file listing.
            _serve_directory(out_dir, port, open_browser=output_format == 'html')

    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


_SERVE_PORT_TRIES = 20


def _bind_http_server(handler: Any, port: int, tries: int = _SERVE_PORT_TRIES):
    """Bind an HTTP server, skipping ports that are already in use.

    Returns ``(httpd, bound_port)``. Raises the last ``OSError`` if every
    candidate from *port* through *port + tries - 1* fails.
    """
    import errno
    import http.server

    last_error: OSError | None = None
    for candidate in range(port, port + max(1, tries)):
        try:
            httpd = http.server.HTTPServer(('', candidate), handler)
            bound = httpd.socket.getsockname()[1]
            return httpd, bound
        except OSError as e:
            last_error = e
            if e.errno != errno.EADDRINUSE:
                raise
    assert last_error is not None
    raise last_error


def _preview_landing_url(root: Path, port: int) -> str:
    """URL to open for a served chunk directory.

    An HTML run writes ``index.html`` at the site root, so that is the landing
    page. The numbered-page fallback covers a directory holding pages written
    some other way, so the browser never opens on a bare file listing.
    """
    base = f'http://localhost:{port}/'
    if (root / 'index.html').is_file():
        return base
    pages = sorted(path.name for path in root.glob('[0-9]*.html'))
    return base + pages[0] if pages else base


def _serve_directory(root: Path, port: int, *, open_browser: bool = False) -> None:
    """Serve *root* over HTTP until interrupted (same behaviour as ``opm serve``).

    With *open_browser*, the landing page is opened once the socket is bound —
    the request waits in the listen backlog until ``serve_forever`` picks it up.

    ``serve_forever`` runs on a daemon thread so Ctrl-C can interrupt the main
    thread on Windows, where Winsock waits do not deliver ``KeyboardInterrupt``.
    """
    import errno
    import functools
    import http.server
    import threading

    root = root.resolve()
    if not root.is_dir():
        _die(f'directory {root} does not exist.')

    class _RevalidatingHandler(http.server.SimpleHTTPRequestHandler):
        # The browser must ask before reusing a file: every opm site served
        # here has assets/ and css/ at the same addresses, so a cached
        # stylesheet of one project would otherwise style the next.
        # Unchanged files still come back as 304 Not Modified.
        def end_headers(self) -> None:
            self.send_header('Cache-Control', 'no-cache')
            super().end_headers()

    handler = functools.partial(_RevalidatingHandler, directory=str(root))
    try:
        httpd, bound_port = _bind_http_server(handler, port)
    except OSError as e:
        if e.errno == errno.EADDRINUSE:
            _die(
                f'port {port} is already in use. Try a different port with -p.',
                cause=e,
            )
        _die(str(e), cause=e)

    if bound_port != port:
        typer.echo(
            f'Port {port} is in use; serving on {bound_port} instead.',
            err=True,
        )
    with httpd:
        from rich.console import Console
        from rich.text import Text

        url = f'http://localhost:{bound_port}/'
        Console().print(
            Text.assemble(
                f'Serving {root} at ',
                (url, _link_style(url)),
                ' — press Ctrl-C to stop.',
            ),
            soft_wrap=True,
            highlight=False,
        )
        if open_browser:
            webbrowser.open(_preview_landing_url(root, bound_port))
        thread = threading.Thread(
            target=httpd.serve_forever,
            name='opm-serve',
            daemon=True,
        )
        thread.start()
        stop = threading.Event()
        try:
            while thread.is_alive():
                stop.wait(0.5)
        except KeyboardInterrupt:
            httpd.shutdown()
            thread.join(timeout=5)


@app.command('index')
def index_cmd(
    input_xml: Annotated[
        Optional[Path],
        typer.Argument(
            help=(
                'XML file to index, or a directory of XML files (searched '
                'recursively). Defaults to ./data when it exists.'
            ),
        ),
    ] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help='ODD file to compile on demand (overrides transform.json.odd in config).',
        ),
    ] = None,
    output: Annotated[
        Optional[Path],
        typer.Option(
            '--output',
            '-o',
            help='JSONL file to write (default: stdout).',
        ),
    ] = None,
    granularity: Annotated[
        Optional[str],
        typer.Option(
            '--granularity',
            help=(
                "'split' writes one record per section, cut to --max-chars, for "
                "vector search; 'page' writes one record per published page, for "
                'site search. Falls back to index.granularity in opm.toml '
                '(default: split).'
            ),
        ),
    ] = None,
    max_chars: Annotated[
        Optional[int],
        typer.Option(
            '--max-chars',
            help=(
                'Split a section longer than this at record boundaries. '
                'Falls back to index.max_chars in opm.toml (default: 1500).'
            ),
        ),
    ] = None,
    min_chars: Annotated[
        Optional[int],
        typer.Option(
            '--min-chars',
            help=(
                'Drop units shorter than this — bare headings are retrieval noise. '
                'Falls back to index.min_chars in opm.toml (default: 40).'
            ),
        ),
    ] = None,
    overlap: Annotated[
        Optional[int],
        typer.Option(
            '--overlap',
            help=(
                'Records of context carried into the next part when a unit splits. '
                'Falls back to index.overlap in opm.toml (default: 1).'
            ),
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option('--strict', help=_STRICT_HELP),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option(
            '--config',
            '-c',
            help='Path to a TOML configuration file (default: opm.toml in the current directory).',
        ),
    ] = None,
) -> None:
    """Emit embedding-ready JSONL records for a search index or vector store.

    Records come from the processing model, not the raw source, so the ODD's
    editorial decisions carry into the index: omitted apparatus stays out, and
    ``alternate`` contributes the reading the page displays.
    """
    import json

    from opm.indexing import IndexOptions, write_jsonl

    try:
        project = _load_project(config)
        cfg = project.config

        input_files = _corpus_files(input_xml)

        options = IndexOptions(
            max_chars=max_chars if max_chars is not None else cfg.index_max_chars,
            min_chars=min_chars if min_chars is not None else cfg.index_min_chars,
            overlap=overlap if overlap is not None else cfg.index_overlap,
            fields=cfg.index_fields,
            units=cfg.index_units,
            granularity=granularity if granularity is not None else cfg.index_granularity,
        )
        with collect_xpath_errors() as xpath_log:
            records = project.index(input_files, odd=odd, options=options)

        if output:
            from rich.console import Console

            write_jsonl(records, output)
            # Progress goes to stderr so `opm index ... | jq` stays clean.
            Console(stderr=True).print(
                f'Wrote {len(records)} records from {len(input_files)} '
                f'document(s) to {output}',
            )
        else:
            for record in records:
                print(json.dumps(record, ensure_ascii=False))
        _report_xpath_errors(xpath_log, strict=strict)
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


@app.command('iiif')
def iiif_cmd(
    input_xml: Annotated[
        Optional[Path],
        typer.Argument(
            help=(
                'XML file, or a directory of XML files (searched recursively). '
                'Defaults to iiif.source in opm.toml, else ./data.'
            ),
        ),
    ] = None,
    output_dir: Annotated[
        Optional[Path],
        typer.Option(
            '--output-dir',
            '-o',
            help='Directory to write to (overrides iiif.output_dir in config; default: iiif).',
        ),
    ] = None,
    iiif_version: Annotated[
        Optional[int],
        typer.Option(
            '--iiif-version',
            min=2,
            max=3,
            help='Version of the IIIF Presentation API to write (overrides iiif.version in config).',
        ),
    ] = None,
    refresh: Annotated[
        bool,
        typer.Option(
            '--refresh',
            help=(
                'Ask the image server for the size of every image again, instead of '
                'taking known sizes from the existing manifests.'
            ),
        ),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option(
            '--config',
            '-c',
            help='Path to a TOML configuration file (default: opm.toml in the current directory).',
        ),
    ] = None,
) -> None:
    """Write a IIIF manifest of the page images for every document.

    Each document gets <output-dir>/<document>/manifest.json, the list of its
    page images a facsimile viewer reads. The settings are in [iiif] in
    opm.toml. The image server is asked for the size of each new image.
    """
    try:
        project = _load_project(config)
        source = input_xml if input_xml is not None else project.config.iiif.source
        files = _corpus_files(source)
        with _chunk_progress() as progress:
            file_task = progress.add_task('Documents', total=len(files))
            image_task = progress.add_task('Images', total=None)

            def _on_document(position: int, path: Path) -> None:
                progress.update(file_task, completed=position)
                progress.update(image_task, completed=0, description=f'Images of {path.name}')

            results = project.iiif_manifests(
                source,
                output_dir=output_dir,
                version=iiif_version,
                refresh=refresh,
                on_document=_on_document,
                on_image=lambda done, total: progress.update(
                    image_task, completed=done, total=total,
                ),
            )
            progress.update(file_task, completed=len(files))

        for result in results:
            if result.manifest is not None:
                typer.echo(f'{_relative_path(result.manifest)}: {result.pages} pages')
            for warning in result.warnings:
                _note(f'{result.document}: {warning}')
        failed = [result for result in results if result.errors]
        for result in failed:
            _stderr_message(
                'error', 'bold red',
                f'{result.document}: no manifest written, {len(result.errors)} image(s) '
                'could not be read:\n  ' + '\n  '.join(result.errors[:10])
                + (f'\n  … and {len(result.errors) - 10} more' if len(result.errors) > 10 else ''),
            )
        if failed:
            raise typer.Exit(1)
        if not any(result.manifest for result in results):
            _die('no page images found in any document, so no manifest was written.')
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


def _coverage_table(
    console,
    title: str,
    columns: list[str],
    rows: list[list[str]],
    note: str = '',
    limit: int | None = 20,
) -> None:
    """One section of the coverage report; skipped when it has no findings.

    Long sections are cut off rather than paged: a stock ODD against one
    document can leave a hundred models unused, and a wall of them buries the
    sections below it. ``--all`` and ``--json`` both give the full list.
    """
    if not rows:
        return
    from rich.table import Table

    shown = rows if limit is None else rows[:limit]
    heading = f'[bold]{title}[/bold]'
    console.print(f'{heading}  [dim]{note}[/dim]' if note else heading, highlight=False)

    table = Table(box=None, padding=(0, 2, 0, 0), pad_edge=False)
    for index, column in enumerate(columns):
        # Identifier columns get a floor so the long free-text ones (a
        # predicate, a description) cannot squeeze them down to an ellipsis.
        # The first column is what a reader looks up, so it is never cut.
        content = max((len(row[index]) for row in shown), default=0)
        floor = max(len(column), content)
        table.add_column(
            column,
            style='bold' if index == 0 else None,
            min_width=floor if index == 0 else min(floor, 18),
            no_wrap=True,
            overflow='ellipsis',
        )
    for row in shown:
        table.add_row(*row)
    console.print(table)
    if len(shown) < len(rows):
        console.print(
            f'[dim]… and {len(rows) - len(shown)} more '
            '(--all to list them, --json for everything)[/dim]',
            highlight=False,
        )
    console.print()


def _relative_path(path: Path) -> str:
    """Shorten a path against the working directory when it is below it."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd()))
    except (OSError, ValueError):
        return str(path)


def _truncate(text: str | None, width: int = 60) -> str:
    if not text:
        return ''
    flat = ' '.join(text.split())
    return flat if len(flat) <= width else f'{flat[: width - 1]}…'


def _render_coverage(report, *, limit: int | None = 20) -> None:
    """Print the coverage report as a set of tables (see ``opm odd coverage``)."""
    from rich.console import Console

    from opm.coverage import _by_count

    console = Console()
    local = report.local_models()
    inherited = report.inherited_models()
    fired_local = sum(1 for m in local if m.hits)
    fired_inherited = sum(1 for m in inherited if m.hits)
    unused = report.unused_models()
    docs = len(report.documents)

    console.print(
        f'[bold]ODD coverage[/bold] — {_relative_path(report.odd)} '
        f'[dim](channel: {report.channel})[/dim]',
        highlight=False, soft_wrap=True,
    )
    console.print(
        f'{docs} document{"s" if docs != 1 else ""}, '
        f'{report.records} records, {report.suppressed} suppressed',
        highlight=False, soft_wrap=True,
    )
    console.print()

    percent = f'{fired_local * 100 // len(local)}%' if local else '—'
    summary = [
        ['Local models', str(len(local)), f'fired {fired_local} ({percent})',
         f'unused {len(unused)}'],
        ['Inherited models', str(len(inherited)), f'fired {fired_inherited}', ''],
        ['Elements in documents', str(len(report.elements_seen)),
         f'no model {len(report.unmatched)}', f'dropped {len(report.dropped)}'],
    ]
    _coverage_table(console, 'Summary', ['', 'total', '', ''], summary, limit=None)

    _coverage_table(
        console, 'Unused local models',
        ['model', 'element', 'behaviour', 'predicate'],
        [
            [m.key, m.element, m.behaviour or '(template)',
             _truncate(m.predicate, 60)]
            for m in unused
        ],
        note='element is in the corpus, this model never won',
        limit=limit,
    )
    _coverage_table(
        console, 'Unreachable models',
        ['model', 'element', 'why'],
        [[m.key, m.element, _truncate(m.unreachable, 70)]
         for m in report.unreachable_models()],
        note='can never fire, whatever the document',
        limit=limit,
    )
    _coverage_table(
        console, 'Expressions opm cannot run',
        # The expression itself is in --json; the reason and the ODD line are
        # what a reader scanning the table acts on.
        ['location', 'where', 'why'],
        [
            [
                f"{entry.get('odd') or ''}:{entry['line']}"
                if entry.get('line') else (entry.get('odd') or ''),
                _truncate(f"{entry.get('element') or ''} {entry.get('where') or ''}", 40),
                _truncate(entry.get('reason'), 60),
            ]
            for entry in report.unsupported
        ],
        note='skipped: a predicate counts as false, a param falls back',
        limit=limit,
    )
    _coverage_table(
        console, 'Models that emit nothing',
        ['model', 'element'],
        [[m.key, m.element] for m in report.silent_models()],
        note='no @behaviour and no pb:template',
        limit=limit,
    )
    _coverage_table(
        console, 'Elements with no model',
        ['element', 'count', 'first seen'],
        [[o.element, str(o.count), o.location] for o in _by_count(report.unmatched)],
        note='nothing in the ODD matched them',
        limit=limit,
    )
    _coverage_table(
        console, 'Elements dropped',
        ['element', 'count', 'first seen'],
        [[o.element, str(o.count), o.location] for o in _by_count(report.dropped)],
        note='a spec exists, but every predicate was false',
        limit=limit,
    )
    _coverage_table(
        console, 'Element specs never exercised',
        ['element', 'models'],
        [[entry['element'], str(entry['models'])] for entry in report.unused_specs],
        note='declared here, absent from the corpus',
        limit=limit,
    )
    if report.attribute_only_specs:
        console.print(
            '[dim]Attribute-only specs (no models): '
            f'{", ".join(report.attribute_only_specs)}[/dim]',
            highlight=False,
        )



@odd_app.command('compile')
def compile_cmd(
    source: Annotated[
        Path,
        typer.Argument(help='The ODD to compile, with its schemaSpec/@source chain.'),
    ],
    output: Annotated[
        Optional[Path],
        typer.Option(
            '--output', '-o',
            help='Where to write the result (default: SOURCE-STEM.compiled.odd, or SOURCE-STEM.rng with --format rng).',
        ),
    ] = None,
    output_format: Annotated[
        str,
        typer.Option(
            '--format',
            help='"odd" (default) for the compiled ODD, or "rng" for the RELAX NG schema made from it.',
        ),
    ] = 'odd',
    force: Annotated[
        bool,
        typer.Option('--force', help='Overwrite the output file if it exists.'),
    ] = False,
) -> None:
    """Follow the ODD inheritance chain and write one self-contained ODD, or its RELAX NG schema.

    Walks each ``schemaSpec/@source``, merges the layers (a TEI customization
    onto the cached TEI schema when needed), and emits a single ``schemaSpec``
    with every selected spec and no ``moduleRef``. Schema tools such as the
    TEI Stylesheets' ``odd2relax`` take that file. Unlike ``opm odd document --prepare``,
    content models stay on the specs rather than in documentation pages.

    ``--format rng`` goes one step further and writes the RELAX NG schema
    itself. Main purpose is to enable simple validation in editors. Use with 
    care: not extensively tested on complex ODDs, does not embed Schematron rules.
    """
    from lxml import etree

    from opm.odd_schema import SchemaError, compile_schema, compiled_odd

    if output_format not in ('odd', 'rng'):
        _die(f'--format must be "odd" or "rng", got {output_format!r}')
    output = output or Path(f'{source.stem}.compiled.odd' if output_format == 'odd' else f'{source.stem}.rng')
    if output.exists() and not force:
        _die(f'{output} already exists; pass --force to overwrite it.')
    try:
        compiled = compile_schema(source)
    except SchemaError as exc:
        _die(str(exc), cause=exc)
    for warning in compiled.warnings:
        _note(warning)

    tree = compiled_odd(compiled)
    if output_format == 'rng':
        from opm.odd_relax import odd_to_rng

        tree = odd_to_rng(tree)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(etree.tostring(tree, xml_declaration=True, encoding='utf-8', pretty_print=output_format == 'rng'))
    typer.echo(f'Wrote {output}')


def _document_prepared(compiled, output: Path | None, *, lang: str, force: bool, project, project_file) -> None:
    """``opm odd document --prepare``: write the tree the site is chunked
    from, for `opm chunk` or `opm transform` to take over."""
    from lxml import etree

    from opm.document_site import prepare_document_tree, site_assets_dir

    if output is None:
        output = Path(_document_output_dir(compiled, None).name + '.xml').resolve()
    if output.exists() and not force:
        _die(f'{output} already exists; pass --force to overwrite it.')
    nav = None
    if project is not None:
        nav = site_assets_dir(project, project_file) / 'nav.xml'
    tree = prepare_document_tree(compiled, lang=lang, nav=nav)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(etree.tostring(tree, xml_declaration=True, encoding='utf-8'))
    typer.echo(f'Wrote {output}')


#: The output types `opm odd document -t` writes one file in, and their
#: default extensions; the HTML site is what it builds without -t.
_DOCUMENT_TYPES = {'typst': '.pdf', 'markdown': '.md', 'epub': '.epub'}


def _document_single(
    compiled,
    transform_type: str,
    output: Path | None,
    *,
    lang: str,
    odd: Path | None,
    force: bool,
    preview: bool,
    project_file: Path | None,
) -> None:
    """``opm odd document -t``: prepare the tree as ``--prepare`` does and
    transform it as ``opm transform`` does, without the file in between."""
    from opm.document_site import (
        copy_figures,
        figure_files,
        prepare_document_tree,
        site_assets_dir,
    )
    from opm.resources import packaged_document_dir

    config_file = project_file or packaged_document_dir() / 'opm.toml'
    try:
        project = Project.load(config_file)
    except (FileNotFoundError, ValueError) as exc:
        _die(str(exc), cause=exc)

    if output is None:
        # Not under odd/, where a documentation project keeps its ODD.
        output = Path(_document_output_dir(compiled, None).name + _DOCUMENT_TYPES[transform_type]).resolve()
    if output.exists() and not force:
        _die(f'{output} already exists; pass --force to overwrite it.')
    pdf = transform_type == 'typst' and output.suffix.lower() == '.pdf'
    if pdf:
        # Fail before the transform rather than after.
        typst_executable()

    tree = prepare_document_tree(
        compiled, lang=lang, nav=site_assets_dir(project.config, config_file) / 'nav.xml',
    )
    typer.echo(f'Documenting {compiled.title or compiled.source_path or "schema"} → {output}')
    figures, figure_warnings = figure_files(compiled, tree)
    for warning in figure_warnings:
        _note(warning)
    # The figures go into a directory of their own, which the EPUB writer
    # resolves image paths against (the document's own) and Typst compiles in.
    staging = tempfile.TemporaryDirectory(prefix='opm-figures-')
    root = Path.cwd()
    if figures:
        root = Path(staging.name)
        copy_figures(figures, root)
        tree.getroottree().docinfo.URL = (root / 'document.xml').as_uri()
    try:
        _report_resolved_module(project.compile(transform_type, odd))
        with collect_xpath_errors() as xpath_log:
            out = project.transform(
                tree,
                mode=transform_type,
                odd=odd,
                # What `opm odd document` passes the ODD for the site, too.
                parameters={'lng': lang, 'mode': 'ref'},
            )
        if pdf:
            out = compile_pdf(str(out), root=root, open_viewer=preview)
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as exc:
        _die(str(exc), cause=exc)
    finally:
        staging.cleanup()

    output.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(out, bytes):
        output.write_bytes(out)
    else:
        output.write_text(out, encoding='utf-8')
    typer.echo(f'Wrote {output}')
    _report_xpath_errors(xpath_log)
    if preview and not pdf:
        _preview_output(out, module_mode(project.module(transform_type, odd)))


@odd_app.command('document')
def document_cmd(
    source: Annotated[
        Optional[Path],
        typer.Argument(
            help=(
                'ODD, compiled spec document (p5subset.xml / Guidelines p5.xml), '
                'or a directory of Specs. Omit to document the TEI Guidelines, '
                'downloaded (specs plus prose, ~2 MB) into the user cache on '
                'first use; TEI-targeting ODDs merge onto the same schema.'
            ),
        ),
    ] = None,
    output_dir: Annotated[
        Optional[Path],
        typer.Option(
            '--output-dir',
            '-o',
            help=(
                'Output directory (default: odd/<schemaSpec ident>). With -t or --prepare, the '
                'output file (default: <schemaSpec ident>.pdf, .md, .epub or .xml); '
                'with -t typst, a .typ file name writes the Typst source instead of a PDF.'
            ),
        ),
    ] = None,
    transform_type: Annotated[
        Optional[str],
        typer.Option(
            '--type',
            '-t',
            metavar='TYPE',
            help=(
                f'Write one document instead of a site: {", ".join(_DOCUMENT_TYPES)}. '
                'Omit to build the HTML site.'
            ),
        ),
    ] = None,
    prepare: Annotated[
        bool,
        typer.Option(
            '--prepare',
            help=(
                'Write only the prepared TEI tree the documentation is made from, '
                'for `opm chunk` or `opm transform` to take over.'
            ),
        ),
    ] = False,
    lang: Annotated[
        Optional[str],
        typer.Option('--lang', help='xml:lang to prefer on gloss/desc/remarks (default: en).'),
    ] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help='Processing ODD used to render nested TEI (default: packaged tagdocs.odd).',
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option('--force', help='Replace the output directory or file if it already exists.'),
    ] = False,
    preview: Annotated[
        bool,
        typer.Option(
            '--preview',
            '-v',
            help=(
                'After building, serve the site and open it in a browser; with -t, '
                'open the document (PDF viewer, Rich for Markdown, the default '
                'application for EPUB).'
            ),
        ),
    ] = False,
    port: Annotated[
        int,
        typer.Option('--port', '-p', help='Port for --preview (default: 8080).'),
    ] = 8080,
) -> None:
    """Generate a static HTML documentation site from an ODD.

    Follows ``schemaSpec/@source`` (processing-model chains included). A
    TEI-targeting ODD (``schemaSpec/@ns`` absent or the TEI namespace) is merged
    onto the cached TEI schema; without SOURCE, TEI alone is documented. Writes
    reference pages plus A–Z catalogs. Processing models are listed on each
    elementSpec.

    Chapter prose from the input is always kept, and when the input is itself
    the schema being documented (no SOURCE, a Guidelines p5.xml, a Specs
    directory)
    its chapters are published too. A customization documents itself, so TEI's
    chapters stay out of its site. An ODD pinning an older TEI/@version is
    compiled against the shipped snapshot, with a warning.

    Run inside a project made by `opm init --example odd`, the site is built
    with that project's ODD, runs, template, assets and extension modules, and
    what to document, the language and the output directory default to its
    [document] and [[chunking]] settings.

    With `-t typst`, `-t markdown` or `-t epub`, the same documentation is
    written as one PDF, Markdown or EPUB file instead, through the project's
    [transform] settings: `opm odd document --prepare` and `opm transform` in
    one step.

    With `--prepare`, only the tree the site or document is made from is
    written: the schema merged onto TEI, all references resolved, and the
    pages the site adds — a title page if there is none, and the A–Z catalogs
    — injected. Inside a documentation project, `opm chunk` over the result
    writes that project's runs in any of its formats, e.g. `--format json`
    for a static site generator.
    """
    from opm.document_site import build_document_site
    from opm.odd_schema import SchemaError, compile_schema

    project_file, project = _documentation_project()
    if project is not None and project.document is not None:
        source = source or project.document.source
        lang = lang or project.document.lang
        if output_dir is None and transform_type is None and not prepare and project.chunking is not None:
            output_dir = project_file.parent / project.chunking.output_dir
    lang = lang or 'en'

    if transform_type is not None and transform_type not in _DOCUMENT_TYPES:
        _die(f'-t must be one of {", ".join(_DOCUMENT_TYPES)}, not {transform_type!r}.')
    if prepare and (transform_type is not None or preview):
        _die('--prepare cannot be combined with -t or --preview.')

    try:
        compiled = compile_schema(source, use_guidelines=source is None)
    except SchemaError as exc:
        _die(str(exc), cause=exc)

    for warning in compiled.warnings:
        _note(warning)

    if prepare:
        _document_prepared(
            compiled, output_dir, lang=lang, force=force, project=project, project_file=project_file,
        )
        return

    if transform_type is not None:
        _document_single(
            compiled,
            transform_type,
            output_dir,
            lang=lang,
            odd=odd,
            force=force,
            preview=preview,
            project_file=project_file,
        )
        return

    out_dir = _document_output_dir(compiled, output_dir)
    _prepare_chunk_output_dir(out_dir, force=force)

    typer.echo(f'Documenting {compiled.title or compiled.source_path or "schema"} → {out_dir}')

    with _chunk_progress() as progress, collect_xpath_errors() as xpath_log:
        task = progress.add_task('Writing pages', total=None)

        def _on_progress(current: int, total: int, label: str) -> None:
            progress.update(
                task,
                completed=current,
                total=total,
                description=f'Writing {label}',
            )

        site = build_document_site(
            compiled,
            out_dir,
            lang=lang,
            odd=odd,
            on_progress=_on_progress,
            config_path=project_file if project is not None else None,
        )

    typer.echo(
        f'Wrote {site.pages} pages ({len(site.index.elements())} elements'
        + (f', {site.chapters} chapters' if site.chapters else '')
        + f') to {out_dir}'
    )
    if site.unsupported:
        count = len(site.unsupported)
        plural = count != 1
        _note(
            f'{count} expression{"s" if plural else ""} in the documentation ODD '
            f'{"are" if plural else "is"} not supported and rendered empty: '
            + '; '.join(
                f'{e.get("element") or "?"} {e.get("where") or ""} — {e.get("reason")}'
                for e in site.unsupported[:_XPATH_FAILURES_SHOWN]
            )
        )
    for warning in site.warnings:
        _note(warning)
    _report_xpath_errors(xpath_log)
    if preview:
        _serve_directory(out_dir, port, open_browser=True)


@odd_app.command('coverage')
def coverage_cmd(
    input_xml: Annotated[
        Optional[Path],
        typer.Argument(
            help=(
                'XML file or directory of XML files to measure the ODD against. '
                'Defaults to ./data when it exists.'
            ),
        ),
    ] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help='ODD file to compile on demand (overrides transform.json.odd in config).',
        ),
    ] = None,
    channel: Annotated[
        Optional[str],
        typer.Option(
            '--channel',
            metavar='CHANNEL',
            help=(
                'ODD output channel to report on '
                '(web, print, epub, markdown, docx, typst, latex). Default: web.'
            ),
        ),
    ] = None,
    param: Annotated[
        Optional[list[str]],
        typer.Option(
            '--param',
            '-p',
            help='Transform parameter KEY=VALUE (repeatable), as for opm transform.',
        ),
    ] = None,
    show_all: Annotated[
        bool,
        typer.Option(
            '--all',
            '-a',
            help='List every finding instead of the first 20 per section.',
        ),
    ] = False,
    as_json: Annotated[
        bool,
        typer.Option(
            '--json',
            help='Print the whole report as JSON instead of tables.',
        ),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option('--config', '-c', help='Path to opm.toml.'),
    ] = None,
) -> None:
    """Diagnose an ODD against a corpus: what never runs, and what is never handled.

    Reports the models and elementSpecs you wrote that no document exercised,
    models that can never fire at all, elements no model matched, and elements
    whose spec exists but whose predicates were all false. Models inherited from
    an extended ODD are counted separately — a local elementSpec replaces the
    inherited one wholesale, so they are not yours to change.

    Coverage transforms whole documents; chunking config is ignored.
    """
    import json

    try:
        project = _load_project(config)

        mode = _apply_json_channel('json', channel) or 'json'
        input_files = _corpus_files(input_xml)

        _report_resolved_module(project.compile(mode, odd))

        # A predicate that raises counts as false, which can make a model look
        # unused; the errors are listed after the report so that shows.
        with collect_xpath_errors() as xpath_log:
            report = project.coverage(
                input_files, mode=mode, odd=odd, parameters=_parameters_from_cli(param),
            )

        if as_json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            _render_coverage(report, limit=None if show_all else 20)
        _report_xpath_errors(xpath_log)
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


@odd_app.command('graph')
def graph_cmd(
    input_xml: Annotated[
        Optional[Path],
        typer.Argument(
            help=(
                'XML file or directory of XML files to run through the ODD. '
                'Defaults to ./data when it exists; without documents only the ODD is drawn.'
            ),
        ),
    ] = None,
    odd: Annotated[
        Optional[Path],
        typer.Option(
            '--odd',
            '-d',
            help='ODD file to compile on demand (overrides transform.json.odd in config).',
        ),
    ] = None,
    output: Annotated[
        Optional[Path],
        typer.Option(
            '--output',
            '-o',
            help=(
                'HTML file to write. Default: odd-graph.html, or a temporary file '
                'with --preview.'
            ),
        ),
    ] = None,
    channel: Annotated[
        Optional[str],
        typer.Option(
            '--channel',
            metavar='CHANNEL',
            help=(
                'ODD output channel to draw '
                '(web, print, epub, markdown, docx, typst, latex). Default: web.'
            ),
        ),
    ] = None,
    no_corpus: Annotated[
        bool,
        typer.Option(
            '--no-corpus',
            help='Draw the ODD alone, even when ./data exists.',
        ),
    ] = False,
    param: Annotated[
        Optional[list[str]],
        typer.Option(
            '--param',
            '-p',
            help='Transform parameter KEY=VALUE (repeatable), as for opm transform.',
        ),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option('--json', help='Print the graph data as JSON instead of writing HTML.'),
    ] = False,
    preview: Annotated[
        bool,
        typer.Option('--preview', help='Open the page in the browser.'),
    ] = False,
    config: Annotated[
        Optional[Path],
        typer.Option('--config', '-c', help='Path to opm.toml.'),
    ] = None,
) -> None:
    """Draw an ODD's processing model as an interactive page.

    Shows every elementSpec with its models, how they are grouped, which are
    inherited and which can never fire. Arrows lead from a model to the elements
    its parameters select. Given documents, opm also runs them through the ODD
    (as for opm odd coverage) and adds how often each model fired and which
    models' output ended up inside which.
    """
    import json

    from opm.odd_graph import render_html

    try:
        project = _load_project(config)
        mode = _apply_json_channel('json', channel) or 'json'
        sources = None
        if not no_corpus and (input_xml is not None or Path('data').is_dir()):
            sources = _corpus_files(input_xml)

        _report_resolved_module(project.compile(mode, odd))

        with collect_xpath_errors() as xpath_log:
            graph = project.graph(
                sources, mode=mode, odd=odd, parameters=_parameters_from_cli(param),
            )

        if as_json:
            print(json.dumps(graph.to_dict(), ensure_ascii=False, indent=2))
        else:
            html = render_html(graph)
            if output is None and preview:
                # Only looked at, not kept: like transform --preview, use a temp file.
                _preview_html_in_browser(html)
            else:
                target = output or Path('odd-graph.html')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(html, encoding='utf-8')
                typer.echo(f'Graph written to {target}')
                if preview:
                    webbrowser.open(target.resolve().as_uri())
        _report_xpath_errors(xpath_log)
    except (FileNotFoundError, ImportError, AttributeError, OSError, ValueError) as e:
        _die(str(e), cause=e)


# ``opm coverage`` shipped in 0.9.0; keep it as a hidden alias of ``odd coverage``.
app.command('coverage', hidden=True, deprecated=True)(coverage_cmd)
app.add_typer(odd_app, name='odd')


_CONFIG_OPTION = typer.Option('--config', '-c', help='Path to opm.toml (default: ./opm.toml).')


def _project_config_path(config: Path | None) -> Path:
    path = config if config is not None else Path('opm.toml')
    if not path.is_file():
        _die(f'{path} not found. Run this in a project directory, or pass --config.')
    return path


@profile_app.command('list')
def profile_list_cmd(
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
) -> None:
    """List the available profiles, marking those the project uses."""
    from rich.console import Console
    from rich.table import Table

    from opm.profile import available_profiles, read_project_profiles

    path = config if config is not None else Path('opm.toml')
    used = read_project_profiles(path) if path.is_file() else []
    profiles = available_profiles(path.resolve().parent)
    table = Table(box=None, padding=(0, 2, 0, 0))
    table.add_column('', width=1)
    table.add_column('profile', style='bold')
    table.add_column('from', style='dim')
    table.add_column('for', style='dim')
    table.add_column('what it adds')
    for p in profiles:
        table.add_row('✓' if p.name in used else '', p.name, p.origin, ', '.join(p.vocabularies) or 'any', p.description)
    console = Console()
    console.print(table)
    missing = [name for name in used if name not in {p.name for p in profiles}]
    if missing:
        _note(f'{path} names profiles that were not found: {", ".join(missing)}')
    console.print('\nSwitch one on with: opm profile add <name>')


@profile_app.command('add')
def profile_add_cmd(
    names: Annotated[list[str], typer.Argument(help='Profiles to switch on.')],
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
) -> None:
    """Switch profiles on: add them to [project] profiles in opm.toml."""
    from opm.profile import available_profiles, read_project_profiles, write_project_profiles

    path = _project_config_path(config)
    known = {p.name: p for p in available_profiles(path.resolve().parent)}
    unknown = [name for name in names if name not in known]
    if unknown:
        _die(
            f'Unknown profile {", ".join(map(repr, unknown))}. '
            f'Available: {", ".join(sorted(known)) or "none"}.'
        )
    current = read_project_profiles(path)
    added = [name for name in dict.fromkeys(names) if name not in current]
    if not added:
        typer.echo(f'Already in {path}: {", ".join(names)}')
        return
    from opm.update import read_manifest

    # Only a warning: the project's own ODD may do what the profile needs.
    manifest = read_manifest(path.resolve().parent)
    vocabulary = str((manifest.options.get('vocabulary') if manifest else '') or '')
    for name in added:
        if vocabulary and not known[name].supports(vocabulary):
            _note(
                f'{name} is made for {", ".join(known[name].vocabularies)} documents, '
                f'but this project is {vocabulary}: its ODD must provide what the profile expects.'
            )
    try:
        write_project_profiles(path, current + added)
    except ValueError as e:
        _die(str(e), cause=e)
    from opm.update import record_profiles

    record_profiles(path.resolve().parent)
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.padding import Padding

    from opm.profile import SETUP_HEADING, profile_readme, readme_section

    console = Console()
    for name in added:
        console.print(f'[bold]Added {name}[/bold]: {known[name].description}')
        readme = profile_readme(known[name].path)
        setup = readme_section(readme) if readme else None
        if setup:
            console.print(f'\n{SETUP_HEADING}:')
            console.print(Padding(Markdown(setup), (0, 0, 0, 2)))
        if readme:
            console.print(f'[dim]More: opm profile show {name}[/dim]\n')


@profile_app.command('show')
def profile_show_cmd(
    name: Annotated[str, typer.Argument(help='The profile to describe.')],
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
) -> None:
    """Describe a profile: what it adds, what it needs, its settings."""
    from rich.console import Console
    from rich.markdown import Markdown

    from opm.profile import available_profiles, profile_readme, top_level_headings

    path = config if config is not None else Path('opm.toml')
    known = {p.name: p for p in available_profiles(path.resolve().parent)}
    profile = known.get(name)
    if profile is None:
        _die(f'Unknown profile {name!r}. Available: {", ".join(sorted(known)) or "none"}.')
    readme = profile_readme(profile.path)
    console = Console()
    if readme is None:
        console.print(f'[bold]{profile.name}[/bold]: {profile.description or "(no description)"}')
        console.print(f'[dim]No README.md in {profile.path}[/dim]')
        return
    console.print(Markdown(top_level_headings(readme)))
    console.print(f'\n[dim]{profile.origin} profile in {profile.path}[/dim]')


@profile_app.command('remove')
def profile_remove_cmd(
    names: Annotated[list[str], typer.Argument(help='Profiles to switch off.')],
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
) -> None:
    """Switch profiles off: remove them from [project] profiles in opm.toml."""
    from opm.profile import read_project_profiles, write_project_profiles

    path = _project_config_path(config)
    current = read_project_profiles(path)
    kept = [name for name in current if name not in names]
    if kept == current:
        typer.echo(f'Not in {path}: {", ".join(names)}')
        return
    try:
        write_project_profiles(path, kept)
    except ValueError as e:
        _die(str(e), cause=e)
    from opm.update import record_profiles

    record_profiles(path.resolve().parent)
    typer.echo(f'Removed {", ".join(n for n in current if n not in kept)} from {path}')


app.add_typer(profile_app, name='profile')


def _templates_project(config: Path | None) -> Project | None:
    """The project whose lookup order `opm templates` follows, if there is one.

    An explicit --config must exist; without it, ./opm.toml is used when
    present, and opm's own templates alone otherwise.
    """
    path = config if config is not None else Path('opm.toml')
    if not path.is_file():
        if config is not None:
            _die(f'{path} not found.')
        return None
    try:
        return Project.load(path)
    except (OSError, ValueError) as e:
        _die(f'{path}: {e}', cause=e)


@templates_app.command('list')
def templates_list_cmd(
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
    show_all: Annotated[
        bool,
        typer.Option('--all', '-a', help="Also list the project's own page templates."),
    ] = False,
) -> None:
    """List the templates, as rendering finds them: the project's copies first.

    In a project, a copy of an opm or profile template in its templates/
    folder is used in place of the original, which is then shown as
    overridden. Outside a project, opm's own templates are listed.
    """
    from rich.console import Console
    from rich.markup import escape
    from rich.table import Table

    from opm.template_rendering import available_templates

    project = _templates_project(config)
    entries = available_templates(project, include_project=show_all)
    table = Table(box=None, padding=(0, 2, 0, 0))
    table.add_column('template', style='bold', no_wrap=True)
    table.add_column('from', style='dim', no_wrap=True)
    table.add_column('what it is')
    for entry in entries:
        if entry.overridden:
            table.add_row(f'[dim]{escape(entry.name)}[/dim]', escape(entry.origin), '[dim](overridden)[/dim]')
        else:
            table.add_row(escape(entry.name), escape(entry.origin), escape(entry.summary))
    console = Console()
    console.print(table)
    console.print(
        '\nRead one with: opm templates show <template>'
        '   (--header: only its documentation, --path: where it is)'
    )


@templates_app.command('show')
def templates_show_cmd(
    name: Annotated[str, typer.Argument(help='The template, as `opm templates list` names it, e.g. opm/layout.html.tpl.')],
    config: Annotated[Optional[Path], _CONFIG_OPTION] = None,
    header: Annotated[
        bool,
        typer.Option('--header', help='Print only its leading comment: the blocks and settings it documents.'),
    ] = False,
    path_only: Annotated[
        bool,
        typer.Option('--path', help='Print only the path of the file rendering uses.'),
    ] = False,
) -> None:
    """Print a template: the copy rendering would use, raw, to stdout."""
    import difflib

    from opm.template_rendering import available_templates, find_template, template_header

    project = _templates_project(config)
    found = find_template(name, project)
    if found is None:
        names = sorted({e.name for e in available_templates(project, include_project=True)})
        close = difflib.get_close_matches(name, names, n=3, cutoff=0.4)
        hint = f' Did you mean: {", ".join(close)}?' if close else ''
        _die(f'No template {name!r}.{hint} `opm templates list` shows them all.')
    if path_only:
        typer.echo(str(found))
        return
    if header:
        text = template_header(found)
        if text is None:
            _die(f'{name} has no leading comment; `opm templates show {name}` prints all of it.')
        typer.echo(text)
        return
    sys.stdout.write(found.read_text(encoding='utf-8'))
    sys.stdout.flush()


app.add_typer(templates_app, name='templates')


@app.command('serve')
def serve_cmd(
    port: Annotated[
        int,
        typer.Option('--port', '-p', help='Port to listen on (default: 8080).'),
    ] = 8080,
    directory: Annotated[
        Optional[Path],
        typer.Option(
            '--directory',
            '-d',
            help='Directory to serve (default: chunking.output_dir from config, or "chunks").',
        ),
    ] = None,
    config: Annotated[
        Optional[Path],
        typer.Option(
            '--config',
            '-c',
            help='Path to a TOML configuration file (default: opm.toml in the current directory).',
        ),
    ] = None,
) -> None:
    """Start a local HTTP server rooted at the chunks output directory."""
    cfg = load_project_config(config)
    if directory is not None:
        root = directory.resolve()
    elif cfg.chunking:
        root = (Path.cwd() / cfg.chunking.output_dir).resolve()
    else:
        root = (Path.cwd() / 'chunks').resolve()

    _serve_directory(root, port)


def main(argv: list[str] | None = None) -> int:
    """Programmatic entry (``argv`` is like ``sys.argv[1:]`` when invoking the installed script)."""
    cmd = get_command(app)
    try:
        cmd.main(args=argv, prog_name='opm', standalone_mode=False)
    except NoArgsIsHelpError:
        # With ``standalone_mode=False``, Click does not turn this into exit 0 (Typer ``no_args_is_help``).
        return 0
    except UsageError as e:
        # Missing required args, bad option values, etc. (``standalone_mode=False`` skips Click's handler).
        e.show()
        return e.exit_code
    except SystemExit as e:
        code = e.code
        if isinstance(code, int):
            return code
        return 1 if code else 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
