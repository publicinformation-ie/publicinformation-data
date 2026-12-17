import hashlib
import ssl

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

