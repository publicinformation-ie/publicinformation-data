import hashlib
import http.client
import io
import json
import ssl
import urllib.error
from email.message import Message

import pytest

from src.lib.bunny_storage import BunnyCdn, BunnyStorage, StorageError


class Resp(io.BytesIO):
    def __init__(self, body=b"", status=200):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class BrokenRead(Resp):
    def __init__(self, exc):
        super().__init__(b"")
        self._exc = exc

    def read(self, *a):
        raise self._exc


def http_error(url, code):
    return urllib.error.HTTPError(url, code, "error", Message(), None)


def make(responses):
    calls = []
    sleeps = []

    def opener(req, timeout=None):
        calls.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
        r = responses(req)
        if isinstance(r, Exception):
            raise r
        return r

    client = BunnyStorage("zone", "s3cret", opener=opener, sleep=sleeps.append)
    return client, calls, sleeps


def test_put_sends_content_type_checksum_and_key():
    client, calls, sleeps = make(lambda req: Resp(b"", status=201))
    data = b"hello world"
    client.put("folder/file.txt", data, content_type="text/plain")
    assert len(calls) == 1
    method, url, body, headers = calls[0]
    assert method == "PUT"
    assert url == "https://storage.bunnycdn.com/zone/folder/file.txt"
    assert body == data
    assert headers["Accesskey"] == "s3cret"
    assert headers["Content-type"] == "text/plain"
    assert headers["Checksum"] == hashlib.sha256(data).hexdigest().upper()
    assert sleeps == []


def test_get_returns_bytes_and_none_on_404():
    client, calls, _ = make(lambda req: Resp(b"payload"))
    assert client.get("a/b.txt") == b"payload"
    assert calls[0][0] == "GET"
    assert calls[0][1] == "https://storage.bunnycdn.com/zone/a/b.txt"

    missing, _, _ = make(lambda req: http_error(req.full_url, 404))
    assert missing.get("missing.txt") is None


def test_delete_treats_404_as_success():
    client, calls, _ = make(lambda req: Resp(b"", status=200))
    client.delete("a/b.txt")
    assert calls[0][0] == "DELETE"
    assert calls[0][1] == "https://storage.bunnycdn.com/zone/a/b.txt"

    gone, _, _ = make(lambda req: http_error(req.full_url, 404))
    gone.delete("a/b.txt")


def test_list_files_recurses_and_lowercases_checksums():
    def responses(req):
        url = req.full_url
        if url == "https://storage.bunnycdn.com/zone/":
            return Resp(json.dumps([
                {"ObjectName": "site", "IsDirectory": True, "Checksum": None},
                {"ObjectName": "token.txt", "IsDirectory": False, "Checksum": "ABCDEF"},
                {"ObjectName": "nocsum.bin", "IsDirectory": False, "Checksum": ""},
            ]).encode())
        if url == "https://storage.bunnycdn.com/zone/site/":
            return Resp(json.dumps([
                {"ObjectName": "index.html", "IsDirectory": False, "Checksum": "DEADBEEF"},
                {"ObjectName": "assets", "IsDirectory": True},
            ]).encode())
        if url == "https://storage.bunnycdn.com/zone/site/assets/":
            return Resp(json.dumps([
                {"ObjectName": "logo.png", "IsDirectory": False, "Checksum": "AA11"},
            ]).encode())
        raise AssertionError(url)

    client, calls, _ = make(responses)
    assert client.list_files() == {
        "token.txt": "abcdef",
        "nocsum.bin": None,
        "site/index.html": "deadbeef",
        "site/assets/logo.png": "aa11",
    }
    assert len(calls) == 3


def test_list_files_404_top_folder_is_empty():
    client, calls, _ = make(lambda req: http_error(req.full_url, 404))
    assert client.list_files("site/") == {}
    assert calls[0][1] == "https://storage.bunnycdn.com/zone/site/"


def test_list_files_missing_name_or_directory_flag_is_error():
    client, _, _ = make(lambda req: Resp(json.dumps([{"ObjectName": "f"}]).encode()))
    with pytest.raises(StorageError, match="ObjectName"):
        client.list_files()


