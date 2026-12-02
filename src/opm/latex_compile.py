# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Compile LaTeX output to PDF with ``lualatex``, ``xelatex`` or ``tectonic``.

``opm transform -t latex`` compiles for a ``.pdf`` output file or ``--preview``,
with the engine from ``[transform.latex] engine``. From Python, pass the LaTeX
output of ``transform_file()`` to [`compile_pdf`][opm.latex_compile.compile_pdf].

The source is written to a temporary directory and compiled there. A TeX
engine such as ``lualatex`` runs until the auxiliary files stop changing (at
least twice, at most four times), so cross-references, footnote series and the
page numbers in a table of contents that is itself several pages long settle;
``tectonic`` reruns by itself as often as needed. Files the source
names by a relative path, images in particular, are looked up in *root*, the
source document's directory: through ``TEXINPUTS`` for a TeX engine, through
``-Z search-path`` for ``tectonic``. When the build fails, the error from the
LaTeX log goes to stderr.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

#: How many lines of the log to show when the build fails.
_LOG_TAIL = 15

#: Runs per build with a TeX engine: the second resolves references and labelled notes.
_RUNS = 2
#: Runs at most, when the auxiliary files keep changing.
_MAX_RUNS = 4
#: The files whose change calls for another run.
_AUX_SUFFIXES = ('.aux', '.toc')

#: Tried in this order when no engine is configured.
DEFAULT_ENGINES = ('lualatex', 'tectonic')

_INSTALL_HINT = (
    'Install a TeX distribution, e.g. BasicTeX on macOS '
    '(brew install --cask basictex, then sudo tlmgr install bigfoot ncctools) or TeX Live, '
    'or Tectonic (brew install tectonic), '
    'or write the LaTeX source instead (an output file ending in .tex).'
)


class LatexError(ValueError):
    """``lualatex`` failed; the error from its log has been printed to stderr."""


def latex_available(engine: str | None = None) -> bool:
    """Whether *engine*, or one of the default engines, is installed."""
    return _find(engine) is not None


def latex_executable(engine: str | None = None) -> str:
    """The path of *engine*; ``FileNotFoundError`` when it is not installed.

    *engine* is a command name on ``PATH`` (``lualatex``, ``xelatex``,
    ``tectonic``) or a path to one. Without it, the first of
    [`DEFAULT_ENGINES`][opm.latex_compile.DEFAULT_ENGINES] that is installed.
    """
    executable = _find(engine)
    if executable is None:
        wanted = engine or ' or '.join(DEFAULT_ENGINES)
        raise FileNotFoundError(f'PDF output needs the {wanted} command. {_INSTALL_HINT}')
    return executable


def _find(engine: str | None) -> str | None:
    if engine:
        return shutil.which(engine)
    return next((found for name in DEFAULT_ENGINES if (found := shutil.which(name))), None)


def _is_tectonic(executable: str) -> bool:
    return Path(executable).stem.lower() == 'tectonic'


def compile_pdf(
    source: str,
    *,
    root: Path,
    open_viewer: bool = False,
    engine: str | None = None,
) -> bytes:
    """Compile LaTeX *source* to PDF and return the PDF.

    *root* is the directory relative paths in *source* resolve against. With
    *open_viewer*, the PDF is kept in a temporary file and opened in the
    default PDF viewer. *engine* is as for
    [`latex_executable`][opm.latex_compile.latex_executable].
    """
    executable = latex_executable(engine)
    root = root.resolve()
    with tempfile.TemporaryDirectory(prefix='opm-latex-') as tmp:
        work = Path(tmp)
        (work / 'document.tex').write_text(source, encoding='utf-8')
        env = dict(os.environ)
        if _is_tectonic(executable):
            command = [
                executable, '-X', 'compile', '--keep-logs',
                '-Z', f'search-path={root}', 'document.tex',
            ]
            runs = 1
        else:
            # A trailing separator keeps TeX's own search path after ours.
            env['TEXINPUTS'] = f'{root}{os.pathsep}{env.get("TEXINPUTS", "")}'
            command = [
                executable, '-interaction=nonstopmode', '-halt-on-error',
                '-file-line-error', 'document.tex',
            ]
            runs = _RUNS
        previous = None
        for run in range(1, _MAX_RUNS + 1 if runs > 1 else 2):
            result = subprocess.run(
                command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, errors='replace', check=False,
            )
            if result.returncode != 0:
                if not _report_log(work / 'document.log'):
                    # No log: the engine failed before LaTeX ran (Tectonic
                    # fetching its packages, say), so show its own output.
                    output = (result.stderr or result.stdout).strip().splitlines()
                    print('\n'.join(output[-_LOG_TAIL:]), file=sys.stderr)
                raise LatexError(
                    f'{Path(executable).name} failed with exit status {result.returncode}; '
                    'see its error above.',
                )
            if runs == 1:
                break
            current = _aux_state(work)
            if run >= runs and current == previous:
                break
            previous = current
        pdf = (work / 'document.pdf').read_bytes()
    if open_viewer:
        _open(pdf)
    return pdf


def _aux_state(work: Path) -> tuple[bytes, ...]:
    """The auxiliary files of the build, to tell whether another run would change the PDF."""
    return tuple(
        (work / f'document{suffix}').read_bytes() if (work / f'document{suffix}').is_file() else b''
        for suffix in _AUX_SUFFIXES
    )


#: The first line of a LaTeX error: ``! …`` or, with ``-file-line-error``, ``file:12: …``.
_ERROR_RE = re.compile(r'^(!|\S+:\d+: )')


def _report_log(log: Path) -> bool:
    """Print the log from its first error on, or its last lines when none is marked.

    ``False`` when there is no log.
    """
    if not log.is_file():
        return False
    lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
    start = next((i for i, line in enumerate(lines) if _ERROR_RE.match(line)), None)
    shown = lines[start:start + _LOG_TAIL] if start is not None else lines[-_LOG_TAIL:]
    print('\n'.join(shown), file=sys.stderr)
    return True


def _open(pdf: bytes) -> None:
    import click  # noqa: PLC0415

    with tempfile.NamedTemporaryFile(suffix='.pdf', prefix='opm-preview-', delete=False) as handle:
        handle.write(pdf)
        path = handle.name
    click.launch(path)
