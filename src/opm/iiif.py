# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""IIIF presentation manifests for the facsimiles of a collection.

A manifest lists the page images of one document, so that a viewer such as
``<pb-tify>`` can turn its pages. ``opm iiif`` writes one per document into the
project (``iiif/<document>/manifest.json``); listed under ``[transform.web]
assets``, the files are published unchanged.

The work is done in two steps. First the pages of a document are collected: an
XPath expression selects them, others give each page's image and label, and the
IIIF image server is asked for the size of each image. Then
[`presentation_2`][opm.iiif.presentation_2] or
[`presentation_3`][opm.iiif.presentation_3] writes the collected
[`Facsimile`][opm.iiif.Facsimile] in the chosen version of the format.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlsplit

import elementpath
from lxml import etree

from opm.indexing import document_title
from opm.runtime.xpath_env import XPathEnvironment, _pipeline_values
from opm.transform import load_project_documents, project_xpath_env
from opm.xml_parser import parse as parse_xml

if TYPE_CHECKING:
    from opm.config import IiifConfig, ProjectConfig

#: The versions of the IIIF Presentation API opm can write.
VERSIONS = (2, 3)

#: Default ``[iiif] pages``: every page break.
DEFAULT_PAGES = '//pb'

#: Default ``[iiif] image``: ``@facs``, or the ``<graphic>`` it points to with
#: ``#id``. A prefix (``FFimg:``) is removed, a web address left whole.
DEFAULT_IMAGE = (
    "let $link := if (starts-with(@facs, '#')) "
    "then (id(substring-after(@facs, '#'))/descendant-or-self::graphic/@url)[1] "
    "else @facs "
    "return if (matches($link, '^https?://')) then string($link) "
    "else replace($link, '^[^:/]+:', '')"
)

#: Default ``[iiif] label``. A page without a label is named by its position.
DEFAULT_LABEL = "if (@n) then 'Page ' || @n else ()"

_TIMEOUT = 30
_PARALLEL_REQUESTS = 4

# The part of an image address that follows the service: region, size,
# rotation, quality and format; or the description of the image.
_IMAGE_REQUEST = re.compile(
    r'/(info\.json|[^/]+/[^/]+/!?[\d.]+/(default|native|color|gray|bitonal)\.\w+)$',
)


@dataclass(frozen=True)
class ImageInfo:
    """What a manifest says about an image, from the image server's ``info.json``."""

    service: str
    """Address of the image on the server, without any size or format."""
    width: int
    height: int
    api: int = 2
    """Version of the IIIF Image API the server answers with, 2 or 3."""
    profile: str = 'http://iiif.io/api/image/2/level2.json'
    """The features the server supports, as it names them."""

    @property
    def url(self) -> str:
        """Address of the whole image as JPEG."""
        size = 'max' if self.api == 3 else 'full'
        return f'{self.service}/full/{size}/0/default.jpg'


@dataclass(frozen=True)
class FacsimilePage:
    """One page: its label and its image."""

    label: str
    image: ImageInfo


@dataclass(frozen=True)
class Facsimile:
    """The facsimile of one document, independent of the manifest format."""

    uri: str
    """Address of the manifest; the canvas identifiers are built from it."""
    title: str
    pages: tuple[FacsimilePage, ...]
    metadata: Mapping[str, str] = field(default_factory=dict)
    language: str | None = None

    def canvas_uri(self, position: int) -> str:
        """Identifier of the page at *position*, counted from 1.

        Numbered rather than named after the image, since a document may show
        the same image twice.
        """
        return f'{self.uri.removesuffix("/manifest.json")}/canvas/{position}'


@dataclass(frozen=True)
class ManifestResult:
    """What became of one document."""

    document: Path
    manifest: Path | None = None
    """The file written; ``None`` if there is none."""
    pages: int = 0
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    """Why no manifest was written. An earlier one is left as it was."""


# ── writing the format ───────────────────────────────────────────────────────


