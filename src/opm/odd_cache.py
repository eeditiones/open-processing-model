# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Compile-on-demand cache for ODD → Python transform modules."""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from opm.odd_compiler import compile_odd
from opm.odd_compiler.parse_odd import resolve_schema_source
from opm.output_modes import output_mode as mode_named
from opm.resources import opm_version, user_opm_cache_dir
from opm.xml_parser import make_parser

TEI_NS = 'http://www.tei-c.org/ns/1.0'
_PARSER = make_parser()


@dataclass(frozen=True)
class ResolvedTransform:
    """A loadable transform module, optionally produced from an ODD."""

    module_path: Path
    source_odd: Path | None = None
    freshly_compiled: bool = False
    #: Expressions the compiler skipped (see `opm.odd_compiler.expression_check`).
    #: Only filled in on a fresh compile, so the CLI mentions them once.
    unsupported: tuple = ()


def modules_cache_dir() -> Path:
    """Return ``…/opm/modules`` under the platform user cache directory."""
    return user_opm_cache_dir() / 'modules'


def _iter_input_files(odd_path: Path, *, leaf_dir: Path, seen: set[Path]) -> list[Path]:
    """Collect the ODD inheritance chain and referenced CSS files for hashing."""
    odd_path = odd_path.resolve()
    if odd_path in seen:
        return []
    seen.add(odd_path)
    files = [odd_path]

    tree = etree.parse(str(odd_path), _PARSER)
    root = tree.getroot()

    for spec in root.iter(f'{{{TEI_NS}}}schemaSpec'):
        for token in (spec.get('source') or '').split():
            parent = resolve_schema_source(token, odd_path)
            files.extend(_iter_input_files(parent, leaf_dir=leaf_dir, seen=seen))

    for rend in root.iter(f'{{{TEI_NS}}}rendition'):
        src = (rend.get('source') or '').strip()
        if not src:
            continue
        # Match css_generator: sources resolve against the leaf ODD directory,
        # but also accept a sibling of the declaring ODD.
        for candidate in (leaf_dir / src, odd_path.parent / src):
            resolved = candidate.resolve()
            if resolved.is_file() and resolved not in seen:
                seen.add(resolved)
                files.append(resolved)
                break

    return files


def cache_key(odd_path: Path, output_mode: str, base_css: str | None = None) -> str:
    """Return a content hash covering the ODD chain, CSS inputs, mode, and opm version."""
    odd_path = odd_path.resolve()
    h = hashlib.sha256()
    h.update(opm_version().encode())
    h.update(b'\0')
    h.update(output_mode.encode())
    h.update(b'\0')

    # The generator decides what the cached module contains, and the mode table
    # which models and output functions it compiles against, so editing either
    # has to invalidate the cache. The version alone does not cover that: it
    # stays put across a working checkout, and a stale module would keep being
    # loaded after a codegen change.
    # The XPath parser counts too: what it cannot parse is compiled out.
    from opm import output_modes
    from opm.odd_compiler import expression_check
    from opm.odd_compiler.codegen import python_generator
    from opm.runtime import xpath_extensions, xpath_parser

    for generator_module in (
        python_generator, expression_check, output_modes, xpath_parser, xpath_extensions,
    ):
        h.update(Path(generator_module.__file__).read_bytes())
        h.update(b'\0')

    # Same for the other generators whose output is baked into the module:
    # the CSS and the typst/LaTeX rendition macros. The reserved-name list
    # decides the LaTeX macro names, so regenerating it has to invalidate too.
    from opm.odd_compiler import css_generator, latex_generator, typst_generator

    for generator_module in (css_generator, latex_generator, typst_generator):
        h.update(Path(generator_module.__file__).read_bytes())
        h.update(b'\0')
    h.update(' '.join(sorted(latex_generator.reserved_names())).encode())
    h.update(b'\0')

    # The base rules are compiled into ODD_GENERATED_CSS, so a project that
    # overrides them via [transform] css needs its own cached module — and
    # editing the packaged default in a checkout has to invalidate too.
    from opm.odd_compiler.css_generator import default_base_css

    effective_base = default_base_css() if base_css is None else base_css
    h.update(effective_base.encode())
    h.update(b'\0')

    for path in _iter_input_files(odd_path, leaf_dir=odd_path.parent, seen=set()):
        h.update(str(path).encode())
        h.update(b'\0')
        h.update(path.read_bytes())
        h.update(b'\0')

    return h.hexdigest()


