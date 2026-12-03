### flexsearch: search in the browser

Adds a search field to the menu bar. As you type, it lists the pages that
contain your words, with a short excerpt around the first match. Search runs
entirely in the browser with [FlexSearch](https://github.com/nextapps-de/flexsearch):
`opm chunk` writes the text of every page to `assets/search/documents.json`,
and the page builds its search index from that file the first time someone
uses the field.

#### Before you start

Nothing to prepare. Run `opm chunk` and the search field appears on every page.
Pages from a single `opm transform` have no search field. To decide what a
search result is, a whole document or a single page, set `granularity` in the
`[index]` section of `opm.toml`.

The FlexSearch library itself is loaded from the jsDelivr CDN, so readers need
an internet connection. To host it yourself, download it and point `url` at
your copy.

#### Settings

| Setting (`[context.features.flexsearch]`) | Default | Meaning |
|---|---|---|
| `base` | `"search"` | Folder below `assets/` the page texts go into |
| `placeholder` | `"Search"` | Text shown in the empty search field |
| `limit` | `20` | Most results shown at a time |
| `url` | FlexSearch 0.8 on jsDelivr | Where the FlexSearch library is loaded from |

The page texts come from the same records as `opm index`, so the `[index]`
section of `opm.toml` applies. See [Search indexing](search-indexing.md).

#### flexsearch or pagefind?

Both search the whole site without a server. flexsearch is simpler: one small
script, one JSON file, and a search field that fits into the menu bar. But the
browser loads the full text of the site before the first search. For an
edition of a few hundred pages that is fine; for a large corpus, the
`pagefind` profile is the better choice, as it loads only the parts of its
index a search needs.
