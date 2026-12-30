---
description: opm index builds the search index of a published edition and writes one JSON record per passage of text.
---

# Search indexing

A published edition is only as findable as its index. `opm index` prepares
that index. It walks through your documents using the same processing model
that renders the reading view, and writes out what it finds as searchable
*records*: one line of JSON per passage of text, together with a handful of
labels saying what the passage is and where it sits in the edition.

```bash
opm index examples/tei-test.xml -o records.jsonl
opm index data/ -o corpus.jsonl          # a directory, subdirectories included
opm index -o corpus.jsonl                # no path: defaults to ./data
```

The file is not tied to a particular search engine. You can load it into a
vector database, Elasticsearch, or even a small search script running in the
browser. What `opm` takes on is the editorial part of the work: how the source
is divided into records, and which labels and additional text each record
should carry.

## Why the processing model

Indexing the TEI as raw XML would copy every abbreviation twice (`Mr` and
`Mister`), keep apparatus the ODD had omitted, and miss expansions a template
had written out. `opm index` runs the ODD instead, in
[JSON output mode](output-formats.md#json). Change the processing model and
the index changes with it — the same relationship the HTML view already has
to the ODD.

Content the ODD suppresses (`omit`, and similar) never reaches the index,
whatever else you configure.

## Basic concepts

The `index` command distinguishes between __units__ and __fields__, which
answer two different questions:

*Units* determine how large a record is. A unit is the piece of text a search
returns: a chapter, a letter, a paragraph. Choosing units means choosing the
grain of your search results.

*Fields* are labels attached to a record without changing its size. A field
answers "what else is this record about?" — who is mentioned in it, for
example, or which note it contains, or where it sits in the page navigation.
Readers can filter and sort by these labels.

In short: units define the records; fields annotate them. A field can also
copy a piece of text the ODD already produces — page headings, for instance —
onto every record.

## Output record shape

Each line of the JSONL file is one record:

```json
{
  "id": "tei-test#pi-first-steps",
  "document": "First steps. To open the visual editor, click…",
  "metadata": {
    "source": "examples/tei-test.xml",
    "doc": "tei-test",
    "title": "TEI Publisher Manual",
    "href": "001.html#pi-first-steps",
    "chunk": "001.html",
    "xml_id": "pi-first-steps",
    "xpath": "/TEI/text[1]/body[1]/div[2]",
    "breadcrumb": "Manual > Getting started > First steps",
    "heading": "First steps",
    "part": 0,
    "n_parts": 1,
    "chars": 812,
    "hash": "9f2c1ab4c8e07d31"
  }
}
```

`heading` is the title of the division the record belongs to. `breadcrumb`
appears only if you declare a field for it (see
[Referencing fragments](#referencing-fragments) below). `kind` names the
declared unit or extracted field a record came from, and `parent` points from
an extracted record back to the record it was extracted from.

## Search engines and web pages

Two kinds of search ask for different records, and `granularity` chooses
between them:

| Value | One record per | Suits |
| --- | --- | --- |
| `split` (default) | section, cut to a maximum length | vector databases and AI assistants, which work best on short pieces of text |
| `page` | published page | site search such as [Pagefind](https://pagefind.app/), where each result should be one page |

```toml
[index]
granularity = "page"
```

or `opm index --granularity page`. With `page`, everything on a page — its
sections, notes and boxes — goes into one record, named after the first
heading and linking to the page. Nothing is cut, so the length settings below
(except `min_chars`) do not apply. Without a `[chunking]` section the whole
document is one page. Fields with `metadata = false` still produce records of
their own.

## Choosing units

With no extra configuration, `opm index` treats **titled divisions** as
units: a chapter, a section, a `div` that carries a heading. That is a
sensible default for a handbook or a monograph. Nested divisions with their
own headings become units of their own, and so does a titled block such as a
note; the text after it goes back to the enclosing division. A heading with
no body to speak of is dropped as noise (see
[Controlling the length of records](#controlling-the-length-of-records)
below).

You do not have to think in XML element names here. The indexer follows the
*behaviour* the ODD assigned — `section`, or any block that opens with a
heading — so a TEI `div` and a DocBook `section` land in the same kind of
record if the processing model presented them that way.

### Smaller units

Correspondence, drama, or a lexicon often want a smaller item than a chapter.
`[[index.units]]` *replaces* the default. Each entry names the behaviours (or,
if you must, the elements or models) that should start a new record.

```toml
[[index.units]]
name = "paragraph"
behaviours = ["paragraph"]
```

Note that you can configure more than one `[[index.units]]`, each defining a
certain type of record to index.

## Extracting metadata

Metadata fields stay attached to their record: they describe it without
changing what the text search covers. This is the right choice when you want
to filter or facet on something — the persons mentioned in a paragraph, say —
while keeping the paragraph itself as one result.

In the simplest case, a metadata field is copied straight from the text:

```toml
[[index.fields]]
name = "persons"
elements = ["persName"]
```

The name remains in `document`. Distinct occurrences are also copied onto the
record as a list, in document order:

```json
"metadata": {
  "persons": ["Aldo Manuzio", "Serafino"]
}
```

### Extracting into separate records

A long note drowning a paragraph, on the other hand, is often exactly what a
reader is searching for. Instead of leaving it embedded in the paragraph, you
can index it as a record of its own, tagged and linked back to the paragraph
it annotates. The `metadata = false` setting does this:

```toml
[[index.fields]]
name = "note"
elements = ["note"]
metadata = false
```

```json
{
  "id": "letters01#n7",
  "document": "Serafino writes from Kraków, where he had been since March.",
  "metadata": { "kind": "note", "parent": "letters01#pi-1450-03" }
}
```

The paragraph remains a paragraph. The note is extra. Whether notes appear
next to prose in the search interface is then a filter on `kind`, not a
decision baked into the file.

### Referencing fragments

When indexing a document, `opm` uses the rules you defined in the `chunking`
sections of `opm.toml` to paginate the text. This is necessary because you
later want to link search hits back to the page on which they appear.

However, each chunk may consist of multiple fragments. For example, `title`
or `breadcrumbs` are distinct fragments, computed for each chunk separately.
A field may reference one of those fragments to include its plain text in
every record:

```toml
[[chunking.fragments]]
name = "breadcrumbs"
scope = "per-chunk"
xpath = "."
parameters = { mode = "breadcrumb" }

[[index.fields]]
name = "breadcrumb"
fragment = "breadcrumbs"
```

## Controlling the length of records

A unit longer than `--max-chars` is split at natural boundaries (paragraphs,
blocks, list items, and the like), with `--overlap` pieces of context carried
into the next part so a sentence is not cut off mid-thought. Units shorter
than `--min-chars` are dropped: a heading with no body is noise in search
results.

| Option | Config key | Default |
| --- | --- | --- |
| `--max-chars` | `[index] max_chars` | 1500 |
| `--min-chars` | `[index] min_chars` | 40 |
| `--overlap` | `[index] overlap` | 1 |

```toml
[index]
max_chars = 1200
min_chars = 60
overlap = 1
```

A unit entry may set its own `min_chars` when the global floor would be wrong
for that kind of record — headings you do intend to retrieve, for example.

## Opening the page from a hit

A search hit is only useful if the reader can open the text it came from.
That is the job of `href`: it names the published page and, where possible,
the exact spot on it.

If the project chunks its documents (a `[chunking]` section in `opm.toml`),
`opm index` splits each document into the same pages `opm chunk` publishes,
and indexes them one page at a time. Every record then knows which page it
came from. `href` is that page's filename, followed by `#` and the `xml:id`
of the section where it has one:

```json
"chunk": "002.html",
"href": "002.html#pi-first-steps"
```

Without a `[chunking]` section there are no pages to point at: the document is
indexed as a whole and records carry no `href`. The `xml_id` and `xpath`
fields are still there, so you can build your own links to wherever you
publish.

## Using the index

Load the JSONL into a store that matches how you want to query — vectors,
full text, or a script that runs in the browser.

### Loading into ChromaDB

The [source repository](https://github.com/eeditiones/open-processing-model)
includes a complete example using [`chromadb`](https://www.trychroma.com/)
(`examples/index_chroma.py`):

```bash
pip install chromadb
opm index examples/tei-test.xml -o records.jsonl
python examples/index_chroma.py records.jsonl
```

It upserts by `id` and skips records whose `hash` is unchanged, so re-running
after an edit re-embeds only what changed.

```python
collection.upsert(
    ids=[r['id'] for r in batch],
    documents=[r['document'] for r in batch],
    metadatas=[r['metadata'] for r in batch],
)
```

### Loading into Elasticsearch

The same records go in through `_bulk`. Index `document` as the analysed text
field and spread `metadata` alongside it:

```python
from elasticsearch import Elasticsearch, helpers
import json

records = [json.loads(line) for line in open('records.jsonl')]
helpers.bulk(Elasticsearch('http://localhost:9200'), [
    {
        '_index': 'opm',
        '_id': r['id'],
        '_source': {'text': r['document'], **r['metadata']},
    }
    for r in records
])
```

`heading` and, if you declared it, `breadcrumb` are worth boosting in a query.
Array fields such as `persons` are keyword arrays; they facet without further
mapping. `href` and `chunk` are the link you render with each hit (see
[Opening the page from a hit](#opening-the-page-from-a-hit)).

### Searching in the browser

The JSONL is already one record per line with the link (and, if you declared
it, the breadcrumb) attached, so it can ship as a static asset beside the
pages and be searched with [MiniSearch](https://github.com/lucaong/minisearch)
— no index server, no build step, and the site stays deployable to any static
host.

Copy the records in with the rest of the site. Under `[chunking]`, `assets`
lands files in `<output>/assets/`, and templates receive an `assets` URL
prefix (`assets` from the collection index, `../assets` from a chunk page):

```toml
[chunking]
assets = ["assets/search.js", "index.jsonl"]
```

Run `opm index` **before** `opm chunk`, or the site ships the previous index.

The client can be small, because the records carry everything a result needs:

```js
import MiniSearch from 'https://cdn.jsdelivr.net/npm/minisearch@7.2.0/dist/es/index.js';

const records = (await (await fetch('assets/index.jsonl')).text())
  .split('\n').filter((line) => line.trim())
  .map((line) => JSON.parse(line))
  .map((r) => ({ id: r.id, text: r.document, ...r.metadata }));

const index = new MiniSearch({
  fields: ['heading', 'breadcrumb', 'title', 'text'],
  storeFields: ['heading', 'breadcrumb', 'href', 'source', 'title'],
});
index.addAll(records);

const hits = index.search(query, {
  prefix: true,
  fuzzy: 0.2,
  boost: { heading: 4, title: 2, breadcrumb: 2 },
});
```

Three things are worth getting right:

- **Load lazily.** Build the index on the first keystroke, not on page load
  — a few hundred records is comfortably under a megabyte, but it should
  never delay the first page the reader sees.
- **Index whole pages.** With the default `split`, a long section becomes
  several records sharing one `href`, and a note becomes a record of its own,
  so one page fills the result list several times. `granularity = "page"`
  gives one record per page.
- **Group by `title`.** It turns a flat ranking into "where in the corpus
  this is", which is what `breadcrumb` and `title` are there for.

This scales to a few thousand records. Past that the whole index still has to
reach the browser on first search, and a tool that shards its index across
files — e.g. [Pagefind](https://pagefind.app/) — will be more adequate.
