[#
  SPDX-FileCopyrightText: 2026 e-editiones
  SPDX-License-Identifier: CC0-1.0
#]
// Parallel-text edition: the Latin transcription and the Polish translation set
// side by side, aligned segment by segment through @corresp.
//
// Not facing pages (verso Latin / recto Polish): that needs the two texts
// paginated independently and then interleaved with synchronised breaks, and
// Typst exposes no way to flow content into a region and ask what is left over.
// Columns are also the stricter layout — they hold the alignment at every
// segment, where facing pages drift apart as soon as one side runs longer.

[% include "opm_css_fns_default.typ" %]

// The title the ODD's metadata behaviour collected is Typst markup already
// (brackets escaped, say), so it goes into a content block, not a string.
#let doc-title = [[[ ($context?metadata?title?*)[1] ]]]
#let source-label = "[[ replace(($context?source_label[. != ''], 'Transcription')[1], '"', '\"', 'q') ]]"
#let translation-label = "[[ replace(($context?translation_label[. != ''], 'Translation')[1], '"', '\"', 'q') ]]"

#set document(title: doc-title)

#set page(
  paper: "a4",
  margin: (x: 2cm, top: 2.4cm, bottom: 2cm),
  header-ascent: 40%,
  header: context {
    if counter(page).at(here()).first() <= 1 { return none }
    grid(
      columns: (1fr, auto),
      align(left + bottom, text(size: 9pt, style: "italic")[#doc-title]),
      align(right + bottom, text(size: 9pt)[#counter(page).display()]),
    )
    v(2pt)
    line(length: 100%, stroke: 0.5pt + luma(140))
  },
)

#set text(font: ("New Computer Modern", "Times New Roman"), size: 9.5pt)
#set par(justify: true, leading: 0.58em)

// Footnote entries with a hanging marker. Typst's default sets the marker flush
// against the note text; here it sits right-aligned in its own narrow column,
// so the text starts a little after it and turned lines align under the text.
#show footnote.entry: it => {
  let loc = it.note.location()
  let marker = numbering(it.note.numbering, ..counter(footnote).at(loc))
  grid(
    columns: (1.2em, 1fr),
    column-gutter: 0.4em,
    align(right, super(marker)),
    it.note.body,
  )
}

// One row of the parallel text. Consecutive calls are separate grids, but the
// column widths are identical, so the two columns line up down the page and
// Typst is free to break between segments — and inside one, if a segment runs
// longer than the page.
#let opm-parallel-gutter = 1.6em
#let opm-parallel(left-col, right-col) = block(
  above: 0.55em,
  below: 0.55em,
  width: 100%,
  grid(
    columns: (1fr, 1fr),
    column-gutter: opm-parallel-gutter,
    align: top,
    left-col,
    right-col,
  ),
)

// marginalia sets the page margins, overriding the `#set page(margin: …)` above,
// so these numbers decide the measure. The outer column holds the text-critical
// notes (a, b, …), which the ODD sends to the margin; the footnotes are left to
// the commentary.
#show: marginalia.setup.with(
  inner: (far: 1.4cm),
  outer: (far: 1cm, width: 3cm, sep: 0.8em),
  top: 2.4cm,
  bottom: 2.2cm,
)

[[ $context?odd_typst ]]

[% include "opm_css.typ" %]

#align(center)[
  #text(size: 1.35em)[#doc-title]
  #v(1.4em)
]

// Column headings, set with the same grid so they sit over their columns.
#opm-parallel(
  align(center, text(size: 0.9em, style: "italic", fill: luma(80))[#source-label]),
  align(center, text(size: 0.9em, style: "italic", fill: luma(80))[#translation-label]),
)
#v(0.3em)
#line(length: 100%, stroke: 0.5pt + luma(160))
#v(0.6em)

[[ $context?content_typst ]]
