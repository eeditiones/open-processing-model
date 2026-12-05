<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: CC0-1.0
-->

# JATS journal article

An example `opm` project for JATS (Journal Article Tag Suite) articles, the
vocabulary scholarly journals publish in. It contains two real articles with
front matter, footnotes and a reference list:

- Elisa Bastianello, “Digital Editions at Bibliotheca Hertziana”, *Journal of
  Art Historiography* 27 (2022),
  [10.48352/uobxjah.00004200](https://doi.org/10.48352/uobxjah.00004200),
  CC BY-NC 4.0.
- Magdalena Turska, James Cummings and Sebastian Rahtz, “Challenging the Myth
  of Presentation in Digital Editions”, *Journal of the Text Encoding
  Initiative* 9 (2016), [10.4000/jtei.1453](https://doi.org/10.4000/jtei.1453),
  CC BY 4.0. Converted to JATS from the journal's TEI source; the author
  biographies are shortened.

It shows what the packaged `jats.odd` does for a journal article:
front-matter apparatus (affiliations, ORCID, DOI, licence), a static table of
contents, and a chunked reading surface.

<!-- opm:repo-only -->
The commands below call `opm` directly, as an installed copy would. From a clone
it lives in the project venv, so either prefix them with `uv run`, activate the
venv (`source .venv/bin/activate`), or put the working tree on your `PATH` once
with `uv tool install --editable .`. Either way `opm` loads this `opm.toml`
automatically.

```bash
cd examples/jats
```
<!-- /opm:repo-only -->

## Transform

```bash
opm transform data/article/hertziana-digital-editions.xml --preview
opm transform data/article/hertziana-digital-editions.xml -t print --preview
opm transform data/article/hertziana-digital-editions.xml -t typst -o /tmp/article.typ
opm transform data/article/hertziana-digital-editions.xml -t epub -o /tmp/article.epub
opm transform data/article/hertziana-digital-editions.xml -t latex -o /tmp/article.pdf
```

EPUB needs no configuration here: `jats_sec_chunks` supplies the chapters, so
front matter, body and references become three EPUB sections plus a nav TOC.

Typst goes through [`arkheion`](https://typst.app/universe/package/arkheion), an
arXiv-preprint layout: rules above and below the title, authors with ORCID
badges, a centred abstract, and the body starting on page one. The book templates
opm ships (`book.typ.tpl`, `docbook.typ.tpl`) open with a title page and a table of
contents — right for a monograph, wrong for a fifteen-page article.

LaTeX (`-t latex`) gets the same arXiv-preprint look from
`templates/article.tex.tpl`, built on KOMA-Script with nothing beyond TeX Live
basic: the title between two rules, each author with an ORCID badge,
affiliation and e-mail, the citation line with the DOI, a centred abstract, a
running head from page two and the licence in the foot of page one. The
front matter reaches it the way it reaches Typst: the packaged `jats.odd` has an
`output="latex"` copy of every Typst metadata model, so nothing of it prints in
the flow.

## Print

`-t print` reads the same article, but the packaged print template is a bare
`<body>` — no typography at all. `[transform.print]` points it at
`templates/print.html.tpl`, which includes `opm-theme-journal.css` before its own
`print.css`: the paged view keeps the reading view's tokens, title block,
byline, abstract and reference list, and only drops what the web template added
(sticky masthead, TOC rail, web components).

Footnotes are the one place the two views necessarily differ.
`PrintOutputFunctions` leaves a note inline where its marker stands, so a
paged-media engine can `float: footnote` it (the packaged `jats.css` does, under
`@media print`). No browser implements that float, so `print.css` numbers the
notes with CSS counters on screen and floats them into a margin column beside
the text — bracketed inline below 60rem, where there is no margin to float
into. Printing from the browser falls back to inline notes; run Prince or
Paged.js over the same file for footnotes set at the foot of the page.

## Chunk and preview

`opm.navigation.jats_sec_chunks` splits at `sec`, and — unlike the TEI and
DocBook selectors — keeps `front` and `back` as chunks of their own. A journal
article holds its apparatus outside `body`, so without that the title, authors,
abstract and reference list would simply be dropped.

```bash
opm chunk data/article/hertziana-digital-editions.xml --force --preview
```

Three pages: front matter, `Content`, references.

Cross-chunk links survive the split: `<xref ref-type="bibr">` in a footnote on
page two comes out as `003.html#eb_Q5LGNTJI`, because `opm chunk` resolves every
`#id` (and every `pb-link`) against the chunk that owns the target.

## The ODD

`odd/custom.odd` inherits the packaged `jats.odd` and changes nothing yet; add
your own `elementSpec` overrides there. Everything this article needs is in the
packaged ODD, each part marked with a `<desc>`:

- **TOC entries for front and back.** `opm.navigation.jats_sec_chunks` makes
  `front` and `back` chunks of their own, so the static TOC lists
  `front | body/sec | back`. Neither carries an `@id`, so they anchor on
  the first descendant that has one, and are left out if there is none. The `pb-link` these emit is rewritten by
  `opm chunk` into a plain anchor pointing at the owning chunk file.
- **Front-matter apparatus.** The `article-meta` sequence renders title, byline,
  `aff`, a citation line (volume, article number, DOI), the abstract and
  `permissions`, and the byline keeps the ORCID and e-mail of each `contrib`.
- **A front-matter block for paged media.** `jats.css` puts `.frontmatter` on
  its own `@page Title`. An `output="opm-print"` model on `front` wraps it in a
  block, so the title page rule applies without changing the web or EPUB markup.
- **Title-block metadata** for Typst and LaTeX: `journal`, `volume`,
  `elocation`, `date`, `doi`, `license`, plus one `author_records` entry per
  contributor holding name, e-mail, affiliation and ORCID pipe-joined, which
  `templates/article.typ.tpl` and `templates/article.tex.tpl` split apart.
  `authors` stays a plain name so the book templates keep working.

## Layout

- `odd/custom.odd` — project ODD, inheriting the packaged `jats.odd`
- `templates/journal.html.tpl` + `opm-theme-journal.css` — journal reading surface:
  sticky masthead, sticky TOC rail, one measure, footnote apparatus. Both are
  byte-identical to what `opm init --vocabulary jats` now writes, which sets
  this template as the project's `[transform.web] template`; the masthead and rail
  appear here because this project declares the `journal` and `toc` fragments
- `templates/print.html.tpl` + `print.css` — paged template for `-t print`: the
  same article surface, margin notes instead of a masthead and rail
- `templates/article.typ.tpl` — arkheion journal template for `-t typst`
- `templates/article.tex.tpl` — the same title block in LaTeX for `-t latex`
- `opm.toml` — `jats_sec_chunks`, title/journal/toc fragments
- `data/article/` — the source article

## Licence

The project furniture here — stylesheets, templates, `opm.toml`, extension and helper
scripts — is released by e-editiones under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/); `opm init --example` copies
it into your own project with no strings attached.

`odd/custom.odd` is CC0 as well, but it inherits from the packaged `jats.odd`, which
comes from TEI Publisher and is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
copyright 2017–2026 e-editiones and individual contributors, building on TEI Consortium
material that is itself CC BY 3.0 / BSD-2-Clause. A transform module compiled from it
therefore incorporates CC BY-licensed processing models, which asks only that you credit
those it names.

The documents under `data/` are not covered by that dedication. They are source texts with
their own provenance and rights, noted above.
