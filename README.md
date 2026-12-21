<div align="center">

<img src="assets/edith-logo.svg" alt="Open EDITH logo: ice-blue smart glasses on a dark tile" width="120">

# Open EDITH

A local-first voice assistant for your PC that answers only its owner.

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-3dc5ff)](LICENSE)
[![Python 3.11–3.13](https://img.shields.io/badge/python-3.11%20%E2%80%93%203.13-3dc5ff)](pyproject.toml)
[![Node 22+](https://img.shields.io/badge/node-22%2B-3dc5ff)](frontend/package.json)
[![Platform: Windows first](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20(server)-3dc5ff)](#platform-support)
[![Servers: 127.0.0.1 only](https://img.shields.io/badge/servers-127.0.0.1%20only-3dc5ff)](#security-and-privacy)

[Quick start](#quick-start) · [Configuration](#configuration) · [Voice lock](#owner-voice-lock) · [Development](#development) · [Credits](#credits)

</div>

---

## Overview

Open EDITH listens for a wake word, answers out loud and runs tasks on your PC: weather, reminders, Google Calendar, Gmail drafts, web search, memory and opening apps. Pilot mode lets it drive Windows apps and websites by voice.

It runs on your machine. The servers listen on `127.0.0.1` only, speech-to-text and the voiceprint stay local, and the brain can be a free cloud model or a local [Ollama](https://ollama.com) model.

Open EDITH is built by Kurubaran Anandhan on top of [Open Ultron](https://github.com/codeWithNitish01/OpenUltron) and [OpenJarvis](https://github.com/open-jarvis/OpenJarvis). Say **"Hey EDITH"** to wake it.

## Features

| | |
|---|---|
| **Voice assistant** | Offline wake word and speech-to-text, spoken replies, instant commands (time, volume, media, brightness) with no model call |
| **Tools** | Weather, web search, reminders, morning brief, Google Calendar, Gmail (read and draft), memory, files, clipboard, browser automation, screen reading with a local vision model |
| **Pilot mode** | Drives Windows apps and websites through UI Automation. Asks before anything that sends, deletes, buys or installs |
| **Owner voice lock** | Answers only the enrolled owner's voice, with a PIN fallback. See [below](#owner-voice-lock) |
| **Any model** | Free NVIDIA and OpenRouter models through OmniRoute, a local Ollama fallback, or Gemini, OpenAI, Claude, GLM, DeepSeek and any OpenAI-compatible API |
| **Interfaces** | Desktop orb and tray app (Windows), a browser HUD, the `edith` CLI and Telegram |

## Platform support

| Component | Windows 10/11 | macOS | Linux |
|---|:---:|:---:|:---:|
| Server, browser HUD, CLI | ✅ | ✅ | ✅ |
| Desktop orb, tray and wake-word ears | ✅ | ❌ | ❌ |
| Pilot mode | ✅ | ❌ | ❌ |

macOS and Linux support for the desktop app is on the [roadmap](#roadmap).

## Quick start

**Requirements:** [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.11–3.13, [Node.js](https://nodejs.org) 22+ and a microphone. [Ollama](https://ollama.com/download) is optional, for offline use.

**Install (macOS and Linux)**

```bash
curl -fsSL https://raw.githubusercontent.com/thisiskurubaran/OpenEDITH/main/scripts/install/install.sh | bash -s -- --no-ollama
```

This installs Open EDITH into `~/.openjarvis` and the `edith` command into `~/.local/bin`. Leave out `--no-ollama` to also install Ollama and a small local model. Set up a model (see [Configuration](#configuration)), then run `edith gui`. `edith-uninstall` removes the app **and** your data in `~/.openjarvis`.

**From source (for development)**

```bash
git clone https://github.com/thisiskurubaran/OpenEDITH.git
cd OpenEDITH
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser
npm --prefix frontend install
```

Set up a model (see [Configuration](#configuration)), then start it.

**Any OS: server and browser HUD**

```bash
uv run edith gui
```

Open <http://localhost:5173/edith>.

**Windows: desktop app with the orb and tray**

```powershell
.venv\Scripts\pythonw.exe -m ultron.ultron_desktop --open
```

Or double-click `Start Ultron.cmd`.

On first start, setup asks you to read four short sentences and choose a PIN. Then say **"Hey EDITH, what's the weather?"**

## Configuration

Settings live in `~/.openjarvis/` (on Windows, `C:\Users\<you>\.openjarvis\`), outside the repo. Set `OPENJARVIS_HOME` to use another folder.

### Model

The default brain is [OmniRoute](https://www.npmjs.com/package/omniroute), a local OpenAI-compatible router, with free models behind it:

1. Get a free key from [build.nvidia.com](https://build.nvidia.com) (starts with `nvapi-`) and, optionally, [openrouter.ai](https://openrouter.ai) (starts with `sk-or-`).
2. Install and start OmniRoute: `npm install -g omniroute && omniroute --no-open`.
3. In its dashboard at <http://127.0.0.1:20128>, add your providers and create a combo named `ultron-free`.
4. Put a fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env`, or the saved keys can't be read after a restart.

If OmniRoute can't be reached, Open EDITH falls back to Ollama (`ollama pull qwen3.5:2b`).

To call a provider directly instead, set it in the keys file:

```ini
EDITH_PROVIDER=gemini      # gemini, openai, claude, glm, deepseek, openrouter, nvidia or custom
GEMINI_API_KEY=your-key
```

`custom` takes `EDITH_API_KEY` and `EDITH_API_BASE` for any OpenAI-compatible API. `EDITH_BRAIN_MODEL` picks the model.

### Keys file

`~/.openjarvis/cloud-keys.env` is loaded at start and its values are never logged. Settings use `EDITH_` names; the older `ULTRON_` names still work, and the `EDITH_` one wins when both are set.

| Variable | Purpose |
|---|---|
| `NVIDIA_API_KEY`, `OPENROUTER_API_KEY` | Free cloud models |
| `EDITH_PROVIDER`, `EDITH_BRAIN_MODEL` | Call one provider directly |
| `EDITH_PILOT_MODEL`, `EDITH_VISION_MODEL` | Models for Pilot and screen reading |
| `OMNIROUTE_MODELS`, `OMNIROUTE_LOCAL_FALLBACK` | OmniRoute combo name and local fallback model |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Gmail read and draft (use an app password) |
| `GOOGLE_CALENDAR_ICS` | Your calendar's secret iCal address |
| `TELEGRAM_BOT_TOKEN` | Telegram bot |
| `EDITH_CREATOR`, `EDITH_HOME_CITY` | Your name (swapped in locally, never sent to a model) and city |
| `EDITH_STT_LANGUAGE`, `EDITH_REPLY_LANGUAGE`, `EDITH_VOICE`, `EDITH_DESKTOP_STT` | Another language: Whisper language, reply language, voice, Whisper model |

The command is `edith`; `ultron` still works as an alias. The `ultron` package, routes and settings names are kept from upstream so updates still merge cleanly.

## Owner voice lock

Open EDITH acts only for its owner, and it fails closed.

- Setup is required. It learns your voice from three sentences and saves it only if a fourth matches. Then you choose a PIN of 6 to 12 digits.
- Every spoken request is checked, including follow-ups and "yes" approvals. A stranger, a clip too short to judge, or a missing or broken model all mean no.
- Strangers get a polite refusal from the desktop app, at most once every 30 seconds, and only if they said the wake word. Speech without the wake word is ignored.
- Typed commands need your PIN, and so does the assistant API (`/v1/ultron/reply`). A correct PIN unlocks for 10 minutes. Five wrong tries lock the PIN out for 5 minutes.
- Risky actions need a click or your PIN. Sending email, power actions, moving or running files, closing apps and risky Pilot or browser clicks wait on an Approve card in the window. A spoken "yes" runs them only after you unlock with your PIN, because a voice can be recorded.
- The lock guards itself: replacing or resetting your voice and turning the lock off need the PIN, never just your voice.

The voiceprint and a salted hash of the PIN are stored in `~/.openjarvis/voiceid/`, readable only by your user account. Voice matching can be fooled by recordings or clones, so treat the PIN as the real key.

Not covered yet: Telegram (limit it with the channel's allowed chat IDs) and the general OpenJarvis chat API (`/v1/chat/completions`), which gets an API key requirement next.

## Security and privacy

- All servers bind to `127.0.0.1`. Upstream telemetry is switched off.
- The wake word, speech-to-text, voiceprint and screen reading stay on your PC.
- Requests go to the model you chose. API keys, one-time codes and card numbers are scrubbed first.
- Pilot sends the model the names of on-screen controls, and a picture of one window only when an icon has no name.
- Actions that send, post, delete or pay wait for your approval.

Full write-up: [SECURITY-ASSESSMENT.md](SECURITY-ASSESSMENT.md). Report vulnerabilities through a private security advisory, not a public issue.

## Development

```bash
uv sync --extra dev                  # Python dependencies and tools
uv run pytest tests/ -q              # Python tests
uv run ruff check src tests          # lint
uv run ruff format src tests         # format

npm --prefix frontend test           # frontend tests (Vitest)
npm --prefix frontend run build      # type-check and build
npm --prefix frontend run dev        # HUD dev server on :5173
```

### Layout

| Path | What's there |
|---|---|
| `src/ultron/server/` | FastAPI server; `ultron_brain.py` routes requests to tools and models |
| `src/ultron/ultron_desktop.py` | Windows desktop app: tray, orb, wake-word ears |
| `src/ultron/voice_id.py`, `voice_lock.py` | Speaker check, PIN and unlock sessions |
| `frontend/` | React and Vite HUD; `src/pages/UltronPage.tsx` is the voice page |
| `docs/` | OpenJarvis framework docs: agents, skills, presets, memory, evals |

The full OpenJarvis framework is available through the `edith` CLI: `uv run edith`, `uv run edith ask "…"`, `uv run edith doctor`. The framework docs use the older name, `ultron`, which still works.

### Troubleshooting

| Problem | Fix |
|---|---|
| The orb doesn't react to the wake word | Only one listener runs at a time: close the HUD mic. Check `~/.openjarvis/desktop.log` |
| "Network error" in the HUD | Use `http://localhost:5173`, not `127.0.0.1` |
| Empty replies from Nemotron | Leave `OMNIROUTE_REASONING` unset |
| Windows blocks `ultron.exe` | Run `.venv\Scripts\python.exe -m ultron.cli doctor` instead |

Logs: `~/.openjarvis/desktop.log` and `~/.openjarvis/server.log`.

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Roadmap

- [x] Pilot mode on Windows
- [x] Owner voice lock with PIN fallback
- [x] "Hey EDITH" wake word
- [ ] Shell tool off by default; API key required
- [ ] Desktop app and Pilot on macOS and Linux
- [ ] One-click Windows installer

## Credits

**Author:** Kurubaran Anandhan ([@thisiskurubaran](https://github.com/thisiskurubaran), <thisiskurubaran@gmail.com>)

Open EDITH is a modified fork of [Open Ultron](https://github.com/codeWithNitish01/OpenUltron) by Nitish, which builds on [OpenJarvis](https://github.com/open-jarvis/OpenJarvis). OpenJarvis was created by the [open-jarvis](https://github.com/open-jarvis) organization and developed at Stanford's [Hazy Research](https://hazyresearch.stanford.edu/) and [Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/).

**OpenJarvis authors:** Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal, Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart, Caia Costello, Chuan Li, Christopher Ré and Azalia Mirhoseini.

- OpenJarvis provides the framework: engines, agents, tools, memory, skills, connectors, channels, presets, evals, the learning loop, the Rust crates, the CLI and the base UI.
- Open Ultron added the voice assistant and Pilot: the desktop orb and tray, the wake word, the HUD, Pilot mode, the OmniRoute engine with local fallback, the assistant tools, Telegram voice notes and telemetry removal.
- Voice ID uses [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34 ([model](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM), CC BY 4.0). Pilot's one-command-per-line design was inspired by [Freefall](https://github.com/walidboulanouar/freefall) (MIT).

If you use the framework in research, please cite OpenJarvis:

```bibtex
@misc{saadfalcon2026openjarvispersonalaipersonal,
      title={OpenJarvis: Personal AI, On Personal Devices},
      author={Jon Saad-Falcon and Avanika Narayan and Robby Manihani and Tanvir Bhathal and Herumb Shandilya and Hakki Orhun Akengin and Gabriel Bo and Andrew Park and Matthew Hart and Caia Costello and Chuan Li and Christopher Ré and Azalia Mirhoseini},
      year={2026},
      eprint={2605.17172},
      archivePrefix={arXiv},
      primaryClass={cs.LG},
      url={https://arxiv.org/abs/2605.17172},
}
```

Open EDITH is an independent project and is not affiliated with or endorsed by the Open Ultron author, the OpenJarvis authors, OpenAI, NVIDIA, OpenRouter or OmniRoute.

## License

[Apache License 2.0](LICENSE). Attribution is in [NOTICE](NOTICE).
