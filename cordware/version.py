"""Which version each application shows on its About page (segment 21G).

Cordware's release sets ``APP_VERSION`` for the whole import and, from
21G rung 4, ``<APP>_VERSION`` per application (``REVIEWROBIN_VERSION``,
``APPLYDESK_VERSION``, ...; the host's registry key, upper-cased): the
last imported commit that changed that application. The host's landing
page reads ``CORDWARE_VERSION`` alike: a change to the shared host moves
the landing page's version alone, not the applications' (author,
2026-12-17). Each reads its own, then ``APP_VERSION``, then ``dev``."""

from __future__ import annotations

import os


def app_version(app: str | None = None) -> str:
    """``app``'s version; the release's, or ``dev``, for the host itself."""
    if app:
        own = os.environ.get(f"{app.upper()}_VERSION", "").strip()
        if own:
            return own
    return os.environ.get("APP_VERSION", "").strip() or "dev"
