---
title: Open Edith
description: A local-first voice assistant for your PC that answers only its owner
search:
  boost: 2
hide:
  - navigation
---

# Open Edith

<p class="hero-tagline">
A local-first voice assistant for your PC that answers only its owner.
</p>

Open Edith listens for a wake word, answers out loud and runs tasks on your PC. The servers listen on `127.0.0.1` only, the voiceprint stays on your machine, and the brain can be a free cloud model or a local [Ollama](https://ollama.com) model.

It is built by Kurubaran Anandhan on top of [Open Ultron](https://github.com/codeWithNitish01/OpenUltron) and the [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) framework. Most of these docs describe that framework, which Open Edith uses unchanged: engines, agents, tools, memory and learning.

<div class="grid cards" markdown>

-   **Voice assistant**

    ---

    Install, set up the owner voice lock and say the wake word.

    [:octicons-arrow-right-24: Quick start](https://github.com/thisiskurubaran/OpenEDITH#quick-start)

-   **Framework**

    ---

    Install the framework, pick an engine and run your first query.

    [:octicons-arrow-right-24: Getting started](getting-started/installation.md)

-   **Security**

    ---

    The voice lock, the PIN, risky-action approvals and how to report a problem.

    [:octicons-arrow-right-24: Security policy](https://github.com/thisiskurubaran/OpenEDITH/blob/main/SECURITY.md)

</div>

---

## Get started

=== "Voice assistant"

    ```bash
    git clone https://github.com/thisiskurubaran/OpenEDITH.git
    cd OpenEDITH
    uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser
    npm --prefix frontend install
    uv run edith gui
    ```

    Open <http://localhost:5173/ultron>. Setup asks you to read four short sentences and choose a PIN. See the [README](https://github.com/thisiskurubaran/OpenEDITH#quick-start) for model setup and the Windows desktop app.

=== "Browser chat"

    ```bash
    git clone https://github.com/thisiskurubaran/OpenEDITH.git
    cd OpenEDITH
    ./scripts/quickstart.sh
    ```

    This installs dependencies, starts Ollama with a small local model, starts the backend and frontend, and opens `http://localhost:5173`.

=== "Python SDK"

    ```python
    from ultron import Ultron

    j = Ultron()                              # auto-detect engine
    response = j.ask("Explain quicksort.")
    print(response)
    ```

    For usage stats, model info and tool results, use `ask_full()`:

    ```python
    result = j.ask_full(
        "What is 2 + 2?",
        agent="orchestrator",
        tools=["calculator"],
    )
    print(result["content"])       # "4"
    print(result["tool_results"])  # [{tool_name: "calculator", ...}]
    ```

=== "CLI"

    ```bash
    edith ask "What is the capital of France?"

    edith ask --agent orchestrator --tools calculator "What is 137 * 42?"

    edith serve --port 8000

    edith memory index ./docs/
    edith memory search "configuration options"
    ```

The command is `edith`. The rest of these docs use its older name, `ultron`, which still works. The Python package is still `ultron`, so upstream updates merge cleanly.

---

## Framework: five primitives

The framework is built around five composable layers. Each has a clean interface and can be swapped independently.

1. **Intelligence** — Pick a model, or let the framework pick one for your hardware. Manages the full catalog of local models across providers.
2. **Engine** — The inference runtime: [Ollama](https://ollama.com), [vLLM](https://github.com/vllm-project/vllm), [SGLang](https://github.com/sgl-project/sglang), [llama.cpp](https://github.com/ggerganov/llama.cpp), cloud APIs, and more. Auto-detects your hardware and recommends the best fit.
3. **Agents** — Multi-step reasoning with tool use. Eight built-in agent types from simple chat to orchestrated workflows.
4. **Tools & Memory** — Web search, calculator, file I/O, code interpreter, retrieval, persistent local state, and any external MCP server.
5. **Learning** — Your AI gets better over time. Every interaction generates traces that drive automatic improvements to model weights, prompts, and agent behavior.

---

## Key Features

<div class="grid cards" markdown>

-   **10+ Engine Backends**

    ---

    [Ollama](https://ollama.com), [vLLM](https://github.com/vllm-project/vllm), [SGLang](https://github.com/sgl-project/sglang), [llama.cpp](https://github.com/ggerganov/llama.cpp), [MLX](https://github.com/ml-explore/mlx), [Exo](https://github.com/exo-explore/exo), [LiteLLM](https://github.com/BerriAI/litellm), cloud (OpenAI/Anthropic/Google), and more. Same `InferenceEngine` interface, swap freely.

-   **Automated Workflows**

    ---

    Cron-based agents that monitor, summarize, and act. Code review, email triage, research digests — running 24/7 on your hardware.

-   **Hardware-Aware**

    ---

    Auto-detects GPU vendor, model, and VRAM. Recommends the optimal engine for your hardware.

-   **Offline-First**

    ---

    All core functionality works without a network connection. Cloud APIs are optional extras.

-   **OpenAI-Compatible API**

    ---

    `ultron serve` starts a FastAPI server with SSE streaming. Drop-in replacement for OpenAI clients.

-   **Energy & Cost Tracking**

    ---

    Built-in telemetry for GPU power draw, token costs, and latency. See exactly what each query costs in watts and dollars.

</div>

---

## Documentation

<div class="grid cards" markdown>

-   **[Getting Started](getting-started/installation.md)**

    ---

    Install the framework, configure your first engine, and run your first query.

-   **[User Guide](user-guide/cli.md)**

    ---

    CLI, Python SDK, and guides for [Morning Digest](user-guide/morning-digest.md), [Deep Research](user-guide/deep-research.md), [Code Assistant](user-guide/code-assistant.md), [Scheduled Monitor](user-guide/scheduled-monitor.md), [Simple Chat](user-guide/chat-simple.md), [Evaluations](user-guide/evaluations.md), agents, memory, tools, and telemetry.

-   **[Architecture](architecture/overview.md)**

    ---

    Five-primitive design, registry pattern, query flow, and cross-cutting learning.

-   **[API Reference](api-reference/ultron/index.md)**

    ---

    Auto-generated reference for every module.

-   **[Deployment](deployment/docker.md)**

    ---

    Docker, systemd, launchd. GPU-accelerated container images.

-   **[Development](development/contributing.md)**

    ---

    Contributing guide, extension patterns, roadmap, and changelog.

</div>

## Research and credits

The OpenJarvis framework is part of [Intelligence Per Watt](https://www.intelligence-per-watt.ai/), a research initiative studying the efficiency of on-device AI systems. Developed at [Hazy Research](https://hazyresearch.stanford.edu/) and the [Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/) at [Stanford SAIL](https://ai.stanford.edu/).

Read the [blog post](https://openjarvis.stanford.edu/) for the full research motivation, architecture details, and experimental results.

## Citation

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

## OpenJarvis sponsors

The OpenJarvis framework is supported by:

<p>
  <a href="https://www.laude.org/">Laude Institute</a> &bull;
  <a href="https://datascience.stanford.edu/marlowe">Stanford Marlowe</a> &bull;
  <a href="https://cloud.google.com/">Google Cloud Platform</a> &bull;
  <a href="https://lambda.ai/">Lambda Labs</a> &bull;
  <a href="https://ollama.com/">Ollama</a> &bull;
  <a href="https://research.ibm.com/">IBM Research</a> &bull;
  <a href="https://hai.stanford.edu/">Stanford HAI</a>
</p>

