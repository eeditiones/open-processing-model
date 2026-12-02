"""Tests for the parsed-expression cache in opm.runtime.xpath_env."""

from __future__ import annotations


def test_expressions_are_parsed_once_across_documents() -> None:
    """The base URI only splits the cache for expressions that can observe it;
    everything else shares one parse and one parser across a corpus."""
    from opm.runtime.xpath_env import (
        _compiled_xpath,
        _static_parser,
        clear_compiled_xpath_cache,
        compiled_xpath,
        uses_base_uri,
    )

    clear_compiled_xpath_cache()
    plain = [compiled_xpath('@rend', '', '', None, f'file:///doc{i}.xml') for i in range(3)]
    assert plain[0] is plain[1] is plain[2]
    assert _static_parser.cache_info().currsize == 1

    a = compiled_xpath("doc('x.xml')", '', '', None, 'file:///a/doc.xml')
    b = compiled_xpath("doc('x.xml')", '', '', None, 'file:///b/doc.xml')
    assert a is not b
    assert _compiled_xpath.cache_info().currsize == 3

    assert uses_base_uri('static-base-uri()')
    assert uses_base_uri("resolve-uri('a', .)")
    assert uses_base_uri("let $d := doc('a.xml') return $d//x")
    assert uses_base_uri("for $u in ('a', 'b') return doc-available($u)")
    assert uses_base_uri("'a.xml' => fn:doc()")
    assert uses_base_uri("let $f := doc#1 return $f('a.xml')")
    assert uses_base_uri("function-lookup(xs:QName('fn:doc'), 1)('a.xml')")
    assert not uses_base_uri('ancestor::tei:div/@xml:id')
    assert not uses_base_uri('let $x := 1 return $x + 1')
    clear_compiled_xpath_cache()
