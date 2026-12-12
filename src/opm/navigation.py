# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Built-in chunk-selection algorithms for TEI, DocBook and JATS documents. Those determine how a
large XML document is split into smaller sections to be viewed on one page.

Functions here can be referenced in ``opm.toml`` via the
``chunking.selector`` key, e.g.:

```toml
[chunking]
selector = "opm.navigation.tei_div_chunks"
depth = 2

# Or page-break milestones (Shakespeare plays, facsimiles, …):
# selector = "opm.navigation.tei_pb_chunks"
```

Each selector callable has the signature:

```python
def my_selector(root: etree._Element, config: ChunkingConfig) -> list[etree._Element]
```
"""

from __future__ import annotations

import copy
import re
from typing import Callable

from lxml import etree

from opm.config import ChunkingConfig
from opm.output_modes import load_callable
from opm.runtime import source_map
from opm.runtime.output_functions import XML_ID


Selector = Callable[[etree._Element, ChunkingConfig], list[etree._Element]]


def load_selector(dotted: str) -> Selector:
    """Import the selector function *dotted* names, e.g. ``opm.navigation.tei_pb_chunks``."""
    return load_callable(dotted)


def tei_div_chunks(root: etree._Element, config: ChunkingConfig) -> list[etree._Element]:
    """Return chunk elements by walking TEI ``div`` divisions up to *config.depth*.

    Mirrors ``nav:next-page`` / ``nav:fill`` in TEI Publisher's
    ``navigation-tei.xql`` (pb-pagination excluded):

    * Walk every ``div`` under ``text/body`` in document order whose nesting
      level (``count(ancestor-or-self::div)``) is at most *depth*.
    * A div with no child ``div`` within the depth limit is a leaf chunk and is
      included as-is.
    * A div whose child divs are separate chunks is skipped, unless it has
      content before its first child div (a heading, an opening section).
      That content becomes a chunk of its own, placed before the children: a
      detached copy of the div holding only the intro, recorded in
      ``opm.runtime.source_map`` so ``$get()`` still reaches the
      stored document.  Whitespace, comments and empty milestones such as
      ``pb`` alone do not count as intro.

    With ``depth = 1`` the result is identical to ``//text/body/div``.

    A document whose ``body`` has no ``div`` at all (a letter, a short
    poem) becomes a single chunk: its ``body``, or each ``body`` of a
    ``group``.
    """
    ns = root.nsmap.get(None, '')
    prefix = 'tei:' if ns else ''
    ns_map = {'tei': ns} if ns else {}
    chunks = _nested_section_chunks(
        root,
        depth=max(1, config.depth),
        step=f'{prefix}div',
        section_tag=f'{{{ns}}}div' if ns else 'div',
        ns_map=ns_map,
        scope=f'//{prefix}text/{prefix}body//',
    )
    return chunks or root.xpath(f'//{prefix}text/{prefix}body', namespaces=ns_map or None)


def tei_pb_chunks(root: etree._Element, config: ChunkingConfig) -> list[etree._Element]:
    """Return one reconstructed page tree per TEI ``pb`` milestone.

    Ports ``nav:get-content`` for ``element(tei:pb)`` and
    ``nav:milestone-chunk`` from ``navigation-tei.xql`` (``view="page"``):

    * Each ``pb`` in document order starts a page.
    * Content runs from that ``pb`` up to (but not including) the next ``pb``.
    * The page is carved from the deepest common ancestor with the next ``pb``,
      or — on the last page — from the nearest ``div`` / ``text`` (or the whole
      ``text`` when the document has only one ``pb``).
    * The returned element is a synthetic tree preserving intervening structure
      (``sp``, ``p``, nested ``div``, …), not the bare ``pb``.

    Chunk roots are stamped with ``xml:id`` from the ``pb`` when present,
    otherwise ``page-{@n}`` or ``page-{index}``, so pb-view / file naming have a
    stable handle even though Folio ``pb`` elements often lack ``xml:id``.
    """
    _ = config  # depth/fill apply to by-division view only
    ns = root.nsmap.get(None, '')
    pb_tag = f'{{{ns}}}pb' if ns else 'pb'
    div_tag = f'{{{ns}}}div' if ns else 'div'
    text_tag = f'{{{ns}}}text' if ns else 'text'

    pbs: list[etree._Element] = [el for el in root.iter(pb_tag)]
    if not pbs:
        return []

    # Positions for every element and for .text / .tail slots (document order).
    el_pos, text_pos, tail_pos = _assign_document_positions(root)
    total_pbs_in_text = {
        text_el: sum(1 for _ in text_el.iter(pb_tag))
        for text_el in root.iter(text_tag)
    }

    chunks: list[etree._Element] = []
    used_ids: set[str] = {
        el.get(XML_ID)
        for el in root.iter()
        if isinstance(el, etree._Element) and el.get(XML_ID)
    }

    for index, pb in enumerate(pbs):
        next_pb = pbs[index + 1] if index + 1 < len(pbs) else None
        context = _pb_chunk_context(
            pb,
            next_pb,
            div_tag=div_tag,
            text_tag=text_tag,
            total_pbs_in_text=total_pbs_in_text,
        )
        if context is None:
            continue

        def descendant_check(
            node: etree._Element,
            ms1: etree._Element,
            ms2: etree._Element | None,
        ) -> bool:
            for desc in node.iter(pb_tag):
                if desc is ms1 or (ms2 is not None and desc is ms2):
                    return True
            return False

        carved = _milestone_chunk(
            pb,
            next_pb,
            context,
            el_pos=el_pos,
            text_pos=text_pos,
            tail_pos=tail_pos,
            descendant_check=descendant_check,
        )
        if carved is None:
            continue

        chunk_id = _pb_chunk_id(pb, index=index, used_ids=used_ids)
        carved.set(XML_ID, chunk_id)
        used_ids.add(chunk_id)
        chunks.append(carved)

    return chunks


def _assign_document_positions(
    root: etree._Element,
) -> tuple[
    dict[etree._Element, int],
    dict[etree._Element, int],
    dict[etree._Element, int],
]:
    """Assign monotonic positions to elements and to ``.text`` / ``.tail`` slots.

    Maps are keyed by the lxml element object (C-level identity). Do not use
    ``id(el)`` — Python proxy objects are recycled and collide across nodes.
    """
    el_pos: dict[etree._Element, int] = {}
    text_pos: dict[etree._Element, int] = {}
    tail_pos: dict[etree._Element, int] = {}
    counter = 0

    def walk(el: etree._Element) -> None:
        nonlocal counter
        el_pos[el] = counter
        counter += 1
        text_pos[el] = counter
        counter += 1
        for child in el:
            walk(child)
            tail_pos[child] = counter
            counter += 1

    walk(root)
    return el_pos, text_pos, tail_pos


def _pb_chunk_context(
    pb: etree._Element,
    next_pb: etree._Element | None,
    *,
    div_tag: str,
    text_tag: str,
    total_pbs_in_text: dict[etree._Element, int],
) -> etree._Element | None:
    """Return the ancestor subtree passed to ``nav:milestone-chunk``."""
    if next_pb is not None:
        next_ancestors = set(next_pb.iterancestors())
        for ancestor in pb.iterancestors():
            if ancestor in next_ancestors:
                return ancestor
        return None

    text_ancestor = next((a for a in pb.iterancestors() if a.tag == text_tag), None)
    if text_ancestor is not None and total_pbs_in_text.get(text_ancestor, 0) == 1:
        return text_ancestor

    for ancestor in pb.iterancestors():
        if ancestor.tag == div_tag or ancestor.tag == text_tag:
            return ancestor
    return pb.getroottree().getroot()


_SAFE_ID = re.compile(r'[^A-Za-z0-9_.-]+')


def _pb_chunk_id(pb: etree._Element, *, index: int, used_ids: set[str]) -> str:
    """Stable ``xml:id`` for a page chunk derived from the milestone ``pb``."""
    existing = pb.get(XML_ID)
    if existing:
        return existing

    raw_n = (pb.get('n') or '').strip()
    if raw_n:
        candidate = 'page-' + _SAFE_ID.sub('-', raw_n).strip('-')
        if candidate and candidate not in used_ids:
            return candidate
        base = candidate or f'page-{index + 1}'
    else:
        base = f'page-{index + 1}'

    candidate = base
    suffix = 2
    while candidate in used_ids:
        candidate = f'{base}-{suffix}'
        suffix += 1
    return candidate


def _milestone_chunk(
    ms1: etree._Element,
    ms2: etree._Element | None,
    node: etree._Element,
    *,
    el_pos: dict[etree._Element, int],
    text_pos: dict[etree._Element, int],
    tail_pos: dict[etree._Element, int],
    descendant_check: Callable[
        [etree._Element, etree._Element, etree._Element | None],
        bool,
    ],
) -> etree._Element | None:
    """Python port of ``nav:milestone-chunk`` for element subtrees."""
    ms1_i = el_pos[ms1]
    ms2_i = el_pos[ms2] if ms2 is not None else None

    def between(pos: int) -> bool:
        return pos > ms1_i and (ms2_i is None or pos < ms2_i)

    def carve(el: etree._Element) -> etree._Element | None:
        # End milestone is exclusive (content runs up to, not including, ms2).
        if ms2 is not None and el is ms2:
            return None
        if el is ms1:
            copied = copy.deepcopy(el)
            # deepcopy carries the tail across; the caller re-adds it only when
            # the slot is in range, so leaving it here duplicates the text.
            copied.tail = None
            source_map.record_subtree(copied, el)
            return copied

        if descendant_check(el, ms1, ms2):
            out = etree.Element(el.tag, attrib=dict(el.attrib), nsmap=el.nsmap)
            # A rebuilt ancestor: same element, minus the content outside the page.
            source_map.record(out, el)
            # Leading text of an ancestor of ms1 sits before ms1 → omit unless
            # the slot itself falls after ms1 (e.g. while carving toward ms2).
            if el.text and between(text_pos[el]):
                out.text = el.text

            last: etree._Element | None = None
            for child in el:
                carved_child = carve(child)
                if carved_child is not None:
                    out.append(carved_child)
                    last = carved_child
                if child.tail and between(tail_pos[child]):
                    if last is not None:
                        last.tail = (last.tail or '') + child.tail
                    else:
                        out.text = (out.text or '') + child.tail
            return out

        if between(el_pos[el]):
            copied = copy.deepcopy(el)
            copied.tail = None
            source_map.record_subtree(copied, el)
            return copied

        return None

    return carve(node)


DBK_NS = 'http://docbook.org/ns/docbook'


def dbk_section_chunks(root: etree._Element, config: ChunkingConfig) -> list[etree._Element]:
    """Return chunk elements by walking DocBook ``section`` elements up to *config.depth*.

    Mirrors ``nav:next-page`` / ``nav:fill`` in ``navigation-dbk.xql``:

    * Sections with no child sections within the depth limit are leaf chunks
      and are included as-is.
    * Sections whose child sections are themselves separate chunks are skipped
      — UNLESS they have content (elements or text) before their first child
      section.  In that case a shallow copy of the parent section containing
      only that pre-subsection content is inserted as an extra chunk immediately
      before the child-section chunks.  This mirrors the ``nav:fill`` logic
      (without the fill-size threshold).
    """
    return _nested_section_chunks(
        root,
        depth=max(1, config.depth),
        step='dbk:section',
        section_tag=f'{{{DBK_NS}}}section',
        ns_map={'dbk': DBK_NS},
    )


def jats_sec_chunks(root: etree._Element, config: ChunkingConfig) -> list[etree._Element]:
    """Return chunk elements for a JATS article: ``front``, then ``sec``, then ``back``.

    ``sec`` nests exactly like DocBook ``section``, so the same depth walk and
    intro-carving applies (see [`dbk_section_chunks`][opm.navigation.dbk_section_chunks]).  A journal article
    keeps its scholarly apparatus outside ``body``, so the front matter (title,
    contributors, abstract) becomes the landing chunk and ``back`` (reference
    list, appendices) the closing one — otherwise chunking would drop both.
    JATS has no namespace, so the element names are unprefixed.
    """
    chunks: list[etree._Element] = []
    chunks.extend(root.xpath('/article/front'))
    chunks.extend(
        _nested_section_chunks(
            root,
            depth=max(1, config.depth),
            step='sec',
            section_tag='sec',
            ns_map={},
        )
    )
    chunks.extend(root.xpath('/article/back[node()]'))
    return chunks


# Empty markers that do not make an intro worth a chunk of its own.
_MILESTONES = frozenset({'pb', 'cb', 'lb', 'milestone', 'anchor'})


def _is_content(node: etree._Element) -> bool:
    """Whether *node* (or its tail) is intro content, not whitespace, a comment or a milestone."""
    if node.tail and node.tail.strip():
        return True
    if not isinstance(node.tag, str):
        return False
    return etree.QName(node).localname not in _MILESTONES or len(node) > 0


def _nested_section_chunks(
    root: etree._Element,
    *,
    depth: int,
    step: str,
    section_tag: str,
    ns_map: dict[str, str],
    scope: str = '//',
) -> list[etree._Element]:
    """Walk a self-nesting sectioning element, carving intro content into its own chunk.

    *step* is the (possibly prefixed) name used inside the XPath, *section_tag*
    the matching Clark-notation tag used to compare children. *scope* is the
    XPath prefix that restricts where sections are looked for.
    """
    candidates: list[etree._Element] = root.xpath(
        f'{scope}{step}[count(ancestor-or-self::{step}) <= {depth}]',
        namespaces=ns_map or None,
    )

    candidate_set = set(candidates)
    chunks = []
    for section in candidates:
        # Direct section children that are themselves separate chunks.
        child_section_chunks = [
            child for child in section
            if child.tag == section_tag and child in candidate_set
        ]

        if not child_section_chunks:
            chunks.append(section)
        else:
            # Collect elements before the first child-section chunk.
            first_child = child_section_chunks[0]
            intro_elements = []
            for child in section:
                if child is first_child:
                    break
                intro_elements.append(child)

            has_intro = bool(section.text and section.text.strip()) or any(
                _is_content(el) for el in intro_elements
            )
            if has_intro:
                # Build a section element containing only the intro content,
                # mirroring the element construction in nav:fill.
                # copy.copy() in lxml includes children, so construct explicitly.
                intro = etree.Element(section.tag, attrib=dict(section.attrib), nsmap=section.nsmap)
                source_map.record(intro, section)
                intro.text = section.text
                for el in intro_elements:
                    copied = copy.deepcopy(el)
                    source_map.record_subtree(copied, el)
                    intro.append(copied)
                chunks.append(intro)

    return chunks
