<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- extend typst output mode to accept the same CSS properties as LaTeX: small capitals, underline, super- and subscript, and a font weight of 600; add `text-align`, `font-family:monospace`, `letter-spacing` and `text-transform`
- `Project.transform`, `transform_file` and `run_transform` accept an `images` list that the run fills with the image urls its `graphic` behaviours emit, as written in the output — each once, in order of first use. Callers that render the output themselves (a browser preview, say) can resolve the references without parsing it
- `opm iiif` writes a IIIF manifest of the page images for every document of a collection, in version 2 or 3 of the IIIF Presentation API (version 3 by default). The new `[iiif]` table names the image server and, as XPath expressions, the pages, images, labels and metadata. It replaces the script of the Shakespeare example
- `[[transform.odd_rules]]`: choose the ODD per document, by an XPath test on the document (`when`), a glob on its path (`path`), or both. `[[transform.<type>.odd_rules]]` does it for one output type; `opm transform`, `opm chunk` and `opm index` all follow the rules, and a `[[chunking]]` run may set `odd_rules` of its own
- LaTeX output mode (`-t latex`, `[transform.latex]`), written to be read and edited: standard LaTeX commands, indented environments, Unicode left as it is. ODD renditions become one macro per element (`\persName`), notes with their own `@n` marker go into a second footnote series (bigfoot), and `-o out.pdf` or `--preview` typeset it with `lualatex`, or with `tectonic` or `xelatex` (`[transform.latex] engine`). Whitespace with a line break between two elements (`</note>⏎<hi>`) stays a space instead of being dropped as pretty-print padding, and a note's marker sits on the word before it
- `opm update` brings the files `opm init` copied up to date with a newer opm: untouched files are replaced, files changed on both sides get an `.opm-new` copy beside them, and profiles whose version changed are listed. `opm init` records what it wrote in `.opm/init.json`
- `opm templates list` and `opm templates show <name>` (`--header`, `--path`) list or display the default templates of opm without copying them into the project (`opm/layout.html.tpl`, `opm/defaults.toml`, `opm/opm-layout.css`, profile templates).
- `doc()` opens any XML file in the project directory the first time an expression asks for it, without listing it under `[transform] documents`; `[transform] document_roots` adds further directories. A master file can reach its chapters through `doc(@href)` on each `xi:include`, each chapter keeping its own tree (and its own `xml:id`s)
- EPUB footnotes link back to the place that cites them (`role="doc-backlink"`): the note's number, or a trailing ↩ for a note without one. Readers that show notes at the end of the chapter instead of as popups (Adobe Digital Editions and others) otherwise offer no way back

### Changed

- The `note` behaviour shows its `label` exactly as the ODD passes it, as `pmf:note` in tei-publisher-lib does. opm no longer formats lemma ranges itself (`a-` … `-a`, `a-a` on the footnote, the `place="start"` convention, `data-range`): ODDs that want those markers write them, as the monograph example now does. The packaged `teipublisher.odd` drops its lemma-range `anchor` model and matches upstream again
- The stylesheet compiled from an ODD (CSS and Typst) carries only the renditions of models the output mode can reach: not those of a `modelSequence` or `modelGrp` whose `@output` excludes the mode, nor those after a model without a predicate

### Fixed

- A heading containing a footnote no longer stops the LaTeX build: the table of contents and running heads take the title without the note
- LaTeX output now scales a big image down to the line width; an image that fits keeps its natural size.
- `opm transform -o` and `--preview` copy images using the references the run collects (the `images` list above) instead of parsing the output, so markdown and typst output get their images beside the output too
- `opm transform -o` and `--preview` copy the images the document itself references (the `<img src>` of the generated HTML) next to the output file or the previewed page, at the relative path the HTML points to, looked up next to the source document and in a sibling `images/` directory — the same resolution `opm chunk` and EPUB output use. Before, only the template's `[transform.web] assets` were copied, so a transformed page kept references to images that were never written.
- LaTeX to PDF with `lualatex` or `xelatex` reruns until the `.aux` and `.toc` files settle (at most four runs), so a table of contents several pages long no longer gives page numbers that are a page or two short
- A path returning mixed content (`dateline/node()`) keeps its text nodes in document order; they used to sort after every element, so a `pb:template` parameter like `[[dateline]]` came out scrambled
- `opm chunk` parses the `[transform] documents` and `[[transform.collections]]` once per build instead of once per document chunked, and XPath evaluation no longer re-checks every one of them for each expression. A project with a few hundred collection documents built in 11 minutes before and in under a minute now, with the same output
- `opm chunk --run` keeps the project's own landing page (a `[[pages]]` entry at `index.html`) instead of overwriting it with the generated collection index
- `doc()` and `doc-available()` accept a node, as XPath requires: `doc(@href)` failed with `XPTY0004` (elementpath does not atomize the argument)
- EPUB chapter titles in the table of contents: a page number or note marker at the start of a chapter no longer hides the heading after it ("Untitled")
- EPUB: only the heading at the very top of a chapter file loses its top margin; the baseline stylesheet took it from every heading that opens a division, so section titles sat close against the text before them

