# Contributing to DevNado

Thank you for your interest in contributing to DevNado. Before opening a pull request, please review [`LICENSE`](LICENSE) (this repository contains proprietary material with all rights reserved unless otherwise licensed) and [`SECURITY.md`](SECURITY.md).

## Development Requirements

- **Runtime**: Python 3.12+ (standard library only; zero third-party runtime dependencies).
- **Container tooling**: Docker and Docker Compose (for container, `validate.sh`, and healthcheck verification).
- **Local dev/lint tools** (isolated in a virtual environment outside the repository, e.g. `.venv`):
  - `ruff==0.15.0`
  - `bandit==1.9.4`

## Local Verification Workflow

1. Create a virtual environment outside the working tree or ensure `.venv` stays untracked:
   ```sh
   python3 -m venv .venv
   .venv/bin/pip install ruff==0.15.0 bandit==1.9.4
   ```
2. Run formatting/linting, shell syntax check, bytecode compile, and unit tests with warnings treated as errors:
   ```sh
   .venv/bin/ruff check .
   sh -n validate.sh
   python3 -m compileall -q worker.py status.py backup.py dashboard.py tests
   python3 -W error -m unittest discover -s tests -v
   ```
3. Run static security analysis:
   ```sh
   .venv/bin/bandit -r worker.py status.py backup.py dashboard.py -ll -ii
   ```
4. Verify container build and Compose configuration (if Docker is available):
   ```sh
   docker build -t devnado:dev .
   ```

## Coding & Security Guidelines

- Keep runtime dependencies at zero (`pyproject.toml` `dependencies = []`) unless explicitly approved.
- Close all SQLite connections deterministically via `contextlib.closing(...)` and preserve WAL/timeout pragmas.
- Never execute untrusted repository code inside `worker.py`.
- Always validate external repository names, Git ref names, API URLs, and checkout paths against traversal, symlink escapes, SSRF, and flag injection (`--`).
- Never commit `.env` files, keys, tokens, or SQLite databases.
- Add regression tests in `tests/` for every bug fix or security hardening change.

## Pull Request Checklist

- [ ] `ruff check .` passes with zero errors.
- [ ] `python3 -W error -m unittest discover -s tests -v` passes with zero warnings or failures.
- [ ] `bandit -r worker.py status.py backup.py dashboard.py -ll -ii` reports zero medium/high issues.
- [ ] Documentation (`README.md`, `CHANGELOG.md`, `docs/ARCHITECTURE.md`) is updated if behavior or configuration changed.
- [ ] Changes are scoped to a single concern and target `main` as a reviewable PR.
