# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Typst serialisation for the TEI processing model."""

from __future__ import annotations

import re

from lxml import etree

from opm.runtime.markdown_output_functions import (
    _get_css_map,
    _join_buf,
    apply_markdown_finish_regexes,
    resolve_inter_element_space,
)
from opm.runtime.output_functions import (
    PMResult,
    TemplateOutput,
    XLINK_HREF,
    XML_ID,
    ProcessingModelFunctions,
    apply_children_without_normalization,
    apply_pb_template,
    literal_code_body,
    child_nodes,
    maybe_normalize_text,
    normalize,
    param_str,
    should_preserve_whitespace,
)

TYPST_INDENT = '  '



_HTML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
# A tag leaked from a web template: `<name …>` or `</name>`. Not an escaped `\<`
# from document text ("LESS-THAN SIGN (<) and …").
_HTML_TAG_RE = re.compile(r'(?<!\\)</?[A-Za-z][^<>]*>')
_FENCED_CODE_RE = re.compile(r'```[^\n]*\n.*?```', re.DOTALL)


def typst_ident_from_class(class_name: str) -> str:
    """Map a CSS class name (e.g. ``tei-pb2``) to a valid Typst identifier."""
    return class_name.replace('-', '_').replace(':', '_')

# CSS properties → Typst wrappers (outermost first)
_CSS_TO_TYPST_WRAPPERS = [
    ('font-weight', 'bold', 'strong'),
    ('font-style', 'italic', 'emph'),
    ('font-style', 'oblique', 'emph'),
    ('font-variant', 'small-caps', 'smallcaps'),
    ('text-decoration', 'line-through', 'strike'),
    ('text-decoration', 'underline', 'underline'),
    ('vertical-align', 'super', 'super'),
    ('vertical-align', 'sub', 'sub'),
]


def _css_typst_wrap(config: dict, cls: list, inner: str) -> str:
    """Wrap *inner* with Typst functions derived from CSS classes (simple_* / tei-*)."""
    css_map = _get_css_map(config)
    class_names: set[str] = set()
    for item in cls:
        if item:
            for name in str(item).split():
                class_names.add(name)
    combined: dict = {}
    for name in class_names:
        if name in css_map:
            combined.update(css_map[name])
    if not combined:
        return inner
    result = inner
    for prop, val_fragment, fn in _CSS_TO_TYPST_WRAPPERS:
        css_val = combined.get(prop, '')
        if val_fragment in css_val:
            # Bracket form avoids ``strong(NB:)`` being parsed as a named argument.
            result = f'{fn}[{result}]'
    return result


def css_length_to_typst(val: str | int | float | None) -> str | None:
    """Map a CSS length (e.g. ``512px``) to a Typst length literal."""
    if val is None:
        return None
    s = str(val).strip().strip('"').strip("'")
    if not s:
        return None
    m = re.match(r'^([\d.]+)\s*(px|pt|mm|cm|in|em|rem|%)?$', s, re.IGNORECASE)
    if not m:
        return s
    num_s, unit = m.group(1), (m.group(2) or '').lower()
    if unit == 'px':
        pt = float(num_s) * 0.75
        return f'{int(pt)}pt' if pt == int(pt) else f'{pt}pt'
    if unit == 'in':
        return f'{num_s}in'
    if unit:
        return f'{num_s}{unit}'
    return num_s


def escape_typst_text_node(text: str) -> str:
    """Escape Typst special characters in a raw XML text node.

    Only call on document-derived text — never on generated Typst markup.
    No protect/restore is needed because these strings contain no pre-generated
    Typst identifiers or markup.
    """
    # Backslash first, so the escapes added below are not escaped again.
    text = text.replace('\\', '\\\\')
    for ch in '#$@*_[]<`~(':
        # [ ] end or open content blocks, < a label, ` raw text, ~ a
        # non-breaking space; ( right after a call (`#link(…)[…](no date)`)
        # would be read as more arguments.
        text = text.replace(ch, '\\' + ch)
    # A text node can follow a call (`#strong[…]`); a leading `.word` would be
    # read as field access on its result.
    if text.startswith('.'):
        text = '\\' + text
    # A line opening with a list, enum, term or heading marker (`1. `, `- `,
    # `+ `, `/ `, `= `) would become that element: "1. Abdruck" at the start of
    # a note turns into an enumerated item. A text node may begin a line, so
    # its start counts as one; escaping where it does not is harmless.
    text = _LINE_START_MARKER.sub(_escape_line_start_marker, text)
    # // opens a comment, which also swallows the rest of a bare URL.
    return text.replace('//', '/\\/')


