from html.parser import HTMLParser
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.database import get_db


client = TestClient(main.app)

ASSET_VERSION = "2.6.0"

UNCHANGED_ASSET_VERSIONS = {
    "login.js": "2.1.1",
    "favicon.svg": "2.1.1",
    "dashboard.js": "2.3.0",
    "campaigns.js": "2.3.0",
}
ASSET_PREFIX = "/dashboard-assets/"


class AssetReferenceParser(HTMLParser):
    """Collect dashboard stylesheet, script and favicon references."""

    def __init__(self):
        super().__init__()
        self.stylesheets = []
        self.scripts = []
        self.icons = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if tag == "link":
            if attributes.get("rel") == "stylesheet":
                self.stylesheets.append(attributes.get("href"))

            if attributes.get("rel") == "icon":
                self.icons.append(
                    (
                        attributes.get("href"),
                        attributes.get("type"),
                    )
                )

        if tag == "script" and "src" in attributes:
            self.scripts.append(attributes["src"])


def versioned_asset(asset):
    version = UNCHANGED_ASSET_VERSIONS.get(
        asset, ASSET_VERSION
    )

    return f"{ASSET_PREFIX}{asset}?v={version}"


@pytest.mark.parametrize(
    "asset",
    [
        "style.css",
        "dashboard.js",
        "campaigns.js",
        "sessions.js",
        "introductions.js",
        "login.js",
        "favicon.svg",
        "vendor/chart.umd.min.js",
    ],
)
def test_dashboard_asset_content_and_cache_policy(asset):
    response = client.get(versioned_asset(asset))

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-cache"

    expected = (main.DASHBOARD_DIR / asset).read_bytes()

    assert response.content == expected


@pytest.mark.parametrize(
    "asset",
    [
        "index.html",
        "login.html",
        "not-allowed.txt",
        ".env",
        "vendor/not-allowed.js",
    ],
)
def test_unapproved_dashboard_assets_are_blocked(asset):
    response = client.get(versioned_asset(asset))

    assert response.status_code == 404


def test_favicon_media_type_and_svg_structure():
    response = client.get(versioned_asset("favicon.svg"))

    assert response.status_code == 200
    assert response.headers["Content-Type"].split(";")[0] == (
        "image/svg+xml"
    )

    root = ElementTree.fromstring(response.content)

    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["viewBox"] == "0 0 64 64"


def test_login_page_uses_versioned_assets():
    response = client.get("/login")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    parser = AssetReferenceParser()
    parser.feed(response.text)

    assert parser.stylesheets == [
        versioned_asset("style.css")
    ]

    assert parser.scripts == [
        versioned_asset("login.js")
    ]

    assert parser.icons == [
        (versioned_asset("favicon.svg"), "image/svg+xml")
    ]


def test_dashboard_page_uses_versioned_assets(monkeypatch):
    # Isolate HTML delivery from authentication and database access.
    monkeypatch.setattr(
        main,
        "require_admin",
        lambda request, db: None,
    )

    monkeypatch.setitem(
        main.app.dependency_overrides,
        get_db,
        lambda: None,
    )

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    parser = AssetReferenceParser()
    parser.feed(response.text)

    assert parser.stylesheets == [
        versioned_asset("style.css")
    ]

    assert parser.scripts == [
        "/dashboard-assets/vendor/chart.umd.min.js",
        versioned_asset("dashboard.js"),
        versioned_asset("campaigns.js"),
        versioned_asset("sessions.js"),
        versioned_asset("introductions.js"),
    ]

    assert parser.icons == [
        (versioned_asset("favicon.svg"), "image/svg+xml")
    ]
