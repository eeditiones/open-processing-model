<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: CC0-1.0
-->

# Serafin letters

An example `opm` project for the 15th-century correspondence of Mikołaj Serafin:
parallel Latin source and Polish translation, with people/place registers.

The tree is self-contained. `odd/serafin.odd` inherits the packaged
`teipublisher` model (`schemaSpec/@source="teipublisher.odd"`). Two letters and
the full registers ship here; the rest of the corpus lives in the [TEI Publisher
jinks profile](https://github.com/eeditiones/jinks/tree/main/profiles/serafin/data/letters).

<!-- opm:repo-only -->
The commands below call `opm` directly, as an installed copy would. From a clone
it lives in the project venv, so either prefix them with `uv run`, activate the
venv (`source .venv/bin/activate`), or put the working tree on your `PATH` once
with `uv tool install --editable .`. Either way `opm` loads this `opm.toml`
automatically.

```bash
cd examples/serafin
```
<!-- /opm:repo-only -->

## Transform

```bash
opm transform data/letters/serafin01.xml -t typst -o letter.pdf
opm transform data/letters/serafin01.xml -t epub -o letter.epub
opm transform data/letters/serafin01.xml -t latex -o letter.pdf
```

Styling was optimized for chunked HTML and other output formats. For preview in the browser,
use `chunk` instead of `transform`.

## Chunk and preview

Each letter is one TEI document. Chunking splits the source text, then fills
translation, letter head, breadcrumbs, and register fragments:

```bash
opm chunk data/letters/serafin01.xml --force --preview
```

Pages go to `chunks/<file>/`, with the stylesheets, assets and an `index.html`
shared at `chunks/`. Or chunk both sample letters at once:

```bash
opm chunk data/letters --force --preview
```

## Parallel text in print

`opm transform -t typst` sets the Latin transcription and the Polish translation
side by side, aligned segment by segment:

```bash
opm transform data/letters/serafin01.xml -t typst -o letter.typ && typst compile letter.typ
```

The alignment is the encoding's: every translation `<seg>` carries
`@corresp="#<id>"` pointing at its source `<seg>`, so `odd/serafin.odd` looks the
counterpart up and emits the pair as one row of a two-column grid. The
translation `<text>` is then omitted, or it would print again underneath.

## Parallel text in LaTeX

`opm transform -t latex` produces the same parallel layout with
[reledmac](https://ctan.org/pkg/reledmac) and
[reledpar](https://ctan.org/pkg/reledpar): line numbers on both sides, the
lettered text-critical notes in an apparatus keyed to the line, the commentary
as numbered footnotes.

```bash
opm transform data/letters/serafin01.xml -t latex -o letter.pdf
```

Each `<seg>` becomes one `\pstart … \pend`, and every source `<seg>` is paired
with the translation `<seg>` pointing at it, so reledpar keeps the pairs side by
side. The `output="latex"` models in `odd/serafin.odd` write that markup;
`templates/letter.tex.tpl`, set in `[transform.latex]`, loads the packages.
opm's default LaTeX template does not load reledmac, so the two belong together.

The template needs these LaTeX packages, besides what opm's own LaTeX output
uses: `reledmac`, `reledpar`, `xargs`, `xstring`, `luavlna`, which
polyglossia loads for Polish under LuaLaTeX, and `hyphen-latin`, the Latin
hyphenation patterns. A full TeX Live has them all; TeX Live basic (BasicTeX)
has none:

```bash
sudo tlmgr install reledmac reledpar xargs xstring luavlna hyphen-latin
```

Without the Latin patterns the PDF still builds, but the narrow Latin column
cannot hyphenate and its spacing gets loose.

Or let [Tectonic](https://tectonic-typesetting.github.io/), which fetches
missing packages itself, typeset the PDF:

```toml
[transform.latex]
engine = "tectonic"
```

## Parallel text in an EPUB

Nothing can stand beside anything in a reflowing book, so the EPUB sets the two
texts one after the other, a chapter each.

```bash
opm transform data/letters/serafin01.xml -t epub -o letter.epub
```

`[chunking]` selects only the source: the reading view fills the translation
from a fragment, into a second panel. An EPUB has neither, so
`[transform.epub] xpath = "//text[@type]"` selects both `<text>` elements
instead — which is also what brings them within reach of the `output="epub"`
models in `odd/serafin.odd`, whose headings name the chapters and, through them,
the table of contents.

## Gaps in print

`<gap/>` follows the [Leiden conventions](https://en.wikipedia.org/wiki/Leiden_Conventions)
in Typst output, the standard sigla for lacunae in a critical edition:

| Source | Print |
| --- | --- |
| `<gap quantity="4" unit="chars"/>` | `[....]` — one dot per lost character |
| `<gap quantity="12" unit="chars"/>` | `[c. 12]` — the count, once dots stop being countable |
| `<gap quantity="3" unit="words"/>` | `[- - -]` — dashes mark an extent undetermined in characters |
| `<gap/>` | `[- - -]` |

## Profiles

The links to the neighbouring letters and the register beside the text come
from two profiles, switched on in `opm.toml`:

```toml
[project]
profiles = ["edition-navigation", "registers"]
```

The register shows people and places as two tabs. Each tab has a fragment of
its own (`register_people`, `register_places`), and
`[context.features.register] categories` lists them.

## Layout

- `odd/serafin.odd` — processing model (plus `serafin.css`)
- `templates/letter.html.tpl` — parallel panes for source and translation
- `templates/letter.typ.tpl` — parallel-text print edition (two aligned columns)
- `templates/letter.tex.tpl` — the same in LaTeX, with reledmac/reledpar
- `opm.toml` — collections, `$global:register-root`, chunk fragments
- `data/letters/` — sample TEI
- `data/registers/` — persons, places, organizations, works

## Licence

The project furniture here — stylesheets, templates, `opm.toml`, extension and helper
scripts — is released by e-editiones under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/); `opm init --example` copies
it into your own project with no strings attached.

The ODD under `odd/` is the exception: it comes from TEI Publisher and is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), copyright 2017–2026
e-editiones and individual contributors, building on TEI Consortium material that is itself
CC BY 3.0 / BSD-2-Clause, as its own `teiHeader` states. Reuse it as you like; CC BY asks
only that you keep that statement in the file and credit those it names.

The documents under `data/` are not covered by that dedication. They are source texts with
their own provenance and rights, noted above.