_LINE_START_MARKER = re.compile(r'(^|\n)([ \t]*)(\d+\.|[-+/]|=+)(?=\s|$)')


def _escape_line_start_marker(m: re.Match) -> str:
    marker = m.group(3)
    escaped = marker[:-1] + '\\.' if marker.endswith('.') else '\\' + marker
    return m.group(1) + m.group(2) + escaped


def escape_typst_underscores(text: str) -> str:
    """Escape lone ``_`` characters except paired ``_emphasis_`` spans from ``@rend``.

    Preserves ``#tei_*`` identifiers and does not treat long spans
    crossing ``[``/``]`` as emphasis.
    """
    protected: list[str] = []

    def protect(m: re.Match) -> str:
        protected.append(m.group(0))
        return f'\x00{len(protected) - 1}\x00'

    t = text
    t = re.sub(r'#[A-Za-z][A-Za-z0-9_]*', protect, t)
    emphasis = re.compile(r'(?<![\w\\])_([^_\n\[\]#:]+?)_(?![\w])')
    t = emphasis.sub(protect, t)
    t = t.replace('_', '\\_')
    for i, orig in enumerate(protected):
        t = t.replace(f'\x00{i}\x00', orig)
    return t


def escape_typst_asterisks(text: str) -> str:
    """Escape lone ``*`` so prose like ``foo * bar`` is not parsed as bold markup.

    Preserves paired ``*bold*`` spans emitted by the pipeline.
    """
    protected: list[str] = []

    def protect(m: re.Match) -> str:
        protected.append(m.group(0))
        return f'\x00{len(protected) - 1}\x00'

    t = text
    t = re.sub(r'#[A-Za-z][A-Za-z0-9_]*', protect, t)
    t = re.sub(r'(?<![\\*])\*([^*\n\[\]]+?)\*(?![*])', protect, t)
    t = t.replace('*', '\\*')
    for i, orig in enumerate(protected):
        t = t.replace(f'\x00{i}\x00', orig)
    return t


def escape_typst_hashes(text: str) -> str:
    """Escape ``#`` not starting a valid Typst identifier.

    Preserves ``#func[...]`` / ``#func(...)`` calls emitted by the pipeline.
    """
    protected: list[str] = []

    def protect(m: re.Match) -> str:
        protected.append(m.group(0))
        return f'\x00{len(protected) - 1}\x00'

    t = re.sub(r'#[A-Za-z_][A-Za-z0-9_]*', protect, text)
    t = t.replace('#', '\\#')
    for i, orig in enumerate(protected):
        t = t.replace(f'\x00{i}\x00', orig)
    return t


def escape_typst_dollar_signs(text: str) -> str:
    """Escape ``$`` so prose like ``$parameters`` is not parsed as math mode."""
    return text.replace('$', '\\$')


def escape_typst_at_signs(text: str) -> str:
    """Escape ``@`` so prose like ``@mode`` is not parsed as a label reference."""
    return text.replace('@', '\\@')


def _get_typst_functions(config) -> frozenset[str]:
    """Typst function names compiled from the ODD (``TYPST_RENDITION_FUNCTIONS``)."""
    return config.typst_functions



def _cls_without_names(cls: list, *skip: str) -> list:
    """Return a dispatch class list with *skip* tokens removed from each entry."""
    skip_set = frozenset(skip)
    filtered: list = []
    for item in cls:
        if not item:
            continue
        kept = [n for n in str(item).split() if n and n not in skip_set]
        if kept:
            filtered.append(' '.join(kept))
    return filtered


