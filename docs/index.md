---
title: Convert XML to HTML, PDF, EPUB, Word or Markdown
description: opm converts TEI, JATS, Docbook or other XML languages to HTML, PDF, EPUB, Word and Markdown, or publishes it as a static website, using TEI ODD.
---

<p align="center">
  <img src="assets/logo-wordmark.svg#only-light" alt="opm — Open Processing Model" width="380">
  <img src="assets/logo-wordmark-dark.svg#only-dark" alt="opm — Open Processing Model" width="380">
</p>

<h1 class="opm-visually-hidden">Open Processing Model</h1>

<p class="opm-lead">Publish your XML as a website, book or ebook from a single source.</p>

**Open Processing Model** (`opm`) is a complete publishing toolkit for XML sources such as TEI, DocBook or JATS. One set of rules produces HTML, PDF (via [Typst](https://typst.app/) or LaTeX), EPUB, Word, Markdown or JSON. It also works as a full __static site generator__, turning an entire XML edition into a website, or it can prepare the data for an external generator. Instead of writing XSLT or XQuery, you describe in XML how each element should look, and `opm` compiles that into a reusable Python module.

The underlying standard is called [TEI Processing Model](https://tei-c.org/release/doc/tei-p5-doc/en/html/TD.html#TDPM) and forms the core of `opm`. While originally conceived for TEI/XML, the _Processing Model_ works equally well for any other kind of text-centric XML.

`opm` is pure Python with minimal dependencies and implements the full _TEI Processing Model_. Most ODDs will be compatible and can be exchanged between [_TEI Publisher_](https://tei-publisher.org) and `opm`, allowing users to combine the benefits of a dynamic, database-backed website with the speed of static rendering.

<div class="opm-overview">
  <img src="images/opm-family.svg" alt="opm and TEI Publisher: two siblings built on the TEI Processing Model">
</div>

To get started, have a look at the [short tutorial](tutorials/tei-to-html.md) included in this documentation. To learn more about ODD as the underlying standard, it is best to read the [TEI Publisher documentation](https://tei-publisher.org/doc/documentation.xml?id=odd#odd).
It also includes a more extensive tutorial in the [Gentle Introduction](https://tei-publisher.org/doc/quickstart.xml?id=pm-tutorial#pm-tutorial) document.

<div class="slideshow" data-interval="5000" role="region" aria-roledescription="carousel" aria-label="Output samples" tabindex="0">
  <div class="slideshow__track">
    <figure class="slideshow__slide" data-label="Letter sample">
      <img src="images/samples/serafin02-page1-1.png" alt="First page of the Serafin typst sample">
      <figcaption>
        <strong>Letter sample (PDF via typst)</strong>
        <a href="https://www.e-editiones.org/img/opm-samples/serafin02.typst.pdf">Open the PDF</a>
      </figcaption>
    </figure>
    <figure class="slideshow__slide" data-label="JATS web sample">
      <img src="images/samples/opm-jats-screenshot.png" alt="Web preview of a journal article">
      <figcaption>
        <strong>Web preview of journal article</strong>
        Using JATS XML format
      </figcaption>
    </figure>
    <figure class="slideshow__slide" data-label="Shakespeare play sample">
      <img src="images/samples/F-ado-page2-02.png" alt="Second page of the Shakespeare sample">
      <figcaption>
        <strong>Shakespeare play (PDF via typst)</strong>
        <a href="https://www.e-editiones.org/img/opm-samples/F-ado.typst.pdf">Open the PDF</a>
      </figcaption>
    </figure>
    <figure class="slideshow__slide" data-label="Static web presentation">
      <img src="images/samples/opm-web-screenshot.png" alt="Static web page screenshot">
      <figcaption>
        <strong>Static web presentation</strong>
        Plain HTML + CSS produced by opm
      </figcaption>
    </figure>
    <figure class="slideshow__slide" data-label="Astro website">
      <img src="images/samples/opm-astro-screenshot.png" alt="Static web page using Astro">
      <figcaption>
        <strong>Full static web site</strong>
        opm JSON output powering an <a href="https://astro.build">Astro-based</a> website
      </figcaption>
    </figure>
    <figure class="slideshow__slide" data-label="EPUB sample">
      <img src="images/samples/opm-epub-screenshot.png" alt="EPUB preview screenshot from the Gentle Introduction sample">
      <figcaption>
        <strong>EPUB sample using TEI Publisher documentation</strong>
        <a href="https://www.e-editiones.org/img/opm-samples/quickstart.epub">Download the EPUB</a>
      </figcaption>
    </figure>
  </div>
  <button class="slideshow__prev" type="button" aria-label="Previous slide">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.41 16.59 10.83 12l4.58-4.59L14 6l-6 6 6 6z"/></svg>
  </button>
  <button class="slideshow__next" type="button" aria-label="Next slide">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.59 16.59 13.17 12 8.59 7.41 10 6l6 6-6 6z"/></svg>
  </button>
  <div class="slideshow__dots"></div>
</div>

## Uses

Typical usage scenarios for `opm` include:

* quick transformation of XML documents on the command line
* split large documents into chunks, so they can be read page by page
* prepare HTML data to be used by other systems such as static site generators
* provide [pre-rendered content for TEI Publisher](guide/tei-publisher.md) to speed up load times
* generate a static HTML reference site from an ODD (`opm odd document`), including processing models and the TEI Guidelines when you have `p5.xml` locally

<div class="opm-overview">
  <img src="images/opm-overview.svg" alt="Animated overview of what opm does">
</div>

## Where to go next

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