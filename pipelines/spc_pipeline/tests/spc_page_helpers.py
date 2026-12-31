"""A stub council website shared by the SPC page discovery tests."""
from datetime import date
from types import SimpleNamespace

SITE = "https://www.cork.ie/"
NAME = "Cork City Council"
BODY = {"public_body_id": 1, "name": NAME, "official_website_url": SITE}
OTHER = {"public_body_id": 2, "name": "Meath County Council",
         "official_website_url": "https://www.meath.ie/"}
TODAY = date(2026, 12, 31)
SECTION = "<h2>Strategic Policy Committees</h2><p>There are six.</p>"


def html(h1="", body="", title=""):
    return f"<html><head><title>{title}</title></head><body><h1>{h1}</h1>{body}</body></html>"


def links(*pairs):
    return "".join(f'<a href="{url}">{text}</a>' for url, text in pairs)


class Site:
    """A stub for ``fetch``: pages by URL, with every request recorded."""

    def __init__(self, pages):
        self.pages, self.requested = pages, []

    def __call__(self, method, url, **kwargs):
        assert kwargs["verify"], "certificate checks must stay on"
        self.requested.append(url)
        page = self.pages.get(url, 404)
        if isinstance(page, Exception):
            raise page
        status, final, text = (page, url, "") if isinstance(page, int) else (
            (200, *page) if isinstance(page, tuple) else (200, url, page))
        return SimpleNamespace(status_code=status, url=final, content=text.encode(),
                               headers={"Content-Type": "text/html; charset=utf-8"})


LANDING = html("Strategic Policy Committees")
