"""Persistence layer for generated prompts."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import config


def save_prompt(
    *,
    task_description: str,
    generated_prompt: str,
    rationale: str | None,
    sample_inputs: dict[str, str] | None,
    sample_output: str | None,
) -> Path:
    """Persist a generated prompt to ~/.local/share/promptmaster/history/<timestamp>.json."""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    payload = {
        "timestamp": timestamp,
        "task_description": task_description,
        "generated_prompt": generated_prompt,
        "rationale": rationale,
        "sample_inputs": sample_inputs or {},
        "sample_output": sample_output,
    }
    target = config.history_dir() / f"{timestamp}.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def list_history(limit: int = 20) -> list[Path]:
    """Return most-recent history files first."""
    files = sorted(config.history_dir().glob("*.json"), reverse=True)
    return files[:limit]
