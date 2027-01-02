# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""LaTeX serialisation for the TEI processing model.

The output is meant to be read and edited by people before it is typeset, so
it sticks to standard LaTeX (``\\section``, ``\\emph``, ``itemize``,
``\\footnote``), indents the contents of environments, separates paragraphs by
one blank line and leaves Unicode text alone: LuaLaTeX reads it as it is. Only
LaTeX's special characters are escaped.

Commands the output uses beyond standard LaTeX are defined by the document
template (``default_document.tex.tpl``): ``\\xref`` for links inside the
document, ``\\labellednote`` for a note with its own marker, ``\\marginnote``,
and ``\\sourcepage`` for a page break of the source. The ODD's renditions become
macros in the preamble (see [`opm.odd_compiler.latex_generator`][opm.odd_compiler.latex_generator]).
"""

from __future__ import annotations

import re

from lxml import etree

from opm.runtime.markdown_output_functions import _join_buf, normalize_markdown_xml_text
from opm.runtime.output_functions import (
    PMResult,
    TemplateOutput,
    XLINK_HREF,
    XML_ID,
    InterElementSpace,
    ProcessingModelFunctions,
    apply_children_without_normalization,
    apply_pb_template,
    literal_code_body,
    maybe_normalize_text,
    normalize,
    param_str,
    should_preserve_whitespace,
    child_nodes,
)
from opm.runtime.typst_output_functions import _flatten_nodes_to_text, strip_html_markup

INDENT = '  '

_ESCAPES = {
    '\\': r'\textbackslash{}',
    '{': r'\{',
    '}': r'\}',
    '$': r'\$',
    '&': r'\&',
    '#': r'\#',
    '%': r'\%',
    '_': r'\_',
    '^': r'\textasciicircum{}',
    '~': r'\textasciitilde{}',
}
_ESCAPE_RE = re.compile(r'[\\{}$&#%_^~]')


def normalize_latex_xml_text(s: str) -> str:
    """``normalize_text`` of the LaTeX output.

    Like [`normalize_markdown_xml_text`][opm.runtime.markdown_output_functions.normalize_markdown_xml_text],
    but whitespace between two elements stays a space: it may separate two
    words (``</note>⏎   <hi>Frieden``), and between two paragraphs TeX ignores it.
    """
    if isinstance(s, InterElementSpace):
        return ' '
    return normalize_markdown_xml_text(s)


def escape_latex_text(text: str) -> str:
    """Escape LaTeX's special characters in document text.

    Only call on text from the document, never on generated LaTeX. Everything
    else, accented letters, Greek, dashes and quotation marks included, is left
    as it is. ``--`` is split so TeX does not turn it into a dash.
    """
    text = _ESCAPE_RE.sub(lambda m: _ESCAPES[m.group(0)], text)
    return text.replace('--', '-{}-')


def escape_latex_url(url: str) -> str:
    """Escape a URL for ``\\href`` and ``\\url``: only ``\\``, ``#``, ``%``, ``{`` and ``}``."""
    return re.sub(r'([#%{}])', r'\\\1', url.replace('\\', '/'))


_LABEL_RE = re.compile(r'[^A-Za-z0-9:._/-]')


def latex_label(value: str) -> str:
    """An xml:id as a LaTeX label: characters ``\\label`` cannot take are dropped."""
    return _LABEL_RE.sub('', value)


# Verbatim text is set aside while the output is assembled, so indenting an
# environment or tidying whitespace never touches it.
_VERBATIM = '\x00V{}\x00'
_VERBATIM_RE = re.compile('\x00V(\\d+)\x00')


def _indent(text: str) -> str:
    """Indent every non-empty line of *text* by one level."""
    return '\n'.join(INDENT + line if line.strip() else '' for line in text.split('\n'))