def _wrap_buf_dispatch_classes(config: dict, cls: list, buf: list) -> None:
    """Replace *buf* with Typst wrappers for ODD renditions and ``@cssClass`` names."""
    if not buf:
        return
    defined = _get_typst_functions(config)
    if not _typst_wrap_class_names(cls, defined):
        return
    buf[:] = [_wrap_typst_classes(config, cls, _join_buf(buf))]


def _typst_wrap_class_names(cls: list, defined: frozenset[str]) -> list[str]:
    """Return class names to wrap, innermost first.

    - ``tei-*`` / ``simple_*`` with an ODD-generated ``#let`` (in *defined*)
      become ``#ident[content]``
    - any other dispatch class (from ``@cssClass`` / ``@rend``) becomes
      ``#opm-css("ident")[content]``; the Typst shell decides whether a
      handler exists or the content passes through

    Tokens containing ``(`` (e.g. ``color(red)`` from ``@rend``) are skipped
    because they are not valid Typst identifiers.
    """
    tei_and_simple: list[str] = []
    custom: list[str] = []
    seen: set[str] = set()
    for item in cls:
        if not item:
            continue
        for name in str(item).split():
            if not name or name == 'r' or name in seen:
                continue
            if '(' in name:
                continue
            seen.add(name)
            if name.startswith(('tei-', 'simple_')):
                if typst_ident_from_class(name) in defined:
                    tei_and_simple.append(name)
            else:
                custom.append(name)
    tei_names = [n for n in tei_and_simple if n.startswith('tei-')]
    other = [n for n in tei_and_simple if not n.startswith('tei-')]
    tei_names.sort(key=lambda n: (len(n), n))
    return tei_names + other + custom


def _css_classes_without_typst_wrap(config: dict, cls: list) -> list:
    """Return *cls* with names removed that are emitted as ``#let`` function calls."""
    skip = set(_typst_wrap_class_names(cls, _get_typst_functions(config)))
    filtered: list = []
    for item in cls:
        if not item:
            continue
        kept = [n for n in str(item).split() if n and n != 'r' and n not in skip]
        if kept:
            filtered.append(' '.join(kept))
    return filtered


def _typst_string_literal(value: str) -> str:
    """Return *value* as a Typst ``"…"`` string literal."""
    escaped = value.replace('\\', '\\\\').replace('"', '\\"')
    return f'"{escaped}"'


def _align_typst_classes(config: dict, cls: list, inner: str) -> str:
    """Wrap *inner*, text on lines of its own, in the alignment its ODD renditions set."""
    defined = _get_typst_functions(config)
    for name in _typst_wrap_class_names(cls, defined):
        fn = typst_ident_from_class(name) + '_block'
        if name.startswith(('tei-', 'simple_')) and fn in defined:
            inner = f'#{fn}[{inner}]'
    return inner


def _wrap_typst_classes(config: dict, cls: list, inner: str) -> str:
    """Wrap *inner* in Typst functions for ODD renditions and ``@cssClass`` names."""
    defined = _get_typst_functions(config)
    for name in _typst_wrap_class_names(cls, defined):
        fn = typst_ident_from_class(name)
        if name.startswith(('tei-', 'simple_')):
            inner = f'#{fn}[{inner}]'
        else:
            # Project templates register handlers in ``opm-css-fns``; unknown
            # names pass through unchanged (no Python-side stub list).
            inner = f'#opm-css({_typst_string_literal(fn)})[{inner}]'
    return inner


def _element_text_content(el: etree._Element) -> str:
    """Extract plain text from an HTML/XML fragment (e.g. from ``pb:template``)."""
    parts: list[str] = [el.text or '']
    for child in el:
        if isinstance(child.tag, str):
            parts.append(_element_text_content(child))
        parts.append(child.tail or '')
    return ''.join(parts)


def _flatten_nodes_to_text(nodes: list) -> str:
    """Join transform fragments as plain text, never serializing markup to HTML."""
    parts: list[str] = []
    for item in nodes:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, etree._Element):
            parts.append(_element_text_content(item))
    return ''.join(parts)


