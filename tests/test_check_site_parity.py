"""Tests for the host parity check, using real local HTTP servers."""
import hashlib
import json
import re
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from scripts import check_site_parity as csp
from src.lib import site_files

TREE = {
    "index.html": b"<html>root index</html>",
    "sub/index.html": b"<html>sub index page</html>",
    "ns/data.json": b'{"name": "Cora"}\n',
    "docs/file.txt": b"".join(f"line {i:03d}\n".encode() for i in range(20)),
    "one.txt": b"x",
}
FILES = sorted(TREE)
MISSING_PATHS = [
    "parity-check-missing",
    "documents/parity-check-missing/meta.json",
    "latest/parity-check-missing/",
]
TAMPERED = b"tampered body\n"
NO_SLEEP = lambda seconds: None  # noqa: E731


class FixtureServer:
    def __init__(self, tree=TREE, switches=None):
        self.tree = dict(tree)
        self.switches = dict(switches or {})
        self.requests = []
        self.lock = threading.Lock()
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                fixture.handle(self)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(
            target=lambda: self.httpd.serve_forever(poll_interval=0.01), daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _send(self, handler, status, body, headers, content_length=None):
        handler.send_response(status)
        for key, value in headers.items():
            handler.send_header(key, value)
        length = len(body) if content_length is None else content_length
        handler.send_header("Content-Length", str(length))
        handler.end_headers()
        if body:
            handler.wfile.write(body)

    def _send_body(self, handler, status, body, headers, truncate):
        if truncate:
            self._send(handler, status, body[:len(body) // 2], headers,
                       content_length=len(body))
        else:
            self._send(handler, status, body, headers)

    def _unknown(self, handler):
        if self.switches.get("soft_404"):
            self._send(handler, 200, b"soft missing\n", {
                "Content-Type": "text/plain; charset=utf-8",
                "Access-Control-Allow-Origin": "*",
            })
        else:
            self._send(handler, 404, b"", {})

    def _serve_file(self, handler, site, range_header):
        body = self.tree[site]
        if self.switches.get("tamper_path") == site:
            body = TAMPERED
        ctype = site_files.content_type(site)
        if self.switches.get("variant_type_path") == site:
            ctype = " ; ".join(part.strip().upper() for part in ctype.split(";"))
        if self.switches.get("strip_charset_path") == site:
            ctype = ctype.split(";")[0]
        if self.switches.get("force_type_path") == site:
            ctype = self.switches.get("force_type_value", "text/plain")
        cors = "*"
        if self.switches.get("bad_cors_path") == site:
            cors = self.switches.get("bad_cors_value", "https://other.example")
        headers = {"Access-Control-Allow-Origin": cors}
        if self.switches.get("strip_type_path") != site:
            headers["Content-Type"] = ctype
        truncate = self.switches.get("truncate_path") == site
        truncate_once = self.switches.get("truncate_once")
        if truncate_once and truncate_once.get(site, 0) > 0:
            truncate_once[site] -= 1
            truncate = True
        ignoring = self.switches.get("ignore_range_path") == site
        if range_header and not ignoring:
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", range_header.strip())
            if not match:
                self._send(handler, 400, b"", {})
                return
            start, end = int(match.group(1)), int(match.group(2))
            if start >= len(body):
                self._send(handler, 416, b"", {})
                return
            end = min(end, len(body) - 1)
            headers["Content-Range"] = f"bytes {start}-{end}/{len(body)}"
            self._send_body(handler, 206, body[start:end + 1], headers, truncate)
        else:
            self._send_body(handler, 200, body, headers, truncate)

    def handle(self, handler):
        path = unquote(urlsplit(handler.path).path)
        headers = {key: value for key, value in handler.headers.items()}
        with self.lock:
            self.requests.append((path, headers))
        site = path.lstrip("/")
        if self.switches.get("status_path") == site:
            self._send(handler, self.switches.get("status_code", 404), b"", {})
            return
        if self.switches.get("fail_status_path") == site:
            self._send(handler, self.switches.get("fail_status_code", 503), b"no\n", {
                "Content-Type": "text/plain; charset=utf-8",
                "Access-Control-Allow-Origin": "*",
            })
            return
        flaky = self.switches.get("flaky")
        if flaky and site in flaky and flaky[site] > 0:
            flaky[site] -= 1
            self._send(handler, self.switches.get("flaky_status", 503), b"later\n", {
                "Content-Type": "text/plain; charset=utf-8",
                "Access-Control-Allow-Origin": "*",
            })
            return
        range_header = handler.headers.get("Range")
        if path == "/":
            self._serve_file(handler, "index.html", range_header)
            return
        if path.endswith("/"):
            index = site + "index.html"
            if index in self.tree:
                self._serve_file(handler, index, range_header)
            else:
                self._unknown(handler)
            return
        if site in self.tree:
            self._serve_file(handler, site, range_header)
            return
        if site + "/index.html" in self.tree:
            if self.switches.get("noslash_200_prefix") == site:
                self._serve_file(handler, site + "/index.html", range_header)
                return
            if self.switches.get("redirect_host_prefix") == site:
                location = f"http://example.invalid/{site}/"
            elif self.switches.get("relative_redirect_prefix") == site:
                location = f"{site}/"
            elif self.switches.get("absolute_redirect_prefix") == site:
                location = f"{self.base}/{site}/"
            elif self.switches.get("encoded_redirect_prefix") == site:
                location = f"/%{ord(site[0]):02x}{site[1:]}/"
            elif self.switches.get("query_redirect_prefix") == site:
                location = f"/{site}/?x=1"
            else:
                location = f"/{site}/"
            self._send(handler, self.switches.get("redirect_status", 301), b"", {
                "Location": location,
            })
            return
        self._unknown(handler)


@pytest.fixture
def start():
    started = []

    def _start(switches=None, tree=TREE):
        server = FixtureServer(tree=tree, switches=switches)
        started.append(server)
        return server

    yield _start
    for server in started:
        server.close()


def make_build(tmp_path, tree=TREE):
    root = tmp_path / "build"
    for site, data in tree.items():
        path = root / "public" / site
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(reference, candidate, root, files=FILES, **kwargs):
    kwargs.setdefault("commit", "abc123")
    kwargs.setdefault("sleep", NO_SLEEP)
    return csp.check(reference, candidate, files, root, **kwargs)


def kinds(report):
    return {d.kind for d in report.differences}


def test_equal_hosts_exit_0_and_identity_encoding(start, tmp_path, capsys):
    ref = start()
    cand = start()
    rc = csp.main([ref.base, cand.base], root=tmp_path, files=FILES,
                  commit="abc123", sleep=NO_SLEEP)
    assert rc == 0
    assert csp.check(ref.base, cand.base, FILES, tmp_path, commit="abc123",
                     sleep=NO_SLEEP).differences == []
    for server in (ref, cand):
        assert server.requests
        assert all(headers.get("Accept-Encoding") == "identity"
                   for _, headers in server.requests)
    out = capsys.readouterr().out.lower()
    assert "no differences" in out


def test_type_comparison_ignores_case_and_spaces(start, tmp_path):
    ref = start()
    cand = start({"variant_type_path": "ns/data.json"})
    assert check(ref.base, cand.base, tmp_path).differences == []


def test_status_difference_reported(start, tmp_path):
    ref = start()
    cand = start({"status_path": "docs/file.txt"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "status", "docs/file.txt", "200", "404")


def test_both_hosts_404_for_listed_file_still_fails(start, tmp_path):
    ref = start({"status_path": "docs/file.txt"})
    cand = start({"status_path": "docs/file.txt"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "status", "docs/file.txt", "404", "404")
    assert csp.main([ref.base, cand.base], root=tmp_path, files=FILES,
                    commit="abc123", sleep=NO_SLEEP) == 1


def test_sha256_difference_reported(start, tmp_path):
    ref = start()
    cand = start({"tamper_path": "docs/file.txt"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("sha256", "docs/file.txt")
    assert diff.reference == sha(TREE["docs/file.txt"])
    assert diff.candidate == sha(TAMPERED)


def test_charset_missing_is_a_type_difference(start, tmp_path):
    ref = start()
    cand = start({"strip_charset_path": "ns/data.json"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "type", "ns/data.json",
        "application/json; charset=utf-8", "application/json")


@pytest.mark.parametrize(("ref_switches", "cand_switches", "expected_ref", "expected_cand"), [
    ({"strip_type_path": "ns/data.json"},
     {"strip_type_path": "ns/data.json"},
     "(missing)", "(missing)"),
    ({"strip_type_path": "ns/data.json"}, {},
     "(missing)", "application/json; charset=utf-8"),
    ({}, {"strip_type_path": "ns/data.json"},
     "application/json; charset=utf-8", "(missing)"),
])
def test_missing_content_type_is_a_type_difference(
        start, tmp_path, ref_switches, cand_switches, expected_ref, expected_cand):
    ref = start(ref_switches)
    cand = start(cand_switches)
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "type", "ns/data.json", expected_ref, expected_cand)


def test_url_hosts_do_not_compare_against_content_type_table(start, tmp_path):
    switches = {"force_type_path": "ns/data.json",
                "force_type_value": "application/octet-stream"}
    ref = start(switches)
    cand = start(switches)
    assert check(ref.base, cand.base, tmp_path).differences == []


def test_cors_difference_reported(start, tmp_path):
    ref = start()
    cand = start({"bad_cors_path": "ns/data.json"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "cors", "ns/data.json", "*", "https://other.example")


def test_range_ignored_is_a_range_difference(start, tmp_path):
    ref = start()
    cand = start({"ignore_range_path": "docs/file.txt"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("range", "docs/file.txt")
    assert diff.reference.startswith("206")
    assert diff.candidate == "200 (expected 206)"


def test_directory_break_is_a_directory_difference(start, tmp_path):
    ref = start()
    cand = start({"noslash_200_prefix": "sub"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("directory", "sub/index.html")
    assert "301" in diff.reference and "Location=/sub/" in diff.reference
    assert "no-slash 200" in diff.candidate


def test_redirect_to_another_host_is_reported(start, tmp_path):
    ref = start()
    cand = start({"redirect_host_prefix": "sub"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("directory", "sub/index.html")
    assert "301" in diff.candidate
    assert "different host" in diff.candidate
    assert "example.invalid" in diff.candidate


def test_redirect_status_must_match_between_hosts(start, tmp_path):
    ref = start()
    cand = start({"redirect_status": 302})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("directory", "sub/index.html")
    assert "301" in diff.reference and "302" in diff.candidate


@pytest.mark.parametrize("switches", [
    {"relative_redirect_prefix": "sub"},
    {"absolute_redirect_prefix": "sub"},
])
def test_relative_and_absolute_redirect_locations_accepted(start, tmp_path, switches):
    ref = start()
    cand = start(switches)
    assert check(ref.base, cand.base, tmp_path).differences == []


def test_percent_encoded_redirect_location_accepted(start, tmp_path):
    ref = start()
    cand = start({"encoded_redirect_prefix": "sub"})
    assert check(ref.base, cand.base, tmp_path).differences == []


def test_redirect_with_query_is_reported(start, tmp_path):
    ref = start()
    cand = start({"query_redirect_prefix": "sub"})
    report = check(ref.base, cand.base, tmp_path)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("directory", "sub/index.html")
    assert "301" in diff.reference
    assert "Location=/sub/?x=1" in diff.candidate
    assert "query" in diff.candidate.lower()


def test_soft_404_is_a_missing_page_difference(start, tmp_path):
    ref = start()
    cand = start({"soft_404": True})
    report = check(ref.base, cand.base, tmp_path)
    assert kinds(report) == {"missing-page"}
    assert sorted(d.path for d in report.differences) == sorted(MISSING_PATHS)
    for diff in report.differences:
        assert (diff.reference, diff.candidate) == ("404", "200")


def test_connection_refused_is_reported_as_network(start, tmp_path):
    ref = start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    report = check(ref.base, f"http://127.0.0.1:{port}", tmp_path,
                   files=["docs/file.txt"])
    assert report.differences
    assert kinds(report) == {"network"}
    by_path = {d.path: d for d in report.differences}
    assert "docs/file.txt" in by_path
    diff = by_path["docs/file.txt"]
    assert diff.reference == "200"
    assert "refused" in diff.candidate.lower()
    assert set(by_path) == {"docs/file.txt", *MISSING_PATHS}
    assert csp.main([ref.base, f"http://127.0.0.1:{port}"], root=tmp_path,
                    files=["docs/file.txt"], commit="abc123",
                    sleep=NO_SLEEP) == 1


def test_build_reference_passes_and_fails_correctly(start, tmp_path):
    root = make_build(tmp_path)
    cand = start()
    report = check("build", cand.base, root)
    assert report.differences == []
    assert report.files_checked == len(FILES)

    cand.switches["tamper_path"] = "docs/file.txt"
    report = check("build", cand.base, root)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path) == ("sha256", "docs/file.txt")
    assert diff.reference == sha(TREE["docs/file.txt"])
    assert diff.candidate == sha(TAMPERED)

    del cand.switches["tamper_path"]
    cand.switches["strip_charset_path"] = "ns/data.json"
    report = check("build", cand.base, root)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "type", "ns/data.json",
        "application/json; charset=utf-8", "application/json")


def test_build_reference_unknown_type_fails_closed(start, tmp_path):
    tree = {"bad.bin": b"1234"}
    root = make_build(tmp_path, tree=tree)
    cand = start(tree=tree)
    with pytest.raises(csp.ParityError, match="bad.bin"):
        check("build", cand.base, root, files=["bad.bin"])


@pytest.mark.parametrize("status", [429, 503])
def test_final_5xx_or_429_is_reported_as_that_status(start, tmp_path, status):
    ref = start()
    cand = start({"fail_status_path": "docs/file.txt", "fail_status_code": status})
    sleeps = []
    report = check(ref.base, cand.base, tmp_path, files=["docs/file.txt"],
                   sleep=sleeps.append)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference, diff.candidate) == (
        "status", "docs/file.txt", "200", str(status))
    attempts = [r for r in cand.requests if r[0] == "/docs/file.txt"]
    assert len(attempts) == 3
    assert len(sleeps) == 2


def test_retry_then_success(start, tmp_path):
    ref = start()
    cand = start({"flaky": {"docs/file.txt": 2}, "flaky_status": 503})
    sleeps = []
    report = check(ref.base, cand.base, tmp_path, files=["docs/file.txt"],
                   sleep=sleeps.append)
    assert report.differences == []
    full = [r for r in cand.requests
            if r[0] == "/docs/file.txt" and "Range" not in r[1]]
    assert len(full) == 3
    assert len(sleeps) == 2


def test_truncated_body_then_good_retries(start, tmp_path):
    ref = start()
    cand = start({"truncate_once": {"docs/file.txt": 1}})
    sleeps = []
    report = check(ref.base, cand.base, tmp_path, files=["docs/file.txt"],
                   sleep=sleeps.append)
    assert report.differences == []
    full = [r for r in cand.requests
            if r[0] == "/docs/file.txt" and "Range" not in r[1]]
    assert len(full) == 2
    assert len(sleeps) == 1


def test_always_truncated_body_reported_as_network(start, tmp_path):
    ref = start()
    cand = start({"truncate_path": "docs/file.txt"})
    sleeps = []
    report = check(ref.base, cand.base, tmp_path, files=["docs/file.txt"],
                   sleep=sleeps.append)
    assert len(report.differences) == 1
    diff = report.differences[0]
    assert (diff.kind, diff.path, diff.reference) == (
        "network", "docs/file.txt", "200")
    assert diff.candidate.startswith("error:")
    attempts = [r for r in cand.requests if r[0] == "/docs/file.txt"]
    assert len(attempts) == 3
    assert len(sleeps) == 2


def test_json_report_only_and_exit_code(start, tmp_path, capsys):
    ref = start()
    cand = start({"bad_cors_path": "docs/file.txt"})
    report_path = tmp_path / "report.json"
    rc = csp.main([ref.base, cand.base, "--report", str(report_path),
                   "--only", "docs/"], root=tmp_path, files=FILES,
                  commit="deadbeef", sleep=NO_SLEEP)
    assert rc == 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["reference"] == ref.base
    assert data["candidate"] == cand.base
    assert data["commit"] == "deadbeef"
    assert data["only"] == "docs/"
    assert data["files_checked"] == 1
    assert data["started_at"]
    assert data["differences"] == [{
        "kind": "cors",
        "path": "docs/file.txt",
        "reference": "*",
        "candidate": "https://other.example",
    }]
    assert data["counts"] == {"cors": 1}
    assert data["type_counts"] == []
    out = capsys.readouterr().out
    assert "docs/file.txt" in out
    assert "*" in out and "https://other.example" in out


def test_report_on_equal_hosts_and_type_counts(start, tmp_path):
    ref = start()
    cand = start({"strip_charset_path": "ns/data.json"})
    report_path = tmp_path / "report.json"
    rc = csp.main([ref.base, cand.base, "--report", str(report_path),
                   "--only", "ns/"], root=tmp_path, files=FILES,
                  commit="abc123", sleep=NO_SLEEP)
    assert rc == 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["files_checked"] == 1
    assert data["only"] == "ns/"
    assert data["counts"] == {"type": 1}
    assert data["type_counts"] == [{
        "extension": ".json",
        "reference": "application/json; charset=utf-8",
        "candidate": "application/json",
        "count": 1,
    }]

    report_path2 = tmp_path / "clean.json"
    rc = csp.main([ref.base, ref.base, "--report", str(report_path2)],
                  root=tmp_path, files=FILES, commit="abc123", sleep=NO_SLEEP)
    assert rc == 0
    clean = json.loads(report_path2.read_text(encoding="utf-8"))
    assert clean["differences"] == [] and clean["counts"] == {}


def git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True)


def write_documents_archive(root, slug="doc-a", *, archive=True):
    index = {"documents": [{
        "doc_slug": slug, "bundle": f"{slug}/bundle.tar.gz"}]}
    docs = root / "public/documents"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "index.json").write_text(json.dumps(index) + "\n", encoding="utf-8")
    if archive:
        bundle = docs / slug / "bundle.tar.gz"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        bundle.write_bytes(b"archive")


def write_data_built_files(root):
    for rel in site_files.BUILT_FILES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n" if rel.endswith(".json") else "x\n", encoding="utf-8")


def make_missing_files_repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "config", "commit.gpgsign", "false")
    for i in range(6):
        path = root / "public" / f"file{i}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    write_data_built_files(root)
    write_documents_archive(root)
    for i in range(6):
        (root / "public" / f"file{i}.txt").unlink()
    return root


@pytest.mark.parametrize("reference_mode", ["url", "build"])
@pytest.mark.parametrize("only", [False, True])
def test_missing_tracked_files_fail_before_requests(
        start, tmp_path, capsys, reference_mode, only):
    server = start()
    root = make_missing_files_repo(tmp_path)
    reference = server.base if reference_mode == "url" else "build"
    argv = [reference, server.base]
    if only:
        argv += ["--only", "file0.txt"]
    rc = csp.main(argv, root=root, commit="abc123", sleep=NO_SLEEP)
    assert rc == 2
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert "6" in err
    for i in range(5):
        assert f"public/file{i}.txt" in err
    assert "public/file5.txt" not in err
    assert server.requests == []


def test_missing_document_archive_fails_before_requests(start, tmp_path, capsys):
    server = start()
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "config", "commit.gpgsign", "false")
    (root / "public").mkdir()
    (root / "public/index.html").write_bytes(b"home")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    write_data_built_files(root)
    write_documents_archive(root, archive=False)

    rc = csp.main([server.base, server.base], root=root, commit="abc123",
                  sleep=NO_SLEEP)
    assert rc == 2
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert "public/documents/doc-a/bundle.tar.gz" in err
    assert "scripts/build_document_bundles.py" in err
    assert server.requests == []


def test_present_document_archive_is_checked(start, tmp_path, capsys):
    server = start()
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / "public").mkdir()
    (root / "public/index.html").write_bytes(b"home")
    (root / ".gitignore").write_text(
        "public/documents/doc-a/bundle.tar.gz\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "commit", "-qm", "init")
    write_data_built_files(root)
    write_documents_archive(root)

    rc = csp.main(
        [server.base, server.base, "--only", "documents/doc-a/bundle.tar.gz"],
        root=root, commit="abc123", sleep=NO_SLEEP)
    assert rc == 1
    out = capsys.readouterr().out
    assert "documents/doc-a/bundle.tar.gz" in out


def test_bad_usage_exits_2_without_requests(start, tmp_path, capsys):
    server = start()
    cases = [
        ["ftp://127.0.0.1:1", server.base],
        [server.base, "build"],
        [server.base, server.base, "--only", "no-such-prefix/"],
        [server.base, server.base, "--workers", "0"],
    ]
    for argv in cases:
        rc = csp.main(argv, root=tmp_path, files=FILES, commit="abc123",
                      sleep=NO_SLEEP)
        assert rc == 2
        assert capsys.readouterr().err.startswith("error:")
    assert server.requests == []


def test_format_report_groups_kinds_type_pairs_and_limits_20():
    diffs = [csp.Difference("status", f"f{i}.txt", "200", "404") for i in range(25)]
    diffs += [
        csp.Difference("type", "a.html", "text/html; charset=utf-8", "text/html"),
        csp.Difference("type", "b.html", "text/html; charset=utf-8", "text/html"),
    ]
    report = csp.ParityReport(
        reference="http://ref", candidate="http://cand", commit="abc",
        started_at="2026-01-01T00:00:00Z", only=None, files_checked=27,
        differences=diffs)
    text = csp.format_report(report)
    assert "status: 25" in text
    assert "f0.txt" in text and "f19.txt" in text and "f20.txt" not in text
    assert "and 5 more" in text
    assert "type: 2" in text
    assert ".html" in text
    assert "text/html; charset=utf-8" in text and "text/html" in text
    data = report.to_dict()
    assert data["counts"] == {"status": 25, "type": 2}
    assert data["type_counts"] == [{
        "extension": ".html",
        "reference": "text/html; charset=utf-8",
        "candidate": "text/html",
        "count": 2,
    }]


def test_sample_keeps_entry_points_and_is_repeatable_per_commit():
    files = sorted([*csp.ENTRY_POINTS, *(f"latest/f{i:03d}.csv" for i in range(200))])
    first = csp.sample_files(files, 10, "commit-a")
    assert set(csp.ENTRY_POINTS) <= set(first)
    assert len(first) == len(csp.ENTRY_POINTS) + 10
    assert first == sorted(first) and set(first) <= set(files)
    assert first == csp.sample_files(files, 10, "commit-a")
    assert first != csp.sample_files(files, 10, "commit-b")
    assert csp.sample_files(files, 1000, "commit-a") == files


def test_sample_fails_when_an_entry_point_is_not_a_site_file():
    with pytest.raises(csp.ParityError, match="documents/index.json"):
        csp.sample_files(["index.html"], 1, "commit-a")


def test_entry_points_exist_in_the_repo():
    public = Path(__file__).resolve().parent.parent / "public"
    assert not [path for path in csp.ENTRY_POINTS if not (public / path).is_file()]


def test_sample_run_finds_a_bad_entry_point(start, tmp_path, capsys):
    tree = {**{path: b"entry\n" for path in csp.ENTRY_POINTS},
            **{f"docs/f{i}.txt": b"text\n" for i in range(20)}}
    server = start(tree=tree)
    root = make_build(tmp_path, tree)
    (root / "public" / "documents/index.json").write_bytes(b"newer\n")
    report_path = tmp_path / "report.json"
    rc = csp.main(["build", server.base, "--sample", "3", "--report", str(report_path)],
                  root=root, files=sorted(tree), commit="abc123", sleep=NO_SLEEP)
    assert rc == 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["files_checked"] == len(csp.ENTRY_POINTS) + 3
    assert "documents/index.json" in {
        d["path"] for d in data["differences"] if d["kind"] == "sha256"}
    assert "documents/index.json" in capsys.readouterr().out


def test_sample_usage_errors(start, tmp_path, capsys):
    server = start()
    for extra in (["--sample", "0"], ["--sample", "3", "--only", "docs/"]):
        assert csp.main([server.base, server.base, *extra], root=tmp_path,
                        files=FILES, commit="abc123", sleep=NO_SLEEP) == 2
        assert capsys.readouterr().err.startswith("error:")
    assert server.requests == []
