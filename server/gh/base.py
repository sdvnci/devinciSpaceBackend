from asyncio import gather, new_event_loop, set_event_loop
from io import BytesIO
from logging import INFO
from os import environ, makedirs
from pathlib import Path
from threading import Lock, Thread
from time import sleep, time
from typing import cast
from urllib.parse import quote

import httpx
from PIL import Image

from asyncPyGithub import (
    GitHubPortal,
    GitHubRepositoryPortal,
    GitHubUserPortal,
    PrivateUser,
    read_json,
    write_json,
)
from asyncPyGithub._types import FullRepository
from asyncPyGithub.base import LOGGER
from dotenv import load_dotenv  # type: ignore

from ._types import RepoGist, RepoSlice

CACHE_LOCK: Lock = Lock()
REFRESH_LOCK: Lock = Lock()
BASE_DIR: Path = Path(__file__).parent.resolve()
CACHE_DIR: Path = BASE_DIR / "cache"
makedirs(CACHE_DIR, exist_ok=True)
REPO_JSON: Path = CACHE_DIR / "repositories.json"
REPO_CACHE: RepoSlice | None = None
THUMBNAIL_CACHE: dict[str, tuple[bytes, str]] = {}
LOGGER.setLevel(INFO)

TOKEN: str | None = None

try:
    assert load_dotenv(verbose=True), (
        "Failed to load environment variables from .env file."
    )
    TOKEN = environ.get("GITHUB_TOKEN", environ.get("TOKEN", None))

    assert TOKEN is not None, "GITHUB_TOKEN must be set in environment variables."
except (AssertionError, AttributeError, OSError) as err:
    LOGGER.error(f"Error during global configuration:::{err}")


def _optimize_thumbnail(data: bytes) -> tuple[bytes, str]:
    """Downscale screenshots to card size and encode as WebP."""
    with Image.open(BytesIO(data)) as image:
        image.thumbnail((480, 320))
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA")
        output = BytesIO()
        image.save(output, format="WEBP", quality=80, method=4)
        return output.getvalue(), "image/webp"


async def fetch_thumbnail(name: str) -> tuple[bytes, str] | None:
    """Fetch a repo thumbnail into RAM, once."""
    cached = THUMBNAIL_CACHE.get(name)
    if cached is not None:
        return cached

    source: str | None = None
    cache = REPO_CACHE
    if cache:
        for repo in cache.get("repos", []):
            if repo.get("name") == name:
                source = repo.get("thumbnail_source") or None
                break

    if not source:
        return None

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
            response = await client.get(source)
        if response.status_code != 200:
            LOGGER.error(f"Thumbnail fetch failed for {name}: {response.status_code}")
            return None
        content_type = (
            response.headers.get("content-type", "image/png").split(";")[0].strip()
            or "image/png"
        )
        data = response.content
        try:
            data, content_type = _optimize_thumbnail(data)
        except Exception as err:
            LOGGER.error(f"Thumbnail optimization failed for {name}: {err}")
        THUMBNAIL_CACHE[name] = (data, content_type)
        return THUMBNAIL_CACHE[name]
    except Exception as err:
        LOGGER.error(f"Thumbnail fetch failed for {name}: {err}")
        return None


async def prefetch_thumbnails() -> None:
    """Warm the RAM thumbnail cache from the current repo cache."""
    cache = REPO_CACHE
    if not cache:
        return
    names = [
        repo["name"]
        for repo in cache.get("repos", [])
        if repo.get("thumbnail_source")
    ]
    if names:
        await gather(*(fetch_thumbnail(name) for name in names))


async def refresh_cache() -> RepoSlice | None:
    global CACHE_LOCK, REPO_CACHE

    try:
        # On auth, the User is stored in GitHubPortal.user on a class level
        status, user = await GitHubPortal.authenticate(TOKEN)  # type: ignore
        if status != 200:
            raise Exception(
                f"Authentication failed with status code: {status} :: {user}"
            )

        user = cast(PrivateUser, user)

        # Get the 10 most recently updated repositories
        status, repos = await GitHubUserPortal.repositories(
            visibility="public", sort="updated", direction="desc", per_page=10, page=1
        )
        if status != 200:
            raise Exception(
                f"Failed to fetch repositories with status code: {status} :: {repos}"
            )

        repos = cast(list[FullRepository], repos)

        langroutines = [
            GitHubRepositoryPortal.list_repository_languages(
                user.login,
                repo.name,
            )
            for repo in repos
        ]

        thumbnailroutines = [
            GitHubRepositoryPortal.get_repo_content(
                user.login,
                repo.name,
                "thumbnail.png",
            )
            for repo in repos
        ]

        await GitHubPortal.close()

        langresults, thumbnailresults = await gather(
            *[
                gather(*langroutines),
                gather(*thumbnailroutines),
            ]
        )

        languages = [
            list(langs.keys()) if stat == 200 else None for stat, langs in langresults
        ]

        thumbnails = [
            thumbnail.download_url
            if stat == 200 and thumbnail is not None
            else "/images/0.png"
            for stat, thumbnail in thumbnailresults
        ]

        repo_gists = []
        for i, repo in enumerate(repos):
            source = (
                str(thumbnails[i])
                if thumbnails[i] and str(thumbnails[i]).startswith("http")
                else ""
            )
            repo_gists.append(
                RepoGist(  # type: ignore
                    name=repo.name,
                    html_url=str(repo.html_url),
                    description=repo.description,
                    stars=repo.stargazers_count,
                    topics=repo.topics,
                    languages=languages[i],
                    thumbnail_url=(
                        f"/thumbnails/{quote(repo.name, safe='')}"
                        if source
                        else "/images/0.png"
                    ),
                    thumbnail_source=source,
                )
            )

        with CACHE_LOCK:
            THUMBNAIL_CACHE.clear()
            REPO_CACHE = {
                "count": len(repos),
                "updated": int(time()),
                "repos": repo_gists,
            }

        await prefetch_thumbnails()
        return REPO_CACHE

    except Exception as e:
        LOGGER.error(f"An error occurred: {e}")


