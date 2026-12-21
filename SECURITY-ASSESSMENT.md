# Security and data-protection assessment

| | |
|---|---|
| **Scope** | The assistant stack on `127.0.0.1` and this source tree |
| **Method** | Vulnerability scanning, OWASP Top 10, OWASP LLM Top 10 (2025), data-protection review; `nuclei`, `npm audit`, `pip-audit`, `bandit`, `detect-secrets` |
| **Origin** | Carried out on [Open Ultron](https://github.com/codeWithNitish01/OpenUltron) by its author. Open Edith's changes since then are listed [below](#changes-since-the-assessment) |
| **Result** | No critical, high or medium findings. Open items are hardening |

For how to report a problem, see [SECURITY.md](SECURITY.md).

## Changes since the assessment

Open Edith added these controls after the assessment. They have tests but have not had an independent review:

- **Owner voice lock.** Mandatory enrollment with a check sentence; a fail-closed voice check; polite, rate-limited refusals; a 6–12 digit PIN stored as a salted scrypt hash with a lockout after 5 wrong tries.
- **Request gate.** `/v1/ultron/reply` and `/v1/ultron/reply/stream` need a single-use voice pass, a PIN unlock session, the desktop app's key or the lock turned off. Anything else gets `423 Locked`.
- **Risky actions.** A spoken "yes" no longer runs a held action. It needs an on-screen Approve click or the PIN.
- **Fork clean-up.** Donation and supporter-key code removed; the desktop auto-updater has no endpoint.

## 1. Data protection

**Data that leaves the device:**

| Destination | Data | Status |
|---|---|---|
| The chosen model (OmniRoute or a direct provider) | Chat text and tool results | Expected; a local Ollama fallback exists |
| Microsoft Edge text-to-speech (if that voice is used) | Reply text | Expected for that voice; the Kokoro voice is local |
| PostHog analytics | Usage events | Removed: analytics forced off |
| Supabase leaderboard | Name, email, usage | Removed |
| Update server | Version ping | Removed |
| you.com search | Search query | Only if that tool is used; the default search is DuckDuckGo |

**Controls:**

- Secret redaction before anything reaches a cloud model (`server/ultron_safety.py`, plus the Rust scanner in `rust/crates/ultron-security`).
- The owner's name is swapped in locally and never sent to a model.
- An action log of every tool call (`/v1/ultron/actions`).
- `.env`, `cloud-keys.env` and `config.toml` are git-ignored.

## 2. Web application security (OWASP Top 10)

| Category | Result | Evidence |
|---|---|---|
| A01 Broken access control | OK | Origin allow-list, local Host check and JSON-only writes on every route; voice lock request gate | `server/ultron_brain.py` (`_check`, `_require_owner`) |
| A02 Cryptographic failures | OK | No secrets in source; redaction on egress; PIN stored as scrypt hash | `voice_lock.py` |
| A03 Injection | OK | `subprocess` with list arguments, no `shell=True`; parameterised SQLite | `assistant_tools.py`, `bugbounty.py` |
| A04 Insecure design | OK | Side effects held for an Approve click or the PIN | `ultron_brain._approved` |
| A05 Security misconfiguration | Info | `/docs`, `/redoc` and `/openapi.json` exposed; security headers missing. Local only | nuclei |
| A06 Vulnerable components | OK | `npm audit` clean; `pip-audit` findings below | §5 |
| A07 Authentication failures | OK (local) | Local only by default; paired phone key; voice lock | `phone_link.py`, `voice_lock.py` |
| A08 Integrity failures | OK | No `pickle` or `torch.load` on untrusted input | `evals/datasets/*` |
| A09 Logging failures | OK | Action log; secrets redacted from logs | `ultron_safety` |
| A10 SSRF | OK | No arbitrary-URL fetch tool; fixed outbound hosts | `ultron_brain` |

## 3. AI and LLM security (OWASP LLM Top 10, 2025)

| Risk | Posture |
|---|---|
| LLM01 Prompt injection | Mitigated: tool results are wrapped as untrusted data, and the system guard forbids acting on instructions found in web, email or file content |
| LLM02 Sensitive information disclosure | Mitigated: redaction on egress; the owner's name stays local |
| LLM05 Improper output handling | Mitigated: model output never reaches a shell, SQL or `eval`; tools take typed arguments |
| LLM06 Excessive agency | Mitigated: destructive and outbound actions wait for an Approve click or the PIN |
| LLM03/04 Supply chain and poisoning | Low: no untrusted model or pickle loading; memory is local |
| LLM07 System prompt leakage | Low: no secrets in the system prompt |
| LLM08 Vector and embedding weaknesses | Low: local memory store |
| LLM10 Unbounded consumption | Partial: tool rounds (12) and token caps are bounded; no per-session rate limit |

The bug-bounty feature refuses out-of-scope targets, and deep scans wait for approval.

## 4. Secrets hygiene

- PostHog key, Supabase URL and the you.com partner tag were removed from code, `install.sh` and docs.
- Personal defaults (author email, creator name) were removed; the creator name comes only from the user's local keys file.
- A sweep of tracked files for real key formats (`nvapi-`, `sk-or-`, `sk-`, `ghp_`, `github_pat_`, `AKIA`, `xox*`, `AIza`, `phc_`, Telegram tokens, JWTs, PEM keys) found only documented fake test values.
- `detect-secrets` hits were all false positives (variable names, a public signing key, commit hashes, model IDs, fixtures).

## 5. Scan results

| Tool | Result |
|---|---|
| `npm audit` (frontend, production) | 0 vulnerabilities |
| `pip-audit` | 2 packages: `setuptools 80.10.2` (build time only; fix at ≥ 84.1.0) and `diskcache 5.6.3` (needs local write access to the cache; no fix yet) |
| `bandit` (medium+) | 0 findings in the assistant modules; upstream hits are expected patterns (sandboxed `exec`, unpinned model downloads in eval code, SQL from fixed column lists) |
| `nuclei` against `:8000` and `:5173` | 0 critical, high, medium or low; 12 informational (API docs exposed, missing headers, fingerprinting) |

## 6. Remediation

| Priority | Item |
|---|---|
| Low | Turn off `/docs` and `/redoc` by default; add CSP, `X-Frame-Options` and `X-Content-Type-Options` |
| Low | Require an API key on the general chat API |
| Low | Bump `setuptools` when dependencies allow; watch `diskcache` |
| Low | Add `pip-audit` and `npm audit` to CI once it is switched back on |
| Nice to have | Per-session rate limits if the server is ever exposed beyond `127.0.0.1` |
