---
title: Live Examples
description: OPM ships with various example projects
---

# Example sites

`opm` comes with a number of example projects. Each one contains XML sources, an ODD, page templates. The websites
below were built from them with `opm chunk`, exactly as they ship. They show
what a static edition made with `opm` can look like, and are a good way to pick
a starting point for your own project.

Each project also has templates for print. The two PDFs next to each site
were made from one of its documents with `opm transform`: once through
[Typst](https://typst.app/) (`-t typst`) and once through LaTeX (`-t latex`).
See [Create a PDF](../tutorials/tei-to-pdf.md) for how this works.

Where a project also has settings for e-books, there is an EPUB of the same
document (`-t epub`). See [EPUB and Word](../tutorials/tei-to-epub-word.md).

| Site | Source | What it shows | Downloads |
| --- | --- | --- | --- |
| [Correspondence Edition](../samples/escher/index.html){target="_blank" rel="noopener"} | TEI | Letters with facsimiles beside the text, registers of people and places, and search | [Typst](../samples/escher/escher-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/escher/escher-latex.pdf){target="_blank" rel="noopener"} |
| [Journal](../samples/jats/index.html){target="_blank" rel="noopener"} | JATS | A scholarly article with a masthead and a contents column | [Typst](../samples/jats/jats-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/jats/jats-latex.pdf){target="_blank" rel="noopener"} |
| [Monograph](../samples/monograph/index.html){target="_blank" rel="noopener"} | TEI | A book chapter as a critical edition, with the original pagination and two series of notes | [Typst](../samples/monograph/monograph-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/monograph/monograph-latex.pdf){target="_blank" rel="noopener"} · [EPUB](../samples/monograph/monograph.epub){target="_blank" rel="noopener"} |
| [Parallel Edition](../samples/serafin/index.html){target="_blank" rel="noopener"} | TEI | Letters with transcription and translation side by side, and registers of people and places | [Typst](../samples/serafin/serafin-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/serafin/serafin-latex.pdf){target="_blank" rel="noopener"} · [EPUB](../samples/serafin/serafin.epub){target="_blank" rel="noopener"} |
| [Parallel Facsimile Edition](../samples/shakespeare/index.html){target="_blank" rel="noopener"} | TEI | A play split by page rather than by scene, with the facsimile of each page | [Typst](../samples/shakespeare/shakespeare-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/shakespeare/shakespeare-latex.pdf){target="_blank" rel="noopener"} · [EPUB](../samples/shakespeare/shakespeare.epub){target="_blank" rel="noopener"} |
| [Software handbook](../samples/docbook/index.html){target="_blank" rel="noopener"} | DocBook | A handbook split into sections, with a table of contents, breadcrumbs and search | [Typst](../samples/docbook/docbook-typst.pdf){target="_blank" rel="noopener"} · [LaTeX](../samples/docbook/docbook-latex.pdf){target="_blank" rel="noopener"} · [EPUB](../samples/docbook/docbook.epub){target="_blank" rel="noopener"} |

## Make one yourself

Each site comes from the example project of the same name. To get a copy of
the project and build the site on your own computer, run `opm init` with the
example's name, then `opm chunk`. For the handbook:

```bash
opm init my-handbook --example docbook
cd my-handbook
opm chunk data/doc --force --preview
```

`opm init --list-examples` lists all example projects. The README of each
project explains what it demonstrates and how to adapt it.

!!! note "For contributors"
    `scripts/build_example_sites.sh` writes the sites and PDFs into
    `docs/samples/`, from where the documentation build copies them, together
    with EPUBs for the projects that have an EPUB setup. The folder
    is not part of the repository: run the script once if you want to see the
    samples in a local `zensical serve`. The PDFs need `typst` and `lualatex`
    or `tectonic`; `--no-pdf` skips the PDFs and `--no-epub` the EPUBs.
