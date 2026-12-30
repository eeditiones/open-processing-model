---
template: home.html
hide:
  - navigation
  - toc
title: Convert XML to HTML, PDF, EPUB, Word or Markdown
description: opm converts TEI, JATS, Docbook or other XML languages to HTML, PDF, EPUB, Word and Markdown, or publishes it as a static website, using TEI ODD.
---

<h1 class="opm-visually-hidden">Open Processing Model</h1>

<div class="opm-band" markdown>

## What you can do with `opm`

<div class="opm-showcase">
  <a class="opm-showcase__tile" href="samples/escher/B0097/edited/index.html" target="_blank" rel="noopener">
    <img src="images/tiles/escher.jpg" alt="A letter from the Alfred Escher edition with the place Zürich highlighted" loading="lazy">
    <span class="opm-showcase__title">Correspondence Edition</span>
    <span class="opm-showcase__text">Full static website with diplomatic and critical reading view, and indexes of people and places.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/jats/index.html" target="_blank" rel="noopener">
    <img src="images/tiles/jats.jpg" alt="Landing page of a journal website listing one article" loading="lazy">
    <span class="opm-showcase__title">Journal</span>
    <span class="opm-showcase__text">Online journal using JATS XML sources.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/monograph/47009.xml/001.html" target="_blank" rel="noopener">
    <img src="images/tiles/monograph.jpg" alt="A chapter of the Römerbrief with a table of contents and a page number in the margin" loading="lazy">
    <span class="opm-showcase__title">Monograph</span>
    <span class="opm-showcase__text">Karl Barth's Römerbrief, with the original pagination in the margin, critical apparatus and commentary.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/serafin/serafin01.xml/001.html" target="_blank" rel="noopener">
    <img src="images/tiles/serafin.jpg" alt="A Latin letter and its Polish translation in two columns" loading="lazy">
    <span class="opm-showcase__title">Parallel Edition</span>
    <span class="opm-showcase__text">Medieval Latin letters aligned with their Polish translation, with linked people and places.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/shakespeare/F-ado.xml/008.html" target="_blank" rel="noopener">
    <img src="images/tiles/shakespeare.jpg" alt="The text of Much Ado About Nothing beside a facsimile page of the First Folio" loading="lazy">
    <span class="opm-showcase__title">Parallel Facsimile Edition</span>
    <span class="opm-showcase__text">Shakespeare's play, page by page, next to the First Folio it was transcribed from.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/monograph/monograph-typst.pdf" target="_blank" rel="noopener">
    <img src="images/tiles/pdf.jpg" alt="Two pages of the Römerbrief typeset as PDF, with footnotes and the original page numbers in the margin" loading="lazy">
    <span class="opm-showcase__title">Print-ready PDF</span>
    <span class="opm-showcase__text">The Römerbrief typeset for print, with footnotes and margin references, through Typst or LaTeX.</span>
  </a>
  <a class="opm-showcase__tile" href="samples/docbook/index.html" target="_blank" rel="noopener">
    <img src="images/tiles/docbook.jpg" alt="A page of a software handbook with navigation sidebar and code sample" loading="lazy">
    <span class="opm-showcase__title">Software handbook</span>
    <span class="opm-showcase__text">A DocBook manual with navigation, table of contents and search.</span>
  </a>
  <a class="opm-showcase__tile" href="https://www.e-editiones.org/img/opm-samples/quickstart.epub" target="_blank" rel="noopener">
    <img src="images/tiles/epub.jpg" alt="An EPUB opened in an e-book reader" loading="lazy">
    <span class="opm-showcase__title">E-books</span>
    <span class="opm-showcase__text">EPUB output for reading on any device.</span>
  </a>
  <a class="opm-showcase__tile" href="guidelines/ref-persName.html" target="_blank" rel="noopener">
    <img src="images/tiles/guidelines.jpg" alt="The reference page for the persName element" loading="lazy">
    <span class="opm-showcase__title">Guidelines</span>
    <span class="opm-showcase__text">A complete reference site, for the full TEI Guidelines or your own project. Generated with <code>opm odd document</code>.</span>
  </a>
</div>

<div class="opm-callout" markdown>

<p class="opm-callout__lead">Each example above ships with <code>opm</code>. Pick the one closest to your material and start your own project from it — or open it in <a href="https://studio.e-editiones.org/">OPM Studio</a> and explore it right in your browser.</p>

```bash
opm init my-edition --example escher
```

[See all examples in various output formats](getting-started/examples.md){ .md-button }

</div>

</div>

<div class="opm-band opm-band--alt" markdown>

## How it works

Describe in an ODD file how each element should look, transform single documents, assemble a whole collection into a static website, design the look and feel using powerful templating, or integrate the results into other systems such as TEI Publisher or a static site generator.

<div class="opm-overview">
  <img src="images/opm-overview.svg" alt="Animated overview of what opm does">
</div>

</div>

<div class="opm-band" markdown>

## Sustainable foundation

