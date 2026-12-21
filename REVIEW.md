# Pull request review checklist

For reviewers of Open Edith pull requests, people or AI. Open Edith is a local-first voice assistant built on the OpenJarvis framework: Python (FastAPI), Rust (PyO3) and TypeScript (React).

## Check

1. **Relevance.** The pull request does something useful: a fix, a feature, docs, tests or performance. Flag empty, generated-without-substance or off-topic changes.
2. **Completeness.** The code does what the title and description claim, fully, not stubbed.
3. **Correctness.** Logic errors and edge cases, especially:
   - PyO3 boundaries: type conversions, error propagation, the GIL.
   - Async code: missing `await`, unclosed resources, blocking calls in async paths.
   - Registry pattern: new engines, tools, agents and channels register in `src/ultron/core/registry.py`.
   - Events: new lifecycle events go through `EventBus` in `src/ultron/core/events.py`.
4. **Tests.** New code paths have tests in `tests/`, mirroring `src/`. Security code has tests for the refusal paths.
5. **Security.**
   - No secrets, personal data or new tracking.
   - Input is validated at boundaries (user input, external APIs).
   - Nothing weakens the owner voice lock (`voice_id.py`, `voice_lock.py`), the route guards (`_check`, `_require_owner`), approvals for risky actions, or the `127.0.0.1`-only default.
   - Anything that can't decide must fail closed.

## Don't comment on

- Formatting or style (Ruff handles it).
- Code outside the diff.
- Naming preferences.
- Missing docstrings on code the pull request didn't touch.

## Output

- Inline comments on the lines that need action.
- One summary: what the pull request does, whether it achieves it, and anything blocking.
- Severity on each comment: `blocking` (fix before merge), `suggestion` (consider it) or `nit` (optional).
