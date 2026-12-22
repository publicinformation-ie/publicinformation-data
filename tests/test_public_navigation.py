from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from scripts import build_homepage

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
HUB = PUBLIC / "README.md"
INDEX = PUBLIC / "index.html"
SITE = "https://data.publicinformation.ie/"
GUIDES = ("GET_THE_DATA.md", "QUICKSTART.md", "DATA_QUALITY.md")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def all(self, name):
        return [attrs for tag, attrs in self.tags if tag == name]


def _page():
    return Page(INDEX.read_text(encoding="utf-8"))


def _site_paths():
    """Every href on the homepage that the data site itself serves."""
    paths = []
    for attrs in _page().all("a"):
        href = attrs["href"]
        if href.startswith(SITE):
            href = href[len(SITE):]
        elif urlsplit(href).scheme or href.startswith(("//", "#")):
            continue
        paths.append(unquote(urlsplit(href).path))
    return paths


def _slugs():
    return sorted(p.name for p in (PUBLIC / "latest").iterdir() if p.is_dir())


def test_homepage_is_current():
    expected = build_homepage.render(HUB.read_text(encoding="utf-8"))
    assert INDEX.read_text(encoding="utf-8") == expected, (
        "run `uv run python scripts/build_homepage.py`")


def test_homepage_links_every_dataset():
    linked = _site_paths()
    missing = [slug for slug in _slugs() if f"latest/{slug}/README.md" not in linked]
    assert not missing, f"homepage is missing dataset(s): {', '.join(missing)}"


def test_homepage_links_the_documents_index_and_guides():
    linked = _site_paths()
    for path in ("documents/index.json", *GUIDES):
        assert path in linked, path


def test_every_link_to_the_site_resolves_to_a_file():
    broken = [path for path in _site_paths() if not (PUBLIC / path).is_file()]
    assert not broken, f"homepage links that would not resolve: {broken}"


def test_homepage_does_not_redirect():
    page = _page()
    assert not [a for a in page.all("meta") if "http-equiv" in a]
    canonical = [a["href"] for a in page.all("link") if a.get("rel") == "canonical"]
    assert canonical == [SITE]
    assert not page.all("script")


def test_homepage_is_accessible():
    page = _page()
    assert page.all("html") == [{"lang": "en"}]
    assert {"charset": "utf-8"} in page.all("meta")
    assert [a for a in page.all("meta") if a.get("name") == "viewport"]
    assert len(page.all("title")) == len(page.all("h1")) == len(page.all("main")) == 1
    assert page.all("th") and all(a.get("scope") == "col" for a in page.all("th"))


def test_hub_links_every_dataset_readme():
    hub = HUB.read_text(encoding="utf-8")
    for slug in _slugs():
        assert f"latest/{slug}/README.md" in hub, slug


def test_hub_links_the_documents_index():
    assert "documents/index.json" in HUB.read_text(encoding="utf-8")


def test_hub_links_the_three_guides():
    hub = HUB.read_text(encoding="utf-8")
    for guide in GUIDES:
        assert guide in hub, guide
