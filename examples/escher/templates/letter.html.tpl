[#
  SPDX-FileCopyrightText: 2026 e-editiones
  SPDX-License-Identifier: CC0-1.0

  A letter in one of its two readings. Both chunking runs (opm.toml) use this
  template; the diplomatic run passes the parameter view = "diplomatic",
  which the ODD renders differently and which picks the link of the toolbar
  that is current:

  - edited (B0097/edited/index.html): running text, popovers for names and
    abbreviations, and the register ("Kontexte") in the `before` column;
  - diplomatic (B0097/diplomatic/index.html): line by line as in the
    manuscript, with additions, deletions and hyphens, and the facsimile in
    the `after` column. Hovering over a line shows its crop of the page above
    it and moves the viewer to the line (escher.js).

  The page is opm's packaged layout in the "paper" theme
  (opm-theme-paper.css, EB Garamond for the text, Alegreya Sans for the
  furniture); letter.css adds what a letter needs on top. The navigation
  above the letter, the register and the facsimile come from the
  edition-navigation, registers and iiif profiles ([project] profiles in
  opm.toml).
#]
---toml
[theme.body]
classes = ["opm-reader", "escher"]

[theme.layout.before]
width = "16rem"
label = "Kontexte"

[theme.layout.after]
width = "26rem"

[templating]
extends = "opm/layout.html.tpl"
---
[% template title %]
<title>[[ (normalize-space($context?fragments?breadcrumbs), $context?site_name)[. != ''][1] ]]</title>
[% endtemplate %]

[# As in the edition: the letter list, then the letter's signature. The title
   itself heads the letter. #]
[% template breadcrumb %]
  <a href="[[ ($context?index_url, $context?site_root || 'index.html')[string(.) != ''][1] ]]">Briefe</a>[% if $context?document %] · AES [[ substring-before($context?document || '/', '/') ]][% endif %]
[% endtemplate %]

[# The two readings of the letter, as links: each sits in a directory of
   its own inside the letter's, B0097/edited/ and B0097/diplomatic/. #]
[% template toggle %]
  [% let $diplomatic = $context?parameters?view = 'diplomatic' %]
  <li class="view-switch">
    <nav aria-label="Ansicht">
      <a href="../edited/index.html" aria-current="![[ if (not($diplomatic)) then 'page' else () ]]">Edierter Text</a>
      <a href="../diplomatic/index.html" aria-current="![[ if ($diplomatic) then 'page' else () ]]">Diplomatischer Text</a>
    </nav>
  </li>
  [% endlet %]
[% endtemplate %]

<div class="opm-reader-page opm-reader-page--chunk">
  <div class="opm-reader-body">
    [% if $context?fragments?letter_head %]
    <header class="letter-head">
      [[ $context?fragments?letter_head ]]
    </header>
    [% endif %]

    <article class="content letter-text[[ if ($context?parameters?view = 'diplomatic') then ' letter-text--diplomatic' else () ]]" id="letter-content" lang="[[ ($context?lang[. != ''], 'de')[1] ]]" 
      data-iiif-base="[[ $context?features?iiif?base_uri ]]">
      [[ $context?content_html ]]
    </article>
  </div>
</div>

[% template body_end %]
  <script src="[[ $context?assets ]]/escher.js"></script>
[% endtemplate %]
