"""JSON settings interface for standalone Home."""

import json
import re
import sys
import tomllib

from . import config, configure


class Stale(ValueError):
    pass


def read(path):
    exists = path.exists()
    text = path.read_text() if exists else ""
    current = tomllib.loads(text)
    current.pop("board", None)
    unknown = set(current) - set(config.DEFAULTS)
    if unknown:
        raise ValueError(f"unknown settings {sorted(unknown)}")
    check_types(current)
    config.validate_assistant(current)
    return text, exists, current


def check_types(values):
    for key, value in values.items():
        if key not in config.DEFAULTS:
            raise ValueError(f"unknown setting {key}")
        if type(value) is not type(config.DEFAULTS[key]):
            raise ValueError(f"{key} has the wrong type")
        if isinstance(value, list) and key != "auto_approvers" and not all(type(v) is str for v in value):
            raise ValueError(f"{key} has the wrong type")
        if isinstance(value, str) and "\x00" in value:
            raise ValueError(f"{key} contains a null character")
        if isinstance(value, list) and any(isinstance(v, str) and "\x00" in v for v in value):
            raise ValueError(f"{key} contains a null character")


def validate(values):
    check_types(values)
    for entry in values.get("auto_approvers", []):
        if not isinstance(entry, dict) or not isinstance(entry.get("repos"), list) or not all(
                type(repo) is str for repo in entry["repos"]):
            raise ValueError("auto_approvers has invalid entries")
        if any("\x00" in str(value) for value in entry.values()):
            raise ValueError("auto_approvers contains a null character")
    for item in values.get("model_names", []):
        name, _, model = item.partition("=")
        model = model.strip()
        if name.split(":", 1)[0].strip() in ("pi", "omp") and ("/" not in model or model.startswith("/") or model.endswith("/")):
            raise ValueError("pi and omp models need provider/model")
    for key in ("role_prepare_domains", "role_agent_domains"):
        for domain in values.get(key, []):
            if not all(re.fullmatch(r"[A-Za-z0-9*](?:[A-Za-z0-9*-]*[A-Za-z0-9*])?", label)
                       and len(label) <= 63 for label in domain.split(".")) or len(domain) > 253:
                raise ValueError(f"{key} contains an invalid domain")
    repos = values.get("repos", [])
    slugs = [item.split("=", 1)[0].split("@", 1)[0].lower() for item in repos]
    if len(slugs) != len(set(slugs)):
        raise ValueError("repos names the same repo twice")
    why = configure.problem(values, {})
    if why:
        if why.startswith(("muster: live_check ", "muster: role_prepare ")):
            raise ValueError("invalid live_check or role_prepare entry")
        raise ValueError(why)


def result(text, exists, current):
    values = {**config.DEFAULTS, **current}
    saved = dict(config.settings)
    try:
        config.settings.clear()
        config.settings.update(values)
        repos = [{"slug": slug, "path": str(path.absolute()), "base": base}
                 for slug, (path, _, base) in config.repos().items()]
    finally:
        config.settings.clear()
        config.settings.update(saved)
    user = configure.gh_user() if not exists else None
    return {"version": configure.version(text, exists), "values": values, "exists": exists,
            "repos": repos, "user": {"login": user[0], "id": user[1]} if user else None}


def main():
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict):
            raise ValueError("request must be an object")
        path = config.home() / "config.toml"
        text, exists, current = read(path)
        if request:
            if set(request) - {"version", "values", "check", "verify_assistant"} or not isinstance(request.get("values"), dict):
                raise ValueError("expected version, values, and optional check or verify_assistant")
            for flag in ("check", "verify_assistant"):
                if flag in request and type(request[flag]) is not bool:
                    raise ValueError(f"{flag} must be a boolean")
            if request.get("version") != configure.version(text, exists):
                raise Stale("settings changed since they were read")
            values = request["values"]
            merged = {**config.DEFAULTS, **current, **values}
            validate(merged)
            if merged["assistant_enabled"] and (request.get("verify_assistant") or not current.get("assistant_enabled")
                    or merged["assistant_model"] != current.get("assistant_model")):
                configure.verify_assistant(merged["assistant_model"])
            if request.get("check"):
                after, after_exists, _ = read(path)
                if configure.version(after, after_exists) != configure.version(text, exists):
                    raise Stale("settings changed since they were read")
            else:
                new = configure.apply(text, values)
                try:
                    configure.save(path, text, exists, new)
                except ValueError as error:
                    raise Stale(str(error)) from error
                text, exists, current = read(path)
        print(json.dumps(result(text, exists, current)))
        return 0
    except (ValueError, OSError, UnicodeError, tomllib.TOMLDecodeError, config.ConfigError) as error:
        print(json.dumps({"error": str(error), **({"stale": True} if isinstance(error, Stale) else {})}))
        return 1
