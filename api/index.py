"""Vercel entrypoint.

Vercel's Python/FastAPI builder looks for an ASGI ``app`` in a default location
(``api/index.py`` here). The real application lives in :mod:`cyberevalkit.server`;
this module only re-exports it. Combined with the catch-all rewrite in
``vercel.json``, every request is handled by the FastAPI app.
"""

from cyberevalkit.server import app

__all__ = ["app"]
