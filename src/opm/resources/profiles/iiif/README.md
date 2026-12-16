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

The Shakespeare example uses `pb-tify` with manifests it ships itself, the
Escher example `pb-facsimile` with the edition's image server.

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
