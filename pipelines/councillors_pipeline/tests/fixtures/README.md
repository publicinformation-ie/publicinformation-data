# contactyourtd.ie fixtures

Captured 2026-12-15 from:

- https://www.contactyourtd.ie/councillors (`index.html`)
- https://www.contactyourtd.ie/councillors/council/cavan-county-council (`cavan-county-council.html`)
- https://www.contactyourtd.ie/councillors/district/lea/ballyjamesduff (`ballyjamesduff.html`)
- https://www.contactyourtd.ie/councillors/district/lea/cavan-belturbet (`cavan-belturbet.html`)
- https://www.contactyourtd.ie/councillors/district/lea/bailieborough-cootehill (`bailieborough-cootehill.html`)

Redaction rule: every email address is replaced with
`redacted@example.invalid`, every `tel:` target with `tel:000`, and every
phone number in visible text or attributes with `000-000`. Personal contact
data is never committed; `test_fixtures_are_redacted` enforces this.

`ballyjamesduff-mismatch.html` is doctored: the `Trevor,Smith,…` CSV row is
deleted from the embedded mail-merge CSV only, so the CSV has 5 rows while
the page still shows 6 councillor cards.