def _environment(name: str, body: str, options: str = '') -> str:
    """``\\begin{name}`` … ``\\end{name}`` on lines of their own, *body* indented."""
    inner = _indent(body.strip('\n'))
    return f'\n\\begin{{{name}}}{options}\n{inner}\n\\end{{{name}}}\n\n'


def _macros(config) -> dict[str, str]:
    return config.latex_macros


def _class_macros(config, cls: list, block: bool = False) -> list[str]:
    """The rendition macros for *cls*, innermost first: the model's, then ``simple:``.

    For a *block*, those that align its text follow, as they end the paragraph.
    """
    defined = _macros(config)
    model: list[str] = []
    simple: list[str] = []
    aligning: list[str] = []
    seen: set[str] = set()
    for item in cls:
        if not item:
            continue
        for name in str(item).split():
            if name in seen:
                continue
            seen.add(name)
            if block and f'{name}@block' in defined:
                aligning.append(defined[f'{name}@block'])
            if name not in defined:
                continue
            (simple if name.startswith('simple_') else model).append(defined[name])
    return model + simple + aligning


def _wrap(config, cls: list, text: str, block: bool = False) -> str:
    """Wrap *text* in the rendition macros for *cls*.

    Commands like ``\\textbf`` cannot span paragraphs, so text of several
    paragraphs is wrapped paragraph by paragraph; environments are left alone.
    """
    macros = _class_macros(config, cls, block)
    if not macros:
        return text
    if not text.strip():
        # A rendition may add text of its own (``content: '[...]'`` on gap).
        return _wrap_one(macros, '')
    parts = _split_paragraphs(text)
    if len(parts) == 1:
        return _wrap_one(macros, text)
    return '\n\n'.join(
        _wrap_one(macros, p) if p.strip() and not p.lstrip().startswith('\\begin') else p
        for p in parts
    )


_PARAGRAPH_TOKEN_RE = re.compile(
    r'\\[\\{}%]'                    # an escaped character: \\ \{ \} \%
    r'|\\(begin|end)\s*\{[^{}]*\}'    # an environment boundary
    r'|%[^\n]*'                       # a comment, which may hold braces
    r'|[{}]'
    r'|\n[ \t]*\n'                   # a blank line
)


def _split_paragraphs(text: str) -> list[str]:
    """Split *text* at blank lines that end a paragraph of its own.

    A blank line inside a group (the argument of ``\\footnote``) or inside
    an environment belongs to that group or environment, so it does not split.
    """
    parts: list[str] = []
    start = 0
    depth = 0
    for m in _PARAGRAPH_TOKEN_RE.finditer(text):
        token = m.group(0)
        if m.group(1) == 'begin' or token == '{':
            depth += 1
        elif m.group(1) == 'end' or token == '}':
            depth = max(depth - 1, 0)
        elif token[0] == '\n' and depth == 0:
            parts.append(text[start:m.start()])
            start = m.end()
    parts.append(text[start:])
    return parts


_NOTE_COMMAND_RE = re.compile(r'\\(?:footnote[A-Za-z]*|labellednote|marginnote)(?=\{)')
_BRACE_RE = re.compile(r'\\.|[{}]', re.DOTALL)


def _without_notes(text: str) -> str:
    """*text* without its note commands and their arguments."""
    kept: list[str] = []
    pos = 0
    while m := _NOTE_COMMAND_RE.search(text, pos):
        kept.append(text[pos:m.start()])
        pos = m.end()
        while text[pos:pos + 1] == '{':
            depth = 0
            for brace in _BRACE_RE.finditer(text, pos):
                depth += {'{': 1, '}': -1}.get(brace.group(0), 0)
                if depth == 0:
                    break
            else:
                return text
            pos = brace.end()
    return ''.join(kept) + text[pos:]


def _wrap_one(macros: list[str], text: str) -> str:
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    inner = text.strip()
    for macro in macros:
        inner = f'\\{macro}{{{inner}}}'
    return lead + inner + trail


def _render(config, node, content) -> str:
    buf: list = []
    config.apply_children(config, node, content, buf)
    return _join_buf(buf)


