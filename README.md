<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/eeditiones/open-processing-model/main/docs/assets/logo-wordmark-dark.svg"><img src="https://raw.githubusercontent.com/eeditiones/open-processing-model/main/docs/assets/logo-wordmark.svg" alt="opm — Open Processing Model" width="380"></picture>
</p>

<h3 align="center">A complete publishing toolkit for XML sources.<br>Publish your edition as a website, book or ebook from a single source.</h3>

<p align="center">
  <a href="https://opm.e-editiones.org"><b>Documentation</b></a> ·
  <a href="https://opm.e-editiones.org/getting-started/quickstart/">Quickstart</a> ·
  <a href="https://opm.e-editiones.org/getting-started/examples/">Live examples</a>
</p>

**Open Processing Model** (`opm`) turns TEI, DocBook or JATS into HTML, PDF, EPUB, Word, Markdown or a complete static website, all from one set of rules. You describe in an ODD file how each element should look; no XSLT or XQuery required.

<table>
  <tr>
    <td width="33%"><a href="https://opm.e-editiones.org/samples/escher/B0097/edited/index.html"><img src="https://raw.githubusercontent.com/eeditiones/open-processing-model/main/docs/images/tiles/escher.jpg" alt="Correspondence edition"></a><br><sub><b>Correspondence edition</b>: diplomatic and critical reading views, indexes of people and places</sub></td>
    <td width="33%"><a href="https://opm.e-editiones.org/samples/monograph/monograph-typst.pdf"><img src="https://raw.githubusercontent.com/eeditiones/open-processing-model/main/docs/images/tiles/pdf.jpg" alt="Print-ready PDF"></a><br><sub><b>Print-ready PDF</b>: footnotes and margin references, through Typst or LaTeX</sub></td>
    <td width="33%"><a href="https://opm.e-editiones.org/samples/jats/index.html"><img src="https://raw.githubusercontent.com/eeditiones/open-processing-model/main/docs/images/tiles/jats.jpg" alt="Journal website"></a><br><sub><b>Journal</b>: an online journal from JATS XML sources</sub></td>
  </tr>
</table>

`opm` implements the [TEI Processing Model](https://tei-c.org/release/doc/tei-p5-doc/en/html/TD.html#TDPM) and shares it with its sibling [TEI Publisher](https://tei-publisher.org), so most ODDs work in both. It is pure Python, needs no database and runs from the command line.

## Try it

Python 3.12 or newer:

```bash
pip install open-processing-model
opm init my-edition --example escher
cd my-edition
opm chunk data/letters --force --preview
```

`opm init --list-examples` shows all example projects. The [documentation](https://opm.e-editiones.org) has step-by-step tutorials for websites, PDF, EPUB and Word.

## Contributing

Development setup, tests and the contributor license agreement are described in [CONTRIBUTING.md](https://github.com/eeditiones/open-processing-model/blob/main/CONTRIBUTING.md).

## Supporters

Development of `opm` is supported by the [Ernst Göhner Stiftung](https://www.ernst-goehner-stiftung.ch/), the [Swiss Academy of Humanities and Social Sciences](https://www.sagw.ch/), the [Zentralbibliothek Zürich](https://www.zb.uzh.ch/), the [Zentrum Digitale Editionen & Editionsanalytik](https://www.zde.uzh.ch/) of the Universität Zürich and the [Karl Barth-Stiftung](https://theologie.unibas.ch/de/karl-barth-zentrum/). It is an initiative of [e-editiones](https://e-editiones.org/).

## License

Copyright © 2026 e-editiones. Licensed under the [GNU Affero General Public License, version 3 or later](https://github.com/eeditiones/open-processing-model/blob/main/LICENSE), with [additional permissions](https://github.com/eeditiones/open-processing-model/blob/main/LICENSING.md): the output of your transformations, the modules compiled from your ODDs and the files `opm init` creates are yours. Members of e-editiones may use `opm` under the LGPL instead. See [the licensing guide](https://opm.e-editiones.org/license/) for details.
