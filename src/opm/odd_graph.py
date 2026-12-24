# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""A map of an ODD's processing model: specs, models, and who processes whom.

``opm odd graph`` draws what [`opm.coverage`][opm.coverage] reports as tables.
The graph has two layers:

* **Static**, from the ODD alone: every ``elementSpec`` that has models for
  the output, with them in document order, nested in their ``modelGrp``/``modelSequence``, with
  predicate, behaviour, locality and the reason a model can never fire. A
  model's ``param`` whose XPath is a plain path (``tei:head``,
  ``.//tei:note``) gives a *selects* edge to the spec of the element it ends
  in; a model that processes its own content (``.`` or no ``content`` param)
  is only marked as doing so, since which children it meets depends on the
  documents.
* **Observed**, from a ``-t json`` run over a corpus: JSON records nest, so
  each record's nearest descendant records name the models whose output ended
  up inside it. Those become *calls* edges with counts, and models get hit
  counts. Elements the ODD has no ``elementSpec`` (with a model for this
  output) for are collected as *unmatched*.

Only one kind of edge is used: *calls* edges when documents were given,
*selects* edges otherwise. The spec and model structure is always shown.

The result is a plain dict ([`OddGraph.to_dict`][opm.odd_graph.OddGraph.to_dict])
rendered by a self-contained HTML page ([`render_html`][opm.odd_graph.render_html]).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from opm.odd_compiler.codegen import _local, _model_children, _top_level_models, model_key
from opm.odd_compiler.parse_odd import TEI_NS, iter_element_specs, spec_origin

#: Behaviours that never process their content, so they get no *children* marker.
_NO_CONTENT = frozenset({'omit'})

_NAME = r'[A-Za-z_][\w.\-]*'
_ELEMENT_STEP = re.compile(
    rf'^(?:(?:child|descendant|descendant-or-self|self|parent|ancestor|'
    rf'ancestor-or-self|following|following-sibling|preceding|preceding-sibling)::)?'
    rf'(?:{_NAME}:)?({_NAME})$'
)
_CONTEXT_ONLY = frozenset({'.', './node()', 'node()', './*', '*', 'self::node()'})


# ── XPath: what elements does a param select? ─────────────────────────────────


def _strip_brackets(expr: str) -> str:
    """Remove predicates ``[…]`` and string literals, keeping the path skeleton."""
    out: list[str] = []
    depth = 0
    quote: str | None = None
    for ch in expr:
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in '"\'':
            quote = ch
            continue
        if ch == '[':
            depth += 1
            continue
        if ch == ']':
            depth = max(0, depth - 1)
            continue
        if not depth:
            out.append(ch)
    return ''.join(out)


