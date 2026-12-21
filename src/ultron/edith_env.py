"""EDITH_* settings: the names to use for Open Edith's environment variables.

The code still reads the older ULTRON_* names, so each EDITH_<NAME> is copied
to ULTRON_<NAME>. When both are set, the EDITH_ one wins. Existing ULTRON_*
setups keep working. No values are logged.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping

NEW, OLD = "EDITH_", "ULTRON_"


def apply_edith_names(env: MutableMapping[str, str] | None = None) -> None:
    """Copy every EDITH_<NAME> in ``env`` (default: os.environ) to ULTRON_<NAME>."""
    env = os.environ if env is None else env
    for name, value in list(env.items()):
        if name.startswith(NEW) and len(name) > len(NEW):
            env[OLD + name[len(NEW) :]] = value
