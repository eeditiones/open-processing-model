<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: CC0-1.0
-->

# Alfred Escher letters

An example `opm` project for a letter edition with two readings of each letter,
after the reading view of the
[Digitale Briefedition Alfred Escher](https://www.briefedition.alfred-escher.ch/briefe/):

- the **edited text** runs on as prose, with popovers on names and
  abbreviations and the letter's people and places in a register beside it;
- the **diplomatic text** keeps the manuscript's lines, alignment, additions
  (⌜ ⌝), deletions and hyphens, with the facsimile beside it. Hovering over a
  line shows that line's crop of the page above it and moves the viewer to it.

Five consecutive letters of the edition ship here (B0095–B0099, June to
September 1831): one from Alfred Escher to Johann Jakob Horner, then four to
his teacher Heinrich Schweizer, an unbroken run of their correspondence, so
both rows of the letter navigation have somewhere to go. The rest of the edition, some 5,000 letters,
is in the [edition's repository](https://github.com/stazh/briefedition-escher).

`odd/escher.odd` is the edition's own processing model, ported to opm. It
inherits the packaged `teipublisher` model (`schemaSpec/@source="teipublisher.odd"`).

<!-- opm:repo-only -->
The commands below call `opm` directly, as an installed copy would. From a clone
it lives in the project venv, so either prefix them with `uv run`, activate the
venv (`source .venv/bin/activate`), or put the working tree on your `PATH` once
with `uv tool install --editable .`. Either way `opm` loads this `opm.toml`
automatically.

```bash
cd examples/escher
```
<!-- /opm:repo-only -->

## Chunk and preview

```bash
opm chunk data/letters --force --preview
```

Each letter gets two pages, one per reading: the edited text at
`chunks/B0096/edited/index.html` and the diplomatic text at
`chunks/B0096/diplomatic/index.html`, with a letter list at
`chunks/index.html`. Serve them (`opm serve`) rather than opening the files:
the facsimile comes from the edition's IIIF server, and the page loads the
TEI Publisher web components from a CDN.

The letters are addressed by their number in the edition, `B0096`, as at
`briefedition.alfred-escher.ch/briefe/B0096`, not by their file name. The
files and their `xml:id` say `K_0096`; `[[chunking]]` derives the directory from
that, adds the reading as a directory inside it (a `/` in the name nests it)
and puts the page at its `index.html`:

```toml
document_name = "'B' || substring-after(/TEI/@xml:id, 'K_') || '/edited'"
file_pattern = "index.html"
```

## Two readings, two runs

Each reading is rendered by a chunking run of its own, over the same files.
Both use the same ODD and the same template; the diplomatic run passes one
parameter more:

```toml
[[chunking]]
name = "edited"
document_name = "'B' || substring-after(/TEI/@xml:id, 'K_') || '/edited'"
context = { features = { iiif = { enabled = false } } }

[[chunking]]
name = "diplomatic"
document_name = "'B' || substring-after(/TEI/@xml:id, 'K_') || '/diplomatic'"
parameters = { view = "diplomatic" }
listed = false
context = { features = { register = { enabled = false } } }
```

The ODD's models test that parameter where the readings differ. In the
diplomatic reading, `del` is struck through, `add` is set in ⌜ ⌝, `metamark`,
hyphens and underlining stay, and `lb` keeps the line ends. Everywhere else,
the edited reading leaves deletions and metamarks out, runs the lines on and
turns underlining into italics. Names and abbreviations open popovers only in
the edited reading.

The other settings of the diplomatic run:

- `listed = false` keeps the diplomatic pages out of the letter list, where the
  edited reading stands for the letter.
- `context` switches a profile off for one run: the edited reading shows the
  register beside the text, the diplomatic one the facsimile.

The **Edierter Text / Diplomatischer Text** links in the toolbar
(`templates/letter.html.tpl`) lead from one page to the other. The template
knows which reading it renders from `$context?parameters?view`.

One deliberate difference from the edition: its edited text hides additions
along with deletions. Here the edited text keeps them (unmarked), since an
addition is the writer's text.

## Lines and the facsimile

Each letter describes its page images in a TEI `<facsimile>` section: a
`<surface>` per page holding its `<graphic>`, and a `<zone>` for each line of the
manuscript, the rectangle where it sits on the image. The text points into it
with `@facs`: every `pb` to its surface, every `lb` to its zone.

```xml
<facsimile>
  <surface xml:id="s1" n="1" ulx="0" uly="0" lrx="1183" lry="1440">
    <graphic url="K_0097_1r_crop.jpg" width="1183px" height="1440px"/>
    <zone xml:id="z-p1-l1" ulx="563" uly="21" lrx="1135" lry="226"/>
    …
</facsimile>
<text><front>
  <pb n="1" facs="#s1"/>
  …<lb xml:id="p1-l1" facs="#z-p1-l1"/>
```

`pb` marks where a page begins, so the first page has one too; it shows no page
bar or number. The ODD follows the pointers with plain XPath
(`id(substring-after(@facs, '#'))`). In the diplomatic reading each `pb` emits a
`<pb-facs-link>` that registers its page image with `<pb-facsimile>`, and each
`lb` becomes `<br class="lb" data-image data-coords>`, the line's image and its
zone as `ulx,uly,lrx,lry`. The `<facsimile>` section itself is not shown.

A few zones (`…-i1`) mark marginal insertions; no `lb` points to them.

On the diplomatic page, `templates/escher.js` then wraps each line in a
`<span class="line">`. Hovering over a line asks the IIIF server for just that region
(`…/escher!<image>/<x,y,w,h>/full/0/default.jpg`) and shows it above the line.
It also emits `pb-show-annotation`, so the viewer turns to the page and frames
the line.

Two things the viewer needs, both in the templates:

- `cors="Anonymous"` on `<pb-facsimile>`: the tiles come from another origin.
- OpenSeadragon's canvas drawer rather than its default WebGL one. With WebGL,
  the viewer can stay blank in Chrome without any error. pb-facsimile has no
  option for it, so `escher.js` sets the default before the viewer is created.

## Profiles

Three of the page's parts come from profiles, switched on in `opm.toml`:

```toml
[project]
profiles = ["edition-navigation", "registers", "iiif"]
```

- `edition-navigation` adds the two rows of links above the letter: the
  edition's own order, and the letters between the same correspondents. As in
  the serafin example, the ODD turns `correspContext` into a hidden `<nav>`
  whose `data-*` attributes name the neighbouring letters. These are the
  edition's letter numbers (`B0097`), which are also the names of the letters'
  folders, so the link is `../../B0097/edited/`, or `../../B0097/diplomatic/`
  from a diplomatic page: each reading links to the same reading of its
  neighbours. A neighbour is linked only if it was chunked in the same
  run, so at the ends of this five-letter sample the links are greyed out. `[context.features.edition-navigation]` gives the labels in
  German.
- `registers` puts the register into the left column of the edited reading,
  under the heading "Kontexte" (`[context.features.register]`). The ODD's own
  `register` mode decides what it lists.
- `iiif` shows the facsimile in the right column of the diplomatic reading
  with `<pb-facsimile>`, which loads single page images from the edition's
  IIIF server (`[context.features.iiif]`).

## Chronology

`data/events.xml` lists more than 6,000 events of Escher's life, each with a
date, a title, often a description and the sources. They are rendered as one
extra page, `chunks/chronologie.html`, linked from the menu. It is a
`[[pages]]` entry, so it gets a fixed address instead of a document folder:

```toml
[[pages]]
path = "chronologie.html"
source = "data/events.xml"
xpath = "//listEvent"
odd = "odd/events.odd"
template = "templates/chronology.html.tpl"
context = { page_title = "Chronologie" }
```

The events have nothing in common with the letters, so they get a small ODD
of their own, `odd/events.odd`. It sorts the events by date and renders each
one as a list item marked with its year. The page template groups the items
by year. Above them, a timeline shows one bar per year, as tall as the
year's number of events: a bar jumps to its year, and the year being read is
highlighted. The edition's
internal remarks (`bibl/note`) are left out.

## Print: Typst and LaTeX

```bash
opm transform data/letters/K_0097.xml -t typst -o letter.pdf
opm transform data/letters/K_0097.xml -t latex -o letter.pdf
```

Both print the edited reading, as its web page shows it: running
text, deletions and metamarks left out, underlining in italics. The layout of
the manuscript stays: the dateline and signature to the right, opener and
closer aligned as written, the postscript set apart. The transcriber's remarks
(`note type="transcript"`: "verschnörkelt", "am linken Seitenrand:"), which the
web page leaves out, stand in the margin beside their line, together with the
page of the letter where it turns (`[2]`, with a bar in the text). A remark
on where an addition was written ("am linken Seitenrand:") would be lost on
its own once the insertion marks are gone, so the addition is set in ⸢ ⸣ and
the remark names its first and last word: "⸢da … aufzuhalten.⸣ am linken
Seitenrand". The
commentary is set as footnotes. The title, letter number, shelfmark and
keywords head the first page.

What is printed is decided by the ODD: the `output="plain"` models, which
Typst and LaTeX share, and a few `output="typst"` and `output="latex"` ones.
How it looks is decided by the templates set in `[transform.typst]` and
`[transform.latex]`. `templates/letter.typ.tpl` styles the classes the models
leave (`para`, `right`, `dateline`, …) through `opm-css-fns`;
`templates/letter.tex.tpl` defines the environments the LaTeX models write
(`pararight`, `dateline`, `postscript`, …) and `\letterpage`. Both use EB
Garamond when it is installed.

## Project layout

- `odd/escher.odd` — processing model (plus `escher.css`)
- `odd/events.odd` — processing model of the chronology
- `templates/chronology.html.tpl` — the chronology page, grouped by year
- `templates/letter.html.tpl` — a letter: head and text, for both readings
- `templates/letter.css` — the diplomatic lines, the look of the navigation, register and facsimile column, and the chronology
- `templates/opm-theme-paper.css` — the "paper" theme, shared with the monograph example
- `templates/escher.js` — lines and hover snippet (diplomatic), register highlighting (edited)
- `templates/letter.typ.tpl` — a letter in print, with Typst
- `templates/letter.tex.tpl` — the same with LuaLaTeX
- `opm.toml` — IIIF base URL, the two chunking runs and their fragments
- `data/letters/` — five letters, each with its `<facsimile>`
- `data/events.xml` — the chronology

## Licence

The project furniture here — stylesheets, templates and `opm.toml` — is released
by e-editiones under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/);
`opm init --example` copies it into your own project with no strings attached.

Two files are the exception. `odd/escher.odd` (with `odd/escher.css`) and
`templates/escher.js` are ported from the Escher edition's TEI Publisher app,
copyright 2021–2026 eXistSolutions GmbH. eXistSolutions has relicensed them from
GPL-3.0 to the licence of the letters,
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as the ODD's
`teiHeader` and the script's header state.

The documents under `data/` are not covered by the CC0 dedication. The letters
(with the line coordinates from the edition's facsimile mapping tables) and the
chronology are published by the Alfred Escher-Stiftung, Zürich, under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); cite them as:
Jung Joseph (Hrsg.), Digitale Briefedition Alfred Escher, Relaunch Januar 2022,
Zürich. The facsimiles are served by the edition and are not part of this
project.
