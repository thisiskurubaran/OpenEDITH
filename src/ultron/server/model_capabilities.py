"""Model capability helpers shared by server model-selection routes."""

_EMBEDDING_MODEL_PREFIXES = (
    "all-minilm",
    "bge-",
    "bge_",
    "e5-",
    "e5_",
    "gte-",
    "gte_",
    "jina-embeddings",
    "nomic-bert",
    "sentence-transformers",
)


def is_embed_only_model(model_name: str) -> bool:
    """Return whether a model identifier denotes a non-chat embedder.

    Ollama does not expose capabilities through its model-list response, so
    model selection needs a conservative name-based guard.  Most embedding
    models contain ``embed``; the explicit prefixes cover common families
    such as MiniLM, BGE, E5, and GTE whose names do not.
    """
    name = (model_name or "").strip().lower()
    leaf = name.rsplit("/", 1)[-1].split(":", 1)[0]
    return (
        "embed" in leaf
        or "minilm" in leaf
        or leaf.startswith(_EMBEDDING_MODEL_PREFIXES)
    )


# Models a provider lists that its chat endpoint does not serve: code
# completion (StarCoder), guard and safety classifiers, retrievers, rerankers,
# detectors and the like. NVIDIA lists all of these next to its chat models.
_NON_CHAT_MARKERS = (
    "starcoder",
    "gliner",
    "nvclip",
    "nemoguard",
    "safety-guard",
    "retriever",
    "rerank",
    "detector",
    "calibration",
    "decider",
)


def cannot_chat(model_name: str) -> bool:
    """Return whether a model is known not to answer chat requests."""
    leaf = (model_name or "").strip().lower().rsplit("/", 1)[-1]
    return is_embed_only_model(model_name) or any(m in leaf for m in _NON_CHAT_MARKERS)


__all__ = ["cannot_chat", "is_embed_only_model"]
