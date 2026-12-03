"""Serves the built React front end, sending unknown paths to index.html so client routes work."""

import hashlib
import ipaddress
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import (
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

# Browsers expect the app manifest as this; Python doesn't know the extension.
mimetypes.add_type("application/manifest+json", ".webmanifest")

# The page, and files that keep their names from one version to the next (icons, the help's
# pictures), are checked with GuildFM every time, so a new version shows up at once. Checking
# a file costs little: an unchanged one comes back as "not modified".
CHECK = "no-cache"
# Everything in /assets has a hash of its contents in its name, so it never changes and
# browsers can keep it for good.
KEEP = "public, max-age=31536000, immutable"


class _Kept(StaticFiles):
    """Static files that browsers keep for good, since their names change with their contents."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = KEEP
        return response


# Left alone by the move to the public address: the speakers fetch media, open pages call the
# API, and Spotify's sign-in comes back to /auth through the SSH tunnel.
UNMOVED = ("/api", "/media", "/auth")


def _by_name(host: str | None) -> bool:
    """Whether a request was addressed to a name, like guildfm.local, rather than an IP address
    as the speakers use."""
    if not host or host == "localhost":
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False


def send_browsers_to(app: FastAPI, public_url: str) -> None:
    """Send browsers that open a page over plain HTTP by name, such as http://guildfm.local, to
    `public_url` instead, where GuildFM is served over HTTPS. Requests by IP address, and API,
    media and sign-in requests, carry on as they are."""
    public = public_url.rstrip("/")

    @app.middleware("http")
    async def to_public(request: Request, call_next):
        url = request.url
        moved = (
            request.method in ("GET", "HEAD")
            and url.scheme == "http"
            and _by_name(url.hostname)
            and not any(url.path == p or url.path.startswith(f"{p}/") for p in UNMOVED)
        )
        if not moved:
            return await call_next(request)
        query = f"?{url.query}" if url.query else ""
        return RedirectResponse(f"{public}{url.path}{query}", status_code=307)


def mount_web(app: FastAPI, dist: Path) -> None:
    """Serve the built front end from `dist`, and keep a short id for this build of it in
    `app.state.build` (None when it isn't built), which open pages compare with their own to
    notice an update."""
    index = dist / "index.html"
    app.state.build = None
    if not index.is_file():

        @app.get("/", include_in_schema=False)
        async def not_built() -> PlainTextResponse:
            return PlainTextResponse(
                "The front end isn't built yet. Run `make build`, or use `make dev`.",
                status_code=503,
            )

        return

    root = dist.resolve()
    if (dist / "assets").is_dir():
        app.mount("/assets", _Kept(directory=dist / "assets"), name="assets")
    files = StaticFiles(directory=dist)
    page = index.read_text()
    # index.html names the build's scripts and styles, whose names change with their contents,
    # so its hash changes whenever anything in the front end does.
    build = hashlib.sha256(page.encode()).hexdigest()[:12]
    app.state.build = build
    page = page.replace("__BUILD__", build)

    def index_page(request: Request) -> HTMLResponse:
        # Link previews need the full address of the picture, which is wherever GuildFM was
        # reached: https://guildfm.com through Cloudflare, or this machine while developing.
        return HTMLResponse(
            page.replace("__ORIGIN__", str(request.base_url).rstrip("/")),
            headers={"Cache-Control": CHECK},
        )

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str, request: Request) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        file = (dist / path).resolve()
        if path and file.is_file() and root in file.parents and file != index.resolve():
            # StaticFiles answers "not modified" when the browser's copy is current.
            response = await files.get_response(path, request.scope)
            response.headers["Cache-Control"] = CHECK
            return response
        return index_page(request)