def presentation_2(facsimile: Facsimile) -> dict[str, Any]:
    """*facsimile* as a manifest of the IIIF Presentation API 2."""
    canvases = []
    for position, page in enumerate(facsimile.pages, 1):
        image = page.image
        canvas = facsimile.canvas_uri(position)
        canvases.append({
            '@id': canvas,
            '@type': 'sc:Canvas',
            'label': page.label,
            'width': image.width,
            'height': image.height,
            'images': [{
                '@type': 'oa:Annotation',
                'motivation': 'sc:painting',
                'on': canvas,
                'resource': {
                    '@id': image.url,
                    '@type': 'dctypes:Image',
                    'format': 'image/jpeg',
                    'width': image.width,
                    'height': image.height,
                    'service': {
                        '@context': f'http://iiif.io/api/image/{image.api}/context.json',
                        '@id': image.service,
                        'profile': image.profile,
                    },
                },
            }],
        })
    manifest: dict[str, Any] = {
        '@context': 'http://iiif.io/api/presentation/2/context.json',
        '@id': facsimile.uri,
        '@type': 'sc:Manifest',
        'label': facsimile.title,
    }
    if facsimile.metadata:
        manifest['metadata'] = [
            {'label': label, 'value': value} for label, value in facsimile.metadata.items()
        ]
    manifest['sequences'] = [{'@type': 'sc:Sequence', 'canvases': canvases}]
    return manifest


def presentation_3(facsimile: Facsimile) -> dict[str, Any]:
    """*facsimile* as a manifest of the IIIF Presentation API 3."""

    def text(value: str) -> dict[str, list[str]]:
        # Every text names its language; "none" means it is not known.
        return {facsimile.language or 'none': [value]}

    items = []
    for position, page in enumerate(facsimile.pages, 1):
        image = page.image
        canvas = facsimile.canvas_uri(position)
        if image.api == 3:
            service = {'id': image.service, 'type': 'ImageService3', 'profile': image.profile}
        else:
            service = {'@id': image.service, '@type': 'ImageService2', 'profile': image.profile}
        items.append({
            'id': canvas,
            'type': 'Canvas',
            'label': text(page.label),
            'width': image.width,
            'height': image.height,
            'items': [{
                'id': f'{canvas}/page',
                'type': 'AnnotationPage',
                'items': [{
                    'id': f'{canvas}/image',
                    'type': 'Annotation',
                    'motivation': 'painting',
                    'target': canvas,
                    'body': {
                        'id': image.url,
                        'type': 'Image',
                        'format': 'image/jpeg',
                        'width': image.width,
                        'height': image.height,
                        'service': [service],
                    },
                }],
            }],
        })
    manifest: dict[str, Any] = {
        '@context': 'http://iiif.io/api/presentation/3/context.json',
        'id': facsimile.uri,
        'type': 'Manifest',
        'label': text(facsimile.title),
    }
    if facsimile.metadata:
        manifest['metadata'] = [
            {'label': text(label), 'value': text(value)}
            for label, value in facsimile.metadata.items()
        ]
    manifest['items'] = items
    return manifest


_WRITERS = {2: presentation_2, 3: presentation_3}


# ── image sizes ──────────────────────────────────────────────────────────────


def fetch_info(service: str) -> dict[str, Any]:
    """The image server's description (``info.json``) of the image at *service*."""
    request = urllib.request.Request(f'{service}/info.json', headers={'User-Agent': 'opm'})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return json.load(response)


