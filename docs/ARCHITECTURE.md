# DevNado Architecture

## System Overview

DevNado is a zero-third-party-dependency Python 3.12+ maintenance worker and operations toolkit packaged in a hardened non-root container. It separates credential-bearing orchestration from untrusted repository inspection and optional offline validation.

```mermaid
flowchart LR
    Env[".env / Secrets Mount"] --> Worker["worker.py (UID 10001, read-only rootfs)"]
    Worker -->|"HTTPS allowlist only"| GitHub["api.github.com"]
    Worker -->|"HTTPS allowlist only"| OpenAI["api.openai.com"]
    Worker -->|"WAL SQLite + fcntl lock"| DB["/data/jobs.db & heartbeat"]
    Status["status.py"] -->|"mode=ro"| DB
    Backup["backup.py"] -->|"sqlite3.backup + fsync"| DB
    Dashboard["dashboard.py (127.0.0.1:8765)"] --> Status
    Validator["validate.sh (network=none)"] -.->|"readonly snapshot"| TargetTests["Target Repo unittest"]
```

## Module Responsibilities

| File | Purpose | Privileges & I/O |
| :--- | :--- | :--- |
| `worker.py` | Scheduled repository scanning, OpenAI patch proposal, Git branch push, draft PR creation, and check polling | Exclusive `fcntl.flock` on `/data/jobs.db.lock`, HTTPS to `api.github.com` & `api.openai.com`, shallow Git clone/push in `/tmp` |
| `status.py` | Read-only operational report (`database_exists`, `heartbeat_age_seconds`, `recent_jobs`, `daily_requests`) | Read-only SQLite URI (`?mode=ro`), no network, no credentials |
| `dashboard.py` | Loopback-only threaded HTTP server exposing `/` (HTML) and `/health` (JSON) | Binds `127.0.0.1`, delegates data collection to `status.main()` |
| `backup.py` | Consistent online SQLite backup via `src.backup(dst)`, `PRAGMA integrity_check`, `os.fsync`, and atomic `os.link` | Read-only source URI (`?mode=ro`), writes new destination file (`0600`) |
| `validate.sh` | Operator-run offline test runner for sanitized Python repository snapshots | Ephemeral Docker container with `--network none`, `--read-only`, `--cap-drop ALL`, no credentials |

## SQLite Persistence Schema

Stored in `DB` (default `/data/jobs.db`) with `WAL` journal mode, `foreign_keys = ON`, and `busy_timeout = 30000`:

- `jobs (time TEXT, repo TEXT, status TEXT, detail TEXT)` — Structured audit trail of worker actions (`jobs_time_idx` index on `time`; pruned after 30 days).
- `budget (day TEXT PRIMARY KEY, requests INTEGER NOT NULL)` — Atomic UTC daily model request counter enforced via `BEGIN IMMEDIATE` (`pruned after 30 days`).
- `reviewed (repo TEXT PRIMARY KEY, revision TEXT NOT NULL)` — Tracks completed `no_change` and `draft_pr` commit SHAs so unchanged revisions are skipped without consuming model requests.
- `schedule (repo TEXT PRIMARY KEY, attempted TEXT NOT NULL)` — Stores last attempt timestamp per repository to order queued work from oldest to newest attempt.

## Maintenance Cycle Flow

1. **Preflight & Locking**: Validate environment config, credentials, scheduling bounds (`INTERVAL >= 300`, `MAX_DAILY_REQUESTS >= 1`), and SQLite `PRAGMA quick_check`. Acquire non-blocking `fcntl.LOCK_EX` on `<DB>.lock`.
2. **Repository Selection**: Deduplicate `REPOSITORIES` (plus opt-in `discover_repos()` if `DISCOVER_REPOSITORIES=true`) ordered by oldest `schedule.attempted`.
3. **Eligibility & Open Draft Check**: Skip archived, forked, or (unless `ALLOW_PRIVATE_SOURCE=true`) private repositories. If an open `devnado/` draft PR already exists, poll check-runs (`proposal_check_state`) and skip new proposal generation.
4. **Isolated Shallow Checkout**: Clone default branch into a temporary directory using `git_environment()` (`core.hooksPath=/dev/null`, `protocol.file.allow=never`). Skip if `HEAD` matches `reviewed`.
5. **Source Filtering**: Walk `git ls-files -z`, enforce `safe_checkout_path()` (no symlinks/traversal), allow only `.py/.js/.ts/.go/.rs/.md` within size caps (`12 KB`/file, `60 KB` total), reject protected paths (`eligible_source()`), decode strictly as UTF-8, and exclude credential matches (`safe_source()`).
6. **Budgeted Model Proposal & Validation**: Reserve 1 daily request (`reserve_request()`), query OpenAI Chat Completions, verify strict JSON structure (`<= 3` edits, no `.md` edits, unique `old` match, no credentials in summary/replacement), check `git diff --check`, enforce `<= 200` changed lines (no binary diffs), and syntax-check `.py` files with `ast.parse()`.
7. **Publish & Recovery**: Stop here if `DRY_RUN=true`. Otherwise verify remote `base_is_current()`, commit on `devnado/<timestamp>-<hex>`, push with `--`, reconcile ambiguous push failures via `remote_commit_matches()`, create a draft PR via `create_proposal()` (with recovery lookup on ambiguous failure), and record `mark_reviewed()`.
