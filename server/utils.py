from pathlib import Path
from typing import Final
from os import getcwd

CWD: Final[Path] = Path(getcwd())

# Views (Jinja templates) always live in backend/static/views/
# They don't need Vite processing, so point there directly.
VIEWS: Final[Path] = CWD / "backend" / "static" / "views"


def _resolve_static_dir() -> Path:
    """Resolve the static assets directory.

    In production (after ``npm run build``), static assets live in ``dist/``.
    In development (no build yet), fall back to ``backend/static/``.
    """
    _dist = CWD / "dist"
    if (_dist / "index.html").exists():
        return _dist
    return CWD / "backend" / "static"


STATIC: Final[Path] = _resolve_static_dir()

ICONS: Final[Path] = STATIC / "icons"
ASSETS: Final[Path] = STATIC / "assets"
FONTS: Final[Path] = STATIC / "fonts"
JS: Final[Path] = STATIC / "js"
CSS: Final[Path] = STATIC / "css"
IMAGES: Final[Path] = STATIC / "images"
AUDIO: Final[Path] = STATIC / "audio"