def test_list_files_unparseable_data_is_error():
    client, _, _ = make(lambda req: Resp(b"not json"))
    with pytest.raises(StorageError, match="unparseable"):
        client.list_files()


def test_500_then_201_succeeds_after_one_sleep():
    seq = [http_error("u", 500), Resp(b"", status=201)]
    client, calls, sleeps = make(lambda req: seq.pop(0))
    client.put("f.txt", b"x")
    assert len(calls) == 2
    assert sleeps == [2]


def test_three_500s_fail_with_path_and_status():
    client, calls, sleeps = make(lambda req: http_error(req.full_url, 500))
    with pytest.raises(StorageError) as exc:
        client.get("folder/file.txt")
    assert len(calls) == 3
    assert sleeps == [2, 4]
    assert "folder/file.txt" in str(exc.value)
    assert "500" in str(exc.value)


def test_urlerror_is_retried():
    seq = [urllib.error.URLError("down"), Resp(b"ok")]
    client, calls, sleeps = make(lambda req: seq.pop(0))
    assert client.get("f.txt") == b"ok"
    assert len(calls) == 2
    assert sleeps == [2]


def test_urlerror_exhausted_names_the_type():
    client, calls, sleeps = make(lambda req: urllib.error.URLError("down"))
    with pytest.raises(StorageError) as exc:
        client.get("f.txt")
    assert len(calls) == 3
    assert sleeps == [2, 4]
    assert "f.txt" in str(exc.value)
    assert "URLError" in str(exc.value)


def test_401_is_not_retried():
    client, calls, sleeps = make(lambda req: http_error(req.full_url, 401))
    with pytest.raises(StorageError) as exc:
        client.put("f.txt", b"x")
    assert len(calls) == 1
    assert sleeps == []
    assert "f.txt" in str(exc.value)
    assert "401" in str(exc.value)


def test_body_read_error_is_retried():
    seq = [BrokenRead(ConnectionResetError("reset")), Resp(b"body")]
    client, calls, sleeps = make(lambda req: seq.pop(0))
    assert client.get("f.txt") == b"body"
    assert len(calls) == 2
    assert sleeps == [2]


def test_key_never_appears_in_errors_or_repr():
    client, _, _ = make(lambda req: http_error(req.full_url, 500))
    assert "s3cret" not in repr(client)
    failures = []
    for call in (
        lambda: client.get("f.txt"),
        lambda: client.put("f.txt", b"x"),
        lambda: client.delete("f.txt"),
        lambda: client.list_files(),
        lambda: client.exists("folder"),
    ):
        with pytest.raises(StorageError) as exc:
            call()
        assert "s3cret" not in str(exc.value)
        assert "s3cret" not in repr(exc.value)
        assert exc.value.__suppress_context__
        failures.append(str(exc.value))
    assert all("s3cret" not in text for text in failures)


@pytest.mark.parametrize("error", [
    http.client.IncompleteRead(b"partial"),
    ssl.SSLError("bad handshake"),
    OSError("socket io error"),
])
def test_transport_errors_are_retried(error):
    seq = [error, Resp(b"ok")]
    client, calls, sleeps = make(lambda req: seq.pop(0))
    assert client.get("f.txt") == b"ok"
    assert len(calls) == 2
    assert sleeps == [2]


@pytest.mark.parametrize("error", [
    http.client.IncompleteRead(b"partial"),
    ssl.SSLError("bad handshake"),
    OSError("socket io error"),
])
def test_transport_errors_exhausted_name_path_and_type(error):
    client, calls, sleeps = make(lambda req: error)
    with pytest.raises(StorageError) as exc:
        client.get("folder/file.txt")
    assert len(calls) == 3
    assert sleeps == [2, 4]
    text = str(exc.value)
    assert "folder/file.txt" in text
    assert type(error).__name__ in text
    assert "s3cret" not in text


def test_incomplete_read_while_reading_body_is_retried():
    seq = [BrokenRead(http.client.IncompleteRead(b"partial")), Resp(b"body")]
    client, calls, sleeps = make(lambda req: seq.pop(0))
    assert client.get("f.txt") == b"body"
    assert len(calls) == 2
    assert sleeps == [2]


