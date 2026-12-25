"""Minimal Bunny Storage HTTP client shared by the publishing scripts."""
import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

BUNNY_HOST = "https://storage.bunnycdn.com"
BUNNY_PURGE_HOST = "https://api.bunny.net"
_RETRY_SLEEPS = (2, 4)


class StorageError(Exception):
    pass


class _BunnyClient:
    """Shared request, retry and error handling for Bunny APIs."""
    error_class: type[StorageError] = StorageError

    def __init__(self, key, opener=None, sleep=time.sleep):
        self._key = key
        self._open = opener or urllib.request.urlopen
        self._sleep = sleep

    @staticmethod
    def _retryable(status):
        return status == 429 or 500 <= status <= 599

    def _request_url(self, operation, method, url, label, data=None, headers=None,
                     read_body=False):
        """Return (status, body). Retries transient failures; raises StorageError."""
        last = ""
        for attempt in range(len(_RETRY_SLEEPS) + 1):
            req_headers = {
                "AccessKey": self._key,
                "Content-Type": "application/octet-stream",
                "Accept": "application/json",
            }
            if headers:
                req_headers.update(headers)
            req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
            try:
                with self._open(req, timeout=300) as resp:
                    status = getattr(resp, "status", 200)
                    body = resp.read() if read_body else b""
            except urllib.error.HTTPError as exc:
                status = exc.code
                exc.close()
                body = b""
                if not self._retryable(status):
                    return status, body
                last = f"HTTP {status}"
            except (OSError, http.client.HTTPException) as exc:
                last = type(exc).__name__
            else:
                if not self._retryable(status):
                    return status, body
                last = f"HTTP {status}"
            if attempt < len(_RETRY_SLEEPS):
                self._sleep(_RETRY_SLEEPS[attempt])
        raise self.error_class(
            f"{operation} {label} failed after {len(_RETRY_SLEEPS) + 1} attempts: {last}") from None


class BunnyStorage(_BunnyClient):
    """Bunny Storage HTTP API. `opener` and `sleep` are injectable for tests."""

    def __init__(self, zone, key, opener=None, sleep=time.sleep):
        if not zone or not key:
            raise self.error_class("BUNNY_STORAGE_ZONE and BUNNY_STORAGE_KEY must be set")
        self.zone = zone
        super().__init__(key, opener=opener, sleep=sleep)

    def __repr__(self):
        return f"{type(self).__name__}(zone={self.zone!r})"

    def _url(self, path):
        zone = urllib.parse.quote(self.zone, safe="")
        return f"{BUNNY_HOST}/{zone}/{urllib.parse.quote(path, safe='/')}"

    def _request(self, operation, method, path, data=None, headers=None, read_body=False):
        return self._request_url(
            operation, method, self._url(path), path or "/",
            data=data, headers=headers, read_body=read_body)

    def exists(self, folder):
        path = folder.rstrip("/") + "/"
        status, body = self._request("list", "GET", path, read_body=True)
        if status == 404:
            return False
        if not 200 <= status < 300:
            raise self.error_class(f"list {path} failed: HTTP {status}") from None
        try:
            return bool(json.loads(body or b"[]"))
        except ValueError:
            raise self.error_class(f"list {path} returned unparseable data") from None

    def get(self, path):
        status, body = self._request("get", "GET", path, read_body=True)
        if status == 404:
            return None
        if not 200 <= status < 300:
            raise self.error_class(f"get {path} failed: HTTP {status}") from None
        return body

    def put(self, path, data, content_type="application/octet-stream"):
        headers = {
            "Content-Type": content_type,
            "Checksum": hashlib.sha256(data).hexdigest().upper(),
        }
        status, _ = self._request("put", "PUT", path, data=data, headers=headers)
        if status not in (200, 201):
            raise self.error_class(f"put {path} failed: HTTP {status}") from None

    def delete(self, path):
        status, _ = self._request("delete", "DELETE", path)
        if status == 404 or 200 <= status < 300:
            return
        raise self.error_class(f"delete {path} failed: HTTP {status}") from None

    def list_files(self, prefix=""):
        base = prefix.lstrip("/")
        if base and not base.endswith("/"):
            base += "/"
        out: dict[str, str | None] = {}
        self._list_dir(base, out, top=True)
        return out

    def _list_dir(self, dir_path, out, top):
        status, body = self._request("list", "GET", dir_path, read_body=True)
        label = dir_path or "/"
        if status == 404:
            if top:
                return
            raise self.error_class(f"list {label} failed: HTTP 404") from None
        if not 200 <= status < 300:
            raise self.error_class(f"list {label} failed: HTTP {status}") from None
        try:
            entries = json.loads(body or b"[]")
        except ValueError:
            raise self.error_class(f"list {label} returned unparseable data") from None
        if not isinstance(entries, list):
            raise self.error_class(f"list {label} returned unparseable data") from None
        for item in entries:
            if not isinstance(item, dict) or "ObjectName" not in item or "IsDirectory" not in item:
                raise self.error_class(
                    f"list {label} returned an item without ObjectName or IsDirectory") from None
            name = item["ObjectName"]
            if not isinstance(name, str) or not name:
                raise self.error_class(f"list {label} returned an item without ObjectName") from None
            if item["IsDirectory"]:
                self._list_dir(dir_path + name.rstrip("/") + "/", out, top=False)
            else:
                checksum = item.get("Checksum")
                if checksum is None or checksum == "":
                    digest = None
                elif isinstance(checksum, str):
                    digest = checksum.lower()
                else:
                    raise self.error_class(
                        f"list {label} returned unparseable data") from None
                out[dir_path + name] = digest


class BunnyCdn(_BunnyClient):
    """Bunny CDN purge API. `opener` and `sleep` are injectable for tests.

    Bunny allows a burst of single-URL purges, then refills the allowance slowly
    and answers 429. After BURST purges each one waits PACE_SECONDS first.
    """
    BURST = 100
    PACE_SECONDS = 0.25

    def __init__(self, key, opener=None, sleep=time.sleep):
        if not key:
            raise self.error_class("BUNNY_PURGE_KEY must be set")
        super().__init__(key, opener=opener, sleep=sleep)
        self._purges = 0

    def __repr__(self):
        return f"{type(self).__name__}()"

    def purge(self, url):
        self._purges += 1
        if self._purges > self.BURST:
            self._sleep(self.PACE_SECONDS)
        encoded = urllib.parse.quote(url, safe="")
        request_url = f"{BUNNY_PURGE_HOST}/purge?url={encoded}&async=false"
        status, _ = self._request_url("purge", "POST", request_url, url)
        if not 200 <= status < 300:
            raise self.error_class(f"purge {url} failed: HTTP {status}") from None
