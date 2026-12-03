import json
import sqlite3

from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from PIL import Image

from guildfm.config import ROOT, Settings
from guildfm.db import MIGRATIONS
from guildfm.main import create_app
from tests.fakes import FakeSpeakers


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_settings_left_empty_in_env(settings: Settings) -> None:
    fields = {**settings.model_dump(), "audio_loudness": "", "backup_dir": ""}
    empty = Settings(_env_file=None, **fields)
    assert empty.audio_loudness is None  # levelling off
    assert empty.backups == settings.data_dir / "backups"


def test_migrations_run_on_startup(client: TestClient, settings: Settings) -> None:
    head = ScriptDirectory(str(MIGRATIONS)).get_current_head()
    with sqlite3.connect(settings.data_dir / "guildfm.db") as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (head,)


def test_unbuilt_front_end_says_so(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 503
    assert "make build" in response.text


def test_serves_built_front_end(settings: Settings) -> None:
    settings.web_dist.mkdir(parents=True)
    (settings.web_dist / "index.html").write_text("<html>GuildFM</html>")
    (settings.web_dist / "assets").mkdir()
    (settings.web_dist / "assets" / "app.js").write_text("console.log('hi')")
    (settings.web_dist.parent / "secret.txt").write_text("nope")

    with TestClient(create_app(settings, FakeSpeakers())) as client:
        assert client.get("/assets/app.js").text == "console.log('hi')"
        # Client-side routes fall back to index.html.
        assert client.get("/search").text == "<html>GuildFM</html>"
        # Unknown API paths are real 404s, not the front end.
        assert client.get("/api/nope").status_code == 404
        # Paths can't escape the build folder.
        assert "nope" not in client.get("/..%2Fsecret.txt").text


def test_browsers_check_the_page_and_keep_the_hashed_assets(settings: Settings) -> None:
    settings.web_dist.mkdir(parents=True)
    (settings.web_dist / "index.html").write_text("<html>GuildFM</html>")
    (settings.web_dist / "assets").mkdir()
    (settings.web_dist / "assets" / "app-1a2b3c.js").write_text("console.log('hi')")
    (settings.web_dist / "favicon.svg").write_text("<svg/>")

    with TestClient(create_app(settings, FakeSpeakers(), poll=False)) as client:
        for path in ("/", "/queue"):
            assert client.get(path).headers["cache-control"] == "no-cache"
        kept = client.get("/assets/app-1a2b3c.js")
        assert kept.headers["cache-control"] == "public, max-age=31536000, immutable"
        # Files that keep their names are checked each time, and cost little when unchanged.
        icon = client.get("/favicon.svg")
        assert icon.headers["cache-control"] == "no-cache"
        again = client.get("/favicon.svg", headers={"If-None-Match": icon.headers["etag"]})
        assert again.status_code == 304
        assert client.get("/assets/nope.js").status_code == 404


def test_the_page_says_which_build_it_is(settings: Settings) -> None:
    settings.web_dist.mkdir(parents=True)
    index = settings.web_dist / "index.html"
    index.write_text('<meta name="guildfm-build" content="__BUILD__" />')
    with TestClient(create_app(settings, FakeSpeakers(), poll=False)) as client:
        first = client.app.state.build
        assert f'content="{first}"' in client.get("/").text

    # A new build gets a new id, and the same build keeps its id across restarts.
    index.write_text('<meta name="guildfm-build" content="__BUILD__" /><script src="new">')
    with TestClient(create_app(settings, FakeSpeakers(), poll=False)) as client:
        assert client.app.state.build not in (None, first)
    index.write_text('<meta name="guildfm-build" content="__BUILD__" />')
    with TestClient(create_app(settings, FakeSpeakers(), poll=False)) as client:
        assert client.app.state.build == first


def test_the_app_manifest_is_served_as_one(settings: Settings) -> None:
    settings.web_dist.mkdir(parents=True)
    (settings.web_dist / "index.html").write_text("<html>GuildFM</html>")
    (settings.web_dist / "manifest.webmanifest").write_text('{"name": "GuildFM"}')

    with TestClient(create_app(settings, FakeSpeakers())) as client:
        response = client.get("/manifest.webmanifest")
        assert response.headers["content-type"] == "application/manifest+json"
        assert response.json() == {"name": "GuildFM"}


def test_the_app_manifests_pictures_are_there_at_their_sizes() -> None:
    # Chrome leaves out an icon or screenshot that isn't the size the manifest gives, and the
    # screenshots are the help's, which `make screenshots` takes again.
    public = ROOT / "web" / "public"
    manifest = json.loads((public / "manifest.webmanifest").read_text())
    assert manifest["screenshots"]
    for picture in manifest["icons"] + manifest["screenshots"]:
        with Image.open(public / picture["src"].lstrip("/")) as image:
            assert f"{image.width}x{image.height}" == picture["sizes"], picture["src"]


def test_media_is_served_without_signing_in(client: TestClient, settings: Settings) -> None:
    (settings.data_dir / "media" / "chime.mp3").write_bytes(b"ID3 fake mp3")
    response = client.get("/media/chime.mp3")
    assert response.status_code == 200
    assert response.content == b"ID3 fake mp3"


def test_link_previews_get_the_full_address_of_the_picture(settings: Settings) -> None:
    settings.web_dist.mkdir(parents=True)
    (settings.web_dist / "index.html").write_text(
        '<meta property="og:image" content="__ORIGIN__/og-image.png" />'
    )
    with TestClient(create_app(settings, FakeSpeakers(), poll=False)) as client:
        for path in ("/", "/queue", "/index.html"):
            page = client.get(f"https://guildfm.com{path}").text
            assert 'content="https://guildfm.com/og-image.png"' in page
