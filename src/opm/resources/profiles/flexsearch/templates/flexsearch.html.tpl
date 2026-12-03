[#
  Blocks the flexsearch profile adds to every page of a chunked site: the
  search field in the menubar and the scripts behind it. search.py writes
  the page texts to assets/<base>/documents.json once all pages are
  written; flexsearch.js builds the index from them in the browser. A
  project switches them off with [context.features.flexsearch] enabled = false.

  Only pages of a chunked site (chunk pages and the collection index, which
  carry site_root) get them: a single `opm transform` writes no page texts.
#]
<template>
    [% template scripts %]
    [% if $context?features?flexsearch?enabled and exists($context?site_root) %]
    <script defer src="[[ $context?features?flexsearch?url ]]"></script>
    <script defer src="[[ $context?site_root ]]assets/flexsearch.js"></script>
    [% endif %]
    [% endtemplate %]

    [% template menu.toggles %]
    [% if $context?features?flexsearch?enabled and exists($context?site_root) %]
    [% let $settings = $context?features?flexsearch %]
    <li class="opm-search">
      <div role="search" data-index="[[ $context?site_root ]]assets/[[ $settings?base ]]/documents.json"
        data-root="[[ $context?site_root ]]" data-limit="[[ $settings?limit ]]">
        <input type="search" placeholder="[[ $settings?placeholder ]]" aria-label="[[ $settings?placeholder ]]"
          autocomplete="off" spellcheck="false">
        <ul class="opm-search__hits" hidden></ul>
      </div>
    </li>
    [% endlet %]
    [% endif %]
    [% endtemplate %]
</template>
