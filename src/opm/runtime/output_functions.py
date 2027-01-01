# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Output format abstraction for TEI transformation.

Equivalent to html-functions.xql (and sibling format modules) in
tei-publisher-lib/content.  Each concrete subclass of
[`ProcessingModelFunctions`][opm.runtime.output_functions.ProcessingModelFunctions] implements a specific serialisation
target (HTML, Markdown, …).  The generated transformation module
calls methods on ``config.pmf`` and never imports a format-specific
module directly.

HTML and Markdown implementations live in `opm.html_output_functions` and
`opm.markdown_output_functions`; they are re-exported here for convenience.
"""

import inspect
import re
from abc import ABC, abstractmethod
from typing import Any

from lxml import etree

from .extensions import method_name

# ── Namespace constants ────────────────────────────────────────────────────────

XLINK_NS   = 'http://www.w3.org/1999/xlink'
MML_NS     = 'http://www.w3.org/1998/Math/MathML'
XML_NS     = 'http://www.w3.org/XML/1998/namespace'
XLINK_HREF = f'{{{XLINK_NS}}}href'
XML_LANG   = f'{{{XML_NS}}}lang'
XML_ID     = f'{{{XML_NS}}}id'
TEI_NS     = 'http://www.tei-c.org/ns/1.0'
PMResult = list[Any]

RTL_LANGUAGES = {
    "ar", "he", "kd", "fa", "ps", "ug", "ur", "yi",
    "ara", "heb", "syr", "syc", "kur", "fas", "per",
    "pus", "uig", "urd", "yid",
}

# ── CSS helpers (equivalent to css.xql) ───────────────────────────────────────

def map_rend_to_class(node):
    """Map @rend attribute tokens directly to CSS class names, e.g. 'bold' → 'bold'."""
    rend = node.get('rend')
    if rend:
        return ' '.join(rend.split())
    return None


def classes(*args):
    """Build a CSS class string, discarding None / empty entries."""
    return ' '.join(c for c in args if c)


# ── Language direction ─────────────────────────────────────────────────────────

def add_lang_attrs(el, source_node):
    """Copy @xml:lang from *source_node* as HTML lang/dir attributes on *el*."""
    lang = source_node.get(XML_LANG)
    if lang:
        base = lang.split('-')[0]
        el.set('lang', lang)
        el.set('dir', 'rtl' if base in RTL_LANGUAGES else 'ltr')


# ── Content normalisation (used by pass_through and apply_children) ────────────

def normalize(content):
    """Return content as a flat list of strings and lxml Elements."""
    if content is None:
        return []
    if isinstance(content, (str, etree._ElementUnicodeResult)):
        return [str(content)]
    if isinstance(content, etree._Element):
        return [content]
    # XPath atomics (number(), count unwrapped elsewhere, booleans) from ``xpath_content``
    if isinstance(content, (int, float, bool)):
        return [str(content)]
    return list(content)


def param_str(value) -> str:
    """Coerce an ODD behaviour parameter (string or singleton sequence) to text.

    A parameter whose XPath selected nothing arrives as an empty list, not as
    ``None`` — ``<param name="label" value="…//note[@target=$t]/@n"/>`` with no
    match, say. Returns ``''`` for all of those, so a caller can treat "no
    value" uniformly.
    """
    if value is None:
        return ''
    if isinstance(value, (list, tuple)):
        if not value:
            return ''
        value = value[0]
    return str(value).strip()


def resolve_xml_id(node: etree._Element, idref: str) -> etree._Element | None:
    """Resolve a bare or ``#``-prefixed ``xml:id`` against *node*'s document."""
    tid = (idref or '').lstrip('#').strip()
    if not tid:
        return None
    root = node.getroottree().getroot()
    for el in root.iter():
        if isinstance(el.tag, str) and (el.get(XML_ID) == tid or el.get('id') == tid):
            return el
    return None


def note_element_id(node: etree._Element, fallback: str) -> str:
    """Stable id fragment for footnote links (``xml:id``, else *fallback*)."""
    raw = node.get(XML_ID) or node.get('id') or fallback
    return re.sub(r'[-.]', '_', raw)