## [0.11.2] - 2026-12-30

### Changed

- The TEI sample `opm init` writes is now a short exchange of (invented) letters with inline markup: names of persons and places, a deletion and an addition, and an abbreviation with its expansion

### Fixed

- ODD class members are expanded in declaration order, not A–Z: a `classRef/@expand` of `sequence…` in a compiled schema now lists members as declared (as the TEI Stylesheets do), so e.g. `decoDesc` after `objectDesc` in `physDesc` validates instead of being rejected

## [0.11.1] - 2026-12-16

### Added

- `opm.schema.json`, a JSON Schema for `opm.toml`, shipped in the package so editors can check and complete the configuration
- `iiif` profile: `type = "image"` lets `pb-facsimile` show plain image files (PNG, JPEG) instead of images from a IIIF server; a relative or empty `base_uri` then points to the output's `assets/` folder

### Changed

- Escher example: line positions on the facsimile come from each letter's own `<facsimile>`, replacing the Python extension and the separate mapping files

### Fixed

- Escher example: a plain web transform no longer shows an empty facsimile viewer; the viewer is on in the diplomatic chunking run only
- `opm.navigation.tei_div_chunks`: if a document has no `div`, take the entire body content
- `teipublisher.odd`: `<facsimile>` is left out of the output, and `pb-facs-link` no longer gets a garbled `facs` attribute
- Chapbook theme: footnote references are styled properly
- Markdown, Typst and DOCX keep the space between two inline elements on separate lines (`<hi>Collegen</hi>⏎  <persName>…`), which they used to drop, running the words together

## [0.11.0] - 2026-12-04

Page templates now use jinks, the templating language of TEI Publisher, instead of Jinja, so templates can be shared between both. Reusable functionality such as IIIF facsimiles, edition navigation, register pages and Pagefind search comes as profiles, which `opm init` can add to a project. Chunking can produce additional pages beside the document pages, and the packaged layout and designs have been rebuilt on a common set of design tokens.

### Added

- Design tokens in `opm-layout.css` (`--opm-surface`, `--opm-font-display`, `--opm-color-accent-soft`, `--opm-radius`, `--opm-shadow`, …) with a default "rubric" palette and an opt-in dark scheme (`theme.color_scheme = "auto"` or `"dark"`)
- Collection index redesigned: masthead with `site_name`, `description` and counts, a filter box, list/grid views and a length bar per document; its words are under `theme.index`
- `theme.index.hero` (`image`, `position`, `text`) and `--opm-masthead-image` / `-position` / `-overlay` / `-min-height` / `-color*`: a picture behind the index masthead with a scrim for light or dark text
- More design tokens: `--opm-display-weight`, `--opm-display-tracking`, `--opm-font-mono`, `--opm-menubar-background`, `--opm-menubar-color`, `--opm-menubar-link-color`, `--opm-menubar-link-hover`, `--opm-breadcrumb-separator`, `--opm-drawer-padding`
- The menubar logo and `<title>` fall back to the document's `title` fragment, so themes need not override them
- `theme.layout.logo_title = false` shows `context.logo` alone, for a wordmark that spells the name; the name becomes its alt text
- `opm chunk` accepts a quoted glob pattern as input (`opm chunk 'data/**/*.col.xml'`), for documents filed in subdirectories; `**` matches any number of them. A pattern behaves like a directory: one subdirectory per document and a collection index
- `[chunking] input`: the file, directory or glob pattern a run reads, relative to `opm.toml`; a run with an input ignores the one given on the command line, and `opm chunk` reports it
- `opm chunk` stops with an error when two input files would be written to the same document directory, and suggests `document_name`
- Every `[[chunking]]` run may read its own `input`, with its own `document_name`, ODD and template: several collections published side by side
- A `[[pages]]` entry with `path = "index.html"` replaces the generated collection index: the site's own landing page
- Template expressions can read the project's documents and `[[transform.collections]]` with `doc()` and `collection()`

### Changed

