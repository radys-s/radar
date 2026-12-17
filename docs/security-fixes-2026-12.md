# Security fixes, December 2026

## Session cookie was not `Secure`

**What.** `backend/app/core/config.py` defaulted `auth_cookie_secure` to `False`,
so the `radar_session` cookie was set without the `Secure` flag.

**Impact.** Anyone able to observe or tamper with plain-HTTP traffic (the same
Wi-Fi network, a captive portal, a proxy) could capture the session cookie and
impersonate a logged-in user, including an admin. Passwords were unaffected
(scrypt hashes), and the cookie was already `HttpOnly` and `SameSite=Strict`.

**Fix.** The default is now `auth_cookie_secure: bool = True` in
`backend/app/core/config.py`. Settings load environment variables with the
`WIFI_` prefix (`pydantic-settings`), so plain-HTTP deployments on a non-localhost
address must opt out explicitly with `WIFI_AUTH_COOKIE_SECURE=false`; that
override is documented in `backend/README.md`. Local development is unaffected:
browsers accept `Secure` cookies on `http://127.0.0.1` and `http://localhost`.
Both cookie sites (`auth_routes.py` set and delete) already read the setting, so
they pick up the new default without code changes.

**Test.** `backend/tests/test_auth.py` adds
`test_auth_cookie_secure_defaults_to_true` (default is `True`, and the
`WIFI_AUTH_COOKIE_SECURE=false` override flips it) and
`test_login_sets_secure_session_cookie` (the `Set-Cookie` on bootstrap and login
carries `Secure`). The shared test fixtures pass `auth_cookie_secure=False`
because the ASGI test client speaks plain HTTP and httpx will not replay a
`Secure` cookie over it.

**Run.** `cd backend && python -m pytest` → 134 passed, 20 subtests passed.
