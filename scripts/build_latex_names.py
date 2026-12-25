# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""List the LaTeX commands the default LaTeX template defines.

The ODD's renditions become macros named after the element they style
(``\\persName``). A name LaTeX or one of the template's packages already uses
(``\\th``, ``\\div``, ``\\underline``) would clash, so
[`opm.odd_compiler.latex_generator`][opm.odd_compiler.latex_generator] gives
those a ``tei`` prefix. This script asks LuaLaTeX which names are taken: it
loads the preamble of ``default_document.tex.tpl`` with each KOMA-Script class
the template can use (``scrartcl`` is the default, ``scrbook`` for books; their
defined commands differ, e.g. only ``scrartcl`` has ``abstract``) and writes
the union of every defined command whose name is letters only to
``src/opm/resources/latex_names.txt``. Each class is loaded twice, without and
with a tagged PDF (``opm_latex_metadata.tex``), since tagging loads packages of
its own (amsmath, so ``\\tag``) and swaps bigfoot for manyfoot.

Run it again after changing the packages ``opm_latex_notes.tex`` or
``opm_latex_base.tex`` load::

    uv run python scripts/build_latex_names.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / 'src' / 'opm' / 'resources' / 'templates'
OUTPUT = ROOT / 'src' / 'opm' / 'resources' / 'latex_names.txt'

_CLASSES = ('scrartcl', 'scrbook')

#: What ``opm_latex_metadata.tex`` writes for a tagged PDF.
_TAGGING = r'\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on}'

_DOCUMENT = r"""\documentclass[11pt]{scrartcl}
\input{opm_latex_notes.tex}
\input{opm_latex_base.tex}
\usepackage{polyglossia}
\setdefaultlanguage{english}
\begin{document}
\directlua{
  local names = {}
  for _, n in ipairs(tex.hashtokens()) do
    if n:match('^[a-zA-Z]+$') and token.is_defined(n) then
      names[\csstring\#names + 1] = n
    end
  end
  table.sort(names)
  local f = io.open('names.txt', 'a')
  f:write(table.concat(names, '\string\n'), '\string\n')
  f:close()
}
% A page: a tagged PDF without one stops the build.
x
\end{document}
"""


def main() -> int:
    lualatex = shutil.which('lualatex')
    if lualatex is None:
        print('lualatex is not on PATH', file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix='opm-latex-names-') as tmp:
        work = Path(tmp)
        for name in ('opm_latex_notes.tex', 'opm_latex_base.tex'):
            shutil.copy(TEMPLATES / name, work)
        (work / 'names.txt').write_text('', encoding='utf-8')
        for class_, tagged in [(c, t) for c in _CLASSES for t in (False, True)]:
            document = _DOCUMENT.replace('scrartcl', class_, 1)
            if tagged:
                document = f'{_TAGGING}\n{document}'
            (work / 'names.tex').write_text(document, encoding='utf-8')
            result = subprocess.run(
                [lualatex, '-interaction=nonstopmode', '-halt-on-error', 'names.tex'],
                cwd=work, stdout=subprocess.DEVNULL, check=False,
            )
            if result.returncode != 0:
                print((work / 'names.log').read_text(errors='replace')[-3000:], file=sys.stderr)
                return result.returncode
        names = sorted(set((work / 'names.txt').read_text(encoding='utf-8').split()))
        OUTPUT.write_text('\n'.join(names) + '\n', encoding='utf-8')
    count = len(OUTPUT.read_text(encoding='utf-8').split())
    print(f'Wrote {count} names to {OUTPUT.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
