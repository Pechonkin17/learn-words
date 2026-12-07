# Vocabulary API

## Authentication

The V1 auth API is mounted at `/api/v1/auth`:

- `POST /register` creates a pending registration and emails an 8-digit verification code.
- `POST /verify-email` activates the account with the matching, unexpired code.
- `POST /resend-verification` replaces the pending code after the configured cooldown.
- `POST /login` verifies credentials for active accounts. It does not issue tokens in this version.

Pending passwords and verification codes are stored as Argon2 hashes. Verification uses a row lock, codes are single-use, and failed attempts are capped. SMTP delivery is configured with `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, optional paired `SMTP_USERNAME` and `SMTP_PASSWORD`, and one of `SMTP_USE_TLS` or `SMTP_USE_SSL`. Verification settings are `VERIFICATION_CODE_TTL_SECONDS`, `VERIFICATION_MAX_ATTEMPTS`, and `VERIFICATION_RESEND_COOLDOWN_SECONDS`; defaults are shown in `.env.example`.

Apply the pending-registration schema with `poetry run alembic upgrade head` from `backend/`.
