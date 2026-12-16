# Extra intermediate certificates

`extra_intermediates.pem` holds a public intermediate CA certificate for the
chain served by `www.meath.ie`. Loading this file as an extra verification
certificate keeps certificate verification on if the server fails to send the
intermediate.

## DigiCert G5 TLS RSA4096 SHA384 2021 CA1

| Field | Value |
|---|---|
| Subject | `CN=DigiCert G5 TLS RSA4096 SHA384 2021 CA1, O=DigiCert, Inc., C=US` |
| Issuer | `CN=DigiCert TLS RSA4096 Root G5, O=DigiCert, Inc., C=US` |
| Valid from | 2021-04-14 |
| Valid to | 2031-04-13 |
| SHA-256 fingerprint | `C6:27:0A:15:06:91:FB:E1:90:D8:31:F5:13:9B:DF:EE:CF:7B:29:8B:4F:A0:CA:17:30:6A:69:D7:E9:1E:7B:A2` |
| Source | Intermediate sent in the `www.meath.ie` TLS chain (captured 2026-12-16) |

`www.meath.ie` renewed its leaf certificate on 2026-11-16. The renewed leaf is
issued by DigiCert G5 TLS RSA4096 SHA384 2021 CA1 instead of the old DigiCert
Global G2 TLS RSA SHA256 2020 CA1, so the old intermediate no longer matched
the served chain. The server currently sends the G5 intermediate, but keeping
it pinned here means verification still works if the chain is incomplete. The
DigiCert TLS RSA4096 Root G5 root is present in certifi.

## Helper

`src/lib/certs/__init__.py` provides:

- `build_ssl_context()` — an `ssl.SSLContext` built from the certifi default
  trust store plus this file.
- `ca_bundle_path()` and `requests_verify()` — a combined CA bundle for
  `requests(..., verify=...)`.

`tests/test_certs.py` pins the fingerprint above, so replacing the file
without updating this README fails the suite.
