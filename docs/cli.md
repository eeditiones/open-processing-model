---
description: All opm commands and their options, generated from the command-line interface itself.
---

# CLI Reference

The `opm` command is a [Typer](https://typer.tiangolo.com/) application. This page is generated from `opm.cli` by `scripts/gen_cli_docs.py`. Run `opm --help` (or `opm <command> --help`) for the same information in your terminal.

## `opm`

Open Processing Model: transform XML via ODD processing models (ODDs compile on demand into the user cache).

**Usage:**

```text
opm [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option | Description |
| --- | --- |
| `--version, -V` | Show the installed version and exit. |
| `--quiet, -q` | Do not print the OPM logo. |
| `--install-completion` | Install completion for the current shell. |
| `--show-completion` | Show completion for the current shell, to copy it or customize the installation. |
| `--help` | Show this message and exit. |


**Commands:**

- [`init`](#opm-init): Create a local project: an empty one or a...
- [`update`](#opm-update): Update the project's files to match the...
- [`transform`](#opm-transform): Transform an XML document via an ODD with...
- [`chunk`](#opm-chunk): Chunk a large XML document into smaller...
- [`index`](#opm-index): Emit embedding-ready JSONL records for a...
- [`iiif`](#opm-iiif): Write a IIIF manifest of the page images...
- [`serve`](#opm-serve): Start a local HTTP server rooted at the...
- [`odd`](#opm-odd): Inspect or document an ODD: corpus...
- [`profile`](#opm-profile): List the profiles a project can use, and...
- [`templates`](#opm-templates): Lists or displays the default templates of...

### `opm init`

Create a local project: an empty one or a copy of a bundled example.

**Usage:**

```text
opm init [OPTIONS] [DIRECTORY]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `DIRECTORY` | Project directory (default: current directory). |


**Options:**

| Option | Description |
| --- | --- |
| `--force` | Overwrite existing generated files. |
| `--vocabulary TEXT` | Empty project for this vocabulary: tei, docbook, jats (default: tei). |
| `--example, -e TEXT` | Start from a bundled example project instead of an empty one: jats, docbook, serafin, escher, monograph, shakespeare, odd. |
| `--list-examples` | List the bundled example projects and exit. |
| `--copy-base-odd` | Also copy the packaged base ODD custom.odd inherits (teipublisher.odd, docbook.odd or jats.odd) and its stylesheet into odd/. |
| `--templates` | Also copy the alternative HTML templates (chapbook, journal, handbook) beside the one the project uses, and opm's plain default Typst template as `templates/document.typ.tpl`. |
| `--base` | Also copy the templates the HTML templates inherit from (`templates/opm/`) and the base stylesheet (`styles/default-styles.css`), to edit them in the project. |
| `--bare` | Skip README.md, AGENTS.md, CLAUDE.md and .gitignore. |
| `--profile, -p TEXT` | Switch on a profile in the new project; repeat for several. See `opm profile list`. |
| `--help` | Show this message and exit. |

### `opm update`

Update the project's files to match the current version of opm.

**Usage:**

```text
opm update [OPTIONS] [DIRECTORY]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `DIRECTORY` | Project directory (default: current directory). |


**Options:**

| Option | Description |
| --- | --- |
| `--apply` | Write the changes; without it, only show what would change. |
| `--theirs` | Replace files changed both in the project and in opm with opm's version, instead of writing it beside them as .opm-new. Never applies to opm.toml. |
| `--resolve TEXT` | Mark a conflicting file as merged by hand: remove its .opm-new file and accept the current version. Repeat for several. |
| `--help` | Show this message and exit. |

### `opm transform`

Transform an XML document via an ODD with processing instructions and return the result (HTML, markdown, …).

**Usage:**

```text
opm transform [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | Input XML file |


**Options:**

| Option | Description |
| --- | --- |
| `--odd, -d PATH` | ODD file to compile on demand into the user cache. Overrides transform.<type>.odd in config. |
| `--type, -t TYPE` | Transform type / ODD output channel (web, print, epub, markdown, docx, typst, latex, json). Selects transform.<type>.odd from config when --odd is omitted; also sets the compile mode for --odd. |
| `--channel CHANNEL` | With -t json only: which ODD output channel to record decisions for (web, print, epub, markdown, docx, typst, latex). Default: web. |
| `--output, -o PATH` | Write transform output to this file (default: stdout unless --preview). With -t typst or -t latex, a .pdf file name compiles the output with the typst or lualatex command. |
| `--preview, -v` | Preview output: channel web/print → browser, markdown → Rich (paged in a TTY so bold/italic survive), docx/epub → the platform default application, typst → the compiled PDF, opened by typst (typst compile --open) when the typst command is installed; latex → the PDF compiled by lualatex, xelatex or tectonic, when installed; other channels → plain text in the terminal. |
| `--param, -p KEY=VALUE` | Runtime parameter for XPath $parameters (repeatable), e.g. -p mode=toc -p display=browse |
| `--css PATH` | CSS file replacing the packaged base rules compiled into the ODD stylesheet. Falls back to transform.css in the project config. |
| `--template PATH` | Template path: a jinks page template (.tpl) for HTML/print/Typst output, or .docx for DOCX output. |
| `--xpath, -x EXPR` | XPath 3.1 expression evaluated with the document root as the context item; the single selected element becomes the transform root. Unprefixed names use the same default element namespace as the document root. $parameters is bound from --param. |
| `--footnote-order TEXT` | Dotted import path of a callable that orders each run's footnotes before they are placed, e.g. --footnote-order opm.runtime.footnote_order.labelled_first (lettered apparatus before numbered commentary). Applies to the output modes that place footnotes themselves (web, markdown). Falls back to transform.footnote_order in opm.toml. Importing the module runs top-level code: only use trusted code. |
| `--webcomponents, --no-webcomponents` | Enable/disable tei-publisher web components mode: alternate behaviours emit <pb-alternate> and the document template loads tei-publisher-components. Falls back to transform.web.webcomponents in the project config. |
| `--strict` | Exit with an error when an XPath expression fails at run time, instead of treating it as false or empty. Expressions opm cannot run at all (eXist functions, XQuery syntax) are reported when the ODD is compiled and do not count. |
| `--config, -c PATH` | Path to a TOML configuration file (default: opm.toml in the current directory). |
| `--help` | Show this message and exit. |

### `opm chunk`

Chunk a large XML document into smaller HTML pages or JSON data files.

**Usage:**

```text
opm chunk [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | XML file to transform and chunk, a directory of XML files, or a quoted glob pattern such as "data/**/*.xml" (** matches any number of subdirectories). Read by the [[chunking]] runs without an input of their own in opm.toml; ignored, with a note, by the others. |


**Options:**

| Option | Description |
| --- | --- |
| `--odd, -d PATH` | ODD file to compile on demand for chunking (overrides chunking.odd in config). |
| `--output-dir, -o PATH` | Directory to write chunked files (overrides chunking.output_dir in config). |
| `--template, -t FILE` | Jinks page template (.tpl) for chunk pages (overrides chunking.template in config). |
| `--force, -f` | Remove the existing output directory without prompting. |
| `--depth INTEGER` | Maximum division/section depth for chunk splitting (overrides chunking.depth in config). |
| `--webcomponents, --no-webcomponents` | Enable/disable tei-publisher web components mode. Falls back to transform.web.webcomponents in the project config. |
| `--footnote-order TEXT` | Dotted import path of a callable that orders each run's footnotes before they are placed, e.g. --footnote-order opm.runtime.footnote_order.labelled_first (lettered apparatus before numbered commentary). Applies to the output modes that place footnotes themselves (web, markdown). Falls back to transform.footnote_order in opm.toml. Importing the module runs top-level code: only use trusted code. |
| `--format TEXT` | Output format for chunk files: "html" (default, rendered via the page template), "json" (one JSON file per chunk containing content, head, odd_css, and fragments — suitable for static site generators such as Eleventy), or "pb-view" (index.json lookup table plus one part file per chunk, consumable by the dynamic pb-view web component in static mode). |
| `--doc-path TEXT` | For --format pb-view: document path subdirectory. Data is written to <output-dir>/<doc-path>/ and must match the pb-document @path; CSS stays shared at <output-dir>/css/. Falls back to chunking.doc_path in config. |
| `--no-pages` | Skip the auxiliary pages declared in [[pages]] (HTML output only); build the chunking runs alone. |
| `--page TEXT` | Build only the auxiliary pages whose path starts with this prefix, e.g. --page places. HTML output only. |
| `--run, -r TEXT` | Rebuild only the [[chunking]] run with this name (repeatable), keeping the rest of the existing output. Skips the [[pages]] unless --page is given. Build every run once first; not for --format pb-view. |
| `--preview, -v` | After chunking, start a local HTTP server rooted at the output directory and open the first page in a browser (HTML output only). |
| `--port, -p INTEGER` | Port for --preview (default: 8080). |
| `--strict` | Exit with an error when an XPath expression fails at run time, instead of treating it as false or empty. Expressions opm cannot run at all (eXist functions, XQuery syntax) are reported when the ODD is compiled and do not count. |
| `--config, -c PATH` | Path to a TOML configuration file (default: opm.toml in the current directory). |
| `--help` | Show this message and exit. |

### `opm index`

Emit embedding-ready JSONL records for a search index or vector store.

Records come from the processing model, not the raw source, so the ODD's
editorial decisions carry into the index: omitted apparatus stays out, and
``alternate`` contributes the reading the page displays.

**Usage:**

```text
opm index [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | XML file to index, or a directory of XML files (searched recursively). Defaults to ./data when it exists. |


**Options:**

| Option | Description |
| --- | --- |
| `--odd, -d PATH` | ODD file to compile on demand (overrides transform.json.odd in config). |
| `--output, -o PATH` | JSONL file to write (default: stdout). |
| `--granularity TEXT` | 'split' writes one record per section, cut to --max-chars, for vector search; 'page' writes one record per published page, for site search. Falls back to index.granularity in opm.toml (default: split). |
| `--max-chars INTEGER` | Split a section longer than this at record boundaries. Falls back to index.max_chars in opm.toml (default: 1500). |
| `--min-chars INTEGER` | Drop units shorter than this — bare headings are retrieval noise. Falls back to index.min_chars in opm.toml (default: 40). |
| `--overlap INTEGER` | Records of context carried into the next part when a unit splits. Falls back to index.overlap in opm.toml (default: 1). |
| `--strict` | Exit with an error when an XPath expression fails at run time, instead of treating it as false or empty. Expressions opm cannot run at all (eXist functions, XQuery syntax) are reported when the ODD is compiled and do not count. |
| `--config, -c PATH` | Path to a TOML configuration file (default: opm.toml in the current directory). |
| `--help` | Show this message and exit. |

### `opm iiif`

Write a IIIF manifest of the page images for every document.

Each document gets <output-dir>/<document>/manifest.json, the list of its
page images a facsimile viewer reads. The settings are in [iiif] in
opm.toml. The image server is asked for the size of each new image.

**Usage:**

```text
opm iiif [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | XML file, or a directory of XML files (searched recursively). Defaults to iiif.source in opm.toml, else ./data. |


**Options:**

| Option | Description |
| --- | --- |
| `--output-dir, -o PATH` | Directory to write to (overrides iiif.output_dir in config; default: iiif). |
| `--iiif-version INTEGER RANGE` | Version of the IIIF Presentation API to write (overrides iiif.version in config). |
| `--refresh` | Ask the image server for the size of every image again, instead of taking known sizes from the existing manifests. |
| `--config, -c PATH` | Path to a TOML configuration file (default: opm.toml in the current directory). |
| `--help` | Show this message and exit. |

### `opm serve`

Start a local HTTP server rooted at the chunks output directory.

**Usage:**

```text
opm serve [OPTIONS]
```

**Options:**

| Option | Description |
| --- | --- |
| `--port, -p INTEGER` | Port to listen on (default: 8080). |
| `--directory, -d PATH` | Directory to serve (default: chunking.output_dir from config, or "chunks"). |
| `--config, -c PATH` | Path to a TOML configuration file (default: opm.toml in the current directory). |
| `--help` | Show this message and exit. |

### `opm odd`

Inspect or document an ODD: corpus coverage, static schema reference sites.

**Usage:**

```text
opm odd [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option | Description |
| --- | --- |
| `--help` | Show this message and exit. |


**Commands:**

- [`compile`](#opm-odd-compile): Follow the ODD inheritance chain and write...
- [`document`](#opm-odd-document): Generate a static HTML documentation site...
- [`coverage`](#opm-odd-coverage): Diagnose an ODD against a corpus: what...
- [`graph`](#opm-odd-graph): Draw an ODD's processing model as an...

#### `opm odd compile`

Follow the ODD inheritance chain and write one self-contained ODD, or its RELAX NG schema.

Walks each ``schemaSpec/@source``, merges the layers (a TEI customization
onto the cached TEI schema when needed), and emits a single ``schemaSpec``
with every selected spec and no ``moduleRef``. Schema tools such as the
TEI Stylesheets' ``odd2relax`` take that file. Unlike ``opm odd document --prepare``,
content models stay on the specs rather than in documentation pages.

``--format rng`` goes one step further and writes the RELAX NG schema
itself. Main purpose is to enable simple validation in editors. Use with 
care: not extensively tested on complex ODDs, does not embed Schematron rules.

**Usage:**

```text
opm odd compile [OPTIONS] SOURCE
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `SOURCE` | The ODD to compile, with its schemaSpec/@source chain. |


**Options:**

| Option | Description |
| --- | --- |
| `--output, -o PATH` | Where to write the result (default: SOURCE-STEM.compiled.odd, or SOURCE-STEM.rng with --format rng). |
| `--format TEXT` | "odd" (default) for the compiled ODD, or "rng" for the RELAX NG schema made from it. |
| `--force` | Overwrite the output file if it exists. |
| `--help` | Show this message and exit. |

#### `opm odd document`

Generate a static HTML documentation site from an ODD.

Follows ``schemaSpec/@source`` (processing-model chains included). A
TEI-targeting ODD (``schemaSpec/@ns`` absent or the TEI namespace) is merged
onto the cached TEI schema; without SOURCE, TEI alone is documented. Writes
reference pages plus A–Z catalogs. Processing models are listed on each
elementSpec.

Chapter prose from the input is always kept, and when the input is itself
the schema being documented (no SOURCE, a Guidelines p5.xml, a Specs
directory)
its chapters are published too. A customization documents itself, so TEI's
chapters stay out of its site. An ODD pinning an older TEI/@version is
compiled against the shipped snapshot, with a warning.

Run inside a project made by `opm init --example odd`, the site is built
with that project's ODD, runs, template, assets and extension modules, and
what to document, the language and the output directory default to its
[document] and [[chunking]] settings.

With `-t typst`, `-t markdown` or `-t epub`, the same documentation is
written as one PDF, Markdown or EPUB file instead, through the project's
[transform] settings: `opm odd document --prepare` and `opm transform` in
one step.

With `--prepare`, only the tree the site or document is made from is
written: the schema merged onto TEI, all references resolved, and the
pages the site adds — a title page if there is none, and the A–Z catalogs
— injected. Inside a documentation project, `opm chunk` over the result
writes that project's runs in any of its formats, e.g. `--format json`
for a static site generator.

**Usage:**

```text
opm odd document [OPTIONS] [SOURCE]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `SOURCE` | ODD, compiled spec document (p5subset.xml / Guidelines p5.xml), or a directory of Specs. Omit to document the TEI Guidelines, downloaded (specs plus prose, ~2 MB) into the user cache on first use; TEI-targeting ODDs merge onto the same schema. |


**Options:**

| Option | Description |
| --- | --- |
| `--output-dir, -o PATH` | Output directory (default: odd/<schemaSpec ident>). With -t or --prepare, the output file (default: <schemaSpec ident>.pdf, .md, .epub or .xml); with -t typst, a .typ file name writes the Typst source instead of a PDF. |
| `--type, -t TYPE` | Write one document instead of a site: typst, markdown, epub. Omit to build the HTML site. |
| `--prepare` | Write only the prepared TEI tree the documentation is made from, for `opm chunk` or `opm transform` to take over. |
| `--lang TEXT` | xml:lang to prefer on gloss/desc/remarks (default: en). |
| `--odd, -d PATH` | Processing ODD used to render nested TEI (default: packaged tagdocs.odd). |
| `--force` | Replace the output directory or file if it already exists. |
| `--preview, -v` | After building, serve the site and open it in a browser; with -t, open the document (PDF viewer, Rich for Markdown, the default application for EPUB). |
| `--port, -p INTEGER` | Port for --preview (default: 8080). |
| `--help` | Show this message and exit. |

#### `opm odd coverage`

Diagnose an ODD against a corpus: what never runs, and what is never handled.

Reports the models and elementSpecs you wrote that no document exercised,
models that can never fire at all, elements no model matched, and elements
whose spec exists but whose predicates were all false. Models inherited from
an extended ODD are counted separately — a local elementSpec replaces the
inherited one wholesale, so they are not yours to change.

Coverage transforms whole documents; chunking config is ignored.

**Usage:**

```text
opm odd coverage [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | XML file or directory of XML files to measure the ODD against. Defaults to ./data when it exists. |


**Options:**

| Option | Description |
| --- | --- |
| `--odd, -d PATH` | ODD file to compile on demand (overrides transform.json.odd in config). |
| `--channel CHANNEL` | ODD output channel to report on (web, print, epub, markdown, docx, typst, latex). Default: web. |
| `--param, -p TEXT` | Transform parameter KEY=VALUE (repeatable), as for opm transform. |
| `--all, -a` | List every finding instead of the first 20 per section. |
| `--json` | Print the whole report as JSON instead of tables. |
| `--config, -c PATH` | Path to opm.toml. |
| `--help` | Show this message and exit. |

#### `opm odd graph`

Draw an ODD's processing model as an interactive page.

Shows every elementSpec with its models, how they are grouped, which are
inherited and which can never fire. Arrows lead from a model to the elements
its parameters select. Given documents, opm also runs them through the ODD
(as for opm odd coverage) and adds how often each model fired and which
models' output ended up inside which.

**Usage:**

```text
opm odd graph [OPTIONS] [INPUT_XML]
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `INPUT_XML` | XML file or directory of XML files to run through the ODD. Defaults to ./data when it exists; without documents only the ODD is drawn. |


**Options:**

| Option | Description |
| --- | --- |
| `--odd, -d PATH` | ODD file to compile on demand (overrides transform.json.odd in config). |
| `--output, -o PATH` | HTML file to write. Default: odd-graph.html, or a temporary file with --preview. |
| `--channel CHANNEL` | ODD output channel to draw (web, print, epub, markdown, docx, typst, latex). Default: web. |
| `--no-corpus` | Draw the ODD alone, even when ./data exists. |
| `--param, -p TEXT` | Transform parameter KEY=VALUE (repeatable), as for opm transform. |
| `--json` | Print the graph data as JSON instead of writing HTML. |
| `--preview` | Open the page in the browser. |
| `--config, -c PATH` | Path to opm.toml. |
| `--help` | Show this message and exit. |

### `opm profile`

List the profiles a project can use, and switch them on or off.

**Usage:**

```text
opm profile [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option | Description |
| --- | --- |
| `--help` | Show this message and exit. |


**Commands:**

- [`list`](#opm-profile-list): List the available profiles, marking those...
- [`add`](#opm-profile-add): Switch profiles on: add them to [project]...
- [`show`](#opm-profile-show): Describe a profile: what it adds, what it...
- [`remove`](#opm-profile-remove): Switch profiles off: remove them from...

#### `opm profile list`

List the available profiles, marking those the project uses.

**Usage:**

```text
opm profile list [OPTIONS]
```

**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--help` | Show this message and exit. |

#### `opm profile add`

Switch profiles on: add them to [project] profiles in opm.toml.

**Usage:**

```text
opm profile add [OPTIONS] NAMES...
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `NAMES` | Profiles to switch on. |


**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--help` | Show this message and exit. |

#### `opm profile show`

Describe a profile: what it adds, what it needs, its settings.

**Usage:**

```text
opm profile show [OPTIONS] NAME
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `NAME` | The profile to describe. |


**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--help` | Show this message and exit. |

#### `opm profile remove`

Switch profiles off: remove them from [project] profiles in opm.toml.

**Usage:**

```text
opm profile remove [OPTIONS] NAMES...
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `NAMES` | Profiles to switch off. |


**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--help` | Show this message and exit. |

### `opm templates`

Lists or displays the default templates of opm without copying them into the project (opm's base layout, its defaults and stylesheet, profile templates). Useful for checking what layout areas are defined and what variables are handled by the template.

**Usage:**

```text
opm templates [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option | Description |
| --- | --- |
| `--help` | Show this message and exit. |


**Commands:**

- [`list`](#opm-templates-list): List the templates, as rendering finds...
- [`show`](#opm-templates-show): Print a template: the copy rendering would...

#### `opm templates list`

List the templates, as rendering finds them: the project's copies first.

In a project, a copy of an opm or profile template in its templates/
folder is used in place of the original, which is then shown as
overridden. Outside a project, opm's own templates are listed.

**Usage:**

```text
opm templates list [OPTIONS]
```

**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--all, -a` | Also list the project's own page templates. |
| `--help` | Show this message and exit. |

#### `opm templates show`

Print a template: the copy rendering would use, raw, to stdout.

**Usage:**

```text
opm templates show [OPTIONS] NAME
```

**Arguments:**

| Argument | Description |
| --- | --- |
| `NAME` | The template, as `opm templates list` names it, e.g. opm/layout.html.tpl. |


**Options:**

| Option | Description |
| --- | --- |
| `--config, -c PATH` | Path to opm.toml (default: ./opm.toml). |
| `--header` | Print only its leading comment: the blocks and settings it documents. |
| `--path` | Print only the path of the file rendering uses. |
| `--help` | Show this message and exit. |