#: List ``type`` → environment. A gloss list pairs a label with each item
#: (``\\item[label] text``); the ODD passes the label as the item's ``n``.
_LIST_ENVIRONMENTS = {
    'ordered': 'enumerate',
    'gloss': 'description',
    'description': 'description',
}

_SECTIONING = ('section', 'subsection', 'subsubsection', 'paragraph', 'subparagraph')


def _heading_label(node) -> str:
    """The id a heading carries: its own, or that of the division it heads."""
    own = node.get(XML_ID)
    if own:
        return own
    parent = node.getparent()
    if parent is not None and parent.get(XML_ID):
        first = next((c for c in parent if isinstance(c.tag, str)), None)
        if first is node:
            return parent.get(XML_ID)
    return ''


# Text that starts a paragraph with \newline has no line to end; LaTeX stops.
# A source page marker (pb, then cb) may come first: it sets no line either.
_LEADING_NEWLINE_RE = re.compile(
    r'(\A|\n[ \t]*\n|\\item )((?:[ \t]*(?:\\sourcepage\{[^{}]*\}|\\newline\b)[ \t]*\n?)+)'
)
_NEWLINE_CMD_RE = re.compile(r'\\newline\b[ \t]*\n?')
_TRAILING_SPACE_RE = re.compile(r'[ \t]+\n')
_BLANK_LINES_RE = re.compile(r'\n{3,}')
# Whitespace between two elements stays a space (normalize_latex_xml_text);
# between two blocks it is left at the start of a line, past the indent.
_STRAY_SPACE_RE = re.compile(r'^((?:  )*) (?=\S)', re.MULTILINE)
# A note's marker sits on the word before it, whatever whitespace the source
# has between the two.
_SPACE_BEFORE_NOTE_RE = re.compile(r'[ \t]+(?=\\(?:footnote[A-Za-z]*|labellednote)\{)')


def tidy_latex(text: str) -> str:
    """Final whitespace tidy: no trailing spaces, at most one blank line in a row."""
    text = _LEADING_NEWLINE_RE.sub(
        lambda m: m.group(1) + _NEWLINE_CMD_RE.sub('', m.group(2)), text
    )
    text = _TRAILING_SPACE_RE.sub('\n', text)
    text = _STRAY_SPACE_RE.sub(r'\1', text)
    text = _SPACE_BEFORE_NOTE_RE.sub('', text)
    text = _BLANK_LINES_RE.sub('\n\n', text)
    return text.strip('\n') + '\n'


