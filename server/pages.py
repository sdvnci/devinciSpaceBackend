import base64
from asyncio import gather
from functools import lru_cache  # type: ignore
from pathlib import Path
from re import search as re_search
from threading import Thread
from typing import Final, no_type_check

from quart import (
    Blueprint,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.wrappers import Response as ResponseWrapper

from ._types import Track
from .gh import (
    RepoGist,
    cache_stamp,
    fetch_repositories,
    fetch_thumbnail,
    schedule_refresh,
)
from .utils import CSS, ICONS, STATIC, VIEWS

TRACKS: Final[list[Track]] = [
    Track(
        title="Bill_Nye",
        url="/audio/Bill_Nye.wav",
        artist="Tadj Cazaubon & Violet Mirrors",
    ),
    Track(title="Cheesed", url="/audio/Cheesed.wav", artist="Violet Mirrors"),
    Track(title="Jello", url="/audio/jello.mp3", artist="Waykool"),
    Track(
        title="Weather",
        url="/audio/Weather.wav",
        artist="Tadj Cazaubon & Violet Mirrors",
    ),
    Track(
        title="In Awe of The Machine",
        url="/audio/machine.wav",
        artist="Tadj Cazaubon & Violet Mirrors",
    ),
    Track(title="Grey Skies", url="/audio/grey_skies.wav", artist="Molly"),
    Track(
        title="Discotheque Diner", url="/audio/discotheque_diner.wav", artist="Molly"
    ),
    Track(title="Jonathan Seagull", url="/audio/jonathan_seagull.wav", artist="Molly"),
    Track(title="Boomer", url="/audio/boomer.wav", artist="Violet Mirrors"),
]


PageRouter = Blueprint(
    "pages", __name__, template_folder=str(VIEWS), static_folder=str(STATIC)
)
# Start the thread to fetch repositories.
Thread(target=schedule_refresh, daemon=True).start()

# Fully rendered pages live here between requests. Thumbnails and the GitHub
# cache are already in RAM, so rendering them once removes all per-request
# template + base64 work and makes each window a single response.
PROJECTS_HTML: str | None = None
PROJECTS_STAMP: int | None = None
INDEX_HTML: str | None = None


@no_type_check
@lru_cache(maxsize=128)
def is_mobile(user_agent: str) -> bool:
    """Detect if user agent is from a mobile device"""
    mobile_patterns = (
        r"Android",
        r"webOS",
        r"iPhone",
        r"iPad",
        r"iPod",
        r"BlackBerry",
        r"Windows Phone",
        r"Mobile",
        r"Opera Mini",
    )
    return any(re_search(pattern, user_agent) for pattern in mobile_patterns)


@no_type_check
@PageRouter.route("/detect")
async def detect_device() -> ResponseWrapper | Response | str:
    """
    Detect the device type based on the User-Agent header.
    If the device is mobile, render the mobile version.
    Otherwise, redirect to the main page.
    """
    user_agent = request.headers.get("User-Agent", "")
    if is_mobile(user_agent):
        return await render_template("mobile.html", tracks=TRACKS)
    else:
        return redirect("/")


@no_type_check
@PageRouter.route("/mobile")
async def mobile_site() -> Response | str:
    """
    Render the mobile site alternative - a long scrolling page with sections.
    """
    projects = await fetch_repositories()
    return await render_template("mobile.html", projects=projects, tracks=TRACKS)


@no_type_check
@PageRouter.route("/", methods=["GET"])
async def catch_all() -> Response | str:
    """
    Catch-all route to serve the main page.
    This will render the main page with the appropriate content based on the device type.
    Mobile users are automatically redirected to the mobile version.
    """
    user_agent = request.headers.get("User-Agent", "")
    prefer_mobile = request.cookies.get("preferMobile")

    # Auto-redirect mobile users to mobile version
    if is_mobile(user_agent) and prefer_mobile != "false":
        return await render_template(
            "mobile.html", tracks=TRACKS, projects=await fetch_repositories()
        )

    global INDEX_HTML
    if INDEX_HTML is None:
        shell = Path(STATIC, "index.html").read_text(encoding="utf-8")
        templates = (
            f'<template data-window-url="/about">{_inline_css(await render_template("about.html"), "about.css")}</template>'
            f'<template data-window-url="/welcome">{_inline_css(await render_template("welcome.html"), "welcome.css")}</template>'
            f'<template data-window-url="/contact">{_inline_css(await render_template("contact.html"), "contact.css")}</template>'
            f'<template data-window-url="/resume">{_inline_css(await render_template("resume.html"), "resume.css")}</template>'
        )
        INDEX_HTML = shell.replace("</body>", templates + "</body>", 1)
    return Response(INDEX_HTML, mimetype="text/html")


@no_type_check
@PageRouter.route("/doom", methods=["GET"])
async def doom() -> Response | str:
    user_agent = request.headers.get("User-Agent", "")
    prefer_mobile = request.cookies.get("preferMobile")

    if is_mobile(user_agent) and prefer_mobile != "false":
        return await render_template("mobile-doom.html")

    return await render_template(
        "doom.html",
    )


@no_type_check
@PageRouter.route("/favicon.ico", methods=["GET"])
async def favicon() -> Response | str:
    return await send_from_directory(
        ICONS, "favicon.ico", mimetype="image/vnd.microsoft.icon"
    )


@no_type_check
@PageRouter.route("/about", methods=["GET"])
async def about() -> Response | str:
    return await render_template("about.html")


@no_type_check
@PageRouter.route("/welcome", methods=["GET"])
async def welcome() -> Response | str:
    return await render_template("welcome.html")


@no_type_check
@PageRouter.route("/contact", methods=["GET"])
async def contact() -> Response | str:
    return await render_template("contact.html")


@no_type_check
@PageRouter.route("/resume", methods=["GET"])
async def resume() -> Response | str:
    return await render_template("resume.html")


@no_type_check
@PageRouter.route("/google5b05a6b637606151.html", methods=["GET"])
async def google_verification() -> Response | str:
    return await render_template("google5b05a6b637606151.html")


@no_type_check
@PageRouter.route("/sitemap.xml", methods=["GET"])
async def sitemap() -> Response:
    return await send_from_directory(STATIC, "sitemap.xml", mimetype="application/xml")


@no_type_check
@PageRouter.route("/robots.txt", methods=["GET"])
async def robots() -> Response:
    return await send_from_directory(STATIC, "robots.txt", mimetype="text/plain")


@no_type_check
@PageRouter.route("/thumbnails/<path:name>", methods=["GET"])
async def thumbnail(name: str) -> Response:
    result = await fetch_thumbnail(name)
    if result is None:
        return redirect("/images/0.png")
    data, mimetype = result
    return Response(
        data,
        mimetype=mimetype,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@no_type_check
def _inline_css(html: str, name: str) -> str:
    """Replace a window's stylesheet link with its CSS, so rendering is instant."""
    css = (CSS / name).read_text(encoding="utf-8")
    return html.replace(
        f'<link rel="stylesheet" href="/css/{name}" />',
        f"<style>{css}</style>",
    )


@no_type_check
async def _inline_thumbnails(projects: list[RepoGist]) -> list[RepoGist]:
    """Embed cached thumbnails as data URIs so opening Projects is one round trip."""

    async def inline(project: RepoGist) -> RepoGist:
        name = project.get("name")
        if not name or not project.get("thumbnail_source"):
            return project
        thumbnail = await fetch_thumbnail(name)
        if thumbnail is None:
            return project
        data, mimetype = thumbnail
        payload = base64.b64encode(data).decode("ascii")
        return {**project, "thumbnail_url": f"data:{mimetype};base64,{payload}"}

    return await gather(*(inline(project) for project in projects))


@no_type_check
@PageRouter.route("/projects", methods=["GET"])
async def projects() -> Response | str:
    global PROJECTS_HTML, PROJECTS_STAMP

    repos = await fetch_repositories() or []
    stamp = cache_stamp()
    if PROJECTS_HTML is not None and stamp == PROJECTS_STAMP:
        return Response(PROJECTS_HTML, mimetype="text/html")

    PROJECTS_HTML = _inline_css(
        await render_template("projects.jinja", projects=await _inline_thumbnails(repos)),
        "projects.css",
    )
    PROJECTS_STAMP = stamp
    return PROJECTS_HTML


@no_type_check
@PageRouter.route("/secrets", methods=["GET"])
async def get_secret() -> Response | str:
    return await render_template("secretbase.html")


@no_type_check
@PageRouter.route("/secretcheck", methods=["GET"])
def secret_check() -> Response | str:
    return jsonify({"Access Granted": "The secret code is correct!"})