- A `/` in the value of `[chunking] document_name` now nests the document directory; it used to be replaced by `-`
- `opm/base.html.tpl` writes `<pb-page>` only on pages built with web components; elsewhere it was an inert wrapper
- Theme stylesheets are named `opm-theme-<name>.css`: `opm-theme-chapbook.css`, `opm-theme-handbook.css`, `opm-theme-journal.css`, which `opm init` copies beside the template of the same name. The monograph and Escher examples' design is the theme `opm-theme-paper.css` (formerly their `chapbook.css`)
- The chapbook template writes `opm-reader-*` classes and `<body class="opm-reader">` instead of `chap-*` and `chapbook`, so any reader theme (chapbook, paper) can style it; chapbook's own custom properties are `--chapbook-*`
- The packaged layout styles more of the page chrome itself: muted menu links, the current breadcrumb, the drawer's header bar, the skip link, a translucent menubar; sticky sidebars stop below the menubar by default
- `handbook`, `chapbook` and `journal` designs rebuilt on the design tokens instead of their own `--hb-*`, `--chap-*` and `--jr-*` copies of them, so their colours, fonts and dark mode also apply to the collection index. Their web fonts load from the stylesheet instead of the template, and they no longer override the logo and `<title>` (journal keeps its journal line as logo, now linking to the index). The chapbook logo shows `site_name` when set, as the index does
- The monograph and Escher design ("Der Römerbrief") hands its palette to the tokens and switches to dark through `theme.color_scheme` instead of its own `data-theme`; the docbook, monograph and Escher examples set `color_scheme = "auto"`
- The Serafin example uses the packaged collection index (its parchment as the masthead picture) instead of its own, and its wordmark through `context.logo` instead of a logo override; `letter.css` is built on the design tokens
- Shakespeare's facsimile column moved to its own `facsimile.css`, so its `chapbook.css` is the scaffold's again; the jats example's `journal.*` are the scaffold's

### Fixed

- Menubar: the title beside a `context.logo` image is centred on it, no longer lifted to the top of the row (the logo link aligned its contents by baseline)
- iiif profile: `pb-facsimile` stayed empty when the page's `<pb-facs-link>` elements subscribe to "transcription" (as `teipublisher.odd`'s pb-facsimile model writes them): it did not emit on that channel, so the links did not wait for it and announced their images before it listened. It now emits on "transcription", like `pb-tify`
- Breadcrumbs no longer inherit the toolbar's wide gap between items, and wrap even where an ODD stylesheet sets them `nowrap`
- Focus rings in a coloured menubar take its text colour
- The journal line in the journal masthead shows in the accent colour again

## [0.10.0] - 2026-10-29

Besides numerous bug fixes, this release supports generating documentation from existing ODDs, either as a static website, markdown, ePub or PDF. It also adds two more examples, showcasing a nicely designed monograph as well as another correspondence edition with a switch between diplomatic and edited text. HTML templates and styling have been refactored accordingly.

### Added

- `[transform] footnote_order` / `--footnote-order` for `web` and `markdown`
- `opm odd document` — generate static documentation from an ODD
- `chunking.file_pattern` — name chunk files using `{xml_id}` / `{ident}`
- `chunking.document_name` — change each document's output directory via XPath expression
- `escher` example — diplomatic/edited letters with facsimile hover
- `monograph` example – using a chapter of Karl Barth's "Der Römerbrief"

### Fixed

- Empty stand-off notes no longer emit a footnote labelled `[]`
- `tp:serialize_egxml` keeps intentional line breaks in mixed content
- A `file_pattern` with no `{…}` fields is used as the literal file name
- Stripping XML comments outside `egXML` no longer drops following text
- Global-fragment `doc` links use the first page's real file under `file_pattern`

### Changed

- `opm init --vocabulary docbook` scaffolds `handbook` instead of `chapbook`
- preserve `@n` on notes; HTML exposes `data-n`
- `opm coverage` is now `opm odd coverage` (old name kept as a hidden alias)
- DocBook `programlisting` / `synopsis` and tagdocs `egXML` use `tp:highlight`

## [0.9.0] - 2026-09-14

First public release. Feature-complete and in use; the 0.x version
signals that the CLI and `opm.toml` surface may still change before 1.0.

### Added

- `opm init` — scaffold a project, empty for a vocabulary (`--vocabulary`) or
  from one of the bundled example projects (`--example`, `--list-examples`).
- `opm transform` — transform a single XML document through an ODD processing
  model to HTML, Markdown, DOCX, EPUB, JSON, or print output.
- `opm chunk` — split a document by an XPath selector, transform each chunk and
  write the chunk files plus a manifest.
- `opm index`, `opm coverage`, and `opm serve`.
- ODDs compile on demand into the per-user cache, keyed by ODD content,
  inheritance chain, CSS, mode, and package version; stock ODDs ship with the
  package.
- `opm.toml` project configuration for templates, CSS, XPath extensions,
  chunking rules, and Python path additions.

[Unreleased]: https://github.com/eeditiones/open-processing-model/compare/v0.11.2...HEAD
[0.11.2]: https://github.com/eeditiones/open-processing-model/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/eeditiones/open-processing-model/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/eeditiones/open-processing-model/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/eeditiones/open-processing-model/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/eeditiones/open-processing-model/releases/tag/v0.9.0
