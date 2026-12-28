"""scripts/find_html_logs.py: the on-demand survey for HTML disclosure logs."""
from pathlib import Path

from scripts.find_html_logs import main, survey, survey_saved

FIXTURES = Path(__file__).resolve().parent.parent / \
    "pipelines/foi_pipeline/steps/find_foi_email_pages/eval/fixtures"

LOG = ("<table><tr><td>Date Received</td><td>Description</td><td>Decision</td></tr>"
       "<tr><td>01/02/2024</td><td>Minutes</td><td>Granted</td></tr></table>")


class Response:
    status_code, headers = 200, {"Content-Type": "text/html"}

    def __init__(self, text):
        self.text, self.content = text, text.encode()


def test_finds_the_phecc_table_in_the_saved_pages():
    hits = {hit["page"]: hit for hit in survey_saved(FIXTURES)}
    assert hits["1643.html"]["tables"] == 1 and hits["1643.html"]["rows"] > 0


def test_survey_follows_two_clicks_on_the_same_site_only():
    site = {
        "https://a.ie/foi": '<a href="/foi-log">Log</a><a href="http://other.ie/foi">x</a>'
                            '<a href="/foi.pdf">FOI log</a><a href="/about">About</a>',
        "https://a.ie/foi-log": '<a href="/log/2024#top">2024</a>',
        "https://a.ie/log/2024": LOG + '<a href="/log/2023">2023</a>',
    }
    fetched = []

    def fetch(method, url, **kwargs):
        fetched.append(url)
        return Response(site[url])

    hits = survey([(1, "A", "https://a.ie/foi")], fetch)
    assert fetched == list(site)
    assert [(h["url"], h["tables"], h["rows"]) for h in hits] == [("https://a.ie/log/2024", 1, 1)]


def test_survey_stops_at_the_page_limit_and_skips_failures():
    def fetch(method, url, **kwargs):
        if url.endswith("0"):
            raise TimeoutError("slow")
        return Response("".join(f'<a href="/foi-{i}">foi</a>' for i in range(50)))

    fetched = []
    survey([(1, "A", "https://a.ie/foi")], lambda *a, **k: fetched.append(a[1]) or fetch(*a, **k))
    assert len(fetched) == 18


def test_command_line_reports_saved_pages(tmp_path, capsys):
    (tmp_path / "7.html").write_text(LOG)
    assert main(["--saved", str(tmp_path)]) == 0
    assert "7.html" in capsys.readouterr().out
