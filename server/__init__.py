from .gh import (
    Repository,
    User,
    RepoGist,
    RepoSlice,
    schedule_refresh,
    fetch_repositories,
)
from .db import Manager, Post, Comment, PostService, CommentService, TagManager
from quart import Quart, request  # type: ignore
from typing import Callable
import mimetypes

# python:3.12-slim has no /etc/mime.types, so teach mimetypes the types we
# serve directly (send_from_directory otherwise falls back to octet-stream).
for _type, _ext in (
    ("image/webp", ".webp"),
    ("font/woff2", ".woff2"),
    ("font/woff", ".woff"),
    ("application/wasm", ".wasm"),
):
    mimetypes.add_type(_type, _ext)


def create_app() -> Quart:
    """
    Create a Quart app with the routes registered.
    Inject builtins like `enumerate` into the Jinja context.
    """
    from .pages import PageRouter
    from .assets import AssetRouter

    
    app = Quart(__name__)
    app.register_blueprint(PageRouter)
    app.register_blueprint(AssetRouter)

    @app.after_request
    async def add_cache_headers(response):
        path = request.path
        if path.startswith("/assets/index-"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.startswith(("/css/", "/js/", "/icons/", "/images/", "/fonts/", "/audio/")):
            response.headers["Cache-Control"] = "public, max-age=86400"
        elif path == "/favicon.ico":
            response.headers["Cache-Control"] = "public, max-age=86400"
        elif path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=300"
        elif path in {"/", "/projects", "/welcome", "/about", "/contact", "/secrets", "/mobile", "/doom"}:
            response.headers["Cache-Control"] = "public, max-age=60"
        return response

    @app.context_processor
    def inject_builtins() -> dict[str, Callable]:
        return {"enumerate": enumerate}

    return app


__version__ = "0.0.1"

__all__ = [
    "Manager",
    "Post",
    "Comment",
    "PostService",
    "CommentService",
    "TagManager",
    "Repository",
    "User",
    "RepoGist",
    "RepoSlice",
    "schedule_refresh",
    "fetch_repositories",
    "create_app",
]