def strip_html_markup(text: str) -> str:
    """Remove HTML/XML tags leaked from web-oriented ODD ``pb:template`` rules."""
    if not text:
        return text
    text = _HTML_COMMENT_RE.sub('', text)
    text = _HTML_TAG_RE.sub('', text)
    # No html.unescape: template markup reaches here already parsed, so an
    # entity left in the text is the document's own (`&lt;` quoted in an example).
    text = re.sub(r'[ \t]+\n', '\n', text)
    return text


def _typst_code_mode_body(s: str) -> str:
    """Normalize markup emitted inside another function's ``(...)`` argument list.

    Typst is in code mode there, so nested show rules must drop the leading ``#``.
    """
    s = re.sub(r'#image\(', 'image(', s)
    s = re.sub(r'#link\(', 'link(', s)
    return s


def _protect_fenced_code_blocks(text: str) -> tuple[str, list[str]]:
    """Temporarily replace fenced code blocks so finish cleanup cannot strip literal XML."""
    protected: list[str] = []

    def replace(m: re.Match) -> str:
        protected.append(m.group(0))
        return f'\x00F{len(protected) - 1}\x00'

    return _FENCED_CODE_RE.sub(replace, text), protected


def _restore_fenced_code_blocks(text: str, protected: list[str]) -> str:
    for i, orig in enumerate(protected):
        text = text.replace(f'\x00F{i}\x00', orig)
    return text


def apply_typst_finish_cleanup(text: str) -> str:
    """Post-process Typst body text after the transform tree is flattened.

    Character escaping (#, $, @, *, _) is handled at the text-node level via
    ``config.text_escape`` (see ``escape_typst_text_node``).  Only HTML tag
    stripping and structural markdown normalisation are performed here.

    Custom ``@cssClass`` / ``@rend`` wrappers are emitted as ``#opm-css("…")[…]``
    so missing handlers fall through in Typst; no identity ``#let`` stubs are
    injected here.
    """
    text = resolve_inter_element_space(text)
    text, fenced = _protect_fenced_code_blocks(text)
    text = strip_html_markup(text)
    text = apply_markdown_finish_regexes(text)
    return _restore_fenced_code_blocks(text, fenced)


def _serialize_typst_pm_result(nodes: list) -> str:
    """Concatenate transform output without HTML serialization of elements."""
    return _flatten_nodes_to_text(nodes)


_REND_FUNC_RE = re.compile(r'^(\w[\w-]*)\(([^)]*)\)$')


def _apply_rend_func_styling(rend_tokens: list[str], text: str) -> str:
    """Apply CSS-function-style ``@rend`` tokens (e.g. ``color(red)``) as Typst styling."""
    from opm.odd_compiler.typst_generator import _css_color_to_typst
    for token in rend_tokens:
        m = _REND_FUNC_RE.match(token)
        if not m:
            continue
        fn, arg = m.group(1).lower(), m.group(2).strip()
        if fn == 'color':
            typst_color = _css_color_to_typst(arg)
            if typst_color:
                text = f'#text(fill: {typst_color})[{text}]'
    return text


def _apply_inline_styling(config, node, cls: list, text: str) -> str:
    rend = (node.get('rend') or '').split()
    if 'bold' in rend:
        text = f'*{text}*'
    elif 'italic' in rend or 'italics' in rend:
        text = f'_{text}_'
    else:
        css_cls = _css_classes_without_typst_wrap(config, cls)
        wrapped = _css_typst_wrap(config, css_cls, 'body')
        if wrapped != 'body':
            text = wrapped.replace('body', text, 1)
    text = _apply_rend_func_styling(rend, text)
    return _wrap_typst_classes(config, cls, text)


