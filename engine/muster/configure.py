"""muster configure: write standalone muster's settings by asking (docs/decisions/2026-12-02-muster-configure.md).

Standalone only. Under Hermes the Plugins hub edits the same keys from plugin.yaml's config_schema. questionary and
tomlkit are imported inside the functions that use them, so nothing else in muster loads them.
"""

import shutil
import subprocess
import sys
import time

from . import config

AGENTS = ("codex", "pi", "omp")  # the kinds model_tiers maps (claude uses the tier names as they are)
HOSTS = ("herdr", "orca", "herdr-core")


def tiers_of(entries, agent):
    """{tier: model} of the model_tiers entries that name agent (`codex:sonnet=gpt-6.1-terra`)."""
    found = {}
    for item in entries:
        name, _, model = item.partition("=")
        owner, colon, word = name.rpartition(":")
        if colon and owner.strip() == agent:
            found[word.strip()] = model.strip()
    return found


def with_tiers(entries, agent, models):
    """entries without agent's own, then agent's from models ({tier: model}; a blank model is left out), in TIERS
    order. Entries with no agent and other agents' entries stay where they were."""
    kept = [item for item in entries if item.partition("=")[0].rpartition(":")[0].strip() != agent]
    return kept + [f"{agent}:{tier}={models[tier]}" for tier in config.TIERS if models.get(tier)]


def apply(text, values):
    """text (a config.toml, "" for none) with each key of values set, its comments and line order kept."""
    import tomlkit

    doc = tomlkit.parse(text)
    for key, value in values.items():
        doc[key] = value
    return tomlkit.dumps(doc)


def problem(values, current):
    """config.require()'s refusal of the settings current (the file's) plus values would make, or None.
    config.settings is restored afterwards."""
    saved = dict(config.settings)
    try:
        config.settings.clear()
        config.settings.update({**config.DEFAULTS, **current, **values, "notify_topics": False})  # as load_file: no chat standalone
        config.require()
        return None
    except config.ConfigError as error:
        return str(error)
    finally:
        config.settings.clear()
        config.settings.update(saved)
