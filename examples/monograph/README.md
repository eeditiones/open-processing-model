<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: CC0-1.0
-->

# Monograph

An example `opm` project for a critical edition of a book: the first chapter of
Karl Barth's *Der Römerbrief* (1922) from the
[Digitale Karl Barth-Gesamtausgabe](https://kbga.karl-barth.ch/texts/47009).

It shows the features a scholarly reading text typically needs: original page
numbers in the margin, two series of notes, lemma ranges, and a breadcrumb
trail through chapters and sections.

`odd/monograph.odd` inherits the packaged `teipublisher` model
(`schemaSpec/@source="teipublisher.odd"`) and overrides a few elements.

<!-- opm:repo-only -->
The commands below call `opm` directly, as an installed copy would. From a clone
it lives in the project venv, so either prefix them with `uv run`, activate the
venv (`source .venv/bin/activate`), or put the working tree on your `PATH` once
with `uv tool install --editable .`. Either way `opm` loads this `opm.toml`
automatically.

```bash
cd examples/monograph
```
<!-- /opm:repo-only -->

## Chunk and preview

```bash
opm chunk data/47009.xml --force --preview
```

`[chunking]` splits at `depth = 2`. The chapter opening (title, heading, and
first section) sits in the chapter `div` before its first child `div`, so it
becomes a page of its own ahead of the sections that follow.

## Print

```bash
opm transform data/47009.xml -t print -o print.html
prince print.html -o print.pdf
```

`templates/print.html.tpl` and `templates/print.css` set the text as a book
page in the design of the Typst output: A5, running head and folio, the
original page numbers in the right margin, footnotes at the foot of the page.
Unlike Typst, CSS cannot move the apparatus in front of the commentary, so each
page lists its notes in the order of their callouts.

## LaTeX

```bash
opm transform data/47009.xml -t latex -o book.pdf
```

`templates/book.tex.tpl` sets the volume the way the Theologischer Verlag
Zürich prints the Gesamtausgabe, after the template of the Karl Barth project's
own opm setup: a 150 × 225 mm book in EB Garamond with old-style figures, a
title page and contents, the work's title on a half-title page, centred heads
(chapter number over the chapter title in spaced capitals, section, pericope),
and the page numbers of the Gesamtausgabe in the outer margin with a | in the
text. The notes are two footnote series, each an apparatus of its own: the
text-critical notes (a, b …, a note on a range of text labelled a–a) above the
editors' commentary (1, 2 …). The `output="latex"` models in `odd/monograph.odd`
write the commands the template defines (`\kbchapter`, `\kbnoteT`, `\kbpb` …).

The template needs EB Garamond (https://github.com/octaviopardo/EBGaramond12,
`fonts/otf`) and falls back to Latin Modern without it. The note series use
`bigfoot`, which opm's default LaTeX template needs as well
(`tlmgr install bigfoot ncctools` if it is missing).

## What the ODD adds

- **Original pagination.** `<pb ed="pga">` marks a page of the printed
  Gesamtausgabe. A `|` appears where the page turns (inside the word when
  `@break="no"`; omitted for `@rend="noPipe"`). The page number from `@xml:id`
  (`p047` → „S. 47“) sits in the right margin. Breaks of other editions
  (`@ed="A"`) are omitted.
- **Two note series.** Lettered notes (`@type="textcritical"`) are the
  text-critical apparatus; numbered ones are the commentary.
  `[transform] footnote_order` in `opm.toml` is set to
  `labelled_first`, so each page lists the lettered notes first. Notes with
  their own `@n` get `data-n`, which `monograph.css` uses to style the
  apparatus. See the [Footnotes](../../docs/guide/footnotes.md) guide.
- **Lemma ranges.** A text-critical note sits at the end of the passage it
  comments on; `<anchor type="note"/>` marks where that passage begins. The
  ODD writes the markers: the `anchor` model shows `a-` at the start, the
  `note` model shows `-a` at the end, and on the web and in EPUB, Typst, print
  and Word the footnote is listed as `a-a`.
- **Headings.** `<head type="sub">` (the Bible passage under a section title)
  is set smaller and closer to the heading above.
- **Breadcrumbs.** Each page shows the work, chapter, and current section.
  The `div` and `head` models answer `mode='breadcrumb'` with those titles as
  plain text.
- **Contents.** The `toc` fragment lists the chapters, and under the
  current chapter its sections with their Bible passages. Each entry links to
  the `xml:id` of its `div`, which opm resolves to the page holding it.
- **Highlights.** `<hi rend="bold">` — Barth's translation of the letter — is
  set in a light semibold.

## Project layout

| Path | Role |
| --- | --- |
| `odd/monograph.odd` | Processing model |
| `templates/monograph.html.tpl` | Page shell (text-size buttons in the menu bar, contents, page turns) |
| `templates/opm-theme-paper.css` | The "paper" theme: paper, type, layout, handed to opm's design tokens |
| `templates/monograph.css` | TEI-specific styles: headings, notes, page breaks |
| `templates/book.typ.tpl` | Typst/PDF output in the same design |
| `templates/book.tex.tpl` | LaTeX/PDF output in the design of the printed Gesamtausgabe |
| `templates/print.html.tpl`, `templates/print.css` | Print (paged media) output in the same design |
| `templates/epub.css` | EPUB output in the same design |
| `templates/default.docx` | DOCX output |
| `opm.toml` | ODD, assets, chunking and fragments |
| `data/47009.xml` | Sample TEI |

The templates (`.tpl`) are written in the template language of TEI Publisher
(jinks), with XPath expressions. See the guide's page on jinks templates.

## Licence

The stylesheets, templates and `opm.toml` are released by e-editiones under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/); `opm init --example`
copies them into your own project with no strings attached.

The ODD under `odd/` inherits from TEI Publisher's `teipublisher.odd`, which is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), copyright 2017–2026
e-editiones and individual contributors, as its own `teiHeader` states.

`data/47009.xml` is not covered by that dedication. It comes from the Digitale
Karl Barth-Gesamtausgabe, published by the Karl Barth-Archiv, Basel, under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); see its
`teiHeader` for the full citation.
