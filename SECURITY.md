# Security policy

## Reporting a vulnerability

Please report security problems privately through a [GitHub security advisory](https://github.com/thisiskurubaran/OpenEDITH/security/advisories/new), or by email to <thisiskurubaran@gmail.com>. Don't open a public issue.

Include what you found, how to reproduce it and what an attacker could do with it. You'll get an acknowledgement, and a fix or a decision, as soon as it has been looked at.

## Supported versions

Only the latest `main` is supported. There are no release builds yet.

## Security model

Open EDITH runs on your own PC and acts on it, so the defaults are strict:

| Area | Default |
|---|---|
| Network | Servers bind to `127.0.0.1`. Off the PC, only a paired phone with its key is accepted |
| Who it obeys | The owner voice lock: a voice check that fails closed, a PIN fallback, and PIN-only control of the lock itself |
| Requests | Every assistant request needs a voice pass, a PIN unlock, the desktop app's local key, or the lock turned off |
| Risky actions | Email, power, file, app and risky click actions wait for an on-screen Approve click or the PIN |
| Web pages | A CSRF and DNS-rebinding guard on every assistant route (origin allow-list, local host only, JSON-only writes) |
| Data | Keys, one-time codes and card numbers are scrubbed before a cloud model sees them. Telemetry is off |
| Secrets on disk | The voiceprint, PIN hash and keys live in `~/.openjarvis/`, readable only by your user account |

Known gaps:

- Voice matching can be fooled by recordings or clones. The PIN and the Approve click are the real controls.
- Telegram is not behind the voice lock. Restrict it with the channel's allowed chat IDs.
- The general OpenJarvis chat API (`/v1/chat/completions`) does not yet require an API key.

The full review of the stack is in [SECURITY-ASSESSMENT.md](SECURITY-ASSESSMENT.md).
