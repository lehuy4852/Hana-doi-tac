"""HANA_* environment variables work as the owner reads them on screen.

The code reads its settings from JAVIS_* names (hundreds of places, and old installs set them). Screens and help text
say HANA_*, the product name, so every HANA_X with a value is copied into JAVIS_X. HANA_X wins when both are set: the
Docker image presets some JAVIS_* defaults (JAVIS_CODEX_SANDBOX=off), and the help text tells the owner to set HANA_X.
Without any HANA_X nothing changes, so existing installs keep working.
"""
import os
import re


def apply(env=None) -> list:
    """Copy every HANA_X that has a value into JAVIS_X. Returns the JAVIS_ names it set."""
    env = os.environ if env is None else env
    filled = []
    for name in list(env):
        if not name.startswith("HANA_") or not str(env.get(name) or "").strip():
            continue
        target = "JAVIS_" + name[len("HANA_"):]
        env[target] = env[name]
        filled.append(target)
        if re.search(r"PASSWORD|SECRET|TOKEN|KEY", name):
            env.pop(name, None)   # one copy of a secret, under the name every scrubber already knows
    return filled
