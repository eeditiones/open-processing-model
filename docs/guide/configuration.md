---
description: opm reads its defaults from an opm.toml file in the project root, and options on the command line override them.
---

# Configuration (`opm.toml`)

Place an `opm.toml` file in the project root to set defaults for all CLI
commands. `opm init` writes a working file; every section is optional, and CLI
options always override config values. Pass a different file with `-c` (for
example `examples/docbook/opm.toml` for a project-specific setup — see
[Integration with TEI Publisher](tei-publisher.md)).

The schema below is loaded into
[`opm.config.ProjectConfig`](../api/config.md); paths are resolved relative to
the config file.

```toml
[project]
# Additional Python paths (relative to the config file) for custom extensions
pythonpath = ["."]
# Ready-made features to add to every page (see the Profiles guide)
profiles = ["edition-navigation"]

[transform]
# Default ODD for every output mode (compiled on demand)
odd = "odd/my-customisation.odd"
# XML documents loaded up front for XPath doc(), such as registers that most
# pages look things up in; paths are relative to this config file
documents = ["data/authority.xml", "data/lookup.xml"]
# doc() can also open any other XML file in this project's folder, read the
# first time an expression asks for it. List further folders here to allow
# files outside the project, e.g. the chapters a master file points to.
document_roots = ["../texts"]
# Orders each run's footnotes before they are placed, for the output modes that
# place them (web, markdown). See the Footnotes guide.
footnote_order = "opm.runtime.footnote_order.labelled_first"

# Base rules compiled into the ODD stylesheet for every output mode, replacing
# the packaged defaults (overridable with --css)
css = "styles/default-styles.css"

# Python modules whose functions the ODD calls as tp:…(), one table each.
# A module may use its own prefix and define behaviours (see the Extension
# modules guide). These tables end [transform], so put them after its keys.
[[transform.extensions]]
module = "extensions.my_functions"

[transform.web]
# Jinks page template for full-document HTML output (overridable with --template)
template = "templates/default.html.tpl"
# Emit tei-publisher web components (overridable with --webcomponents/--no-webcomponents).
# The bundle URL is a template value: set webcomponents_url in [transform.web.context]
# to serve it yourself or pin another version.
webcomponents = false
# Stylesheets, images and fonts the template uses, copied into an assets/ folder
# next to the output (the ODD stylesheet is handled for you)
assets = ["templates/edition.css", "templates/parchment.jpg"]
# Show the document page by page instead of as one continuous text. Each page
# goes into its own <section class="opm-page">, which your CSS can style.
# Takes the same functions as selector under [chunking].
# pages = "opm.navigation.tei_pb_chunks"

[transform.docx]
# Optional per-mode ODD override; omit to use [transform].odd
# odd = "odd/docx-special.odd"
# Default Word style template for DOCX output (overridable with --template)
template = "templates/corporate.docx"

[transform.typst]
# Typst (.typ.tpl) template for Typst output
template = "templates/book.typ.tpl"

[context]
# Free-form values handed to every template's context map. TOML types are
# preserved; a [transform.<type>.context] table overlays this per output type.
site_name = "The Serafin Letters"
show_downloads = true

[context.menu]
# Links in the menu bar of opm's page layout
items = [{ label = "Home", url = "/" }]

[chunking]
# What `opm chunk` reads without an argument: an XML file, a directory, or a
# glob pattern (** matches any number of subdirectories), relative to opm.toml
# input = "data/**/*.xml"
# Web components for this run's pages only (default: [transform.web] webcomponents)
# webcomponents = true
# Template values for this run's pages only, merged over [context]
# context = { features = { iiif = { enabled = false } } }
# Leave this run's documents out of the collection index, e.g. for a second
# reading of documents another run lists (default: true)
# listed = false
# ODD used for chunking (falls back to [transform].odd / packaged default)
# odd = "odd/my-customisation.odd"
# XPath expression selecting chunk root elements
xpath = "//text/body/div"
# Python callable for custom chunk selection logic
# selector = "extensions.my_chunk_selector"
# Maximum heading depth for chunk splitting
depth = 2
# Filename pattern for chunk pages ({xml_id}, {ident}, {index}, {stem}).
# Omit for the default 001.html, 002.html, …
# file_pattern = "{xml_id}.html"
# XPath naming each document's directory (default: its file name, doc.xml/);
# a "/" in the name nests it (slug/collation/)
# document_name = "/TEI/@xml:id"
# Output directory for chunk files
output_dir = "chunks"
# Page template for chunk pages (default: the [transform.web] template)
template = "templates/chunk.html.tpl"
# URL pattern for cross-chunk links ({file}, {stem}, {anchor}, {doc}, {doc_stem})
link_pattern = "/{doc}/{file}"
# Page template for the collection index written when chunking a directory
index_template = "templates/index.html.tpl"
# Heading for that index (default: the input directory name)
index_title = "Correspondence"
# Files copied into <output-root>/assets/ instead of the [transform.web] assets
# assets = ["templates/edition.css", "templates/parchment.jpg"]
```

