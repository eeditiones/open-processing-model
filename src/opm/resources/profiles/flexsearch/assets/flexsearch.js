/* SPDX-FileCopyrightText: 2026 e-editiones
   SPDX-License-Identifier: CC0-1.0 */

/* The flexsearch profile's search field. The page texts come from
   documents.json (written by search.py after `opm chunk`); the index is built
   from them in the browser the first time the field is used. */

(function () {
  var box = document.querySelector('.opm-search [role="search"]');
  if (!box) return;
  var input = box.querySelector('input');
  var list = box.querySelector('.opm-search__hits');
  var root = box.getAttribute('data-root') || '';
  var limit = parseInt(box.getAttribute('data-limit'), 10) || 20;
  var loading = null;
  var index = null;
  var selected = -1;

  function load() {
    if (!loading) {
      loading = fetch(box.getAttribute('data-index'))
        .then(function (r) { return r.json(); })
        .then(function (documents) {
          index = new FlexSearch.Document({
            tokenize: 'forward',
            encoder: FlexSearch.Charset.LatinBalance,
            document: {
              id: 'id',
              index: ['title', 'content'],
              store: ['url', 'title', 'breadcrumb', 'content']
            }
          });
          documents.forEach(function (doc) { index.add(doc); });
        })
        .catch(function (err) {
          console.error('opm search: could not load the search index', err);
        });
    }
    return loading;
  }

  // Lower case without accents, one entry per character of the original, so
  // a match in the folded text maps back to the same place in the original.
  function fold(text) {
    var out = '';
    for (var i = 0; i < text.length; i++) {
      var c = text[i].normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
      out += c.length === 1 ? c : text[i].toLowerCase()[0] || ' ';
    }
    return out;
  }

  function excerpt(content, terms) {
    var folded = fold(content);
    var at = -1, len = 0;
    terms.forEach(function (term) {
      var i = folded.indexOf(term);
      if (i !== -1 && (at === -1 || i < at)) { at = i; len = term.length; }
    });
    var span = document.createElement('span');
    span.className = 'opm-search__excerpt';
    if (at === -1) {
      span.textContent = content.slice(0, 160) + (content.length > 160 ? ' …' : '');
      return span;
    }
    var start = Math.max(0, content.lastIndexOf(' ', Math.max(0, at - 60)) + 1);
    var end = content.indexOf(' ', Math.min(content.length, at + len + 100));
    if (end === -1) end = content.length;
    var mark = document.createElement('mark');
    mark.textContent = content.slice(at, at + len);
    span.append(
      (start > 0 ? '… ' : '') + content.slice(start, at), mark,
      content.slice(at + len, end) + (end < content.length ? ' …' : '')
    );
    return span;
  }

  function line(className, text) {
    var span = document.createElement('span');
    span.className = className;
    span.textContent = text;
    return span;
  }

  function render(q) {
    list.replaceChildren();
    selected = -1;
    q = q.trim();
    if (!q || !index) {
      list.hidden = true;
      return;
    }
    var hits = index.search(q, { limit: limit, enrich: true, merge: true });
    if (!hits.length) {
      list.append(line('opm-search__empty', 'No results'));
      list.hidden = false;
      return;
    }
    var terms = fold(q).split(/\s+/).filter(Boolean);
    hits.forEach(function (hit) {
      var doc = hit.doc;
      var li = document.createElement('li');
      li.setAttribute('role', 'option');
      var a = document.createElement('a');
      a.href = root + doc.url;
      a.append(line('opm-search__title', doc.title || doc.url));
      if (doc.breadcrumb && doc.breadcrumb !== doc.title) {
        a.append(line('opm-search__breadcrumb', doc.breadcrumb));
      }
      a.append(excerpt(doc.content || '', terms));
      li.append(a);
      list.append(li);
    });
    list.hidden = false;
  }

  function search() {
    var q = input.value;
    load().then(function () {
      if (input.value === q) render(q);
    });
  }

  input.addEventListener('focus', load);
  input.addEventListener('input', search);
  input.addEventListener('keydown', function (ev) {
    var items = list.querySelectorAll('li[role="option"]');
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      if (!items.length) return;
      ev.preventDefault();
      selected = ev.key === 'ArrowDown'
        ? Math.min(selected + 1, items.length - 1)
        : Math.max(selected - 1, 0);
      items.forEach(function (li, i) {
        li.setAttribute('aria-selected', i === selected ? 'true' : 'false');
      });
      items[selected].scrollIntoView({ block: 'nearest' });
    } else if (ev.key === 'Enter') {
      var target = items[selected >= 0 ? selected : 0];
      if (target) {
        ev.preventDefault();
        window.location.href = target.querySelector('a').href;
      }
    } else if (ev.key === 'Escape') {
      list.hidden = true;
    }
  });
  input.addEventListener('focus', function () {
    if (input.value.trim() && list.children.length) list.hidden = false;
  });
  document.addEventListener('click', function (ev) {
    if (!box.contains(ev.target)) list.hidden = true;
  });
})();
