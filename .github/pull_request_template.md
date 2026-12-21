## What changed

<!-- What this pull request does, and why. Link the issue: Fixes #123 -->

## How it was tested

<!-- Tests added, and any manual checks (for the voice page: checked in a browser?) -->

## Checklist

- [ ] `uv run pytest tests/ -q` passes (or failures are unrelated and noted above)
- [ ] `uv run ruff check src/ tests/` and `uv run ruff format --check src/ tests/` pass
- [ ] `npm --prefix frontend test` and `npm --prefix frontend run build` pass (frontend changes)
- [ ] New code paths have tests, including refusal paths for security code
- [ ] Nothing weakens the voice lock, route guards, risky-action approvals or the `127.0.0.1` default
- [ ] No secrets, personal data or new tracking
- [ ] Docs updated if behaviour changed
