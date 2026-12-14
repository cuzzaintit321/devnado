![DevNado](assets/cover.png)

# DevNado
Self-hosted continuous GitHub maintenance worker. Explicit repository allowlist or opt-in repository discovery; one model request per eligible repository per cycle; draft pull requests only. No auto-merge. No repository code is executed locally. Python syntax and diff whitespace checks are not full tests. Configure trusted CI separately before merging. Repository contents are sent to the configured OpenAI API; review confidentiality and exclude sensitive repositories. Filename filtering is not a secret scanner. Use a fine-grained GitHub token scoped to selected repositories with contents and pull requests read/write. Configure API billing limits separately; ChatGPT subscriptions do not cover API usage.

Copy `.env.example` to `.env`, fill credentials locally, chmod 600 .env, then `docker compose up -d --build`. Stop with `docker compose down`. Inspect persisted job records with `docker compose exec worker python -c "import sqlite3; print(sqlite3.connect('/data/jobs.db').execute('select * from jobs order by time desc limit 20').fetchall())"`.

## Release status

DevNado supports operator-managed deployment with a read-only local dashboard, GitHub App authentication, opt-in discovery, persistent scheduling, backups, health monitoring, automated regression tests and container security scanning. The full maintenance workflow is covered by a simulated integration test. Live API authentication, a real draft pull request cycle and sustained operation must be verified in each deployment before enabling unattended writes. Validate on a disposable repository first.

## Operational limits

`MAX_DAILY_REQUESTS` defaults to 10 across all repositories per UTC day, persisted in SQLite. Failed model attempts consume a reservation. This is a request cap, not a dollar budget. `INTERVAL` must be at least 300 seconds. Use one worker replica and a dedicated disposable repository for initial validation.

## Safe rollout

Dry-run is enabled by default. It still sends selected source to the AI API and consumes requests, but does not push branches or create pull requests. Set `DRY_RUN=false` only after reviewing the configuration and testing on a disposable repository. Common credential patterns are excluded before model submission and checked in proposed edits; this is not comprehensive secret scanning. CI compiles Python, runs regression tests and builds the container on pushes and pull requests.

## Operations

Run `docker compose exec worker python status.py` for recent jobs, daily request reservations and heartbeat age. Heartbeat is updated after each complete cycle, so long-running cycles can increase its age. The worker handles SIGTERM/SIGINT and stops between repository jobs; an active network or Git operation may finish first. A database-adjacent lock prevents concurrent workers sharing the same local volume.

### Source privacy and resource limits

Private repositories are skipped unless `ALLOW_PRIVATE_SOURCE=true` is explicitly configured. Public repository source may still contain secrets; basic filtering is not a comprehensive guarantee. Proposals are limited to 200 changed lines and one replacement per file. The container limits CPU and rotates logs. Git subprocesses use a restricted environment.

### Database backups

Run `docker compose exec worker python backup.py /data/jobs-backup.db` to create a consistent, integrity-checked SQLite snapshot. The destination must not exist. Copy it off the volume using `docker compose cp worker:/data/jobs-backup.db ./jobs-backup.db`. To restore, stop the worker and replace the database with a verified backup while preserving volume permissions. Test restoration before relying on backups. Heartbeat updates occur between jobs and at cycle boundaries; structured logs are available via `docker compose logs worker`.

### Local dashboard

Run `DB=/path/to/jobs.db python dashboard.py` on a trusted Linux host with read access to the database. Open http://127.0.0.1:8765. The dashboard is read-only, binds to loopback and has no authentication; do not expose it publicly. The `/health` endpoint reports database presence and heartbeat age, not readiness certification. The container also includes the dashboard module, but no dashboard port is published by default.

### Scheduling and revision tracking

Configured repositories are deduplicated and ordered by least recent attempt. Completed no-change reviews and successful draft PRs record the source revision in SQLite; subsequent cycles skip that revision. Dry-run proposals are not marked complete so a later live run can still propose changes. A new commit makes a repository eligible again. This is revision-based deduplication, not exhaustive code review.

### Automatic discovery

Set `DISCOVER_REPOSITORIES=true` to discover repositories owned by the authenticated GitHub user matching `GITHUB_OWNER`. Discovery is disabled by default, skips archived repositories and forks, and respects `ALLOW_PRIVATE_SOURCE`. Explicitly configured repositories remain supported. GitHub read requests retry transient HTTP 429/5xx and network failures up to three attempts; writes are not automatically retried.

### Security checks

CI includes Bandit static analysis (medium/high severity and confidence) and Trivy image scanning for high/critical fixable vulnerabilities and secrets. These checks are not a comprehensive audit of managed repositories. The Docker build context excludes common local credential and database files. Review scanner results before deployment; do not treat an unverified run as a passing security gate.

