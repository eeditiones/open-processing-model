"""``opm iiif``: manifests of the page images, without a real image server."""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest
from typer.testing import CliRunner

import opm.iiif
from opm.cli import app
from opm.iiif import image_service
from opm.project import Project

BASE = 'https://images.test/iiif/2'
SETTINGS = f'[iiif]\nimage_base = "{BASE}"\nbase_uri = "https://example.org/assets/"\n'


class Server:
    """Stands in for the image server and records what it is asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.missing: set[str] = set()
        self.down = False
        self.api = 2

    def __call__(self, service: str) -> dict:
        self.asked.append(service)
        if self.down:
            raise urllib.error.URLError('no route to host')
        if service.rsplit('/', 1)[-1] in self.missing:
            raise urllib.error.HTTPError(service, 404, 'Not Found', None, None)  # type: ignore[arg-type]
        size = {'width': 800, 'height': 1000 + len(service)}
        if self.api == 3:
            return {'@context': 'http://iiif.io/api/image/3/context.json', 'id': service,
                    'type': 'ImageService3', 'profile': 'level2', **size}
        return {'@context': 'http://iiif.io/api/image/2/context.json', '@id': service,
                'profile': ['http://iiif.io/api/image/2/level2.json', {}], **size}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    fake = Server()
    monkeypatch.setattr(opm.iiif, 'fetch_info', fake)
    return fake


def _tei(body: str, facsimile: str = '') -> str:
    return (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt>'
        '<title>A\n   Letter</title><author>Ann</author></titleStmt></fileDesc></teiHeader>'
        f'{facsimile}<text><body><p>{body}</p></body></text></TEI>'
    )


def _project(root: Path, documents: dict[str, str], toml: str = SETTINGS) -> Project:
    (root / 'opm.toml').write_text(toml, encoding='utf-8')
    for name, text in documents.items():
        path = root / 'data' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return Project.load(root / 'opm.toml')


def _read(root: Path, name: str) -> dict:
    return json.loads((root / 'iiif' / name / 'manifest.json').read_text(encoding='utf-8'))


TWO_PAGES = _tei('<pb n="1" facs="FF:a.jpg"/>x<pb facs="b.jpg"/>')


def test_version_2(tmp_path: Path, server: Server) -> None:
    toml = SETTINGS + 'version = 2\n[iiif.metadata]\nAuthor = "//author"\nDate = "//date"\n'
    [result] = _project(tmp_path, {'a.xml': TWO_PAGES}, toml).iiif_manifests()
    assert (result.pages, result.warnings, result.errors) == (2, (), ())
    manifest = _read(tmp_path, 'a.xml')
    assert manifest['@id'] == 'https://example.org/assets/a.xml/manifest.json'
    assert manifest['label'] == 'A Letter'
    # An expression that selects nothing leaves its entry out.
    assert manifest['metadata'] == [{'label': 'Author', 'value': 'Ann'}]
    first, second = manifest['sequences'][0]['canvases']
    assert (first['label'], second['label']) == ('Page 1', 'Page 2')
    resource = first['images'][0]['resource']
    assert resource['@id'] == f'{BASE}/a.jpg/full/full/0/default.jpg'
    assert resource['service']['@id'] == f'{BASE}/a.jpg'
    assert first['width'] == resource['width'] == 800
    assert first['@id'] == first['images'][0]['on'] != second['@id']


def test_default_version_is_3(tmp_path: Path, server: Server) -> None:
    [result] = _project(tmp_path, {'a.xml': TWO_PAGES}).iiif_manifests()
    assert (result.pages, result.warnings, result.errors) == (2, (), ())
    manifest = _read(tmp_path, 'a.xml')
    assert manifest['@context'] == 'http://iiif.io/api/presentation/3/context.json'
    assert manifest['type'] == 'Manifest' and 'sequences' not in manifest
    assert manifest['id'] == 'https://example.org/assets/a.xml/manifest.json'


@pytest.mark.parametrize('api', [2, 3])
def test_version_3_is_valid(tmp_path: Path, server: Server, api: int) -> None:
    prezi3 = pytest.importorskip('iiif_prezi3')
    server.api = api
    toml = SETTINGS + 'version = 3\nlanguage = "en"\n[iiif.metadata]\nAuthor = "//author"\n'
    _project(tmp_path, {'a.xml': TWO_PAGES}, toml).iiif_manifests()
    data = _read(tmp_path, 'a.xml')
    manifest = prezi3.Manifest(**data)
    assert len(manifest.items) == 2
    assert data['label'] == {'en': ['A Letter']}
    body = data['items'][0]['items'][0]['items'][0]['body']
    size = 'max' if api == 3 else 'full'
    assert body['id'] == f'{BASE}/a.jpg/full/{size}/0/default.jpg'
    service = body['service'][0]
    assert (service.get('type') or service.get('@type')) == f'ImageService{api}'


def test_facs_pointing_to_a_graphic(tmp_path: Path, server: Server) -> None:
    facsimile = '<facsimile><surface xml:id="s1"><graphic url="s one.jpg"/></surface></facsimile>'
    _project(tmp_path, {'a.xml': _tei('<pb facs="#s1"/>', facsimile)}).iiif_manifests()
    assert server.asked == [f'{BASE}/s%20one.jpg']


def test_image_service() -> None:
    assert image_service('a.jpg', BASE + '/') == f'{BASE}/a.jpg'
    for tail in ('', '/', '/info.json', '/full/full/0/default.jpg', '/0,0,5,5/!200,200/90/native.png'):
        assert image_service(f'https://other.test/x/a.jpg{tail}', BASE) == 'https://other.test/x/a.jpg'
    with pytest.raises(ValueError, match='image_base'):
        image_service('a.jpg', None)


def test_paths_follow_the_source_directory(tmp_path: Path, server: Server) -> None:
    project = _project(tmp_path, {'x/a.xml': TWO_PAGES, 'y/a.xml': TWO_PAGES})
    project.iiif_manifests()
    assert _read(tmp_path, 'x/a.xml')['id'].endswith('/assets/x/a.xml/manifest.json')
    # The same address when only this document is built.
    [result] = project.iiif_manifests(tmp_path / 'data' / 'y' / 'a.xml')
    assert result.manifest == tmp_path / 'iiif' / 'y' / 'a.xml' / 'manifest.json'
    # Each image is asked for once in the whole run.
    assert len(server.asked) == 2


def test_known_sizes_are_kept(tmp_path: Path, server: Server) -> None:
    project = _project(tmp_path, {'a.xml': TWO_PAGES})
    project.iiif_manifests()
    before = _read(tmp_path, 'a.xml')
    server.asked.clear()
    project.iiif_manifests(version=2)
    project.iiif_manifests()
    assert server.asked == []
    assert _read(tmp_path, 'a.xml') == before
    project.iiif_manifests(refresh=True)
    assert len(server.asked) == 2


def test_unreadable_image_keeps_the_earlier_manifest(
    tmp_path: Path, server: Server, monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _project(tmp_path, {'a.xml': TWO_PAGES, 'b.xml': _tei('<pb facs="c.jpg"/>')})
    project.iiif_manifests()
    before = _read(tmp_path, 'a.xml')
    server.missing = {'b.jpg'}
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ['iiif', '--refresh', '--iiif-version', '3'])
    assert result.exit_code == 1
    assert f'{BASE}/b.jpg/info.json: the server answered 404' in result.output
    assert _read(tmp_path, 'a.xml') == before
    # The other document is still written.
    assert _read(tmp_path, 'b.xml')['type'] == 'Manifest'


def test_unreachable_server_is_not_asked_for_every_image(tmp_path: Path, server: Server) -> None:
    server.down = True
    pages = ''.join(f'<pb facs="{n}.jpg"/>' for n in range(50))
    [result] = _project(tmp_path, {'a.xml': _tei(pages)}).iiif_manifests()
    assert 'could not be reached' in result.errors[0] and result.manifest is None
    assert len(server.asked) <= 8


def test_page_break_without_image_is_reported(tmp_path: Path, server: Server) -> None:
    [result] = _project(tmp_path, {'a.xml': _tei('<pb n="1"/><pb n="2" facs="b.jpg"/>')}).iiif_manifests()
    assert result.pages == 1
    assert '1 page(s) without an image' in result.warnings[0] and 'Page 1' in result.warnings[0]


def test_image_api_3_is_reported_for_version_2(tmp_path: Path, server: Server) -> None:
    server.api = 3
    [result] = _project(tmp_path, {'a.xml': TWO_PAGES}, SETTINGS + 'version = 2\n').iiif_manifests()
    assert 'version 3 of the IIIF Image API' in result.warnings[0]


def test_settings_for_another_encoding(tmp_path: Path, server: Server) -> None:
    toml = SETTINGS + 'pages = "//graphic"\nimage = "@url"\nlabel = "\'Plate\'"\ntitle = "\'T\'"\n'
    _project(tmp_path, {'a.xml': _tei('<graphic url="z.png"/>')}, toml).iiif_manifests()
    manifest = _read(tmp_path, 'a.xml')
    assert manifest['label'] == {'none': ['T']}
    assert manifest['items'][0]['label'] == {'none': ['Plate']}


def test_mistakes_are_explained(tmp_path: Path, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    documents = {'a.xml': TWO_PAGES}
    with pytest.raises(ValueError, match='base_uri'):
        _project(tmp_path, documents, '').iiif_manifests()
    with pytest.raises(ValueError, match=r'\[iiif\] label'):
        _project(tmp_path, documents, SETTINGS + 'label = "((("\n').iiif_manifests()
    with pytest.raises(ValueError, match='version must be 2 or 3'):
        _project(tmp_path, documents, SETTINGS + 'version = 4\n')
    with pytest.raises(ValueError, match='unknown key'):
        _project(tmp_path, documents, SETTINGS + 'imagebase = "x"\n')
    _project(tmp_path, {'a.xml': _tei('no pages')})
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ['iiif'])
    assert result.exit_code == 1 and 'no page images found' in result.output
