[#
  SPDX-FileCopyrightText: 2026 e-editiones
  SPDX-License-Identifier: CC0-1.0

  The chronology (chronologie.html): the events of data/events.xml as
  odd/events.odd renders them, one list item per event in date order,
  grouped here by year.

  Above them, a timeline: one bar per year from the first to the last, as
  tall as the year's number of events, so years without events show as
  gaps. A bar links to its year; the script at the end marks the bar of the
  year being read.
#]
---toml
[theme.body]
classes = ["chronology-page"]

# No toolbar: the page has no breadcrumb or prev/next.
[features.toolbar]
enabled = false

[templating]
extends = "opm/layout.html.tpl"
---
[% let $events = parse-xml-fragment(string($context?content_html))//*:li[@data-year] %]
[% let $years = distinct-values($events/@data-year) %]
[% let $counts = map:merge(for $year in $years return map { $year: count($events[@data-year = $year]) }) %]
[% let $most = max($counts?*) %]
<div class="chronology">
  <header class="chronology__head">
    <h1>[[ $context?page_title ]]</h1>
    <p class="chronology__count">[[ count($events) ]] Ereignisse, [[ $years[1] ]]–[[ $years[last()] ]]</p>
  </header>
  <nav class="timeline" aria-label="Jahre">
    [% for $year in (xs:integer($years[1]) to xs:integer($years[last()])) ! string() %]
    [% let $count = ($counts($year), 0)[1] %]
    <div class="timeline__year">
      [% if $count gt 0 %]
      <a class="timeline__bar" href="#year-[[ $year ]]" style="--share: [[ $count div $most ]]" title="[[ $year ]]: [[ $count ]] [[ if ($count = 1) then 'Ereignis' else 'Ereignisse' ]]"><span class="timeline__label">[[ $year ]]</span></a>
      [% endif %]
      [% if ends-with($year, '0') %]<span class="timeline__decade" aria-hidden="true">[[ $year ]]</span>[% endif %]
    </div>
    [% endlet %]
    [% endfor %]
  </nav>
  [% for $year in $years %]
  <section class="chronology__year" id="year-[[ $year ]]">
    <h2>[[ $year ]]</h2>
    <ol class="chronology__list">
      [[ $events[@data-year = $year] ]]
    </ol>
  </section>
  [% endfor %]
</div>
[% endlet %][% endlet %][% endlet %][% endlet %]

[% template body_end %]
<script>
  // Marks the timeline bar of the year at the top of the window.
  (function () {
    var bars = {};
    document.querySelectorAll('.timeline__bar').forEach(function (bar) {
      bars[bar.getAttribute('href').slice(1)] = bar;
    });
    var current = null;
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var bar = bars[entry.target.id];
        if (!bar || bar === current) return;
        if (current) current.removeAttribute('aria-current');
        bar.setAttribute('aria-current', 'location');
        current = bar;
      });
    }, { rootMargin: '-30% 0px -65% 0px' });
    document.querySelectorAll('.chronology__year').forEach(function (section) {
      observer.observe(section);
    });
  })();
</script>
[% endtemplate %]