def _refresh_and_write() -> None:
    """Refresh GitHub data in a background thread."""

    async def _refresh() -> None:
        await refresh_cache()
        with CACHE_LOCK:
            snapshot = REPO_CACHE
        if snapshot:
            write_json(REPO_JSON, snapshot)
            LOGGER.info("Background refresh wrote cache to disk.")

    loop = new_event_loop()
    set_event_loop(loop)
    try:
        loop.run_until_complete(_refresh())
    except Exception as err:
        LOGGER.error(f"Background refresh failed: {err}")
    finally:
        loop.close()
        REFRESH_LOCK.release()


def _schedule_background_refresh() -> None:
    """Start a refresh unless one is already running."""
    if not REFRESH_LOCK.acquire(blocking=False):
        return
    try:
        Thread(target=_refresh_and_write, daemon=True).start()
    except Exception:
        REFRESH_LOCK.release()
        raise


def _cache_is_current(cache: RepoSlice) -> bool:
    """A cache is current only if all thumbnails point at our RAM route."""
    repos = cache.get("repos") or []
    if not repos:
        return False
    for repo in repos:
        url = str(repo.get("thumbnail_url", ""))
        if url.startswith("/thumbnails/"):
            if not repo.get("thumbnail_source"):
                return False
        elif not url.startswith("/images/"):
            return False
    return True


def cache_stamp() -> int | None:
    """Timestamp identifying the current in-memory repo cache version."""
    cache = REPO_CACHE
    return int(cache["updated"]) if cache else None


async def fetch_repositories() -> list[RepoGist] | None:
    global REPO_CACHE, CACHE_LOCK

    repocopy: RepoSlice | None = None

    with CACHE_LOCK:
        if not REPO_CACHE:
            LOGGER.info(
                "fetch_repositories :: No in-memory cache, fetching cache on disk."
            )
            REPO_CACHE = cast(RepoSlice | None, read_json(REPO_JSON))

        repocopy = REPO_CACHE.copy() if REPO_CACHE else None

    if repocopy and "updated" in repocopy:
        LOGGER.info("fetch_repositories :: In-memory cache found - validating")
        diff = int(time()) - repocopy["updated"]
        if diff < 7200 and _cache_is_current(repocopy):
            LOGGER.info("fetch_repositories :: Cache is valid, returning cached data.")
            return REPO_CACHE["repos"] if REPO_CACHE else None

        LOGGER.info(
            "fetch_repositories :: Cache is stale or outdated, serving cached data and refreshing in background."
        )
        _schedule_background_refresh()
        return repocopy.get("repos")

    LOGGER.info("fetch_repositories :: Cache is invalid, refreshing cache.")
    _ = await refresh_cache()

    LOGGER.info("fetch_repositories :: Writing refreshed cache to disk.")
    _ = write_json(REPO_JSON, REPO_CACHE)  # type: ignore
    LOGGER.info("fetch_repositories :: Cache written to disk.")
    return REPO_CACHE["repos"] if REPO_CACHE else None


def schedule_refresh() -> None:
    global LOGGER
    ttl = 3600  # 1 hour
    LOGGER.info("schedule_refresh :: Starting cache refresh scheduler.")
    loop = new_event_loop()
    set_event_loop(loop)

    try:
        while True:
            loop.run_until_complete(fetch_repositories())
            loop.run_until_complete(prefetch_thumbnails())
            sleep(ttl)
    except Exception as e:
        LOGGER.error(f"An error occurred in the scheduler: {e}")
    finally:
        loop.close()


if __name__ == "__main__":
    Thread(target=schedule_refresh, daemon=True).start()
    while True:
        pass