class TypstOutputFunctions(ProcessingModelFunctions):
    """Serialise to Typst markup text fragments."""

    def finish(self, config, nodes: list) -> list:
        text = apply_typst_finish_cleanup(_serialize_typst_pm_result(nodes))
        return [text]

    def block(self, config, node, cls, content) -> PMResult:
        body: list = []
        if should_preserve_whitespace(cls):
            apply_children_without_normalization(config, node, content, body)
        else:
            config.apply_children(config, node, content, body)
        text = _wrap_typst_classes(config, cls, _join_buf(body))
        text = _align_typst_classes(config, cls, text)
        out: list = []
        ind = config.indent
        if ind:
            out.append(ind)
        if text:
            out.append(text)
        out.append('\n\n')
        return out

    def inline(self, config, node, cls, content) -> PMResult:
        out: list = []
        config.apply_children(config, node, content, out)
        text = _join_buf(out)
        return [_apply_inline_styling(config, node, cls, text)]

    def paragraph(self, config, node, cls, content) -> PMResult:
        body: list = []
        config.apply_children(config, node, content, body)
        text = _wrap_typst_classes(config, cls, _join_buf(body))
        text = _align_typst_classes(config, cls, text)
        out: list = []
        if node.getprevious() is not None:
            out.append('\n')
        ind = config.indent
        if ind:
            out.append(ind)
        if text:
            out.append(text)
        out.append('\n\n')
        return out

    def heading(self, config, node, cls, content, level) -> PMResult:
        try:
            lvl = int(level) if level is not None else 1
        except (TypeError, ValueError):
            lvl = 1
        lvl = max(1, min(6, lvl))
        hashes = '=' * lvl
        body: list = []
        config.apply_children(config, node, content, body)
        text = _wrap_typst_classes(config, cls, _join_buf(body))
        line = f'{config.indent}{hashes} {text}'
        aligned = _align_typst_classes(config, cls, f'\n{line}\n')
        if aligned != f'\n{line}\n':
            line = aligned
        return ['\n', line, '\n\n']

    def section(self, config, node, cls, content) -> PMResult:
        return self.block(config, node, cls, content)

    def body(self, config, node, cls, content) -> PMResult:
        out: list = []
        config.apply_children(config, node, content, out)
        return out

    def document(self, config, node, cls, content) -> PMResult:
        out: list = []
        config.apply_children(config, node, content, out)
        return out

    def pass_through(self, config, node, cls, content) -> PMResult:
        norm = config.normalize_text
        text_escape = config.text_escape
        result: list = []
        for item in normalize(content):
            if isinstance(item, str):
                t = maybe_normalize_text(item, norm)
                if text_escape and not isinstance(item, TemplateOutput):
                    t = text_escape(t)
                result.append(t)
            elif isinstance(item, etree._Element):
                sub = (
                    config.apply(config, child_nodes(node))
                    if item is node
                    else config.apply(config, [item])
                )
                result.extend(sub)
        return result

    def list(self, config, node, cls, content, type=None) -> PMResult:
        effective = type or node.get('type')
        sub = config.derive(list_type='ordered' if effective == 'ordered' else 'unordered')
        out: list = []
        config.apply_children(sub, node, content, out)
        out.append('\n')
        return out

    def list_item(self, config, node, cls, content, n=None) -> PMResult:
        _ = n
        ind = config.indent
        list_type = config.list_type or 'unordered'
        # Count only siblings of the same element, so an ordered list whose items
        # follow a heading (JATS <ref-list><title>… then <ref>) still starts at 1.
        pos = sum(1 for s in node.itersiblings(preceding=True) if s.tag == node.tag) + 1
        marker = f'{pos}. ' if list_type == 'ordered' else '- '
        body: list = []
        deeper = config.derive(indent=ind + TYPST_INDENT)
        config.apply_children(deeper, node, content, body)
        text = _wrap_typst_classes(config, cls, _join_buf(body))
        return ['\n', ind, marker, text, '\n']

    def link(self, config, node, cls, content, uri, target, optional) -> PMResult:
        _ = target, optional
        if isinstance(uri, etree._Element):
            href = uri.get(XLINK_HREF)
        else:
            href = uri
        href_s = str(href) if href else ''
        if href_s.startswith('#') and len(href_s) > 1:
            # A pointer into the document: a link to its label when the
            # document carries it, plain text when not (see `opm-xref`).
            out: list = [f'#opm-xref({_typst_string_literal(href_s[1:])})[']
        else:
            out = [f'#link({_typst_string_literal(href_s)})[']
        body: list = []
        config.apply_children(config, node, content, body)
        out.append(_wrap_typst_classes(config, _cls_without_names(cls, 'link'), _join_buf(body)))
        out.append(']')
        return out

    def table(self, config, node, cls, content) -> PMResult:
        rows_buf: list = []
        sub = config.derive(table_rows=rows_buf)
        config.apply_children(sub, node, content, rows_buf)
        if not rows_buf:
            return ['\n']
        row_strs = [_join_buf(r) if isinstance(r, list) else str(r) for r in rows_buf]
        cols = max(len(r.split('|')) for r in row_strs if r.strip()) if row_strs else 1
        col_spec = ','.join(['auto'] * cols)
        lines = ['\n#table(\n  columns: (' + col_spec + '),\n']
        for i, row in enumerate(row_strs):
            cells = [c.strip() for c in row.split('|') if c.strip() or row.count('|') > 0]
            if not cells and row:
                cells = [row.strip()]
            cell_exprs = ', '.join(f'[{c}]' for c in cells) if cells else '[]'
            lines.append(f'  {cell_exprs},\n')
        lines.append(')\n\n')
        return [''.join(lines)]

    def row(self, config, node, cls, content) -> PMResult:
        out: list = []
        config.apply_children(config, node, content, out)
        row_text = _join_buf(out).strip()
        rows = config.table_rows
        if rows is not None:
            rows.append(row_text)
            return []
        return [row_text + '\n']

    def cell(self, config, node, cls, content, type=None) -> PMResult:
        _ = type
        out: list = []
        config.apply_children(config, node, content, out)
        return [_join_buf(out) + ' |']

    def figure(self, config, node, cls, content, title=None) -> PMResult:
        body: list = []
        config.apply_children(config, node, content, body)
        body_text = _typst_code_mode_body(
            _wrap_typst_classes(
                config,
                _cls_without_names(cls, 'figure'),
                _join_buf(body).strip(),
            )
        )
        parts = [f'\n#figure(\n  {body_text}']
        if title:
            tbuf: list = []
            config.apply_children(config, node, title, tbuf)
            caption = _join_buf(tbuf).strip()
            parts.append(f',\n  caption: [{caption}]')
        parts.append('\n)\n\n')
        return [''.join(parts)]

    def graphic(self, config, node, cls, content, url,
                width, height, scale, title) -> PMResult:
        _ = content, scale, title
        if isinstance(url, etree._Element):
            href = url.get(XLINK_HREF) or ''
        else:
            href = str(url) if url else ''
        opts: list[str] = []
        w = css_length_to_typst(width)
        if w:
            opts.append(f'width: {w}')
        h = css_length_to_typst(height)
        if h:
            opts.append(f'height: {h}')
        opt_s = ', '.join(opts)
        if opt_s:
            return [f'#image("{href}", {opt_s})']
        return [f'#image("{href}")']

    def note(self, config, node, cls, content, place=None, label=None) -> PMResult:
        buf: list = []
        config.apply_children(config, node, content, buf)
        body = _join_buf(buf).strip()
        place_s = param_str(place)
        label_s = param_str(label)
        # Trailing ';' ends the code expression so a following ".Word" is
        # markup, not field access (``#footnote[n].Sciatis``).
        if place_s and place_s.lower() == 'margin':
            # Document shells define ``#marginnote``; finish cleanup will not stub it.
            if label_s:
                return [f'#marginnote(marker: {_typst_string_literal(label_s)})[{body}];']
            return [f'#marginnote[{body}];']
        if label_s:
            # The source's own marker (`@n`: a, b, … for text-critical notes and
            # 1, 2, … for commentary, say) instead of Typst's running number,
            # exactly as the ODD passes it.
            marker = _typst_string_literal(label_s)
            return [f'#footnote(numbering: (..) => {marker})[{body}];']
        return [f'#footnote[{body}];']

    def cit(self, config, node, cls, content, source=None) -> PMResult:
        body: list = []
        config.apply_children(config, node, content, body)
        main = _wrap_typst_classes(config, _cls_without_names(cls, 'quote'), _join_buf(body))
        out: list = ['#quote(block: true)[\n', main]
        if source is not None and source != []:
            src: list = []
            config.apply_children(config, node, source, src)
            src_text = _join_buf(src).strip()
            if src_text:
                # The source goes on a line of its own, right-aligned, but in the
                # same paragraph as the end of the quote, so Typst's widow control
                # keeps the two together across a page break. The empty box stops
                # the 1fr space from being dropped at the start of the line.
                out[-1] = main.rstrip()
                out.append(f'#linebreak()#box()#h(1fr)— {src_text}')
        out.append('\n]')
        return out

    def webcomponent(self, config, node, cls, content, name, optional=None) -> PMResult:
        _ = name, optional
        out: list = []
        config.apply_children(config, node, content, out)
        _wrap_buf_dispatch_classes(config, cls, out)
        return out

    def omit(self, config, node, cls, content) -> PMResult:
        return []

    def index(self, config, node, cls, content, type=None) -> PMResult:
        _ = type
        return []

    def break_(self, config, node, cls, content, type=None, label=None) -> PMResult:
        _ = content, cls, label
        if (type or '').lower() == 'page':
            lb = _join_buf(normalize(label)) if label is not None else ''
            if lb:
                return [f'\n#pagebreak()\n_{lb}_\n']
            return ['\n#pagebreak()\n']
        # Prefer #linebreak(); over \ so a break immediately before ] cannot
        # form Typst's \] escape (e.g. end of #footnote[…]), and the trailing
        # semicolon stops #(…) after the call from being parsed as more args.
        return ['#linebreak();']

    def anchor(self, config, node, cls, content, id=None) -> PMResult:
        # A label of its own, so it needs no element before it to attach to,
        # and given as a string, so any xml:id is a valid one.
        sid = str(id) if id else ''
        return [f'#metadata(none)#label({_typst_string_literal(sid)})\n']

    def alternate(self, config, node, cls, content, default, alternate, optional=None) -> PMResult:
        _ = alternate, optional
        out: list = []
        config.apply_children(config, node, default, out)
        return out

    def glyph(self, config, node, cls, content) -> PMResult:
        if content == 'char:EOLhyphen':
            return ['\u00ad']
        return []

    def text(self, config, node, cls, content) -> PMResult:
        norm = config.normalize_text
        text_escape = config.text_escape
        out = []
        for item in normalize(content):
            if isinstance(item, str):
                t = maybe_normalize_text(item, norm)
                if text_escape and not isinstance(item, TemplateOutput):
                    t = text_escape(t)
                out.append(t)
            else:
                out.append(str(item))
        return out

    def metadata(self, config, node, cls, content, key=None) -> PMResult:
        if key:
            buf: list = []
            config.apply_children(config, node, content, buf)
            text = resolve_inter_element_space(_join_buf(buf)).strip()
            config.state.metadata.setdefault(str(key), []).append(text)
        return []

    def title(self, config, node, cls, content) -> PMResult:
        out: list = []
        config.apply_children(config, node, content, out)
        _wrap_buf_dispatch_classes(config, cls, out)
        return out

    def match(self, config, node, cls, content) -> PMResult:
        body: list = []
        config.apply_children(config, node, content, body)
        inner = _wrap_typst_classes(config, _cls_without_names(cls, 'highlight'), _join_buf(body))
        return [f'#highlight[{inner}]']

    def template(self, config, node, cls, template_str: str, params: dict) -> PMResult:
        nodes = apply_pb_template(template_str, params, config)
        text = _flatten_nodes_to_text(nodes)
        if not text or not text.strip():
            return []
        return [TemplateOutput(text)]

    def code(self, config, node, cls, content, language=None) -> PMResult:
        lang = language or ''
        body = literal_code_body(node, content)
        return [TemplateOutput(f'\n```{lang}\n{body}\n```\n')]

    def code_inline(self, config, node, cls, content) -> PMResult:
        body = literal_code_body(node, content)
        return [TemplateOutput(f'`{body}`')]
