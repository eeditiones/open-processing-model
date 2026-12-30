### iiif: facsimile viewer

Shows the facsimile in the right column. The viewer follows the page breaks of
the transcription, so the facsimile turns with the text.

#### Before you start

1. Switch on TEI Publisher's web components in `opm.toml`:

    ```toml
    [transform.web]
    webcomponents = true
    ```

2. Give your page breaks a facsimile: `<pb facs="…"/>`. For each one,
   `teipublisher.odd` writes the `<pb-facs-link>` element the viewer follows.
3. Choose the viewer below: `pb-tify` if you have IIIF manifests,
   `pb-facsimile` with `base_uri` if you have single images, either on a IIIF
   image server or as plain image files such as PNGs.

#### Settings

| Setting (`[context.features.iiif]`) | Default | Meaning |
|---|---|---|
| `viewer` | `"pb-tify"` | `"pb-tify"` for IIIF manifests, `"pb-facsimile"` for single images from a IIIF image server |
| `base_uri` | `""` | For `pb-facsimile`: the address each image name is added to; with `type = "image"`, a relative one counts from `assets/` |
| `type` | `"iiif"` | For `pb-facsimile`: `"iiif"` for images from a IIIF image server, `"image"` for plain image files (PNG, JPEG) |
| `label` | `"Facsimile"` | Read out by screen readers |

The Shakespeare example uses `pb-tify` with manifests written by `opm iiif`, the
Escher example `pb-facsimile` with the edition's image server.

#### Creating the manifests

A manifest lists the page images of one document. If your images are on a IIIF
image server, `opm iiif` writes the manifests for the whole collection into the
project. `opm chunk` and `opm transform` then publish them unchanged:

```toml
[iiif]
image_base = "https://images.example.org/iiif/2"    # the image server
base_uri = "https://example.org/edition/assets"     # where the manifests are published

[iiif.metadata]                                     # shown by the viewer; optional
Author = "//titleStmt/author"

[transform.web]
webcomponents = true
assets = ["iiif/*"]

# teipublisher.odd then links page breaks to the published manifests
[transform.parameters]
static = "1"
context-path = "{prefix}assets"

[transform.namespaces]
global = "http://teipublisher.com/global"

[transform.variables.global]
data-root = "data"
address-by-id = false
```

```bash
opm iiif      # writes iiif/<document>/manifest.json
opm chunk data
```

Each `<pb>` becomes one page. Its image is the name in `@facs`, without a prefix
such as `iiif:`; `facs="#s1"` leads to the `<graphic>` in the `<facsimile>`
section. Other encodings are described with XPath expressions:

| Setting (`[iiif]`) | Default | Meaning |
|---|---|---|
| `image_base` | none | Address put before each image name; not needed if the documents give full addresses |
| `base_uri` | required | Web address the manifests are published under |
| `version` | `3` | Version of the IIIF Presentation API, `2` or `3` |
| `language` | none | Language code of the texts, e.g. `"en"` (version 3 only) |
| `source` | `"data"` | The documents; manifest paths are relative to it |
| `output_dir` | `"iiif"` | Where the manifests are written |
| `pages` | `"//pb"` | XPath selecting the pages |
| `image` | see above | XPath evaluated on each page: image name or full address |
| `label` | "Page" and `@n` | XPath evaluated on each page, e.g. `"'Folio ' \|\| @n"` |
| `title` | title in the header | XPath evaluated on the document |

- **Version**: `pb-tify` reads version 3 only from pb-components releases after
  3.6.10. opm pins 3.7.0, so version 3 is the default; set `version = 2` only if you
  pin an older `webcomponents_url` or use a viewer that reads version 2 alone.
- **Running it again**: image sizes are taken from the existing manifests, and
  only new images are looked up. Use `--refresh` if images were replaced on the
  server.
- **Unreadable images**: the document gets no new manifest, and `opm iiif` lists
  the addresses. Otherwise the viewer would show wrong images after the gap.
- **Page breaks without an image** are left out, with a warning. The ODD counts
  every `<pb>`, so the facsimile is then shifted for the pages after them.
- **DocBook and JATS**: set `pages` and `image`; the defaults are for TEI.

#### Plain image files

For plain image files, set `type = "image"` and list the images under
`assets` in `[transform.web]`, so opm copies them into the output's
`assets/` folder:

```toml
[transform.web]
assets = ["data/*.png"]

[context.features.iiif]
viewer = "pb-facsimile"
type = "image"
```

With `type = "image"`, a `base_uri` that is not a full web address counts
from the `assets/` folder, so leave it empty when the images sit directly in
it. This works for `opm chunk` and `opm transform` alike.