### GitHub App authentication (optional)

Create and install a GitHub App on selected repositories with Contents and Pull requests read/write and Metadata and Checks read permissions. Set GITHUB_APP_ID, GITHUB_INSTALLATION_ID and GITHUB_APP_KEY_FILE=/run/secrets/github-app.pem in .env. Mount the private key read-only at that path using a Compose override; ensure UID 10001 can read it. Never commit the key. Leave GITHUB_TOKEN empty in App mode. Installation tokens are cached and refreshed before expiry; discovery is limited to installed repositories and the configured owner. Live installation verification is required before relying on this mode.

### Managed repository validation

DevNado never runs repository-supplied commands inside its credential-bearing worker. Draft proposals require independent CI and human approval before merge. Configure required status checks and branch protection in each managed repository; use ephemeral hosted runners without deployment secrets for untrusted code. The DevNado CI pipeline also smoke-tests the packaged worker as a non-root user with networking disabled and a read-only root filesystem. This smoke test does not validate managed repository code or replace target repository CI.

### Offline Python validation (operator-run)

Build the trusted DevNado image with `docker build --pull -t devnado:validation .` and scan it before use. Run `sh validate.sh /path/to/sanitized-repository-snapshot` on a dedicated disposable validation host. The snapshot must exclude .git, secrets, credentials, and unrelated files. This optional runner executes standard-library unittest tests in a network-disabled, resource-limited container without worker credentials. It does not install dependencies, support arbitrary languages, or automatically gate proposals. Docker shares the host kernel; use a disposable VM for hostile code. Review test discovery and results before relying on them.

Existing DevNado proposals are polled for GitHub check-run outcomes. Missing, pending, failed and successful observed checks are logged separately. This is informational only: it does not verify required-check coverage, legacy commit statuses, or authorize merging.

Set `REQUIRED_CHECKS=unit@123,security@123` to require exact check names from a specific GitHub App ID (replace 123 with the actual trusted provider ID). Bare names are supported but do not authenticate the provider. This is an informational monitoring policy, not a merge gate; enforce branch protection independently.

### Deployment acceptance check

After configuring `.env` and any App key mount, run `docker compose run --rm worker python worker.py --preflight`. This checks database integrity, GitHub authentication and configured repository read access, and OpenAI model access without creating branches, pull requests or model completions. A passing result does not establish write permission or end-to-end production reliability. Start in dry-run mode and inspect logs before enabling remote writes.

### Worker health

`docker compose ps` reports container health based on the persistent worker heartbeat. A stale or missing heartbeat marks the container unhealthy; this is a liveness signal, not proof of successful jobs or API availability. Docker Compose does not automatically restart an unhealthy but running container. Inspect `docker compose logs --tail=100 worker` before restarting. The heartbeat threshold includes the configured scheduling interval and a 30-minute processing allowance.

The worker excludes common CI, deployment, infrastructure and script directories and Python startup/build hooks from AI source selection and edits. This conservative path policy is not a complete semantic security review; keep independent CI and human approval enabled.

## Single-repository deployment acceptance

Stop the scheduled worker first (`docker compose stop worker`). With a disposable repository in `REPOSITORIES`, run `docker compose run --rm worker python worker.py --once REPOSITORY` (replace REPOSITORY with its short name). This uses the configured dry-run policy, API preflight, request budget and exclusive database lock. Inspect `docker compose run --rm worker python status.py` for the actual outcome; exit zero alone does not establish that a proposal was created. For write acceptance, explicitly configure `DRY_RUN=false` on the disposable repository and verify a real draft pull request and its independent CI. Resume the scheduler with `docker compose up -d` only after acceptance.

The single-run command prints its recorded outcome and exits nonzero for incomplete or blocked attempts. A successful exit can also mean no changes were needed; only `draft_pr` confirms a newly created or reconciled proposal, which must still be checked on GitHub.

### Hosted live acceptance

The manually dispatched **Live acceptance** GitHub Actions workflow provides an alternative to server-side dry-run testing. Configure the `acceptance` environment with `DEVNADO_ACCEPTANCE_TOKEN` (read-only access to a disposable public repository), `DEVNADO_OPENAI_API_KEY`, and the environment variable `DEVNADO_AI_MODEL`. Restrict environment access to trusted branches and reviewers where supported. Dispatch with the disposable repository short name. The workflow makes at most one model request, never pushes or creates pull requests, and uses ephemeral state. A successful dry-run is not write acceptance or sustained deployment verification.