def _image_info(service: str, info: Any) -> ImageInfo:
    """*info*, an ``info.json``, reduced to what a manifest needs."""
    try:
        width, height = int(info['width']), int(info['height'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('the reply gives no width and height') from None
    context = str(info.get('@context', ''))
    api = 3 if info.get('type') == 'ImageService3' or '/image/3/' in context else 2
    profile = info.get('profile')
    if isinstance(profile, list):
        # Version 2 lists the level first, then the server's additions to it.
        profile = profile[0] if profile else None
    if not isinstance(profile, str):
        profile = 'level0' if api == 3 else 'http://iiif.io/api/image/2/level0.json'
    return ImageInfo(service, width, height, api, profile)


def known_images(manifest: Path) -> dict[str, ImageInfo]:
    """The images an earlier manifest describes, by service address.

    Reads both versions of the format. A file that is missing or is not such a
    manifest gives nothing: the image server is then asked again.
    """
    try:
        data = json.loads(manifest.read_text(encoding='utf-8'))
        if 'sequences' in data:
            resources = [
                image['resource']
                for sequence in data['sequences']
                for canvas in sequence['canvases'] for image in canvas['images']
            ]
        else:
            resources = [
                annotation['body']
                for canvas in data['items']
                for page in canvas['items'] for annotation in page['items']
            ]
        images = {}
        for resource in resources:
            service = resource['service']
            if isinstance(service, list):
                service = service[0]
            address = service.get('id') or service['@id']
            images[address] = _image_info(
                address, {**service, 'width': resource['width'], 'height': resource['height']},
            )
        return images
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return {}


class _ImageServer:
    """Asks for image sizes, once per image over a whole run."""

    def __init__(self) -> None:
        self._images: dict[str, ImageInfo] = {}
        # A server that cannot be reached is not tried again for every image:
        # each attempt may take as long as the time limit.
        self._unreachable: dict[str, str] = {}

    def _ask(self, service: str) -> ImageInfo:
        host = urlsplit(service).netloc
        if host in self._unreachable:
            raise ValueError(self._unreachable[host])
        try:
            return _image_info(service, fetch_info(service))
        except urllib.error.HTTPError as exc:
            raise ValueError(f'the server answered {exc.code} {exc.reason}') from exc
        except OSError as exc:
            reason = getattr(exc, 'reason', None) or exc
            self._unreachable[host] = f'{host} could not be reached ({reason})'
            raise ValueError(self._unreachable[host]) from exc

    def images(
        self,
        services: Sequence[str],
        known: Mapping[str, ImageInfo],
        on_image: Callable[[int, int], None] | None = None,
    ) -> tuple[dict[str, ImageInfo], list[str]]:
        """The images at *services*, and a message for each that cannot be read."""
        wanted = list(dict.fromkeys(services))
        for service in wanted:
            if service in known:
                self._images.setdefault(service, known[service])
        missing = [service for service in wanted if service not in self._images]
        failures: dict[str, str] = {}
        done = len(wanted) - len(missing)
        if on_image is not None:
            on_image(done, len(wanted))
        with ThreadPoolExecutor(_PARALLEL_REQUESTS) as pool:
            requests = {pool.submit(self._ask, service): service for service in missing}
            for request in as_completed(requests):
                service = requests[request]
                try:
                    self._images[service] = request.result()
                except ValueError as exc:
                    failures[service] = f'{service}/info.json: {exc}'
                done += 1
                if on_image is not None:
                    on_image(done, len(wanted))
        found = {service: self._images[service] for service in wanted if service in self._images}
        return found, [failures[service] for service in missing if service in failures]


# ── reading the documents ────────────────────────────────────────────────────


def _select(env: XPathEnvironment, node: etree._Element, expr: str, key: str) -> list:
    """The values of *expr*, the setting *key*. An error in it stops the run."""
    try:
        return _pipeline_values(env.evaluate(node, expr))
    except elementpath.ElementPathError as exc:
        raise ValueError(f'opm.toml: [iiif] {key}: {expr}: {exc}') from exc


def _text(values: list) -> str:
    """*values* as one line of text, several separated by semicolons."""
    texts = (
        ''.join(value.itertext()) if isinstance(value, etree._Element) else str(value)
        for value in values
    )
    return '; '.join(text for text in (' '.join(t.split()) for t in texts) if text)


def image_service(image: str, image_base: str | None) -> str:
    """Address of *image* on the image server: a name below *image_base*, or a full address."""
    if re.match(r'https?://', image):
        address = _IMAGE_REQUEST.sub('', image)
    elif image_base:
        address = f'{image_base.rstrip("/")}/{image.lstrip("/")}'
    else:
        raise ValueError(
            f'the image {image!r} is not a full web address: '
            'set image_base in [iiif] to the address of the IIIF image server.',
        )
    # Spaces and the like; "%" stays, as the name may be encoded already.
    return quote(address.rstrip('/'), safe="/:!$&'()*+,;=@~%")


def manifest_name(document: Path, source: Path, folders: Sequence[Path] = ()) -> str:
    """The directory of *document*'s manifest: its path below the *source* directory.

    ``teipublisher.odd`` addresses a manifest in the same way. A document
    outside *source* is named by its path below the first of *folders* that
    holds it, else by its file name.
    """
    path = document.resolve()
    for folder in (source, *folders):
        if path.is_relative_to(folder.resolve()) and path != folder.resolve():
            return path.relative_to(folder.resolve()).as_posix()
    return path.name


def build_manifests(
    files: Sequence[Path],
    *,
    settings: IiifConfig,
    config: ProjectConfig,
    folders: Sequence[Path] = (),
    refresh: bool = False,
    on_document: Callable[[int, Path], None] | None = None,
    on_image: Callable[[int, int], None] | None = None,
) -> list[ManifestResult]:
    """Write a manifest for each of *files* below ``settings.output_dir``.

    Args:
        files: The documents.
        settings: The ``[iiif]`` table.
        config: The project, for the environment XPath expressions run in.
        folders: Directories the files were found in; see
            [`manifest_name`][opm.iiif.manifest_name].
        refresh: Ask the image server for every size, instead of taking those
            it gave before from the existing manifest.
        on_document: Called with the position and path of each document.
        on_image: Called with the number of images read and their total.

    An image that cannot be read is reported in the document's result, and its
    manifest is not written: with the page left out, the viewer would show the
    wrong image for every page after it.

    Raises:
        ValueError: A setting is missing or an expression is wrong.
    """
    if not settings.base_uri:
        raise ValueError(
            'opm.toml: set base_uri in [iiif] to the web address the manifests are '
            'published under, e.g. "https://example.org/edition/assets".',
        )
    base_uri = settings.base_uri.rstrip('/')
    names: dict[str, Path] = {}
    for path in files:
        name = manifest_name(path, settings.source, folders)
        if name in names:
            raise ValueError(f'{names[name]} and {path} would share the manifest {name}/manifest.json.')
        names[name] = path

    server = _ImageServer()
    # The registers are parsed once for the run, not once per document.
    documents = load_project_documents(config)
    results = []
    for position, (name, path) in enumerate(names.items()):
        if on_document is not None:
            on_document(position, path)
        root = parse_xml(str(path)).getroot()
        env = project_xpath_env(config, path, documents=documents)
        target = settings.output_dir / name / 'manifest.json'

        selected = _select(env, root, settings.pages or DEFAULT_PAGES, 'pages')
        found: list[tuple[str, str]] = []
        without_image = []
        for number, page in enumerate(selected, 1):
            if not isinstance(page, etree._Element):
                raise ValueError('opm.toml: [iiif] pages must select elements')
            label = _text(_select(env, page, settings.label or DEFAULT_LABEL, 'label'))
            image = _text(_select(env, page, settings.image or DEFAULT_IMAGE, 'image')[:1])
            label = label or f'Page {number}'
            if image:
                found.append((label, image_service(image, settings.image_base)))
            else:
                without_image.append(f'{label} (line {page.sourceline})')

        if not found:
            hint = ''
            if not selected and not settings.pages:
                hint = ' Outside TEI, set pages and image in [iiif].'
            results.append(ManifestResult(path, warnings=(f'no page images found.{hint}',)))
            continue
        warnings = []
        if without_image:
            shown = ', '.join(without_image[:5]) + (', …' if len(without_image) > 5 else '')
            warnings.append(
                f'{len(without_image)} page(s) without an image left out: {shown}. '
                'teipublisher.odd counts every page break, so the viewer will show '
                'the wrong image for the pages after them.',
            )

        images, errors = server.images(
            [service for _, service in found],
            {} if refresh else known_images(target),
            on_image,
        )
        if errors:
            results.append(ManifestResult(path, warnings=tuple(warnings), errors=tuple(errors)))
            continue
        if settings.version == 2 and any(image.api == 3 for image in images.values()):
            warnings.append(
                'the image server answers in version 3 of the IIIF Image API, which viewers '
                'for version 2 manifests may not read. If the server also offers version 2, '
                'use that address as image_base.',
            )

        title = _text(_select(env, root, settings.title, 'title')) if settings.title else document_title(root)
        metadata = {
            label: value for label, expr in settings.metadata.items()
            if (value := _text(_select(env, root, expr, f'metadata.{label}')))
        }
        facsimile = Facsimile(
            uri=f'{base_uri}/{quote(name)}/manifest.json',
            title=title or path.name,
            pages=tuple(FacsimilePage(label, images[service]) for label, service in found),
            metadata=metadata,
            language=settings.language,
        )
        manifest = _WRITERS[settings.version](facsimile)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        results.append(ManifestResult(path, target, len(found), tuple(warnings)))
    return results
