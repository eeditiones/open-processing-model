"""Tests for the built-in chunk selectors."""

from __future__ import annotations

from lxml import etree

from opm.config import ChunkingConfig
from opm.navigation import dbk_section_chunks, jats_sec_chunks, tei_div_chunks, tei_pb_chunks
from opm.runtime import source_map
from opm.runtime.output_functions import XML_ID

TEI_NS = 'http://www.tei-c.org/ns/1.0'


def _parse(xml: str) -> etree._Element:
    return etree.fromstring(xml.encode('utf-8'))


def test_tei_pb_chunks_splits_on_milestones_preserving_structure() -> None:
    root = _parse(
        f'''<TEI xmlns="{TEI_NS}">
  <text><body>
    <div type="play">
      <pb facs="a.jpg" n="1"/>
      <head>Title</head>
      <div type="scene">
        <sp><speaker>A</speaker>
          <p>Before the break
            <pb facs="b.jpg" n="2"/>
            and after it.</p>
        </sp>
        <sp><speaker>B</speaker><p>Next speech.</p></sp>
        <pb facs="c.jpg" n="3"/>
        <sp><speaker>C</speaker><p>Last page.</p></sp>
      </div>
    </div>
  </body></text>
</TEI>'''
    )
    chunks = tei_pb_chunks(root, ChunkingConfig())
    assert len(chunks) == 3
    assert [c.get(XML_ID) for c in chunks] == ['page-1', 'page-2', 'page-3']

    # Page 1: from first pb through head, up to but not including second pb.
    page1 = etree.tostring(chunks[0], encoding='unicode')
    assert 'facs="a.jpg"' in page1
    assert 'Title' in page1
    assert 'Before the break' in page1
    assert 'facs="b.jpg"' not in page1
    assert 'and after it' not in page1

    # Page 2: starts at second pb, includes rest of speech + next speech, not third pb.
    page2 = etree.tostring(chunks[1], encoding='unicode')
    assert 'facs="b.jpg"' in page2
    assert 'and after it' in page2
    assert 'Next speech' in page2
    assert 'facs="c.jpg"' not in page2
    assert 'Last page' not in page2

    # Page 3: last pb through end of context.
    page3 = etree.tostring(chunks[2], encoding='unicode')
    assert 'facs="c.jpg"' in page3
    assert 'Last page' in page3


def test_tei_pb_chunks_unnamespaced_and_single_pb_uses_text() -> None:
    root = _parse(
        '''<TEI>
  <text><body>
    <div>
      <pb n="10"/>
      <p>Only page.</p>
    </div>
  </body></text>
</TEI>'''
    )
    chunks = tei_pb_chunks(root, ChunkingConfig())
    assert len(chunks) == 1
    assert chunks[0].get(XML_ID) == 'page-10'
    # Single-pb documents carve from tei:text.
    assert etree.QName(chunks[0]).localname == 'text'
    assert 'Only page' in etree.tostring(chunks[0], encoding='unicode')


def test_tei_pb_chunks_prefers_existing_xml_id() -> None:
    root = _parse(
        f'''<TEI xmlns="{TEI_NS}">
  <text><body><div>
    <pb xml:id="leaf-1" n="9"/>
    <p>a</p>
    <pb xml:id="leaf-2" n="10"/>
    <p>b</p>
  </div></body></text>
</TEI>'''
    )
    chunks = tei_pb_chunks(root, ChunkingConfig())
    assert [c.get(XML_ID) for c in chunks] == ['leaf-1', 'leaf-2']


def test_tei_pb_chunks_empty_without_pb() -> None:
    root = _parse(f'<TEI xmlns="{TEI_NS}"><text><body><div><p>x</p></div></body></text></TEI>')
    assert tei_pb_chunks(root, ChunkingConfig()) == []


def test_dbk_intro_chunks_are_detached_copies() -> None:
    """Fill intros are new elements; ``$parameters?root`` maps back via xml:id."""
    dbk = 'http://docbook.org/ns/docbook'
    root = etree.fromstring(
        f'''<article xmlns="{dbk}">
  <info><title>Guide</title></info>
  <section xml:id="install">
    <title>Install</title>
    <para>Intro</para>
    <section xml:id="pip"><title>pip</title><para>x</para></section>
  </section>
</article>'''.encode(),
    )
    chunks = dbk_section_chunks(root, ChunkingConfig(depth=2))
    assert len(chunks) == 2
    intro, pip = chunks
    assert intro.get(XML_ID) == 'install'
    assert intro.getroottree().getroot() is intro
    assert pip.getroottree().getroot() is root


