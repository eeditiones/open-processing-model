<!--
SPDX-FileCopyrightText: 2026 e-editiones
SPDX-License-Identifier: CC0-1.0
-->

# DocBook documentation

An example `opm` project for handbook-style DocBook, matching the TEI Publisher
documentation setup: section chunking, global TOC, title and browse fragments,
and per-chunk breadcrumbs. This is the config
[Integration with TEI Publisher][tp-guide] refers to.

[tp-guide]: https://github.com/eeditiones/tei-publisher-py/blob/main/docs/guide/tei-publisher.md

Only one article ships here (Gentle Introduction). The rest of the
corpus lives in the Jinks docs profile (`../jinks/profiles/docs/data/doc`).
Screenshots referenced from those files are not included.

<!-- opm:repo-only -->
The commands below call `opm` directly, as an installed copy would. From a clone
it lives in the project venv, so either prefix them with `uv run`, activate the
venv (`source .venv/bin/activate`), or put the working tree on your `PATH` once
with `uv tool install --editable .`. Either way `opm` loads this `opm.toml`
automatically.

```bash
cd examples/docbook
```
<!-- /opm:repo-only -->

## Transform

```bash
opm transform data/doc/quickstart.xml --preview
opm transform data/doc/quickstart.xml -t print --preview
opm transform data/doc/quickstart.xml -t typst -o /tmp/quickstart.typ
```

`-t print` uses `templates/print.html.tpl` (no handbook chrome / web components).
The packaged ODD’s `docbook.css` supplies `@page` and `float: footnote` rules for Prince,
Paged.js, or the browser print dialog. Screen-only layout in `print.css` stays
under `@media screen` so those engines see the print rules.
## Chunk and preview

Sections are split at depth 2 (same as the `<?teipublisher … depth="2"?>`
processing instruction). The handbook template fills title, TOC, and breadcrumbs:

```bash
opm chunk data/doc/quickstart.xml --force --preview
```

Pages go to `chunks/<file>/`, with the stylesheets, assets and an `index.html`
shared at `chunks/`. Or chunk both sample articles at once:

```bash
opm chunk data/doc --force --preview
```

## Search

`opm.toml` switches on the `pagefind` profile (`[project] profiles`). It adds a
search button to every page, and after chunking it builds a search index of all
documents into `chunks/assets/search/`.

## Layout

- `odd/custom.odd` — project ODD, inheriting the packaged `docbook.odd`
- `templates/handbook.html.tpl` — documentation template with sidebar TOC
- `templates/print.html.tpl` — paged-media template for `-t print`
- `opm.toml` — `dbk_section_chunks`, depth 2, title/toc/breadcrumb fragments
- `data/doc/` — sample DocBook articles

## Licence

The project furniture here — stylesheets, templates, `opm.toml`, extension and helper
scripts — is released by e-editiones under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/); `opm init --example` copies
it into your own project with no strings attached.

`odd/custom.odd` is CC0 as well, but it inherits from the packaged `docbook.odd`, which
comes from TEI Publisher and is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
copyright 2017–2026 e-editiones and individual contributors, building on TEI Consortium
material that is itself CC BY 3.0 / BSD-2-Clause. A transform module compiled from it
therefore incorporates CC BY-licensed processing models, which asks only that you credit
those it names.

The documents under `data/` are not covered by that dedication. They are source texts with
their own provenance and rights, noted above.
