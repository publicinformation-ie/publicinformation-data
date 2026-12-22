"""The generator turns public/README.md into public/index.html, or fails."""
import pytest

from scripts import build_homepage as bh


def body(markdown):
    return bh.render("# Title\n\n" + markdown)


def test_renders_the_constructs_the_hub_uses():
    html = body(
        "## Sub `code/` heading\n\n"
        "A paragraph\non two lines with a [link](a/b.md).\n\n"
        "| Name | What |\n|---|---|\n| [A](a.md) | first |\n\n"
        "- one\n  continued\n  - nested\n- two\n")
    assert "<h1>Title</h1>" in html
    assert "<h2>Sub <code>code/</code> heading</h2>" in html
    assert '<p>A paragraph\non two lines with a <a href="a/b.md">link</a>.</p>' in html
    assert '<th scope="col">Name</th>' in html
    assert '<td><a href="a.md">A</a></td>' in html
    assert "<li>one\ncontinued\n<ul>\n<li>nested</li>\n</ul>\n</li>\n<li>two</li>" in html


def test_escapes_text_code_and_link_targets():
    html = body('Fish & "chips" `<b>` [x & y](a.json?b=1&c="2")\n')
    assert "Fish &amp; &quot;chips&quot; <code>&lt;b&gt;</code>" in html
    assert '<a href="a.json?b=1&amp;c=&quot;2&quot;">x &amp; y</a>' in html


@pytest.mark.parametrize("markdown", [
    "```\ncode\n```\n",
    "    indented code\n",
    "> quote\n",
    "1. ordered\n",
    "* star list\n",
    "![image](a.png)\n",
    "**bold**\n",
    "_emphasis_\n",
    "<div>raw</div>\n",
    "[reference][ref]\n",
    "[titled](a.md \"Title\")\n",
    "[script](javascript:alert)\n",
    "an unmatched ` backtick\n",
    "an &amp; entity\n",
    "a back\\slash\n",
    "#### too deep\n",
    "---\n",
    "Setext\n===\n",
    "| a | b |\n| c | d |\n",
    "| a | b |\n|---|---|\n| only one |\n",
    "- item\n    - four spaces\n",
    "| a |\n|:-:|\n| b |\n",
    "# Second title\n",
])
def test_unsupported_markdown_is_an_error_not_dropped(markdown):
    with pytest.raises(bh.UnsupportedMarkdown):
        body(markdown)


def test_page_needs_a_title():
    with pytest.raises(bh.UnsupportedMarkdown):
        bh.render("Just text.\n")


def test_check_exits_1_when_stale_and_writes_nothing(tmp_path, capsys):
    source, out = tmp_path / "README.md", tmp_path / "index.html"
    source.write_text("# Title\n", encoding="utf-8")
    args = ["--source", str(source), "--out", str(out)]
    assert bh.main([*args, "--check"]) == 1
    assert not out.exists()
    assert bh.main(args) == 0
    assert bh.main([*args, "--check"]) == 0
    source.write_text("# Changed\n", encoding="utf-8")
    assert bh.main([*args, "--check"]) == 1
    assert "Title" in out.read_text(encoding="utf-8")
    assert "build_homepage.py" in capsys.readouterr().err
