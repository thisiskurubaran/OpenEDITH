# Contributing to Open EDITH

Thanks for helping. Open EDITH is maintained by Kurubaran Anandhan ([@thisiskurubaran](https://github.com/thisiskurubaran)). This guide covers setup, the checks to run and how to open a pull request.

## Before you start

- **Small fixes** (typos, docs, a clear bug with a test): open a pull request directly.
- **Anything larger** (a new feature, a refactor, a new dependency, a change to the voice lock or other security code): [open an issue](https://github.com/thisiskurubaran/OpenEDITH/issues/new/choose) first, so we can agree on the approach before you write it.

Security problems go through a private advisory, not an issue. See [SECURITY.md](SECURITY.md).

## Set up

You need [uv](https://docs.astral.sh/uv/), Python 3.11–3.13 and [Node.js](https://nodejs.org) 22+.

```bash
git clone https://github.com/thisiskurubaran/OpenEDITH.git
cd OpenEDITH
uv sync --extra dev
npm --prefix frontend install
uv run pre-commit install           # runs Ruff on every commit
```

To run the app while you work, see the [quick start](README.md#quick-start).

## Checks

Run these before you push. Continuous integration is switched off on this fork for now, so these local runs are the gate.

```bash
uv run pytest tests/ -q                     # Python tests
uv run ruff check src/ tests/               # lint
uv run ruff format --check src/ tests/      # formatting
npm --prefix frontend test                  # frontend tests (Vitest)
npm --prefix frontend run build             # type-check and build
```

A few tests depend on the native Rust extension or optional extras and fail without them. Compare against `main` if a failure looks unrelated to your change.

## Making changes

- **One change per pull request.** One fix, feature or refactor.
- **Add tests** for new code paths. Tests in `tests/` mirror the layout of `src/ultron/`.
- **Keep internal names.** The `ultron` package, CLI and `ULTRON_*` settings come from upstream; renaming them makes upstream updates hard to merge. Change user-visible text only.
- **New components** (engines, tools, agents, channels) register through the registries in `src/ultron/core/registry.py`. See the [development guide](docs/development/contributing.md).
- **Security-sensitive code** (`voice_id.py`, `voice_lock.py`, `phone_link.py`, `owner_lock.py`, the route guards in `server/ultron_brain.py`) must fail closed and needs tests for the refusal paths, not just the happy path.
- **Frontend changes** to the voice page should be checked in a browser, not only by the build.

## Commit messages

Use a one-line summary in plain words, under 72 characters where you can, and add detail in the body:

```
Hold risky actions for an Approve click or the PIN

- A spoken "yes" runs a held action only after a PIN unlock
- New /v1/ultron/approvals routes for the on-screen click
```

Reference issues in the body (`Fixes #42`).

## Pull requests

Fill in the [pull request template](.github/pull_request_template.md): what changed, why, and how you tested it. A reviewer looks for:

- the change does what the description says,
- tests cover it, including failure cases,
- nothing weakens the voice lock, the route guards or the `127.0.0.1`-only default,
- no secrets, personal data or new tracking.

Reviewers use [REVIEW.md](REVIEW.md) as their checklist.

## Code of conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By taking part, you agree to it.

## License

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE).
