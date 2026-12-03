[#
  The packaged print template: a minimal shell for paged-media CSS, without
  the page layout.
#]
---json
{ "templating": { "extends": "opm/base.html.tpl" }, "theme": { "body": { "classes": ["content", "print"] } } }
---
[% template meta %]<!-- opm-default-print-template: minimal shell for paged-media CSS -->[% endtemplate %]
[% template body %]
  [[ $context?content_html ]]
[% endtemplate %]
