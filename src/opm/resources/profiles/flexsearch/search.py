# SPDX-FileCopyrightText: 2026 e-editiones
# SPDX-License-Identifier: CC0-1.0

"""Write the text of every page for FlexSearch once `opm chunk` has written the site.

Registered as the profile's ``after_chunking`` hook. The records come from
[`Project.index`][opm.project.Project.index], so the ``[index]`` settings of
the project apply; ``granularity = "page"`` gives one search result per page.
No index is built here: flexsearch.js builds it in the browser.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from opm.assets import ASSETS_DIR


def write_documents(project: Any, run: Any) -> None:
    """Write ``assets/<base>/documents.json``: one entry per search record.

    Each entry has ``url`` (relative to the site root), ``title``,
    ``breadcrumb`` and ``content``. ``base`` comes from
    ``[context.features.flexsearch]`` (default ``search``).
    """
    if run.format != 'html':
        return
    context = project.config.template_context
    settings = (context.get('features') or {}).get('flexsearch') or {}
    if not settings.get('enabled', True):
        return
    output = run.output_dir / ASSETS_DIR / str(settings.get('base') or 'search')
    dirs = {Path(source).resolve(): name for source, name in run.document_dirs.items()}

    documents = []
    for record in project.index(list(run.documents)):
        metadata = record.get('metadata', {})
        href = metadata.get('href', '')
        if not href:
            continue
        source = Path(metadata.get('source', '')).resolve()
        # opm chunk writes each document into a directory of its own.
        documents.append({
            'id': len(documents),
            'url': f"{dirs.get(source, source.name)}/{href}",
            'title': str(metadata.get('heading') or metadata.get('title') or ''),
            'breadcrumb': str(metadata.get('breadcrumb') or ''),
            'content': record.get('document', ''),
        })

    output.mkdir(parents=True, exist_ok=True)
    (output / 'documents.json').write_text(
        json.dumps(documents, ensure_ascii=False, separators=(',', ':')), encoding='utf-8',
    )