def _write_atomically(dest: Path, text: str) -> None:
    """Write *text* to *dest* so that no reader ever sees a partial file.

    Several opm processes may compile the same ODD at once (a build running
    volumes in parallel right after an ODD edit). Each writes its own temporary
    file beside *dest* and renames it into place; the rename is atomic, so a
    concurrent reader finds either no module or a complete one, and the last of
    several identical compiles simply wins.
    """
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f'.{dest.stem}-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def cached_module_path(
    odd_path: Path,
    output_mode: str,
    digest: str | None = None,
    base_css: str | None = None,
) -> Path:
    """Return the cache path for *odd_path* in *output_mode* (does not compile)."""
    odd_path = Path(odd_path)
    digest = digest or cache_key(odd_path, output_mode, base_css)
    return modules_cache_dir() / f'{odd_path.stem}-{output_mode}-{digest[:12]}.py'


def ensure_compiled_module(
    odd_path: Path | str,
    *,
    output_mode: str = 'web',
    module_name: str | None = None,
    base_css: str | None = None,
    diagnostics: list | None = None,
) -> tuple[Path, bool]:
    """Return ``(module_path, freshly_compiled)`` for *odd_path*.

    On a cache miss, compiles the ODD into the user cache directory and returns
    the new path. On a hit, returns the existing cached module unchanged.

    *diagnostics*, when given, receives the expressions a fresh compile skipped
    (see [`compile_odd`][opm.odd_compiler.compile_odd]); a cache hit leaves it empty.
    """
    odd_path = Path(odd_path).resolve()
    if not odd_path.is_file():
        raise FileNotFoundError(f'ODD not found: {odd_path}')

    mode = mode_named(output_mode).name
    digest = cache_key(odd_path, mode, base_css)
    dest = cached_module_path(odd_path, mode, digest, base_css)
    if dest.is_file():
        return dest, False

    dest.parent.mkdir(parents=True, exist_ok=True)
    name = module_name or odd_path.stem
    src = compile_odd(
        str(odd_path), module_name=name, output_mode=mode, base_css=base_css,
        diagnostics=diagnostics,
    )
    _write_atomically(dest, src)
    return dest, True


def resolve_transform_module(
    *,
    module: Path | None = None,
    odd: Path | None = None,
    output_mode: str = 'web',
    use_packaged_default: bool = True,
    base_css: str | None = None,
) -> ResolvedTransform:
    """Resolve a loadable ``.py`` module from an explicit path, ODD, or packaged default.

    Precedence: *module* → *odd* → packaged ``teipublisher.odd`` (when
    *use_packaged_default* is true).

    *base_css* replaces the packaged rules prepended to the generated
    stylesheet, and is part of the cache key, so a project overriding them gets
    its own compiled module.
    """
    if module is not None:
        return ResolvedTransform(module_path=Path(module), source_odd=None, freshly_compiled=False)

    odd_path = Path(odd) if odd is not None else None
    if odd_path is None and use_packaged_default:
        from opm.resources import packaged_odd

        odd_path = packaged_odd('teipublisher')

    if odd_path is None:
        raise ValueError(
            'No transform ODD specified. '
            'Pass --odd, set transform.odd (or transform.<type>.odd) in config, '
            'or install the package with stock ODDs.',
        )

    unsupported: list = []
    path, fresh = ensure_compiled_module(
        odd_path, output_mode=output_mode, base_css=base_css, diagnostics=unsupported,
    )
    return ResolvedTransform(
        module_path=path,
        source_odd=odd_path,
        freshly_compiled=fresh,
        unsupported=tuple(unsupported),
    )
