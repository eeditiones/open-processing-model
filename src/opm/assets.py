# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Files copied next to the output that references them.

Two kinds of file travel with the output:

- Assets a web template references, listed under ``[transform.web] assets``
  (or ``[chunking] assets`` for one chunking run). ``opm chunk`` and
  ``opm transform`` copy them into an ``assets/`` directory beside their
  output and hand the template the stylesheets among them as ``asset_styles``.
- Images the transformed document itself references (``img/@src`` in the
  generated HTML), copied by [`copy_referenced_images`][opm.assets.copy_referenced_images]
  to the same relative path beside the output.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import etree
from lxml import html as lxml_html

#: The directory the assets are copied into, relative to the output root.
ASSETS_DIR = 'assets'


def resolve_assets(root: Path, assets: Sequence[Path]) -> list[Path]:
    """Expand ``assets`` entries to the paths to copy.

    An entry holding ``*``, ``?`` or ``[`` is matched against the filesystem, so
    ``iiif/*`` copies every document's directory in one line instead of naming
    each one — and keeps working when a document is added. Matches are sorted,
    which fixes the cascade order of any stylesheets among them. Every other
    entry is taken literally. Relative entries resolve against *root*.

    A literal path that does not exist, or a pattern matching nothing, raises
    ``FileNotFoundError``. The alternative is output quietly missing a file a
    template or model expects, which surfaces much later as a 404.
    """
    resolved: list[Path] = []
    for asset in assets:
        source = asset if asset.is_absolute() else root / asset
        text = str(source)
        if any(char in text for char in '*?['):
            pattern = str(source.relative_to(source.anchor))
            matches = sorted(Path(source.anchor).glob(pattern))
            if not matches:
                raise FileNotFoundError(f'Asset pattern matched nothing: {source}')
            resolved.extend(matches)
        elif source.exists():
            resolved.append(source)
        else:
            raise FileNotFoundError(f'Asset not found: {source}')
    return resolved


def copy_assets(root: Path, assets: Sequence[Path], output_root: Path) -> list[Path]:
    """Copy *assets* into ``<output_root>/assets/`` and return their sources.

    Each entry keeps its own name, a directory its whole tree. Copying again
    over an earlier run is safe.
    """
    sources = resolve_assets(root, assets)
    if not sources:
        return sources
    target_dir = output_root / ASSETS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    for source in sources:
        target = target_dir / source.name
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)
    return sources


def asset_styles(sources: Sequence[Path], prefix: str = '') -> list[str]:
    """URLs of the stylesheets among *sources*, in the order they were declared.

    That is the cascade order, so a template can link them blind. *prefix* is
    the path from the page back to the output root (``../`` for a chunk page).
    """
    return [
        f'{prefix}{ASSETS_DIR}/{source.name}'
        for source in sources
        if source.suffix.lower() == '.css'
    ]


def resolve_image_sources(hrefs: Sequence[str], base_dir: Path | None) -> dict[str, Path]:
    """Map each ``img/@src`` to a file on disk, dropping the ones that are missing.

    Looked up next to the source document and in a sibling ``images/``
    directory, the layout TEI Publisher uses. Unresolved images are left out
    entirely — an OPF item without a file makes the EPUB invalid, and a page
    copied without its image keeps a reference to a file that is not there.
    """
    resolved: dict[str, Path] = {}
    for href in hrefs:
        candidate = Path(href)
        if candidate.is_absolute():
            if candidate.is_file():
                resolved[href] = candidate
            continue
        if base_dir is None:
            continue
        for path in (base_dir / href, base_dir / 'images' / href):
            if path.is_file():
                resolved[href] = path
                break
    return resolved


def copy_images(refs: Sequence[str], source_dir: Path | None, output_dir: Path) -> None:
    """Copy the image urls a run emitted (see `run_transform`'s *images*) into *output_dir*.

    Each ref goes to the same relative path in *output_dir*, looked up the way
    [`resolve_image_sources`][opm.assets.resolve_image_sources] resolves it: next
    to the source document, then in a sibling ``images/`` directory. Remote and
    root-relative refs are left alone, as are paths that would land outside
    *output_dir*, refs that cannot be found, and files already in place.
    """
    if source_dir is None:
        return
    hrefs: list[str] = []
    for ref in refs:
        parts = urlsplit(ref)
        if not parts.path or parts.scheme or parts.netloc or ref.startswith('/'):
            continue
        href = unquote(parts.path)
        if href not in hrefs:
            hrefs.append(href)
    out_root = output_dir.resolve()
    for href, source in resolve_image_sources(hrefs, source_dir).items():
        target = (output_dir / href).resolve()
        if not target.is_relative_to(out_root) or target == source.resolve():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def copy_referenced_images(
    html: str,
    source_dir: Path | None,
    output_dir: Path,
    copied: set[str] | None = None,
) -> None:
    """Copy the local images *html* references into *output_dir*.

    An ``img/@src`` is written relative to the source document, so each image
    goes to the same relative path in *output_dir*. Remote and root-relative
    URLs are left alone, as are paths that would land outside *output_dir* and
    images that cannot be found; the copying itself is
    [`copy_images`][opm.assets.copy_images].

    *copied* tracks the hrefs already handled, so a caller copying page by page
    (chunking) passes one set for the whole run and an image is looked up once,
    not once per page that references it.
    """
    if source_dir is None or not html or '<img' not in html:
        return
    try:
        root = lxml_html.fromstring(f'<div>{html}</div>')
    except (etree.ParserError, ValueError):
        return
    seen = copied if copied is not None else set()
    hrefs: list[str] = []
    for img in root.iter('img'):
        src = img.get('src') or ''
        parts = urlsplit(src)
        if not parts.path or parts.scheme or parts.netloc or src.startswith('/'):
            continue
        href = unquote(parts.path)
        if href in seen:
            continue
        seen.add(href)
        hrefs.append(href)
    copy_images(hrefs, source_dir, output_dir)
