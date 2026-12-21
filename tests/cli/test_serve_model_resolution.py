"""Tests for API server model selection."""

from __future__ import annotations

from ultron.cli.serve import _resolve_server_model
from ultron.core.config import UltronConfig


class _FakeEngine:
    def __init__(self, models: list[str]) -> None:
        self._models = models

    def list_models(self) -> list[str]:
        return self._models


def test_server_model_falls_back_to_reachable_ollama_model() -> None:
    cfg = UltronConfig()
    cfg.server.model = "mlx-community/Qwen2.5-7B-Instruct-4bit"
    cfg.intelligence.default_model = "mlx-community/Qwen2.5-7B-Instruct-4bit"
    cfg.intelligence.fallback_model = "qwen3.5:9b"

    model = _resolve_server_model(
        None,
        config=cfg,
        engine_name="multi",
        engine=_FakeEngine(["qwen3.5:9b"]),
        all_models={"multi": ["qwen3.5:9b"]},
    )

    assert model == "qwen3.5:9b"


def test_server_model_prefers_reachable_configured_model() -> None:
    cfg = UltronConfig()
    cfg.server.model = "mlx-community/Qwen2.5-7B-Instruct-4bit"
    cfg.intelligence.default_model = "qwen3.5:9b"
    cfg.intelligence.fallback_model = "qwen3.5:9b"

    model = _resolve_server_model(
        None,
        config=cfg,
        engine_name="multi",
        engine=_FakeEngine(["mlx-community/Qwen2.5-7B-Instruct-4bit", "qwen3.5:9b"]),
        all_models={"multi": ["mlx-community/Qwen2.5-7B-Instruct-4bit"]},
    )

    assert model == "mlx-community/Qwen2.5-7B-Instruct-4bit"


def test_server_model_keeps_explicit_cli_model() -> None:
    cfg = UltronConfig()
    cfg.server.model = "configured-model"
    cfg.intelligence.fallback_model = "fallback-model"

    model = _resolve_server_model(
        "explicit-model",
        config=cfg,
        engine_name="multi",
        engine=_FakeEngine(["fallback-model"]),
        all_models={"multi": ["fallback-model"]},
    )

    assert model == "explicit-model"


NVIDIA_LIST = [
    "bigcode/starcoder2-15b",
    "fastino/gliner2-pii",
    "google/gemma-3-12b-it",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
]


def _unconfigured() -> UltronConfig:
    cfg = UltronConfig()
    cfg.server.model = ""
    cfg.intelligence.default_model = ""
    cfg.intelligence.fallback_model = ""
    return cfg


def test_unconfigured_server_uses_the_voice_assistants_model(monkeypatch) -> None:
    monkeypatch.setenv("ULTRON_PROVIDER", "nvidia")
    monkeypatch.delenv("ULTRON_BRAIN_MODEL", raising=False)

    model = _resolve_server_model(
        None,
        config=_unconfigured(),
        engine_name="nim",
        engine=_FakeEngine(NVIDIA_LIST),
        all_models={},
    )

    assert model == "nvidia/nemotron-3.5-lightning-30b-a3b"


def test_unconfigured_server_skips_models_that_cannot_chat(monkeypatch) -> None:
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    monkeypatch.delenv("ULTRON_BRAIN_MODEL", raising=False)

    model = _resolve_server_model(
        None,
        config=_unconfigured(),
        engine_name="nim",
        engine=_FakeEngine(NVIDIA_LIST),
        all_models={},
    )

    assert model == "google/gemma-3-12b-it"