class LatexOutputFunctions(ProcessingModelFunctions):
    """Serialise to LaTeX source."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._verbatim: list[str] = []

    def _set_aside(self, text: str) -> str:
        self._verbatim.append(text)
        return _VERBATIM.format(len(self._verbatim) - 1)

    def finish(self, config, nodes: list) -> list:
        text = strip_html_markup(_flatten_nodes_to_text(nodes))
        text = tidy_latex(text)
        text = _VERBATIM_RE.sub(lambda m: self._verbatim[int(m.group(1))], text)
        self._verbatim.clear()
        return [text]

    # ── blocks ──────────────────────────────────────────────────────────────

    def block(self, config, node, cls, content) -> PMResult:
        body: list = []
        if should_preserve_whitespace(cls):
            apply_children_without_normalization(config, node, content, body)
        else:
            config.apply_children(config, node, content, body)
        text = _wrap(config, cls, _join_buf(body).strip(), block=True)
        return [text, '\n\n'] if text else []

    def paragraph(self, config, node, cls, content) -> PMResult:
        text = _wrap(config, cls, _render(config, node, content).strip(), block=True)
        return ['\n', text, '\n\n'] if text else []

    def heading(self, config, node, cls, content, level) -> PMResult:
        try:
            lvl = int(param_str(level) or 1)
        except ValueError:
            lvl = 1
        command = _SECTIONING[max(1, min(len(_SECTIONING), lvl)) - 1]
        rendered = _render(config, node, content).strip()
        text = _wrap(config, cls, rendered)
        aligned = _wrap(config, cls, rendered, block=True)
        short = _without_notes(text)
        if aligned != short:
            # The table of contents and running heads take a title without
            # alignment and notes, which would stop LaTeX there.
            command += f'[{{{short}}}]'
        label = latex_label(_heading_label(node))
        tail = f'\\label{{{label}}}' if label else ''
        return [f'\n\n\\{command}{{{aligned}}}{tail}\n\n']

    def section(self, config, node, cls, content) -> PMResult:
        return [_render(config, node, content), '\n\n']

    def body(self, config, node, cls, content) -> PMResult:
        return [_render(config, node, content)]

    def document(self, config, node, cls, content) -> PMResult:
        return [_render(config, node, content)]

    def cit(self, config, node, cls, content, source=None) -> PMResult:
        body = _wrap(config, cls, _render(config, node, content).strip())
        if source is not None and source != []:
            src = _render(config, node, source).strip()
            if src:
                # \nopagebreak keeps the source on the page where the quote ends.
                body += f'\\par\\nopagebreak\n\\hfill {src}'
        return [_environment('quote', body)]

    def figure(self, config, node, cls, content, title=None) -> PMResult:
        body = ['\\centering', _render(config, node, content).strip()]
        if title:
            caption = _render(config, node, title).strip()
            if caption:
                body.append(f'\\caption{{{caption}}}')
        return [_environment('figure', '\n'.join(b for b in body if b), '[htbp]')]

    def graphic(self, config, node, cls, content, url,
                width, height, scale, title) -> PMResult:
        _ = content, title
        href = url.get(XLINK_HREF) or '' if isinstance(url, etree._Element) else param_str(url)
        if not href:
            return []
        if re.match(r'^[a-z][a-z0-9+.-]*://', href, re.IGNORECASE):
            # LaTeX cannot include a remote image; link to it instead.
            return [f'\\url{{{escape_latex_url(href)}}}']
        opts: list[str] = []
        w = css_length_to_latex(width)
        if w:
            opts.append(f'width={w}')
        h = css_length_to_latex(height)
        if h:
            opts.append(f'height={h}')
        s = param_str(scale)
        if s and not opts:
            opts.append(f'scale={s}')
        if w and h:
            opts.append('keepaspectratio')
        opt_s = f'[{",".join(opts)}]' if opts else ''
        return [f'\\includegraphics{opt_s}{{{href}}}']

    # ── lists and tables ────────────────────────────────────────────────────

    def list(self, config, node, cls, content, type=None) -> PMResult:
        effective = param_str(type) or node.get('type') or ''
        environment = _LIST_ENVIRONMENTS.get(effective, 'itemize')
        sub = config.derive(list_type='ordered' if environment == 'enumerate' else 'unordered')
        buf: list = []
        config.apply_children(sub, node, content, buf)
        items = _join_buf(buf).strip('\n')
        if not items.strip():
            return []
        return [_environment(environment, items)]

    def list_item(self, config, node, cls, content, n=None) -> PMResult:
        text = _wrap(config, cls, _render(config, node, content).strip())
        label = ''
        if n is not None and normalize(n):
            label = _render(config, node, n).strip()
        else:
            previous = node.getprevious()
            while previous is not None and not isinstance(previous.tag, str):
                previous = previous.getprevious()
            if previous is not None and etree.QName(previous).localname == 'label':
                # A gloss list pairs each item with the label before it; the
                # ODD omits the label itself in LaTeX output.
                label = _render(config, previous, child_nodes(previous)).strip()
        if label:
            # \item[…] ends at the first ], so a label holding one is braced.
            label = f'[{{{label}}}]' if ']' in label else f'[{label}]'
        elif text.startswith('['):
            # Would be read as \item's optional label.
            text = '{}' + text
        first, _, rest = text.partition('\n')
        if rest:
            # Further paragraphs of the item line up under its text.
            first += '\n' + _indent(rest)
        return [f'\\item{label} {first}\n']

    def table(self, config, node, cls, content) -> PMResult:
        rows: list = []
        sub = config.derive(table_rows=rows)
        buf: list = []
        config.apply_children(sub, node, content, buf)
        lead = _join_buf(buf).strip()
        rows = [r for r in rows if isinstance(r, list)]
        if not rows:
            return [lead, '\n\n'] if lead else []
        cols = max(len(r) for r in rows)
        wide = any(len(cell) > 30 for r in rows for cell in r)
        lines = []
        for r in rows:
            cells = r + [''] * (cols - len(r))
            lines.append(' & '.join(cells) + ' \\\\')
        if wide:
            table = _environment('tabularx', '\n'.join(lines), '{\\linewidth}{' + 'X' * cols + '}')
        else:
            table = _environment('tabular', '\n'.join(lines), '{' + 'l' * cols + '}')
        out = []
        if lead:
            out += ['\n', lead, '\n\n']
        out.append(table)
        return out

    def row(self, config, node, cls, content) -> PMResult:
        cells: list = []
        sub = config.derive(table_rows=cells)
        buf: list = []
        config.apply_children(sub, node, content, buf)
        rows = config.table_rows
        if rows is not None:
            rows.append([c for c in cells if isinstance(c, str)])
            return []
        return [' & '.join(c for c in cells if isinstance(c, str)) + ' \\\\\n']

    def cell(self, config, node, cls, content, type=None) -> PMResult:
        _ = type
        sub = config.derive(table_rows=None)
        text = _wrap(config, cls, _render(sub, node, content).strip())
        # A blank line inside a cell would end the row.
        text = re.sub(r'\n\s*\n', ' \\\\newline ', text).replace('\n', ' ')
        cells = config.table_rows
        if cells is not None:
            cells.append(text)
            return []
        return [text]

    # ── inline ──────────────────────────────────────────────────────────────

    def inline(self, config, node, cls, content) -> PMResult:
        text = _render(config, node, content)
        rend = (node.get('rend') or '').split() if text else []
        if 'bold' in rend:
            text = f'\\textbf{{{text}}}'
        elif 'italic' in rend or 'italics' in rend:
            text = f'\\emph{{{text}}}'
        text = _wrap(config, cls, text)
        return [text] if text else []

    def link(self, config, node, cls, content, uri, target, optional) -> PMResult:
        _ = target, optional
        href = uri.get(XLINK_HREF) if isinstance(uri, etree._Element) else param_str(uri)
        href = href or ''
        text = _wrap(config, cls, _render(config, node, content))
        if href.startswith('#') and len(href) > 1:
            return [f'\\xref{{{latex_label(href[1:])}}}{{{text}}}']
        if not href:
            return [text]
        return [f'\\href{{{escape_latex_url(href)}}}{{{text}}}']

    def note(self, config, node, cls, content, place=None, label=None, series=None) -> PMResult:
        body = _wrap(config, cls, _render(config, node, content).strip())
        place_s = param_str(place).lower()
        label_s = param_str(label)
        series_s = re.sub(r'[^A-Za-z]', '', param_str(series))
        if place_s == 'margin':
            return [f'\\marginnote{{{body}}}']
        if series_s:
            return [f'\\footnote{series_s}{{{body}}}']
        if label_s:
            return [f'\\labellednote{{{escape_latex_text(label_s)}}}{{{body}}}']
        return [f'\\footnote{{{body}}}']

    def break_(self, config, node, cls, content, type=None, label=None) -> PMResult:
        _ = content, cls
        if param_str(type).lower() == 'page':
            lb = _join_buf(normalize(label)).strip() if label is not None else ''
            # A page of the source, not of the print: marked in the margin.
            return [f'\\sourcepage{{{lb}}}'] if lb else []
        return ['\\newline\n']

    def anchor(self, config, node, cls, content, id=None) -> PMResult:
        sid = latex_label(param_str(id))
        return [f'\\phantomsection\\label{{{sid}}}'] if sid else []

    def match(self, config, node, cls, content) -> PMResult:
        return [f'\\colorbox{{yellow}}{{{_render(config, node, content)}}}']

    def glyph(self, config, node, cls, content) -> PMResult:
        if content == 'char:EOLhyphen':
            return ['\\-']
        return []

    def code(self, config, node, cls, content, language=None) -> PMResult:
        _ = language
        body = literal_code_body(node, content).strip('\n')
        verbatim = f'\\begin{{verbatim}}\n{body}\n\\end{{verbatim}}'
        return ['\n', self._set_aside(verbatim), '\n\n']

    def code_inline(self, config, node, cls, content) -> PMResult:
        # \verb cannot appear inside another command's argument (a footnote,
        # say), so inline code is set in \texttt with escaped text instead.
        body = escape_latex_text(literal_code_body(node, content))
        return [TemplateOutput(f'\\texttt{{{body}}}')]

    # ── text and plumbing ───────────────────────────────────────────────────

    def _text_items(self, config, items) -> list:
        norm = config.normalize_text
        text_escape = config.text_escape
        out: list = []
        for item in normalize(items):
            if isinstance(item, str):
                t = maybe_normalize_text(item, norm)
                if text_escape and not isinstance(item, TemplateOutput):
                    t = text_escape(t)
                out.append(t)
            elif isinstance(item, etree._Element):
                out.append(item)
        return out

    def text(self, config, node, cls, content) -> PMResult:
        out = []
        for item in self._text_items(config, content):
            out.append(item if isinstance(item, str) else _flatten_nodes_to_text([item]))
        return out

    def pass_through(self, config, node, cls, content) -> PMResult:
        result: list = []
        for item in self._text_items(config, content):
            if isinstance(item, str):
                result.append(item)
            elif item is node:
                result.extend(config.apply(config, child_nodes(node)))
            else:
                result.extend(config.apply(config, [item]))
        return result

    def alternate(self, config, node, cls, content, default, alternate, optional=None) -> PMResult:
        _ = alternate, optional
        return [_render(config, node, default)]

    def webcomponent(self, config, node, cls, content, name, optional=None) -> PMResult:
        _ = name, optional
        return [_wrap(config, cls, _render(config, node, content))]

    def title(self, config, node, cls, content) -> PMResult:
        return [_wrap(config, cls, _render(config, node, content))]

    def metadata(self, config, node, cls, content, key=None) -> PMResult:
        if key:
            text = _render(config, node, content).strip()
            config.state.metadata.setdefault(str(key), []).append(text)
        return []

    def omit(self, config, node, cls, content) -> PMResult:
        return []

    def index(self, config, node, cls, content, type=None) -> PMResult:
        _ = type
        return []

    def template(self, config, node, cls, template_str: str, params: dict) -> PMResult:
        text = _flatten_nodes_to_text(apply_pb_template(template_str, params, config))
        if not text or not text.strip():
            return []
        return [TemplateOutput(text)]


def css_length_to_latex(val) -> str | None:
    """A CSS length (``512px``, ``50%``, ``3cm``) as a LaTeX length."""
    s = param_str(val).strip().strip('"').strip("'")
    if not s:
        return None
    m = re.match(r'^([\d.]+)\s*(px|pt|mm|cm|in|em|rem|%)?$', s, re.IGNORECASE)
    if not m:
        return None
    num, unit = m.group(1), (m.group(2) or 'px').lower()
    if unit == 'px':
        pt = float(num) * 0.75
        return f'{pt:g}pt'
    if unit == '%':
        return f'{float(num) / 100:g}\\linewidth'
    if unit == 'rem':
        unit = 'em'
    return f'{num}{unit}'