def test_jats_sec_chunks_wrap_sections_in_front_and_back() -> None:
    """A journal article keeps title and references outside ``body``."""
    root = etree.fromstring(
        b"""<article>
  <front><article-meta><title-group><article-title>T</article-title></title-group></article-meta></front>
  <body>
    <sec id="s1">
      <title>One</title>
      <p>Intro</p>
      <sec id="s1a"><title>Nested</title><p>x</p></sec>
    </sec>
    <sec id="s2"><title>Two</title><p>y</p></sec>
  </body>
  <back><ref-list><ref id="r1"/></ref-list></back>
</article>""",
    )
    chunks = jats_sec_chunks(root, ChunkingConfig(depth=2))
    assert [c.tag for c in chunks] == ['front', 'sec', 'sec', 'sec', 'back']
    # s1 has content before its nested sec, so it is carved into its own copy.
    intro, nested, s2 = chunks[1:4]
    assert intro.get('id') == 's1'
    assert intro.getroottree().getroot() is intro
    assert nested.get('id') == 's1a'
    assert s2.get('id') == 's2'


def test_jats_sec_chunks_omit_an_empty_back() -> None:
    root = etree.fromstring(
        b'<article><front/><body><sec id="s1"><title>One</title></sec></body><back/></article>',
    )
    assert [c.tag for c in jats_sec_chunks(root, ChunkingConfig(depth=2))] == ['front', 'sec']


def test_tei_pb_chunks_do_not_duplicate_text_across_a_break() -> None:
    """A carved copy carries its own tail; the caller re-adds it in range."""
    root = _parse(
        f'''<TEI xmlns="{TEI_NS}">
  <text><body>
    <div>
      <pb n="1"/>
      <p>you haue of
        <lb n="1"/>late stood out against your brother,
        <pb n="2"/>
        <lb n="2"/>and hee hath tane you newly into his grace.</p>
    </div>
  </body></text>
</TEI>'''
    )
    chunks = tei_pb_chunks(root, ChunkingConfig())
    assert len(chunks) == 2

    page1 = ' '.join(chunks[0].itertext())
    assert page1.count('late stood out') == 1
    # Text past the closing milestone belongs to the next page only.
    assert 'and hee hath tane' not in page1

    page2 = ' '.join(chunks[1].itertext())
    assert page2.count('and hee hath tane') == 1
    assert 'late stood out' not in page2


_NESTED_TEI = f'''<TEI xmlns="{TEI_NS}"><text>
  <front><div xml:id="pref"><p>Preface</p></div></front>
  <body>
    <div xml:id="ch1">
      <head>Chapter</head>
      <p>Opening</p>
      <div xml:id="s1"><p>one</p></div>
      <div xml:id="s2"><p>two</p></div>
    </div>
    <div xml:id="ch2">
      <!-- no intro here --><pb n="2"/>
      <div xml:id="s3"><p>three</p></div>
    </div>
    <div xml:id="ch3"><p>leaf</p></div>
  </body>
</text></TEI>'''


def test_tei_div_chunks_carves_intro_before_children() -> None:
    """A div's content before its first child div becomes a chunk of its own."""
    root = _parse(_NESTED_TEI)
    source_map.clear()
    try:
        chunks = tei_div_chunks(root, ChunkingConfig(depth=2))
        assert [c.get(XML_ID) for c in chunks] == ['ch1', 's1', 's2', 's3', 'ch3']
        intro = chunks[0]
        assert intro.getroottree().getroot() is intro
        assert [etree.QName(c).localname for c in intro] == ['head', 'p']
    finally:
        source_map.clear()


def test_tei_div_chunks_skips_parent_without_intro_content() -> None:
    root = _parse(_NESTED_TEI)
    source_map.clear()
    try:
        ids = [c.get(XML_ID) for c in tei_div_chunks(root, ChunkingConfig(depth=2))]
        assert 'ch2' not in ids
    finally:
        source_map.clear()


def test_tei_div_chunks_depth_one_returns_top_level_divs() -> None:
    root = _parse(_NESTED_TEI)
    chunks = tei_div_chunks(root, ChunkingConfig(depth=1))
    assert [c.get(XML_ID) for c in chunks] == ['ch1', 'ch2', 'ch3']
    assert all(c.getroottree().getroot() is root for c in chunks)


def test_tei_div_chunks_without_divs_returns_body() -> None:
    """A body with no div, such as a letter, is one chunk rather than none."""
    root = _parse(f'''<TEI xmlns="{TEI_NS}"><text>
  <front><div type="opener"><p>Dear Sir</p></div></front>
  <body><p>one</p><p>two</p></body>
</text></TEI>''')
    chunks = tei_div_chunks(root, ChunkingConfig(depth=2))
    assert [etree.QName(c).localname for c in chunks] == ['body']
    assert chunks[0].getroottree().getroot() is root


def test_tei_div_intro_maps_back_to_original_div() -> None:
    """``$get()`` on the intro copy reaches the stored div and its siblings."""
    from opm.runtime.xpath_env import XPathEnvironment

    root = _parse(_NESTED_TEI)
    source_map.clear()
    try:
        intro = tei_div_chunks(root, ChunkingConfig(depth=2))[0]
        original = root.xpath('//tei:div[@xml:id="ch1"]', namespaces={'tei': TEI_NS})[0]
        assert source_map.source_of(intro) is original
        head = intro[0]
        assert source_map.source_of(head) is original[0]
        env = XPathEnvironment(root=root)
        assert env.select(intro, 'count(tp:source-node(.)/div)') == 2
    finally:
        source_map.clear()