def test_http_error_response_is_closed():
    class TrackedFile:
        closed = False

        def close(self):
            self.closed = True

    fp = TrackedFile()
    error = urllib.error.HTTPError("u", 401, "denied", Message(), fp)
    client, _, _ = make(lambda req: error)
    with pytest.raises(StorageError):
        client.get("f.txt")
    assert fp.closed


def test_repr_uses_the_class_name():
    assert repr(BunnyStorage("zone", "key")) == "BunnyStorage(zone='zone')"

    class ReleaseTarget(BunnyStorage):
        pass

    assert repr(ReleaseTarget("zone", "key")) == "ReleaseTarget(zone='zone')"


def test_body_read_error_never_leaks_key():
    client, _, _ = make(lambda req: BrokenRead(TimeoutError("slow")))
    with pytest.raises(StorageError) as exc:
        client.get("f.txt")
    assert "s3cret" not in str(exc.value)
    assert "TimeoutError" in str(exc.value)
    assert "f.txt" in str(exc.value)


def test_path_with_space_is_encoded():
    client, calls, _ = make(lambda req: Resp(b"ok"))
    client.get("docs/my file.txt")
    assert calls[0][1] == "https://storage.bunnycdn.com/zone/docs/my%20file.txt"


def make_cdn(responses):
    calls = []
    sleeps = []

    def opener(req, timeout=None):
        calls.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
        r = responses(req)
        if isinstance(r, Exception):
            raise r
        return r

    client = BunnyCdn("cdn-key", opener=opener, sleep=sleeps.append)
    return client, calls, sleeps


def test_cdn_purge_posts_encoded_url_with_key():
    client, calls, sleeps = make_cdn(lambda req: Resp(b"", status=200))
    url = "https://data.publicinformation.ie/documents/my file.json"
    client.purge(url)
    assert len(calls) == 1
    method, full_url, body, headers = calls[0]
    assert method == "POST"
    assert full_url == (
        "https://api.bunny.net/purge?url="
        "https%3A%2F%2Fdata.publicinformation.ie%2Fdocuments%2Fmy%20file.json"
        "&async=false")
    assert headers["Accesskey"] == "cdn-key"
    assert sleeps == []


@pytest.mark.parametrize("status", [200, 201, 204])
def test_cdn_purge_accepts_any_2xx(status):
    client, calls, _ = make_cdn(lambda req: Resp(b"", status=status))
    client.purge("https://example.test/a.json")
    assert len(calls) == 1


def test_cdn_purge_retries_transient_and_uses_storage_error():
    seq = [http_error("u", 500), Resp(b"", status=200)]
    client, calls, sleeps = make_cdn(lambda req: seq.pop(0))
    client.purge("https://example.test/a.json")
    assert len(calls) == 2
    assert sleeps == [2]

    failing, calls, sleeps = make_cdn(lambda req: http_error(req.full_url, 500))
    with pytest.raises(StorageError) as exc:
        failing.purge("https://example.test/a.json")
    assert len(calls) == 3
    assert sleeps == [2, 4]
    assert "https://example.test/a.json" in str(exc.value)
    assert "500" in str(exc.value)
    assert "cdn-key" not in str(exc.value)


def test_cdn_purge_401_is_not_retried():
    client, calls, sleeps = make_cdn(lambda req: http_error(req.full_url, 401))
    with pytest.raises(StorageError) as exc:
        client.purge("https://example.test/a.json")
    assert len(calls) == 1
    assert sleeps == []
    assert "401" in str(exc.value)


def test_cdn_key_never_appears_and_empty_key_is_rejected():
    client, _, _ = make_cdn(lambda req: Resp(b"", status=200))
    assert "cdn-key" not in repr(client)
    with pytest.raises(StorageError):
        BunnyCdn("")


def test_purge_slows_down_after_the_burst_allowance():
    sleeps = []

    class Response(io.BytesIO):
        status = 204

    client = BunnyCdn(
        "cdn-key", opener=lambda req, timeout=None: Response(), sleep=sleeps.append)
    for i in range(BunnyCdn.BURST + 2):
        client.purge(f"https://example.test/{i}")
    assert sleeps == [BunnyCdn.PACE_SECONDS] * 2