class InterElementSpace(str):
    """Whitespace with a line break between two sibling elements.

    It may be pretty-print padding between two blocks (``</p>⏎  <p>``) or a
    word separator between two inline elements (``</note>⏎   <hi>Frieden``);
    which one, only the output knows. [`child_nodes`][opm.runtime.output_functions.child_nodes]
    marks such text with this type, so an output mode's ``normalize_text`` can
    tell it apart: LaTeX keeps it as a space, which TeX ignores between
    paragraphs.
    """


def child_nodes(node):
    """All child content as a flat list of strings and elements.

    Equivalent to the XPath ``node()`` axis: preserves interleaved text and
    element children (including tail text of each child element). Whitespace
    with a line break between two elements comes as an
    [`InterElementSpace`][opm.runtime.output_functions.InterElementSpace].
    """
    result = []
    if node.text:
        result.append(node.text)
    for child in node:
        result.append(child)
        tail = child.tail
        if tail:
            if '\n' in tail and not tail.strip() and child.getnext() is not None:
                tail = InterElementSpace(tail)
            result.append(tail)
    return result


#: Arguments every behaviour takes by position; never passed again as a keyword.
_POSITIONAL = frozenset({'config', 'node', 'cls', 'content'})


def _accepted_kwargs(fn, params: dict) -> dict:
    """The entries of *params* that *fn* accepts as keywords."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return params
    accepted = sig.parameters
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in accepted.values()):
        return params
    return {k: v for k, v in params.items() if k in accepted}


# ── pb:template runtime engine ────────────────────────────────────────────────

_PLACEHOLDER_RE = re.compile(r'\[\[\s*([\w-]+)\s*\]\]')


class TemplateOutput(str):
    """Preformatted or template text; skip prose normalisation that collapses line breaks."""


_PRESERVE_WHITESPACE_CLASS_NAMES = frozenset({
    'code',
    'programlisting',
    'Code',
    'Preformatted',
    'CodeChar',
    'tei-code',
    'tei-tag',
})


def should_preserve_whitespace(cls: list) -> bool:
    """Return True when dispatch classes indicate preformatted / code content."""
    for item in cls:
        if not item:
            continue
        for name in str(item).split():
            if name in _PRESERVE_WHITESPACE_CLASS_NAMES:
                return True
    return False


def apply_children_without_normalization(
    config: dict,
    source_node,
    content,
    parent_el,
) -> None:
    """Call ``config.apply_children`` with ``normalize_text`` off for this subtree."""
    config.apply_children(config.derive(normalize_text=None), source_node, content, parent_el)


_CLARK_TAG_RE = re.compile(r'^\{[^}]+\}')


def _qname_local(name: str) -> str:
    if name.startswith('{'):
        return _CLARK_TAG_RE.sub('', name)
    return etree.QName(name).localname


def _serialize_xml_element_local(el: etree._Element, *, with_tail: bool) -> str:
    """Serialize one element as literal XML using local names (no PM dispatch)."""
    if not isinstance(el.tag, str):
        raw = etree.tostring(el, encoding='unicode')
        return raw.decode('utf-8') if isinstance(raw, bytes) else raw
    name = _qname_local(el.tag)
    attr_bits: list[str] = []
    for key, val in el.attrib.items():
        attr_bits.append(f' {_qname_local(str(key))}="{val}"')
    parts = [f'<{name}{"".join(attr_bits)}>']
    if el.text:
        parts.append(el.text)
    for child in el:
        if isinstance(child.tag, str):
            parts.append(_serialize_xml_element_local(child, with_tail=True))
        else:
            raw = etree.tostring(child, encoding='unicode')
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8')
            parts.append(raw)
            if child.tail:
                parts.append(child.tail)
    parts.append(f'</{name}>')
    if with_tail and el.tail:
        parts.append(el.tail)
    return ''.join(parts)


def serialize_element_content_literal(el: etree._Element) -> str:
    """Serialize the mixed content inside *el* as literal XML/text."""
    parts: list[str] = []
    if el.text:
        parts.append(el.text)
    for child in el:
        if isinstance(child.tag, str):
            parts.append(_serialize_xml_element_local(child, with_tail=True))
        else:
            raw = etree.tostring(child, encoding='unicode')
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8')
            parts.append(raw)
            if child.tail:
                parts.append(child.tail)
    return ''.join(parts)


def literal_code_body(node: etree._Element, content) -> str:
    """Build a code-block body without running child elements through the PM."""
    items = normalize(content)
    if len(items) == 1 and isinstance(items[0], etree._Element) and items[0] is node:
        return serialize_element_content_literal(node)
    parts: list[str] = []
    for item in items:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, etree._Element):
            parts.append(_serialize_xml_element_local(item, with_tail=True))
    return ''.join(parts)


# A soft hyphen followed by source indentation: a word the source broke across
# two lines.
_EOL_HYPHEN_RE = re.compile('\u00ad[ \t\r\n]+')


def join_eol_hyphen(s: str) -> str:
    """Close up a word the source split across lines at a soft hyphen.

    Where an encoder marks the split with U+00AD and indents the continuation
    (``Arra\u00ad<lb/>gon``), dropping the ``lb`` leaves that indentation behind,
    and every renderer collapses it to a space: "Arra gon". The soft hyphen is
    kept, so a reading system may still break the word there.
    """
    return _EOL_HYPHEN_RE.sub('\u00ad', s)


def maybe_normalize_text(s: str, norm) -> str:
    """Apply *norm* unless *s* is template output that must keep ``\\n``."""
    if isinstance(s, TemplateOutput):
        return s
    if isinstance(s, InterElementSpace):
        # Whitespace only: no hyphen to join, and norm needs to see the type.
        return norm(s) if norm else s
    s = join_eol_hyphen(s)
    return norm(s) if norm else s


def _coerce_template_strings(nodes: list) -> list:
    return [
        TemplateOutput(item) if isinstance(item, str) and item else item
        for item in nodes
    ]


def _to_str_param(val) -> str:
    """Stringify a param value for use in attribute values or plain text nodes."""
    if val is None:
        return ''
    if isinstance(val, etree._Element):
        result = etree.tostring(val, encoding='utf-8')
        if isinstance(result, bytes):
            result = result.decode('utf-8')
        return result
    if isinstance(val, list):
        result_parts = []
        for v in val:
            if isinstance(v, etree._Element):
                result = etree.tostring(v, encoding='utf-8')
                if isinstance(result, bytes):
                    result = result.decode('utf-8')
                result_parts.append(result)
            else:
                result_parts.append(str(v))
        return ''.join(result_parts)
    return str(val)


def _substitute_node(el: etree._Element, params: dict) -> None:
    """Recursively substitute [[param]] in *el*'s attributes, text, and descendant tails."""
    for k, v in list(el.attrib.items()):
        if '[[' in v:
            el.set(k, _PLACEHOLDER_RE.sub(lambda m: _to_str_param(params.get(m.group(1))), v))
    original_children = list(el)
    if el.text and '[[' in el.text:
        _substitute_mixed(el, is_text=True, ref_child=None, params=params)
    for child in original_children:
        _substitute_node(child, params)
        if child.tail and '[[' in child.tail:
            _substitute_mixed(el, is_text=False, ref_child=child, params=params)


