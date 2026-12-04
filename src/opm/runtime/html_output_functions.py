# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""HTML5 serialisation for the TEI processing model."""

from __future__ import annotations

from lxml import etree

from opm.runtime.output_functions import (
    PMResult,
    TEI_NS,
    XLINK_HREF,
    XML_ID,
    ProcessingModelFunctions,
    add_lang_attrs,
    apply_pb_template,
    classes,
    is_lemma_range_note,
    lemma_range_markers,
    normalize,
    note_element_id,
    note_for_anchor,
    param_str,
    child_nodes,
)


class HtmlOutputFunctions(ProcessingModelFunctions):
    """Serialise to HTML5 using lxml elements."""

    def finish(self, config, nodes: list) -> list:
        """HTML pipeline has no ``finish`` normalisation; return *nodes* unchanged."""
        return nodes

    @staticmethod
    def _el(tag, cls, node):
        """Create an element with a class attribute and language attributes."""
        el = etree.Element(tag)
        el.set('class', classes(*cls))
        add_lang_attrs(el, node)
        xml_id = node.get(XML_ID) if node is not None else None
        if xml_id and not el.get('id'):
            el.set('id', xml_id)
        return el

    def block(self, config, node, cls, content) -> PMResult:
        el = self._el('div', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def inline(self, config, node, cls, content) -> PMResult:
        el = self._el('span', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def paragraph(self, config, node, cls, content) -> PMResult:
        el = self._el('p', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def heading(self, config, node, cls, content, level) -> PMResult:
        try:
            lvl = int(level) if level is not None else 1
        except (TypeError, ValueError):
            lvl = 1
        el = self._el(f'h{max(1, min(6, lvl))}', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def section(self, config, node, cls, content) -> PMResult:
        el = self._el('section', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def body(self, config, node, cls, content) -> PMResult:
        el = self._el('body', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    @staticmethod
    def _append_style_once(head_el: etree._Element, css: str | None) -> None:
        if not css:
            return
        for child in head_el.findall('style'):
            if (child.text or '') == css:
                return
        st = etree.SubElement(head_el, 'style')
        st.set('type', 'text/css')
        st.text = css

    def _append_odd_css(self, config, head_el: etree._Element) -> None:
        self._append_style_once(head_el, config.odd_css)

    def document(self, config, node, cls, content) -> PMResult:
        el = self._el('html', cls, node)
        # Create proper HTML structure with head and body
        head = etree.Element('head')
        meta = etree.SubElement(head, 'meta')
        meta.set('charset', 'utf-8')
        el.append(head)
        body = etree.SubElement(el, 'body')
        config.apply_children(config, node, content, body)
        odd_css = config.odd_css
        if odd_css:
            self._append_odd_css(config, head)
        return [el]

    def pass_through(self, config, node, cls, content) -> PMResult:
        """Render content without adding a wrapper element."""
        result = []
        for item in normalize(content):
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, etree._Element):
                sub = (config.apply(config, child_nodes(node))
                       if item is node
                       else config.apply(config, [item]))
                result.extend(sub)
        return result

    NSMAP = {'tei': TEI_NS}

    def list(self, config, node, cls, content, type=None) -> PMResult:
        # Output <dl> if node has tei:label children, else <ul>/<ol>
        if node.xpath('tei:label', namespaces=self.NSMAP):
            el = self._el('dl', cls, node)
            config.apply_children(config, node, content, el)
            return [el]
        effective = type or node.get('type')
        tag = 'ol' if effective == 'ordered' else 'ul'
        el = self._el(tag, cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def list_item(self, config, node, cls, content, n=None) -> PMResult:
        # Output <dt>/<dd> if parent has labels and this item has a preceding label
        parent = node.getparent()
        if parent is not None and parent.xpath('tei:label', namespaces=self.NSMAP):
            label = node.xpath('preceding-sibling::*[1][self::tei:label]', namespaces=self.NSMAP)
            if label or n is not None:
                dt = self._el('dt', cls, node)
                if label:
                    config.apply_children(config, label[0], [label[0]], dt)
                elif n is not None:
                    dt.text = str(n)
                dd = self._el('dd', cls, node)
                config.apply_children(config, node, content, dd)
                return [dt, dd]
        el = self._el('li', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def link(self, config, node, cls, content, uri, target, optional) -> PMResult:
        if isinstance(uri, etree._Element):
            href = uri.get(XLINK_HREF)
        else:
            href = uri
        el = etree.Element('a')
        el.set('class', classes(*cls))
        if href:
            el.set('href', str(href))
        if target:
            el.set('target', str(target))
        add_lang_attrs(el, node)
        config.apply_children(config, node, content, el)
        return [el]

    def table(self, config, node, cls, content) -> PMResult:
        el = self._el('table', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def row(self, config, node, cls, content) -> PMResult:
        el = self._el('tr', cls, node)
        config.apply_children(config, node, content, el)
        return [el]

    def cell(self, config, node, cls, content, type=None) -> PMResult:
        el = etree.Element('th' if type == 'head' else 'td')
        el.set('class', classes(*cls))
        if node.get('cols'):
            el.set('colspan', node.get('cols'))
        if node.get('rows'):
            el.set('rowspan', node.get('rows'))
        add_lang_attrs(el, node)
        config.apply_children(config, node, content, el)
        return [el]

    def figure(self, config, node, cls, content, title=None) -> PMResult:
        el = etree.Element('figure')
        el.set('class', classes(*cls))
        config.apply_children(config, node, content, el)
        if title:
            cap = etree.SubElement(el, 'figcaption')
            add_lang_attrs(cap, node)
            config.apply_children(config, node, title, cap)
        return [el]

    def graphic(self, config, node, cls, content, url,
                width, height, scale, title) -> PMResult:
        _ = content
        el = etree.Element('img')
        el.set('class', classes(*cls))
        if isinstance(url, etree._Element):
            href = url.get(XLINK_HREF)
        else:
            href = str(url) if url else None
        if href:
            el.set('src', href)
        style = '; '.join(filter(None, [
            f'width: {width}'   if width  else None,
            f'height: {height}' if height else None,
            f'scale: {scale}'   if scale  else None,
        ]))
        if style:
            el.set('style', style)
        xml_id = node.get(XML_ID)
        if xml_id:
            el.set('id', xml_id)
        return [el]

    def note(self, config, node, cls, content, place=None, label=None) -> PMResult:
        """Emit note - margin notes as inline spans, others as footnotes.

        A footnote body is deferred to [`RunState`][opm.runtime.context.RunState]
        and placed by
        [`inject_cached_footnotes`][opm.runtime.pm_runtime.inject_cached_footnotes]
        at the end of the run, which is where a
        [`footnote_order`][opm.runtime.context.RenderContext]
        hook may reorder it. The label is also kept as ``data-n`` — as
        [`PrintOutputFunctions.note`][opm.runtime.print_output_functions.PrintOutputFunctions.note]
        does — so CSS can tell a note carrying its own ``@n`` from one numbered
        by the running counter without parsing the marker back out.

        Lemma ranges (``<anchor type="note"/>`` … ``<note target="…">``) show
        ``a-`` at the start, ``-a`` at the end, and ``a-a`` on the footnote.
        """
        # An ODD param whose XPath selected nothing arrives as an empty
        # sequence, not as None — the stand-off ``anchor`` models look the note
        # up in a ``listAnnotation`` the document may not have.
        label_s = param_str(label) or None
        place_s = param_str(place) or None

        # Start of a lemma range: the ODD passes place="start" and the label
        # of the note that closes the range. Emit only the opening marker.
        if place_s == 'start':
            return self._lemma_range_start(config, node, cls, label_s)

        # Such a lookup that found neither content nor a label is not a note:
        # emit nothing rather than an empty numbered entry, and leave both
        # counters alone.
        if place_s != 'margin' and not label_s and isinstance(content, (list, tuple)) \
                and not content:
            return []

        # A note without an id of its own still needs a unique one for the
        # ``#fn_…`` link. Its own counter, not the running note number: a
        # labelled note leaves that one alone (see below), so two of them would
        # otherwise collide on the same id.
        safe_id = note_element_id(node, str(config.state.next_id()))

        # Margin notes: output inline span(s), not footnotes
        if place_s == 'margin':
            result = []
            if label_s:
                # Label reference span
                ref_span = self._el('span', list(cls) + ['margin-note-ref'], node)
                config.apply_children(config, node, [label_s], ref_span)
                result.append(ref_span)
                # Margin note content with label
                note_span = self._el('span', list(cls) + ['margin-note'], node)
                n_span = etree.SubElement(note_span, 'span')
                n_span.set('class', 'n')
                n_span.text = label_s
                n_span.tail = ' '
                config.apply_children(config, node, content, note_span)
                result.append(note_span)
            else:
                # Margin note without label
                note_span = self._el('span', list(cls) + ['margin-note'], node)
                note_span.set('id', f'margin_ref_{safe_id}')
                config.apply_children(config, node, content, note_span)
                result.append(note_span)
            return result

        # Footnote handling (default). A note carrying its own ``@n`` does not
        # draw on the running counter — otherwise the two series of a critical
        # edition share one sequence and the numbered commentary skips every
        # value the lettered apparatus took (1, 3, 4, 7, …).
        range_note = bool(label_s) and is_lemma_range_note(node)
        if label_s:
            counter = config.state.note_counter
            if range_note:
                _start, ref_marker, fn_marker = lemma_range_markers(label_s)
            else:
                ref_marker = fn_marker = label_s
        else:
            counter = config.state.next_note()
            ref_marker = fn_marker = str(counter)

        ref_span = etree.Element('span')
        ref_span.set('id', f'fnref_{safe_id}')
        ref_span.set('style', 'display:inline-block')
        ref_span.set('class', classes(*cls))
        if label_s:
            ref_span.set('data-n', label_s)
            if range_note:
                ref_span.set('data-range', 'end')
        a = etree.SubElement(ref_span, 'a')
        a.set('class', 'note')
        a.set('rel', 'footnote')
        a.set('href', f'#fn_{safe_id}')
        a.text = ref_marker

        dl = etree.Element('dl')
        dl.set('class', 'footnote')
        dl.set('id', f'fn_{safe_id}')
        if label_s:
            dl.set('data-n', label_s)
            if range_note:
                dl.set('data-range', 'end')
        dt = etree.SubElement(dl, 'dt')
        dt.set('class', 'fn-number')
        dt.text = fn_marker
        dd = etree.SubElement(dl, 'dd')
        dd.set('class', 'fn-content')
        add_lang_attrs(dd, node)
        config.apply_children(config, node, content, dd)
        back = etree.SubElement(dd, 'a')
        back.set('class', 'fn-back')
        back.set('href', f'#fnref_{safe_id}')
        back.text = '↩'

        config.state.add_note(
            dl,
            number=counter,
            label=label_s,
            anchor=f'fn_{safe_id}',
            place=place_s,
            node=node,
        )
        return [ref_span]

    def _lemma_range_start(self, config, node, cls, label_s: str | None) -> PMResult:
        """Opening marker of a lemma range (``a-``), linking to the end note."""
        if not label_s:
            return []
        start_marker, _end, _fn = lemma_range_markers(label_s)
        end_note = note_for_anchor(node)
        if end_note is not None:
            safe_id = note_element_id(end_note, str(config.state.next_id()))
        else:
            safe_id = note_element_id(node, str(config.state.next_id()))

        ref_span = etree.Element('span')
        ref_span.set('style', 'display:inline-block')
        ref_span.set('class', classes(*cls, 'note-range-start'))
        ref_span.set('data-n', label_s)
        ref_span.set('data-range', 'start')
        a = etree.SubElement(ref_span, 'a')
        a.set('class', 'note')
        a.set('rel', 'footnote')
        a.set('href', f'#fn_{safe_id}')
        a.text = start_marker
        return [ref_span]

    def cit(self, config, node, cls, content, source=None) -> PMResult:
        el = self._el('blockquote', cls, node)
        config.apply_children(config, node, content, el)
        if source is not None and source != []:
            cite = etree.SubElement(el, 'cite')
            config.apply_children(config, node, source, cite)
        return [el]

    def webcomponent(self, config, node, cls, content, name, optional=None) -> PMResult:
        # Without the JS bundle, custom elements are unknown inline tags and the
        # browser collapses whitespace — fatal for code listings. Degrade to a
        # real <pre><code> (same path print always takes: webcomponents=False).
        if not config.webcomponents and name == 'pb-code-highlight':
            language = (optional or {}).get('language')
            return self.code(config, node, cls, content, language=language)

        el = etree.Element(name)
        el.set('class', classes(*cls))
        xml_id = node.get(XML_ID)
        if xml_id:
            el.set('id', xml_id)
        for k, v in (optional or {}).items():
            if isinstance(v, bool):
                if v:
                    el.set(k, k)
            else:
                el.set(k, str(v))
        config.apply_children(config, node, content, el)
        return [el]

    def code(self, config, node, cls, content, language=None) -> PMResult:
        """Emit a ``<pre><code>`` block so whitespace is preserved without JS.

        ``data-language`` is omitted when web components are on: Prism in
        pb-components would otherwise re-highlight already-rendered listings
        (Pygments spans from ``tp:highlight``, or the source itself).
        """
        pre = self._el('pre', cls, node)
        code_el = etree.SubElement(pre, 'code')
        if (
            language is not None
            and not isinstance(language, (list, tuple))
            and not config.webcomponents
        ):
            lang = str(language).strip()
            if lang:
                code_el.set('data-language', lang)
        config.apply_children(config, node, content, code_el)
        return [pre]

    def omit(self, config, node, cls, content) -> PMResult:
        return []

    def index(self, config, node, cls, content, type=None) -> PMResult:
        return []

    def break_(self, config, node, cls, content, type=None, label=None) -> PMResult:
        kind = (type or '').lower()
        if kind == 'page':
            el = self._el('span', cls, node)
            config.apply_children(config, node, label if label is not None else [], el)
            return [el]
        # Column breaks must be real block elements: Chromium ignores
        # ``break-before: column`` on ``<br>``, which collapses Folio pages
        # into a single tall column. Line breaks stay as ``<br>``.
        el = etree.Element('div' if kind == 'column' else 'br')
        el.set('class', classes(*cls))
        # Surface @n (ODD label param) so CSS can skip Folio ``cb[@n='1']``
        # start-of-column markers while breaking on later columns.
        if label is not None and not isinstance(label, (list, tuple)):
            n = str(label).strip()
            if n:
                el.set('data-n', n)
        elif node is not None:
            n = (node.get('n') or '').strip()
            if n:
                el.set('data-n', n)
        return [el]

    def anchor(self, config, node, cls, content, id=None) -> PMResult:
        el = etree.Element('span')
        if id:
            el.set('id', str(id))
        el.set('class', classes(*cls))
        add_lang_attrs(el, node)
        return [el]

    def alternate(self, config, node, cls, content, default, alternate, optional=None) -> PMResult:
        if config.webcomponents:
            outer = etree.Element('pb-popover')
            if cls:
                outer.set('class', classes(*cls))
            d = etree.SubElement(outer, 'span')
            d.set('slot', 'default')
            config.apply_children(config, node, default, d)
            if alternate is not None:
                a = etree.SubElement(outer, 'template')
                a.set('slot', 'alternate')
                config.apply_children(config, node, alternate, a)
            return [outer]
        alt_parts = list(cls) + ['alternate'] if cls is not None else ['alternate']
        outer = self._el('span', alt_parts, node)
        d = etree.SubElement(outer, 'span')
        config.apply_children(config, node, default, d)
        if alternate is not None:
            a = etree.SubElement(outer, 'span')
            a.set('class', 'altcontent')
            config.apply_children(config, node, alternate, a)
        return [outer]

    def glyph(self, config, node, cls, content) -> PMResult:
        if content == 'char:EOLhyphen':
            return ['\u00ad']
        return []

    def text(self, config, node, cls, content) -> PMResult:
        out = []
        for item in normalize(content):
            if isinstance(item, str):
                out.append(item)
            else:
                out.append(str(item))
        return out

    def metadata(self, config, node, cls, content) -> PMResult:
        el = etree.Element('head')
        el.set('class', classes(*cls))
        title_el = node.find(f'.//{{{TEI_NS}}}fileDesc/{{{TEI_NS}}}titleStmt/{{{TEI_NS}}}title')
        if title_el is None:
            title_el = node.find('.//fileDesc/titleStmt/title')
        t = etree.SubElement(el, 'title')
        if title_el is not None:
            t.text = ''.join(title_el.itertext())
        meta = etree.SubElement(el, 'meta')
        meta.set('charset', 'utf-8')
        return [el]

    def title(self, config, node, cls, content) -> PMResult:
        el = etree.Element('title')
        el.set('class', classes(*cls))
        add_lang_attrs(el, node)
        config.apply_children(config, node, content, el)
        return [el]

    def match(self, config, node, cls, content) -> PMResult:
        el = etree.Element('mark')
        el.set('class', classes(*cls))
        add_lang_attrs(el, node)
        config.apply_children(config, node, content, el)
        return [el]

    def template(self, config, node, cls, template_str: str, params: dict) -> PMResult:
        return apply_pb_template(template_str, params, config)
