# Security Policy

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

If you discover a security issue in DevNado, report it privately using one of the following channels:

1. **GitHub Private Vulnerability Reporting** via the **Security** tab (`Security Advisories`) on `cuzzaintit321/devnado`, if enabled on the repository.
2. **Direct contact** via the maintainer contact page listed in [`LICENSE`](LICENSE): <https://jasonpauledwards.com/>.

Please include:

- A description of the issue and potential impact.
- Steps to reproduce or a minimal proof of concept.
- Affected files, versions, or configurations.

## Supported Scope

Security fixes target the default branch (`main`) and the container packaging defined in `Dockerfile` and `compose.yaml`.

## Implemented Security Controls

DevNado treats all managed repository files and model outputs as untrusted data:

- **No Target Code Execution in Worker**: The credential-bearing worker only parses Python AST (`ast.parse`) and runs `git diff --check`. Managed repository tests or build commands are never run inside the worker container.
- **API Host Allowlisting & No Redirects**: Outbound HTTPS requests use `http.client.HTTPSConnection` with explicit TLS context verification, strict allowlisting (`api.github.com`, `api.openai.com`), control-character rejection, no userinfo/custom ports, an 8 MiB response limit, and no automatic HTTP redirects.
- **Isolated Git Subprocesses**: Local `git` commands run with scrubbed environments (`GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `core.hooksPath=/dev/null`, `protocol.file.allow=never`) and `--` end-of-options markers. Repository credentials are never passed to non-network local Git invocations.
- **Path & Edit Policy Enforcement**: Symlink escapes and traversal are rejected (`safe_checkout_path`), protected automation/deployment/CI/credential paths are excluded (`eligible_source`), edits are capped at 3 files and 200 changed lines, and Markdown edits are disallowed.
- **Credential Pattern Filtering**: Common private-key and token patterns are screened out before submitting source files to the AI API and before applying proposed edits (`safe_source`). This is defense-in-depth and does not replace dedicated secret scanning.
- **Container & Host Hardening**: The worker runs as non-root UID/GID `10001`, with a read-only root filesystem, `cap_drop: [ALL]`, `no-new-privileges`, `pids_limit`, memory/CPU bounds, and `nosuid,nodev,noexec` `/tmp`.
- **Loopback-Only Read-Only Dashboard**: `dashboard.py` binds exclusively to `127.0.0.1`, escapes all rendered fields with `html.escape`, sets `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`, and hides internal exceptions behind a generic `503 Status unavailable` response.

## Operator Responsibilities

- Keep `DRY_RUN=true` until configuration and safety controls are verified on a disposable repository.
- Use fine-grained GitHub tokens or scoped GitHub App installations limited to explicitly selected repositories.
- Enforce independent CI and branch protection (requiring human review) on all managed repositories.
- Never expose `dashboard.py` on a public network interface or reverse proxy without authentication.
- Review [`.github/workflows/ci.yml`](.github/workflows/ci.yml) Bandit and Trivy findings before deploying.