def _substitute_mixed(
    parent: etree._Element,
    is_text: bool,
    ref_child,
    params: dict,
) -> None:
    """Replace [[param]] in a text or tail node; inserts element-valued params into the tree."""
    text = parent.text if is_text else (ref_child.tail if ref_child is not None else None)
    if text is None:
        text = ""
    parts = _PLACEHOLDER_RE.split(text)
    # parts: [literal0, name1, literal1, name2, literal2, ...]

    has_elements = any(
        isinstance(params.get(parts[i]), list)
        for i in range(1, len(parts), 2)
    )

    if not has_elements:
        result = _PLACEHOLDER_RE.sub(
            lambda m: _to_str_param(params.get(m.group(1))), text or ""
        )
        if is_text:
            parent.text = result or None
        else:
            ref_child.tail = result or None
        return

    # Mixed case: some params are element lists — splice them into the tree.
    children = list(parent)
    if is_text:
        insert_idx = 0
        parent.text = parts[0] or None
    else:
        insert_idx = children.index(ref_child) + 1
        ref_child.tail = parts[0] or None

    last_inserted = None

    for i in range(1, len(parts), 2):
        name = parts[i]
        after = parts[i + 1] if i + 1 < len(parts) else ''
        val = params.get(name)

        if isinstance(val, list):
            for item in val:
                if isinstance(item, etree._Element):
                    item.tail = None
                    parent.insert(insert_idx, item)
                    insert_idx += 1
                    last_inserted = item
                elif isinstance(item, str) and item:
                    if last_inserted is not None:
                        last_inserted.tail = (last_inserted.tail or '') + item
                    elif is_text:
                        parent.text = (parent.text or '') + item
                    elif ref_child is not None:
                        ref_child.tail = (ref_child.tail or '') + item
            if last_inserted is not None:
                last_inserted.tail = (last_inserted.tail or '') + after
            elif is_text:
                parent.text = (parent.text or '') + after
            elif ref_child is not None:
                ref_child.tail = (ref_child.tail or '') + after
        else:
            s = _to_str_param(val) + after
            if last_inserted is not None:
                last_inserted.tail = (last_inserted.tail or '') + s
            elif is_text:
                parent.text = (parent.text or '') + s
            else:
                ref_child.tail = (ref_child.tail or '') + s


