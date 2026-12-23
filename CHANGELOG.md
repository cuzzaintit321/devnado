# Changelog

All notable changes to DevNado are documented in this file.

## [Unreleased]

### Security
- Enforced `--` end-of-options markers for `git clone` and `git push` and validated Git ref names (`validate_ref_name`) and repository names (`validate_repo_name`) against leading-dash flag injection.
- Hardened `api()` to reject control characters, userinfo, and custom ports in endpoint URLs or bearer tokens and pass an explicit TLS context (`ssl.create_default_context()`).
- Guarded GitHub App signing key path against leading-dash option injection and synchronized installation token refresh with a threading lock.
- Expanded `SECRET_PATTERNS` and `BLOCKED_PATH_PARTS` (`.devcontainer`, `.vscode`, `.husky`, `.ssh`, `terraform`, `helm`, `k8s`) and enforced strict UTF-8 decoding when reading candidate source files.
- Escaped all HTML-interpolated metrics in `dashboard.py`, added `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Cross-Origin-Resource-Policy` headers, hid the stdlib `Server` version banner, and applied socket timeouts on `Handler`.
- Hardened `validate.sh` against comma-containing mount paths and added `nosuid,nodev` mount options on `/tmp`; hardened `compose.yaml` `/tmp` mount with `nosuid,nodev,noexec,size=128m`.

### Reliability & Ops
- Fixed unclosed `sqlite3.Connection` resource leaks across `worker.py` and `status.py` using `contextlib.closing()`, added `WAL` journal mode, `foreign_keys = ON`, and 30s `busy_timeout`, and wrapped the worker database lock file in a context manager.
- Added `status.collect_status()`, regular-file database verification in `status.py`, broken-symlink rejection and directory checks in `backup.py`, and `ThreadingHTTPServer` (`DashboardServer`) with `HEAD` support and graceful signal shutdown in `dashboard.py`.
- Added Dockerfile `HEALTHCHECK`, `PYTHONDONTWRITEBYTECODE=1`, explicit `/data` `0700` permissions, and expanded `.dockerignore`.
- Added validation for malformed OpenAI JSON payloads, empty proposal summaries, binary Git diffs, and non-integer scheduling environment variables.

### Testing, CI & Documentation
- Added `tests/test_status.py` and expanded `tests/test_backup.py`, `tests/test_dashboard.py`, and `tests/test_worker.py` to 37 total tests passing with `-W error`.
- Added `pyproject.toml`, `ruff==0.15.0` linting, `sh -n validate.sh`, and zero-dependency checks to `.github/workflows/ci.yml`.
- Added `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/ARCHITECTURE.md`, and updated `README.md` and `.env.example`.

## [1.0.0] - 2026-12-14

### Added
- Continuous maintenance worker (`worker.py`) with daily SQLite request caps, `DRY_RUN=true` default, private repo opt-in, GitHub App authentication, stale base revision guard, ambiguous push/PR reconciliation, and protected automation path filtering.
- Read-only operational CLI (`status.py`), loopback HTML/JSON operations dashboard (`dashboard.py`), and atomic SQLite snapshot utility (`backup.py`) with non-regular source rejection.
- Hardened non-root container (`Dockerfile`), Compose service (`compose.yaml`) with heartbeat healthcheck, offline isolated Python test runner (`validate.sh`), CI workflow (`ci.yml`), and manually dispatched acceptance workflow (`acceptance.yml`).
- Proprietary copyright notice (`LICENSE`).
