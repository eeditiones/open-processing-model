# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Pick the ODD for one document from ``odd_rules`` in ``opm.toml``.

A project whose documents need different processing models (letters,
sermons, lectures) lists rules under ``[[transform.odd_rules]]``; each names
an ODD and the documents it is for, by an XPath test on the document, a
glob on its file path, or both. See [`OddRule`][opm.config.OddRule].
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import elementpath
from lxml import etree

if TYPE_CHECKING:
    from opm.config import OddRule
    from opm.runtime.xpath_env import XPathEnvironment


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """*pattern* as a regex over a whole POSIX path.

    ``*`` and ``?`` stay within one directory, ``**`` spans any number of
    them (``a/**/b`` also matches ``a/b``), ``[…]`` is a character class.
    """
    out: list[str] = []
    i, n = 0, len(pattern)
    while i < n:
        ch = pattern[i]
        if pattern.startswith('**/', i):
            out.append('(?:.*/)?')
            i += 3
        elif pattern.startswith('**', i):
            out.append('.*')
            i += 2
        elif ch == '*':
            out.append('[^/]*')
            i += 1
        elif ch == '?':
            out.append('[^/]')
            i += 1
        elif ch == '[':
            end = pattern.find(']', i + 2)
            if end < 0:
                out.append(re.escape(ch))
                i += 1
            else:
                body = pattern[i + 1:end]
                if body.startswith('!'):
                    body = '^' + body[1:]
                out.append(f'[{body}]')
                i = end + 1
        else:
            out.append(re.escape(ch))
            i += 1
    return re.compile(''.join(out) + r'\Z')


def path_matches(pattern: str, xml_path: Path) -> bool:
    """Whether the file *xml_path* matches the absolute glob *pattern*."""
    regex = _glob_regex(Path(pattern).as_posix())
    return any(
        regex.match(candidate.as_posix())
        for candidate in (xml_path.absolute(), xml_path.resolve())
    )


def _effective_boolean(result: Sequence) -> bool:
    """XPath's effective boolean value of an expression's result sequence."""
    if not result:
        return False
    first = result[0]
    if isinstance(first, (etree._Element, etree._ElementTree)) or hasattr(first, 'elem'):
        return True
    if len(result) > 1:
        return True
    if isinstance(first, bool):
        return first
    if isinstance(first, (int, float, Decimal)):
        return bool(first) and first == first  # NaN is false
    return bool(str(first))


def rule_matches(
    rule: OddRule,
    root: etree._Element | None,
    xml_path: Path | None,
    env: XPathEnvironment | None,
) -> bool:
    """Whether *rule* applies to the document *root*, read from *xml_path*.

    A ``path`` rule never matches a document that has no file; a ``when`` rule
    never matches without a parsed document.

    Raises:
        ValueError: ``when`` is not a valid expression or fails to evaluate.
    """
    if rule.path is not None and (xml_path is None or not path_matches(rule.path, xml_path)):
        return False
    if rule.when is None:
        return True
    if root is None or env is None:
        return False
    try:
        result = env.evaluate(root, rule.when)
    except elementpath.ElementPathError as exc:
        raise ValueError(f'odd_rules: "when" expression {rule.when!r} failed: {exc}') from exc
    return _effective_boolean(result)


def match_odd(
    rules: Sequence[OddRule],
    root: etree._Element | None,
    xml_path: Path | None,
    env: XPathEnvironment | None,
) -> int | None:
    """Position of the first rule of *rules* matching the document, or ``None``."""
    for position, rule in enumerate(rules):
        if rule_matches(rule, root, xml_path, env):
            return position
    return None


def select_odd(
    levels: Sequence[tuple[Sequence[OddRule], Path | None]],
    root: etree._Element | None,
    xml_path: Path | None,
    env: XPathEnvironment | None,
) -> Path | None:
    """The ODD for a document from (rules, default ODD) *levels*, in order.

    At each level the first matching rule wins, else the level's ODD if set;
    ``None`` when no level decides. See
    [`ProjectConfig.odd_levels`][opm.config.ProjectConfig.odd_levels].
    """
    for rules, default in levels:
        position = match_odd(rules, root, xml_path, env)
        if position is not None:
            return rules[position].odd
        if default is not None:
            return default
    return None


def needs_document(rules: Sequence[OddRule]) -> bool:
    """Whether any of *rules* tests the document's content, so it must be parsed."""
    return any(rule.when is not None for rule in rules)