def apply_pb_template(template_str: str, params: dict, config: dict | None = None) -> list:
    """Execute a pb:template: parse *template_str* as XML, substitute [[param]] placeholders,
    and return the resulting list of nodes (strings and lxml Elements).

    *config* is accepted for API symmetry but not currently used; element-valued params that
    appear in text positions are inserted directly into the result tree. The ODD compiler is
    expected to pass already-rendered output nodes (see
    [`apply_template_param_value`][opm.runtime.pm_runtime.apply_template_param_value], which expands a context node
    to processed children instead of raw TEI).
    """
    wrapped = f'<__w__>{template_str}</__w__>'
    try:
        root = etree.fromstring(wrapped.encode('utf-8'))
    except etree.XMLSyntaxError:
        return []
    _substitute_node(root, params)
    result = []
    if root.text:
        result.append(root.text)
    for child in root:
        tail = child.tail
        child.tail = None
        result.append(child)
        if tail:
            result.append(tail)
    return _coerce_template_strings(result)


# ── Abstract base class ────────────────────────────────────────────────────────

class ProcessingModelFunctions(ABC):
    """Abstract base for output format implementations.

    Method names mirror the TEI Processing Model function vocabulary used by
    ``html-functions.xql`` / ``markdown-functions.xql`` etc.  The generated
    transformation module calls these methods via ``config.pmf`` so that
    only the *config* construction needs to change
    when a different output format is required.

    Every method receives *config*, a [`RenderContext`][opm.runtime.context.RenderContext],
    as its first argument. Output functions delegate recursive processing
    through it without importing the dispatch module:

    ``config.apply``            – ``apply(config, nodes) → list``
    ``config.apply_children``   – ``apply_children(config, node, content,
                                    parent) → None``

    A run creates its own instance, so per-run caches may live on ``self``.
    """

    @abstractmethod
    def block(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def inline(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def paragraph(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def heading(self, config, node, cls, content, level) -> PMResult: ...

    @abstractmethod
    def section(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def body(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def document(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def pass_through(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def list(self, config, node, cls, content, type=None) -> PMResult: ...

    @abstractmethod
    def list_item(self, config, node, cls, content, n=None) -> PMResult: ...

    @abstractmethod
    def link(self, config, node, cls, content, uri, target, optional) -> PMResult: ...

    @abstractmethod
    def table(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def row(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def cell(self, config, node, cls, content, type=None) -> PMResult: ...

    @abstractmethod
    def figure(self, config, node, cls, content, title=None) -> PMResult: ...

    @abstractmethod
    def graphic(self, config, node, cls, content, url,
                width, height, scale, title) -> PMResult: ...

    @abstractmethod
    def note(self, config, node, cls, content, place=None, label=None) -> PMResult: ...

    @abstractmethod
    def cit(self, config, node, cls, content, source=None) -> PMResult: ...

    @abstractmethod
    def webcomponent(self, config, node, cls, content, name, optional=None) -> PMResult: ...

    @abstractmethod
    def omit(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def index(self, config, node, cls, content, type=None) -> PMResult: ...

    @abstractmethod
    def break_(self, config, node, cls, content, type=None, label=None) -> PMResult: ...

    @abstractmethod
    def anchor(self, config, node, cls, content, id=None) -> PMResult: ...

    @abstractmethod
    def alternate(self, config, node, cls, content, default, alternate, optional=None) -> PMResult: ...

    @abstractmethod
    def glyph(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def text(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def metadata(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def title(self, config, node, cls, content) -> PMResult: ...

    @abstractmethod
    def match(self, config, node, cls, content) -> PMResult: ...  # type: ignore[override]

    @abstractmethod
    def template(self, config, node, cls, template_str: str, params: dict) -> PMResult: ...  # type: ignore[override]

    def code(self, config, node, cls, content, language=None) -> PMResult:
        """Fallback code behaviour for output modes without dedicated formatting."""
        _ = language
        return self.pass_through(config, node, cls, content)

    def code_inline(self, config, node, cls, content) -> PMResult:
        """Inline code span — raw text, no markup escaping applied to the body."""
        return self.inline(config, node, cls, content)

    @property
    def builtin(self) -> Any:
        """The stock behaviours, bypassing those of project extension modules.

        A project behaviour that replaces a built-in one (see
        [`opm.runtime.extensions`][opm.runtime.extensions]) calls
        ``pmf.builtin.note(...)`` to wrap the original instead of recursing
        into itself. Without extensions this is the instance itself.
        """
        extended = getattr(type(self), '_opm_extended', None)
        return self if extended is None else super(extended, self)

    def call_behaviour(self, behaviour: str, config, node, cls, content, /, **params) -> PMResult:
        """Run a behaviour opm does not ship, from a project extension module.

        The generated module calls this for every ``@behaviour`` outside
        [`BEHAVIOUR_METHOD`][opm.odd_compiler.behaviour_map.BEHAVIOUR_METHOD],
        passing all the model's parameters; the behaviour receives those its
        signature accepts. When no extension defines *behaviour* for this
        output, the element's children are rendered without one, as before.
        """
        method = getattr(self, method_name(behaviour), None)
        if method is None or not callable(method):
            return config.apply(config, child_nodes(node))
        params = {k: v for k, v in params.items() if k not in _POSITIONAL}
        return method(config, node, cls, content, **_accepted_kwargs(method, params))

    def unmatched(self, config, node) -> PMResult:
        """Handle an element no model matched, i.e. the generated ``case _:`` arm.

        Default: recurse into the children, which is what the generated dispatch
        does inline for every other output mode.  Only the JSON mode overrides
        this — it is the sole way to see elements the ODD has no model for,
        since they otherwise never reach a ``pmf`` method at all.
        """
        return config.apply(config, child_nodes(node))

    def finish(self, config, nodes: list) -> list:
        """Post-process output after [`apply`][opm.runtime.pm_runtime.apply], before footnotes.

        Equivalent to ``pmf:finish`` in ``markdown-functions.xql`` / HTML siblings.
        Default: return *nodes* unchanged.
        """
        return nodes


def with_image_recording(pmf: ProcessingModelFunctions, images: list[str]) -> ProcessingModelFunctions:
    """Wrap *pmf*'s ``graphic`` method so every image url a run emits lands in *images*.

    The url arrives as the ODD model passed it — a string, or an element whose
    xlink:href names the file — and is recorded as the output modes write it,
    each once, in order of first use. Installed by
    [`build_context`][opm.runtime.context.build_context] only when the caller
    passed a list (see [`run_transform`][opm.transform.run_transform]'s *images*),
    so runs that do not ask pay nothing.
    """
    original = pmf.graphic

    def graphic(config, node, cls, content, url=None, **kwargs):
        href = (url.get(XLINK_HREF) or '') if isinstance(url, etree._Element) else (str(url) if url else '')
        if href and href not in images:
            images.append(href)
        return original(config, node, cls, content, url=url, **kwargs)

    pmf.graphic = graphic
    return pmf


__all__ = [
    'ProcessingModelFunctions',
    'PMResult',
    'TEI_NS',
    'XML_ID',
    'XLINK_HREF',
    'with_image_recording',
    'child_nodes',
    'normalize',
    'param_str',
    'map_rend_to_class',
    'classes',
    'resolve_xml_id',
    'note_element_id',
]
