![DevNado](assets/cover.png)

# DevNado

[![CI](https://github.com/cuzzaintit321/devnado/actions/workflows/ci.yml/badge.svg)](https://github.com/cuzzaintit321/devnado/actions/workflows/ci.yml)

Self-hosted, AI-powered continuous GitHub maintenance worker. Uses an explicit repository allowlist or opt-in repository discovery, makes at most one model request per eligible repository per cycle, and opens **draft pull requests only** with no auto-merge.

> **Important Boundaries:**
> - **No target code is executed locally** inside the credential-bearing worker. Python syntax (`ast.parse`) and diff whitespace (`git diff --check`) checks are not full tests—configure independent CI and branch protection on managed repositories before merging.
> - **Confidentiality:** Selected source files are sent to the configured OpenAI API (`api.openai.com`). Review data-handling requirements and exclude sensitive repositories. Credential pattern filtering is defense-in-depth, not a comprehensive secret scanner.
> - **Credentials & Billing:** Use a fine-grained GitHub token (scoped only to selected repositories with `Contents` and `Pull requests` read/write) or a scoped GitHub App installation. Configure OpenAI API billing caps separately; ChatGPT subscriptions do not cover API usage.

## Engineering overview

A constrained maintenance pipeline: select a repository and revision, request a bounded proposal, validate its diff, and optionally open a draft PR. Persistent scheduling and budget controls are separate from independent target-repository CI, preserving the distinction between proposal validation and deployment approval.

**Source map**

- [`worker.py`](worker.py) — Maintenance orchestration.
- [`dashboard.py`](dashboard.py) — Read-only operations UI.
- [`backup.py`](backup.py) — State backup.
- [`validate.sh`](validate.sh) — Isolated validation runner.
- [`docs`](docs) — Architecture and operating guidance.
- [`tests`](tests) — Regression suite.

## Features

- **Safety-First Maintenance Loop (`worker.py`)**: `DRY_RUN=true` default, private-repository opt-in (`ALLOW_PRIVATE_SOURCE=false`), protected CI/deployment/credential path exclusion, 200-line/3-file patch caps, stale base revision guard, and ambiguous Git push / PR recovery reconciliation.
- **Persistent SQLite State & Budgets**: UTC daily model request cap (`MAX_DAILY_REQUESTS`), revision deduplication (`reviewed`), least-recently-attempted repository scheduling (`schedule`), 30-day job/budget pruning, WAL mode, and single-worker `fcntl.flock` locking.
- **Operational Tooling**: Read-only CLI status report (`status.py`), loopback-only threaded operations dashboard (`dashboard.py` with `/` and `/health`), and integrity-checked online SQLite backup (`backup.py`).
- **Hardened Container Packaging**: Non-root UID/GID `10001`, read-only root filesystem, dropped Linux capabilities (`ALL`), `no-new-privileges`, bounded memory/CPU/PIDs, heartbeat healthcheck, and isolated offline Python test runner (`validate.sh`).

## Quick Start

1. Copy `.env.example` to `.env`, populate your credentials, and restrict permissions:
   ```sh
   cp .env.example .env
   chmod 600 .env
   ```
2. Run preflight validation before starting scheduled runs:
   ```sh
   docker compose run --rm worker python worker.py --preflight
   ```
3. Start the worker in dry-run mode and inspect logs/status:
   ```sh
   docker compose up -d --build
   docker compose exec worker python status.py
   docker compose logs -f worker
   ```
4. Stop cleanly with:
   ```sh
   docker compose down
   ```

## Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GITHUB_OWNER` | *(required)* | GitHub owner login (user or organization) matching target repositories. |
| `GITHUB_TOKEN` | `""` | Fine-grained GitHub PAT (leave empty when using GitHub App mode). |
| `OPENAI_API_KEY` | *(required)* | OpenAI API key for `api.openai.com` chat completions and model preflight. |
| `AI_MODEL` | *(required)* | OpenAI model identifier (e.g. `gpt-4.1-mini`). |
| `REPOSITORIES` | *(required unless discovery enabled)* | Comma-separated target repository short names. |
| `GITHUB_APP_ID` | `""` | Optional numeric GitHub App ID for short-lived installation tokens. |
| `GITHUB_INSTALLATION_ID` | `""` | Optional numeric GitHub App installation ID. |
| `GITHUB_APP_KEY_FILE` | `""` | Container path to mounted GitHub App PEM private key (readable by UID `10001`). |
| `DB` | `/data/jobs.db` | Path to SQLite state database (heartbeat and `.lock` sit alongside it). |
| `INTERVAL` | `3600` | Seconds between scheduling cycles (minimum `300`). |
| `MAX_DAILY_REQUESTS` | `10` | UTC daily model request cap across all repositories (minimum `1`). |
| `DRY_RUN` | `true` | When not `false`, validates proposals locally without pushing branches or opening PRs. |
| `ALLOW_PRIVATE_SOURCE` | `false` | Set `true` to allow processing private repositories. |
| `DISCOVER_REPOSITORIES` | `false` | Set `true` to discover non-archived, non-fork repositories owned by `GITHUB_OWNER`. |
| `REQUIRED_CHECKS` | `""` | Optional comma-separated exact check-run names (or `name@app_id`) for existing draft PR status monitoring. |
| `DASHBOARD_PORT` | `8765` | Optional loopback port (`1024`–`65535`) for `dashboard.py`. |

## CLI & Dashboard Usage

- **Worker preflight check**: `docker compose run --rm worker python worker.py --preflight`
- **Single-repository acceptance run**: `docker compose run --rm worker python worker.py --once REPOSITORY`
- **Local operational status JSON**: `docker compose exec worker python status.py`
- **Atomic SQLite backup**: `docker compose exec worker python backup.py /data/jobs-backup.db`
- **Loopback operations dashboard**: `DB=/path/to/jobs.db python3 dashboard.py` (serves `GET`/`HEAD` on `http://127.0.0.1:8765/` and `http://127.0.0.1:8765/health`)
- **Offline Python unit test validation runner**: `sh validate.sh /path/to/sanitized-repository-snapshot`

## Release Status & Operational Limits

DevNado supports operator-managed deployment with a read-only local dashboard, GitHub App authentication, opt-in discovery, persistent scheduling, atomic backups, heartbeat monitoring, regression tests, and container security scanning. The full maintenance workflow is covered by a simulated integration test. Live API authentication, a real draft pull request cycle, and sustained operation must be verified in each deployment before enabling unattended writes. Validate on a disposable repository first.

`MAX_DAILY_REQUESTS` defaults to `10` across all repositories per UTC day, persisted in SQLite. Failed model attempts consume a reservation. This is a request cap, not a dollar budget. `INTERVAL` must be at least `300` seconds. Use one worker replica (`fcntl.flock` rejects concurrent workers on the same database volume).

## Safe Rollout

Dry-run is enabled by default. It sends selected source to the AI API and consumes requests, but does not push branches or create pull requests. Set `DRY_RUN=false` only after reviewing the configuration and testing on a disposable repository. Common credential patterns are excluded before model submission and checked in proposed edits; this is not comprehensive secret scanning.

## Operations

### Source Privacy and Resource Limits

Private repositories are skipped unless `ALLOW_PRIVATE_SOURCE=true` is explicitly configured. Proposals are limited to 3 files, 200 changed lines, and one replacement per file. The worker container limits CPU, memory, PIDs, and rotates JSON logs (`10m` × 3). Git subprocesses run with a scrubbed environment (`core.hooksPath=/dev/null`, `protocol.file.allow=never`).

### Database Backups

Run `docker compose exec worker python backup.py /data/jobs-backup.db` to create an integrity-checked, `fsync`-synced SQLite snapshot. The destination path must not exist or be a symlink. Copy it off the volume using `docker compose cp worker:/data/jobs-backup.db ./jobs-backup.db`. To restore, stop the worker and replace the database with a verified backup while preserving volume permissions (`UID 10001`). Test restoration before relying on backups.

### Local Dashboard

Run `DB=/path/to/jobs.db python3 dashboard.py` on a trusted Linux host with read access to the database and open `http://127.0.0.1:8765`. The dashboard is read-only, binds strictly to loopback (`127.0.0.1`), and has no authentication; do not expose it publicly. The `/health` endpoint reports `database_exists` and `heartbeat_age_seconds`, not full readiness certification.

### Scheduling and Revision Tracking

Configured repositories are deduplicated and ordered by least recent attempt. Completed `no_change` reviews and `draft_pr` proposals record the source revision in SQLite so subsequent cycles skip unchanged revisions. Dry-run proposals are not marked complete so a later live run can still propose changes.

### Automatic Discovery

Set `DISCOVER_REPOSITORIES=true` to discover repositories owned by the authenticated GitHub user matching `GITHUB_OWNER`. Discovery is disabled by default, skips archived repositories and forks, and respects `ALLOW_PRIVATE_SOURCE`. GitHub read requests retry transient HTTP `429`/`5xx` and network errors up to three attempts; writes are not automatically retried.

### GitHub App Authentication (Optional)

Create and install a GitHub App on selected repositories with `Contents` and `Pull requests` read/write and `Metadata` and `Checks` read permissions. Set `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, and `GITHUB_APP_KEY_FILE=/run/secrets/github-app.pem` in `.env`, mount the private key read-only (readable by UID `10001`), and leave `GITHUB_TOKEN` empty. Installation tokens are cached and refreshed before expiry.

### Managed Repository Validation & Offline Runner

DevNado never runs repository-supplied commands inside its credential-bearing worker. Configure required status checks and branch protection in each managed repository using ephemeral runners without deployment secrets.

For isolated local checks of Python `unittest` suites, build the DevNado validation image (`docker build --pull -t devnado:validation .`) and run `sh validate.sh /path/to/sanitized-repository-snapshot` on a dedicated disposable validation host (the snapshot must exclude `.git`, secrets, and credentials).

Existing DevNado proposals are polled for GitHub check-run outcomes (`checks_missing`, `checks_pending`, `checks_failed`, `checks_passed`). Set `REQUIRED_CHECKS=unit@123,security@123` to require exact check names from a specific GitHub App ID (replace `123` with the trusted provider ID). This is informational monitoring only—enforce branch protection independently.

### Worker Health & Security Checks

`docker compose ps` reports container health based on the persistent `heartbeat` file (`INTERVAL + 1800` seconds allowance, minimum `1800` seconds). Inspect `docker compose logs --tail=100 worker` before restarting an unhealthy container.

CI runs `ruff` linting, `compileall`, `unittest -W error`, isolated `--network none` container smoke tests, `validate.sh` fixture checks, Compose healthcheck verification, Bandit static analysis (`-ll -ii`), and Trivy vulnerability/secret image scanning.

## Single-Repository Deployment Acceptance

1. Stop the scheduled worker first: `docker compose stop worker`
2. Run a bounded single-repository cycle with a disposable repository in `REPOSITORIES`:
   ```sh
   docker compose run --rm worker python worker.py --once REPOSITORY
   docker compose run --rm worker python status.py
   ```
3. Only `draft_pr` confirms a newly created or reconciled proposal. For write acceptance, explicitly set `DRY_RUN=false` on the disposable repository and verify the resulting draft PR and independent CI on GitHub.
4. Resume the scheduler with `docker compose up -d` only after acceptance.

### Hosted Live Acceptance

The manually dispatched **Live acceptance** workflow (`.github/workflows/acceptance.yml`) runs an ephemeral read-only dry-run in GitHub Actions (`acceptance` environment with `DEVNADO_ACCEPTANCE_TOKEN`, `DEVNADO_OPENAI_API_KEY`, and `DEVNADO_AI_MODEL`), making at most one model request and never pushing branches or opening pull requests.

## Documentation & Policies

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Security Policy](SECURITY.md)
- [Contributing Guide](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)
- [License](LICENSE) — Proprietary. Copyright (c) 2026 Jason Paul Edwards. All rights reserved.