def _top_level_split(expr: str, sep: str) -> list[str]:
    """Split on *sep* outside parentheses."""
    parts: list[str] = []
    depth = 0
    start = 0
    i = 0
    while i < len(expr):
        ch = expr[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif not depth and expr.startswith(sep, i):
            parts.append(expr[start:i])
            start = i + len(sep)
            i = start
            continue
        i += 1
    parts.append(expr[start:])
    return parts


def selected_elements(expr: str) -> tuple[list[str], bool]:
    """Element names a param expression selects, and whether it is the context.

    Only plain paths are understood: each branch of a top-level union (``|``,
    ``union``) or sequence (``,``) must end in an element name test such as ``tei:head`` or
    ``ancestor::tei:div``. Anything else — attributes, function calls, string
    expressions — selects nothing this function can name, and is ignored.

    Returns ``(names, context)`` where *context* says the expression is the
    current node or its children (``.``, ``node()``), which the caller shows
    as "processes its content" rather than as edges.
    """
    skeleton = _strip_brackets(expr.strip())
    if skeleton.startswith('(') and skeleton.endswith(')'):
        skeleton = skeleton[1:-1].strip()
    names: list[str] = []
    context = False
    branches = [
        part
        for alternative in _top_level_split(skeleton, ',')
        for union in _top_level_split(alternative, '|')
        for part in _top_level_split(union, ' union ')
    ]
    for branch in branches:
        branch = branch.strip()
        if not branch:
            continue
        if branch in _CONTEXT_ONLY:
            context = True
            continue
        last = _top_level_split(branch, '/')[-1].strip()
        match = _ELEMENT_STEP.match(last)
        if match and match.group(1) not in names:
            names.append(match.group(1))
    return names, context


# ── the graph ────────────────────────────────────────────────────────────────


@dataclass
class OddGraph:
    """Specs, model trees and edges of one ODD, optionally measured on a corpus."""

    odd: str
    channel: str
    #: ``ident`` → ``{ident, local, source, items}``; *items* is the model tree.
    specs: dict[str, dict] = field(default_factory=dict)
    #: ``(from model key, to spec ident, param name)`` → 1.
    selects: dict[tuple[str, str, str], int] = field(default_factory=dict)
    #: ``(from model key, to model key or "unmatched:<element>")`` → count.
    calls: Counter = field(default_factory=Counter)
    #: Element → count, for records no model matched.
    unmatched: Counter = field(default_factory=Counter)
    documents: list[str] = field(default_factory=list)
    corpus: bool = False

    def models(self):
        """Every model entry in every spec, depth first."""
        def walk(items):
            for item in items:
                if item['kind'] == 'model':
                    yield item
                else:
                    yield from walk(item['items'])
        for spec in self.specs.values():
            yield from walk(spec['items'])

    def to_dict(self) -> dict:
        """The graph as the page reads it.

        With a corpus, only the observed *calls* edges are exported: they show
        what actually ran, and the *selects* edges guessed from param paths
        would only clutter that. The param targets stay on each model.
        """
        selects = [] if self.corpus else [
            {'from': src, 'to': dst, 'kind': 'selects', 'param': param}
            for (src, dst, param) in self.selects
        ]
        return {
            'odd': self.odd,
            'channel': self.channel,
            'corpus': self.corpus,
            'documents': self.documents,
            'specs': list(self.specs.values()),
            'edges': selects + [
                {'from': src, 'to': dst, 'kind': 'calls', 'count': count}
                for (src, dst), count in self.calls.most_common()
            ],
            'unmatched': dict(self.unmatched.most_common()),
        }


def build_static(parsed, channel: str, models: dict | None = None,
                 unsupported: list | None = None) -> OddGraph:
    """The ODD's own structure for output *channel*.

    *models* is the compiled ``ODD_MODELS`` table, *unsupported* its
    ``ODD_UNSUPPORTED`` list; both are optional and only add detail.
    """
    from opm.coverage import unreachable_models

    primary = Path(parsed.odd_path).resolve()
    dead = unreachable_models(parsed, channel)
    table = models or {}
    problems: dict[str, list[dict]] = {}
    for entry in unsupported or []:
        if entry.get('model'):
            problems.setdefault(entry['model'], []).append({
                'where': entry.get('where'),
                'expression': entry.get('expression'),
                'reason': entry.get('reason'),
            })

    graph = OddGraph(odd=str(parsed.odd_path), channel=channel)
    for spec in iter_element_specs(parsed):
        ident = spec.get('ident')
        if not ident or ident in ('*', 'text()') or ident in graph.specs:
            continue
        top = _top_level_models(spec, channel)
        if not top:
            continue  # a schema-only spec: no rules, nothing to draw
        origin = spec_origin(spec)
        local = origin is None or Path(origin).resolve() == primary
        items = [
            _item(el, ident, spec, channel, graph, dead, table, problems)
            for el in top
        ]
        graph.specs[ident] = {
            'ident': ident,
            'local': local,
            'source': None if local else (Path(origin).name if origin else None),
            'items': items,
        }
    # Selects edges may name elements without a spec; keep only real targets.
    graph.selects = {k: v for k, v in graph.selects.items() if k[1] in graph.specs}
    return graph


def _item(el, ident, spec, channel, graph, dead, table, problems) -> dict:
    loc = _local(el.tag)
    if loc != 'model':
        return {
            'kind': loc,
            'predicate': el.get('predicate'),
            'output': el.get('output'),
            'items': [
                _item(child, ident, spec, channel, graph, dead, table, problems)
                for child in _model_children(el, channel)
            ],
        }
    key = model_key(ident, spec, el)
    compiled = table.get(key, {})
    behaviour = compiled.get('behaviour') or el.get('behaviour')
    desc_el = el.find(f'{{{TEI_NS}}}desc')
    desc = ' '.join(''.join(desc_el.itertext()).split()) if desc_el is not None else None
    params = []
    has_content = False
    for param in el.findall(f'{{{TEI_NS}}}param'):
        name = param.get('name') or ''
        value = param.get('value') or ''
        targets, context = selected_elements(value) if value else ([], False)
        if name == 'content':
            has_content = True
        for target in targets:
            graph.selects[(key, target, name)] = 1
        params.append({'name': name, 'value': value, 'targets': targets,
                       'context': context})
    # Without a content param a behaviour processes the element itself — unless
    # other params name what it processes (``alternate``'s default/alternate).
    processes_content = (
        not has_content
        and (behaviour or '') not in _NO_CONTENT
        and not any(p['targets'] for p in params)
    ) or any(p['context'] for p in params)
    return {
        'kind': 'model',
        'key': key,
        'behaviour': behaviour,
        'predicate': el.get('predicate'),
        'output': el.get('output'),
        'desc': desc or compiled.get('desc'),
        'template': bool(compiled.get('template')),
        'params': params,
        'children': processes_content,
        'unreachable': dead.get(key),
        'unsupported': problems.get(key, []),
        'hits': None,
    }


# ── corpus ───────────────────────────────────────────────────────────────────


def collect_calls(nodes, graph: OddGraph, parent: str | None = None) -> None:
    """Add *calls* edges from nested JSON records.

    A record without a ``model`` key (a model with no record of its own sits
    between them, or the record is unmatched) is passed through: its children
    attach to the nearest ancestor that has one.
    """
    for record in nodes:
        if not isinstance(record, dict):
            continue
        key = record.get('model')
        target = key
        if record.get('behaviour') is None:
            element = record.get('element') or '?'
            graph.unmatched[element] += 1
            target = f'unmatched:{element}'
        if parent and target:
            graph.calls[(parent, target)] += 1
        collect_calls(record.get('children', []), graph, key or parent)


def add_coverage(graph: OddGraph, report) -> None:
    """Copy hit counts from a [`CoverageReport`][opm.coverage.CoverageReport]."""
    graph.corpus = True
    graph.documents = [str(p) for p in report.documents]
    for model in graph.models():
        info = report.models.get(model['key'])
        model['hits'] = info.hits if info is not None else 0
    for spec in graph.specs.values():
        spec['seen'] = report.elements_seen.get(spec['ident'], 0)


def analyze(
    paths=None,
    *,
    cfg=None,
    odd: Path | None = None,
    output_mode: str = 'json',
    parameters: dict | None = None,
    base_css: str | None = None,
) -> OddGraph:
    """Build the graph for an ODD, measured on *paths* when any are given.

    Arguments are those of [`opm.coverage.analyze`][opm.coverage.analyze]; with
    no *paths* the transform is not run and only the static layer is built.
    """
    from opm.coverage import analyze as coverage
    from opm.odd_cache import resolve_transform_module
    from opm.odd_compiler.parse_odd import load_odd
    from opm.output_modes import output_mode as mode_named
    from opm.transform import load_transform_module

    resolved_odd = odd if odd is not None else (cfg.odd_for_type('json') if cfg else None)
    resolved = resolve_transform_module(
        odd=resolved_odd,
        output_mode=output_mode,
        use_packaged_default=resolved_odd is None,
        base_css=base_css,
    )
    if resolved.source_odd is None:
        raise ValueError('opm odd graph needs an ODD, not a precompiled module.')
    module = load_transform_module(resolved.module_path)
    channel = mode_named(output_mode).channel
    graph = build_static(
        load_odd(resolved.source_odd),
        channel,
        getattr(module, 'ODD_MODELS', {}),
        list(getattr(module, 'ODD_UNSUPPORTED', [])),
    )
    if paths:
        report = coverage(
            paths, cfg=cfg, odd=odd, output_mode=output_mode,
            parameters=parameters, base_css=base_css,
            on_payload=lambda payload, _doc: collect_calls(
                payload.get('document', []), graph,
            ),
        )
        add_coverage(graph, report)
    return graph


# ── HTML ─────────────────────────────────────────────────────────────────────


def render_html(graph: OddGraph) -> str:
    """One self-contained page drawing *graph*; opens from disk, no server."""
    base = resources.files('opm.resources') / 'graph'
    page = (base / 'odd-graph.html').read_text(encoding='utf-8')
    scripts = ''.join(
        f'<script>{(base / name).read_text(encoding="utf-8")}</script>\n'
        for name in ('cytoscape.min.js', 'dagre.min.js', 'cytoscape-dagre.js')
    )
    data = json.dumps(graph.to_dict(), ensure_ascii=False).replace('</', '<\\/')
    title = Path(graph.odd).name
    return (
        page.replace('<!--SCRIPTS-->', scripts)
        .replace('/*DATA*/null', data)
        .replace('{{title}}', title)
    )