## Sections

| Section | Purpose | Related guide |
| --- | --- | --- |
| `[project]` | `pythonpath` additions so local extension modules import; `profiles` to switch on | [Extension modules](xpath-extensions.md), [Profiles](profiles.md) |
| `[context.features.<name>]` | Settings of a profile | [Profiles](profiles.md) |
| `[[transform.extensions]]` | Extension modules with their own prefix and custom behaviours (`module`, `prefix`, `namespace`, `output`) | [Extension modules](xpath-extensions.md) |
| `[transform]` | Shared settings (`odd`, `odd_rules`, `documents`, `document_roots`, `footnote_order`, `parameters`, base `css`) | [Output formats](output-formats.md), [ODD `$parameters`](odd-files.md#parameters), [Footnotes](footnotes.md), [Templates & CSS](templates-and-css.md#adding-custom-css) |
| `[transform.web]` | Optional web-only `odd` override, HTML `template` and its `assets` | [Templates & CSS](templates-and-css.md), [Assets](assets.md) |
| `[transform.print]` | Optional print `odd` and HTML `template` | [Output formats](output-formats.md#print-paged-media) |
| `[transform.epub]` | Optional EPUB `odd`, `css` and `skip_title` | [Output formats](output-formats.md#epub) |
| `[transform.docx]` | Optional DOCX `odd` override and Word style `template` | [Output formats](output-formats.md#docx) |
| `[transform.typst]` | Optional Typst `odd` override and Typst `template` | [Output formats](output-formats.md#typst) |
| `[transform.json]` | Optional `odd` override for the JSON data output | [Output formats](output-formats.md#json) |
| `[transform.markdown]`, … | Other optional per-type `odd` (and `template`) overrides | [Output formats](output-formats.md) |
| `[transform.web] webcomponents` | Web-only flag enabling [TEI Publisher](https://tei-publisher.org) web components | [Templates & CSS](templates-and-css.md#web-components) |
| `[transform.web] pages` | Show the whole document page by page, one `<section class="opm-page">` per page | [Chunking](chunking.md) |
| `[context]` | Free-form values exposed to every template as `context` | [Templates & CSS](templates-and-css.md#template-context) |
| `[transform.<type>.context]` | Per-output-type overlay on `[context]` | [Templates & CSS](templates-and-css.md#template-context) |
| `[chunking]` | Splitting rules, output, templates, fragments | [Chunking](chunking.md) |
| `[index]` | `granularity`, `max_chars`, `min_chars`, `overlap`, `[[index.units]]` and `[[index.fields]]` for `opm index` | [Search indexing](search-indexing.md) |
| `[iiif]` | `image_base`, `base_uri`, `version`, XPath expressions and `[iiif.metadata]` for `opm iiif` | [Profiles](profiles.md#creating-the-manifests) |

Loaded programmatically, these map to
[`ProjectConfig`](../api/config.md) and
[`ChunkingConfig`](../api/config.md). The `[chunking]` section also accepts
`fragments`, `view`, `map`, `parameters`, and `doc_path` keys consumed by the
chunking pipeline.

`[transform].documents` is loaded into the XPath dynamic context for both
`opm transform` and `opm chunk`. During evaluation, the XPath base URI is set to
the main XML document being processed, so `doc("lookup.xml")` resolves relative
to that input document's URI and must match one of the configured document URIs.

The same URI is attached to the document node, so `document-uri()` and
`base-uri()` report the input file. Under `opm chunk` this holds inside a chunk
too: the chunk is a rebuilt copy of the page, but `$parameters?root` still
points into the source document, and `root($parameters?root)` reaches the whole
of it — which is how ODD models climb back to the `teiHeader` from a page.

### Selecting an ODD by type

`opm transform --type|-t` picks the ODD from config without passing `--odd`.
ODDs are compiled on demand into the user cache.

Precedence for each mode:

1. `--odd` / `-d` on the CLI
2. The first matching `[[transform.<type>.odd_rules]]` entry (see below)
3. `[transform.<type>].odd` for the selected `--type`
4. The first matching `[[transform.odd_rules]]` entry
5. `[transform].odd` (shared default)
6. Packaged stock teipublisher ODD

| `--type` | Config key (override) | Falls back to |
| --- | --- | --- |
| `web` (default when `--type` is omitted) | `[transform.web].odd` | `[transform].odd` |
| `print` | `[transform.print].odd` | `[transform].odd` |
| `epub` | `[transform.epub].odd` | `[transform].odd` |
| `docx` | `[transform.docx].odd` | `[transform].odd` |
| `typst` | `[transform.typst].odd` | `[transform].odd` |
| `markdown`, … | `[transform.<type>].odd` | `[transform].odd` |

Legacy configs that only set `[transform.web].odd` still work: that value is
treated as the shared default when `[transform].odd` is omitted. Legacy
top-level `[docx]` / `[typst]` sections are still accepted as a fallback.

```bash
opm transform examples/tei-test.xml -t web --preview
opm transform examples/tei-test.xml -t typst -o out.typ
opm transform examples/tei-test.xml -t docx -o out.docx
```

### Selecting an ODD by document

When the documents of one project need different processing models — letters,
sermons and lectures, say — list rules under `[[transform.odd_rules]]`. Each
names an `odd` and the documents it is for: `when`, an XPath expression
evaluated on the document (its effective boolean value decides), `path`, a
glob on the input file relative to `opm.toml` (`*` stays in one folder, `**`
spans several), or both, in which case both must match. The first matching rule
wins; a document no rule matches falls back to `[transform].odd`.

```toml
[transform]
odd = "odd/edition.odd"

[[transform.odd_rules]]
when = "head(//body/div/@type) = 'letter'"
odd = "odd/letters.odd"

[[transform.odd_rules]]
path = "data/lectures/*.xml"
odd = "odd/lectures.odd"
```

`when` sees what the ODD's own expressions see: unprefixed names in the
document's namespace, `[transform.namespaces]`, `[transform.variables]`,
extension functions and `doc()`. A rule applies to the input file as a whole:
in a master file that pulls its chapters in with `xi:include`, it is tested
against the master, and all chapters share one ODD.

`[[transform.<type>.odd_rules]]` does the same for one output type and is
tried before that type's `odd`. `opm chunk` and `opm index` follow the same
rules: a `[chunking]` run that sets neither `odd` nor `odd_rules` inherits
`[[transform.web.odd_rules]]` and `[[transform.odd_rules]]`, as it inherits
`[transform].odd`; a run may also list `[[chunking.odd_rules]]` of its own.
`--odd` overrides every rule. Each ODD's stylesheet is written to `css/`
under its own name, so pages rendered with different ODDs sit side by side.