`opm` implements the [TEI Processing Model](https://tei-c.org/release/doc/tei-p5-doc/en/html/TD.html#TDPM), a standard way to describe in an ODD file how each element of a text should be rendered. Although designed for TEI, it works equally well for any other kind of text-centric XML.

`opm` is a sibling of [_TEI Publisher_](https://tei-publisher.org), which implements the same standard in XQuery on an eXist-db database. `opm` is written in pure Python with minimal dependencies. Most ODDs work in both, so you can combine a dynamic, database-backed website with the speed of static rendering. The animation below shows how the two compare.

<div class="opm-overview">
  <img src="images/opm-family.svg" alt="opm and TEI Publisher: two siblings built on the TEI Processing Model">
</div>

</div>

<div class="opm-band opm-band--alt" markdown>

## Next steps

- Want to try before you install?
  [OPM Studio](https://studio.e-editiones.org/) runs `opm` entirely in your
  browser: edit the rules (the ODD) and your XML side by side and watch the
  output change as you type. Nothing is uploaded to a server.
- New here? Start with [Installation](getting-started/installation.md) and the
  [Quickstart](getting-started/quickstart.md), or follow one of the tutorials:
  [Convert XML to HTML](tutorials/tei-to-html.md),
  [Publish a website](tutorials/tei-website.md),
  [Create a PDF](tutorials/tei-to-pdf.md),
  [EPUB and Word](tutorials/tei-to-epub-word.md).
- Working with an AI assistant? Point it to
  [llms.txt](https://opm.e-editiones.org/llms.txt) or
  [llms-full.txt](https://opm.e-editiones.org/llms-full.txt), plain-text
  versions of this documentation written for AI tools.
- Learn the concepts: [ODD files](guide/odd-files.md),
  [Output formats](guide/output-formats.md),
  [XPath extensions](guide/xpath-extensions.md),
  [Templates & CSS](guide/templates-and-css.md),
  [Chunking](guide/chunking.md),
  [ODD documentation](guide/odd-documentation.md),
  [Integration with TEI Publisher](guide/tei-publisher.md), and the
  [`opm.toml` configuration](guide/configuration.md).
- Reference: the [CLI](cli.md) and the [Python API](api/index.md).
- Learn more about ODD and the Processing Model in the
  [TEI Publisher documentation](https://tei-publisher.org/doc/documentation.xml?id=odd#odd)
  and its [Gentle Introduction](https://tei-publisher.org/doc/quickstart.xml?id=pm-tutorial#pm-tutorial).

</div>

<div class="opm-band" markdown>

## Supporters

Development of `opm` is supported by:

<ul class="supporters">
  <li>
    <a href="https://www.ernst-goehner-stiftung.ch/" title="Ernst Göhner Stiftung">
      <img src="assets/EGS_Logo_Standard_RGB.svg#only-light" alt="Ernst Göhner Stiftung">
      <img src="assets/EGS_Logo_Standard_RGB_white.svg#only-dark" alt="Ernst Göhner Stiftung">
    </a>
  </li>
  <li>
    <a href="https://www.sagw.ch/" title="Swiss Academy of Humanities and Social Sciences">
      <img src="assets/SAGW_Logo_addition_supported_pos.svg#only-light" alt="Swiss Academy of Humanities and Social Sciences">
      <img src="assets/SAGW_Logo_addition_supported_pos_white.svg#only-dark" alt="Swiss Academy of Humanities and Social Sciences">
    </a>
  </li>
  <li>
    <a href="https://www.zb.uzh.ch/" title="Zentralbibliothek Zürich">
      <img src="assets/ZB_Logo_RGB_1024px.png" alt="Zentralbibliothek Zürich">
    </a>
  </li>
  <li>
    <a href="https://www.zde.uzh.ch/" title="Zentrum Digitale Editionen &amp; Editionsanalytik, Universität Zürich">
      <img src="assets/uzh-logo-black.png#only-light" alt="Universität Zürich">
      <img src="assets/uzh-logo-white.png#only-dark" alt="Universität Zürich">
      <span class="supporters__note">Zentrum Digitale Editionen &amp; Editionsanalytik</span>
    </a>
  </li>
  <li>
    <a href="https://theologie.unibas.ch/de/karl-barth-zentrum/" title="Karl Barth-Zentrum für reformierte Theologie">
      <img src="assets/karl-barth.png#only-light" alt="Karl Barth-Stiftung">
      <img src="assets/karl-barth-white.png#only-dark" alt="Karl Barth-Stiftung">
      <span class="supporters__note">Karl Barth-Stiftung</span>
    </a>
  </li>
</ul>

### An initiative of

<ul class="supporters supporters--initiative">
  <li>
    <a href="https://e-editiones.org/" title="e-editiones">
      <img src="assets/e-editiones-logo-color.svg#only-light" alt="e-editiones">
      <img src="assets/e-editiones-logo-white.svg#only-dark" alt="e-editiones">
    </a>
    <p class="supporters__note">e-editiones is a non-profit association under Swiss law, recognised as serving the public benefit, with no commercial interests.</p>
  </li>
</ul>

</div>
