import hashlib
import socket
import ssl
import time
import urllib.error
import urllib.request

import pytest

from src.lib.certs import (
    EXTRA_INTERMEDIATES,
    build_ssl_context,
    ca_bundle_path,
    requests_verify,
)

EXPECTED_FINGERPRINT = (
    "C6:27:0A:15:06:91:FB:E1:90:D8:31:F5:13:9B:DF:EE:"
    "CF:7B:29:8B:4F:A0:CA:17:30:6A:69:D7:E9:1E:7B:A2"
)
MEATH_SPC_PAGE = (
    "https://www.meath.ie/council/your-council/your-elected-council/"
    "strategic-policy-committees/transportation-and-urban-regeneration-spc"
)


def _pem_fingerprint(path) -> str:
    pem = path.read_text(encoding="ascii")
    der = ssl.PEM_cert_to_DER_cert(pem)
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def test_extra_intermediate_fingerprint_is_pinned():
    """The committed intermediate is the DigiCert G5 TLS RSA4096 SHA384 2021 CA1."""
    assert _pem_fingerprint(EXTRA_INTERMEDIATES) == EXPECTED_FINGERPRINT


def test_build_ssl_context_still_verifies():
    context = build_ssl_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


def test_combined_bundle_contains_roots_and_intermediate():
    bundle = ca_bundle_path()
    text = bundle.read_text(encoding="ascii")
    assert "BEGIN CERTIFICATE" in text
    # The intermediate's fingerprint proves it is in the combined file.
    der = ssl.PEM_cert_to_DER_cert(EXTRA_INTERMEDIATES.read_text(encoding="ascii"))
    assert ssl.DER_cert_to_PEM_cert(der).strip() in text
    assert requests_verify() == str(bundle)


def _online() -> bool:
    try:
        with socket.create_connection(("www.meath.ie", 443), timeout=5):
            return True
    except OSError:
        return False


def _get_meath_page(attempts: int = 3):
    """Fetch the Meath page with verification on.

    Only transient connection resets/timeouts are retried. A TLS/certificate
    failure is never retried or turned into a skip: it fails the test
    immediately, so a real certificate problem is not hidden.
    """
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(MEATH_SPC_PAGE, context=build_ssl_context(),
                                        timeout=30) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.URLError as exc:
            transient = isinstance(exc.reason, (ConnectionResetError, ConnectionAbortedError,
                                                socket.timeout, TimeoutError))
            if not transient or attempt == attempts - 1:
                raise
            time.sleep(2 * (attempt + 1))
        except (ConnectionResetError, ConnectionAbortedError,
                socket.timeout, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


@pytest.mark.skipif(not _online(), reason="offline: cannot reach www.meath.ie")
def test_meath_page_fetches_with_verification_on():
    status, body = _get_meath_page()
    assert status == 200
    assert "Transportation and Urban Regeneration" in body
