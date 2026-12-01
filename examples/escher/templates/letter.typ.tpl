[#
  SPDX-FileCopyrightText: 2026 e-editiones
  SPDX-License-Identifier: CC0-1.0
#]
// An Escher letter for print, in the edited reading of the web page: running
// text with the alignment of the manuscript (dateline and signature to the
// right, opener and closer as written), deletions left out, underlining in
// italics. The transcriber's remarks ("verschnörkelt", "am linken
// Seitenrand:") stand in the outer margin beside their line, with the pages of
// the letter; the commentary is set as footnotes.
//
// The ODD's typst and plain models decide what is printed; this template
// decides how the classes they leave (para, right, dateline, …) look.

[% include "opm_css_fns_default.typ" %]

// Metadata from the ODD's teiHeader models is Typst markup already, so it goes
// into content blocks, not strings.
#let letter-title = [[[ ($context?metadata?title?*)[1] ]]]
#let letter-id = [[[ ($context?metadata?letter_id?*)[1] ]]]
#let letter-shelfmark = [[[ ($context?metadata?shelfmark?*)[1] ]]]
#let letter-keywords = [[[ ($context?metadata?keywords?*)[1] ]]]

#let ink-muted = luma(90)
#let ink-faint = luma(130)

#set document(title: letter-title)
#set text(lang: "de", font: ("EB Garamond", "Libertinus Serif"), size: 11.5pt)
#set par(justify: true, leading: 0.62em, spacing: 0.75em)

#set page(
  paper: "a4",
  header: context {
    if counter(page).get().first() <= 1 { return none }
    set text(size: 9pt, fill: ink-muted)
    grid(
      columns: (1fr, auto),
      align(left, emph(letter-title)),
      align(right, letter-id),
    )
  },
  footer: context align(center, text(size: 9pt, fill: ink-muted, counter(page).display())),
)

// The commentary.
#set footnote.entry(separator: line(length: 30%, stroke: 0.4pt + ink-faint), gap: 0.5em)
#show footnote.entry: set text(size: 9pt)

// Classes of the ODD's models. A paragraph is wrapped twice: in "para" and in
// its @rend (indent, left, center, right); a part of the letter (dateline,
// opener, closer, signature, postscript) wraps its paragraphs.
#let opm-css-fns = opm-css-fns + (
  para: (body) => block(width: 100%, spacing: 0.75em, body),
  // A block holding only inline content makes no paragraph of its own, so
  // the indent needs an explicit one.
  indent: (body) => par(first-line-indent: (amount: 1.5em, all: true), body),
  left: (body) => align(left, body),
  center: (body) => align(center, body),
  right: (body) => align(right, body),
  dateline: (body) => block(width: 100%, below: 1.6em, body),
  opener: (body) => block(width: 100%, below: 1.2em, body),
  closer: (body) => block(width: 100%, above: 1.4em, body),
  signature: (body) => block(width: 100%, below: 1em, body),
  postscript: (body) => block(width: 100%, above: 3em, body),
  page-break: (body) => text(fill: ink-faint, body),
  // The ODD's vertical-align rendition has no Typst counterpart of its own.
  sup: (body) => super(body),
)

// marginalia sets the page margins, overriding any `#set page(margin: …)`:
// these numbers decide the measure. The outer column holds the transcriber's
// remarks and the page numbers of the letter.
#show: marginalia.setup.with(
  inner: (far: 2.4cm),
  outer: (far: 1.4cm, width: 3.4cm, sep: 0.9em),
  top: 2.6cm,
  bottom: 2.6cm,
)

// Margin notes in italics, ragged, not raised: they describe the hand, not
// the text.
#let opm-css-fns = opm-css-fns + (
  marginnote: (body, marker: none) => opm-marginnote(
    text-style: (size: 8.5pt, fill: ink-muted, style: "italic"),
    shift: true,
    body,
  ),
)

[[ $context?odd_typst ]]

[% include "opm_css.typ" %]

// Letter head: title, number and shelfmark, keywords.
#block(width: 100%, below: 2.2em)[
  #set par(justify: false)
  #block(below: 0.9em, text(size: 17pt, letter-title))
  #set text(size: 9.5pt, fill: ink-muted)
  #block(above: 1em, below: 0.45em)[#letter-id #h(0.4em)|#h(0.4em) #letter-shelfmark]
  [% if normalize-space(string(($context?metadata?keywords?*)[1])) != '' %]#block(spacing: 0.45em)[Schlagwörter: #letter-keywords]
  [% endif %]#block(above: 1em, line(length: 100%, stroke: 0.5pt + ink-faint))
]

[[ $context?content_typst ]]
