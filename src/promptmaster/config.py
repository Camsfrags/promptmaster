"""Configuration: API key resolution and persistent storage paths.

Resolution order for ANTHROPIC_API_KEY:
1. Environment variable ANTHROPIC_API_KEY
2. ~/.promptmaster/config.toml -> [anthropic] api_key = "..."
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]


APP_NAME = "promptmaster"
DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 4096


def config_dir() -> Path:
    path = Path(user_config_dir(APP_NAME))
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    path = Path(user_data_dir(APP_NAME))
    path.mkdir(parents=True, exist_ok=True)
    return path


def history_dir() -> Path:
    path = data_dir() / "history"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_file() -> Path:
    return config_dir() / "config.toml"


def _load_toml_config() -> dict:
    cfg_path = config_file()
    if not cfg_path.exists():
        return {}
    try:
        with cfg_path.open("rb") as fp:
            return tomllib.load(fp)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def get_api_key() -> str | None:
    """Resolve API key: env var first, then config file."""
    env_key = os.environ.get("ANTHROPIC_API_KEY")
    if env_key:
        return env_key.strip()

    cfg = _load_toml_config()
    section = cfg.get("anthropic", {})
    file_key = section.get("api_key")
    if file_key and isinstance(file_key, str):
        return file_key.strip()

    return None


def get_model() -> str:
    """Allow overriding model via config; falls back to default."""
    cfg = _load_toml_config()
    section = cfg.get("anthropic", {})
    model = section.get("model")
    if model and isinstance(model, str):
        return model.strip()
    return DEFAULT_MODEL


def write_initial_config(api_key: str) -> Path:
    """Helper used by the `init` command to seed the config file."""
    cfg_path = config_file()
    content = (
        "# Prompt Master configuration\n"
        "# Generated automatically. The ANTHROPIC_API_KEY env var, if set, takes precedence.\n\n"
        "[anthropic]\n"
        f'api_key = "{api_key}"\n'
        f'model = "{DEFAULT_MODEL}"\n'
    )
    cfg_path.write_text(content, encoding="utf-8")
    try:
        cfg_path.chmod(0o600)
    except OSError:
        pass
    return cfg_path
