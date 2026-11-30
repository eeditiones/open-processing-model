# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""List the LaTeX commands the default LaTeX template defines.

The ODD's renditions become macros named after the element they style
(``\\persName``). A name LaTeX or one of the template's packages already uses
(``\\th``, ``\\div``, ``\\underline``) would clash, so
[`opm.odd_compiler.latex_generator`][opm.odd_compiler.latex_generator] gives
those a ``tei`` prefix. This script asks LuaLaTeX which names are taken: it
loads the preamble of ``default_document.tex.tpl`` with the KOMA-Script book
class (a superset of the article class) and writes every defined command
whose name is letters only to ``src/opm/resources/latex_names.txt``.

Run it again after changing the packages ``opm_latex_defaults.tex`` loads::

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

_DOCUMENT = r"""\documentclass[11pt]{scrbook}
\input{opm_latex_defaults.tex}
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
  local f = io.open('names.txt', 'w')
  f:write(table.concat(names, '\string\n'), '\string\n')
  f:close()
}
\end{document}
"""


def main() -> int:
    lualatex = shutil.which('lualatex')
    if lualatex is None:
        print('lualatex is not on PATH', file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix='opm-latex-names-') as tmp:
        work = Path(tmp)
        shutil.copy(TEMPLATES / 'opm_latex_defaults.tex', work)
        (work / 'names.tex').write_text(_DOCUMENT, encoding='utf-8')
        result = subprocess.run(
            [lualatex, '-interaction=nonstopmode', '-halt-on-error', 'names.tex'],
            cwd=work, stdout=subprocess.DEVNULL, check=False,
        )
        if result.returncode != 0:
            print((work / 'names.log').read_text(errors='replace')[-3000:], file=sys.stderr)
            return result.returncode
        OUTPUT.write_text((work / 'names.txt').read_text(encoding='utf-8'), encoding='utf-8')
    count = len(OUTPUT.read_text(encoding='utf-8').split())
    print(f'Wrote {count} names to {OUTPUT.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
