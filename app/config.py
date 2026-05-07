from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class AppConfig:
    openai_api_key: str
    openai_model: str
    answers_dir: Path
    logs_dir: Path
    confidence_threshold: float
    clipboard_check_interval_ms: int
    normalize_with_openai: bool
    max_question_chars: int
    ignore_text_less_than_chars: int
    window_always_on_top: bool
    debug: bool
    hotkey_enabled: bool
    hotkey: str


DEFAULT_CONFIG: dict[str, Any] = {
    "openai_api_key": "",
    "openai_model": "gpt-4.1-mini",
    "answers_dir": "answers",
    "logs_dir": "logs",
    "confidence_threshold": 0.65,
    "clipboard_check_interval_ms": 600,
    "normalize_with_openai": True,
    "max_question_chars": 2000,
    "ignore_text_less_than_chars": 4,
    "window_always_on_top": True,
    "debug": True,
    "hotkey_enabled": False,
    "hotkey": "ctrl+shift+a",
}


def load_config(config_path: str | Path = "config.json") -> AppConfig:
    base_dir = Path(config_path).resolve().parent
    raw = DEFAULT_CONFIG.copy()

    path = Path(config_path)
    if path.exists():
        with path.open("r", encoding="utf-8") as file:
            loaded = json.load(file)
            if isinstance(loaded, dict):
                raw.update(loaded)

    api_key = os.getenv("OPENAI_API_KEY") or str(raw.get("openai_api_key", "")).strip()
    answers_dir = Path(raw["answers_dir"])
    logs_dir = Path(raw["logs_dir"])
    if not answers_dir.is_absolute():
        answers_dir = base_dir / answers_dir
    if not logs_dir.is_absolute():
        logs_dir = base_dir / logs_dir

    return AppConfig(
        openai_api_key=api_key,
        openai_model=str(raw["openai_model"]),
        answers_dir=answers_dir,
        logs_dir=logs_dir,
        confidence_threshold=float(raw["confidence_threshold"]),
        clipboard_check_interval_ms=int(raw["clipboard_check_interval_ms"]),
        normalize_with_openai=bool(raw["normalize_with_openai"]),
        max_question_chars=int(raw["max_question_chars"]),
        ignore_text_less_than_chars=int(raw["ignore_text_less_than_chars"]),
        window_always_on_top=bool(raw["window_always_on_top"]),
        debug=bool(raw["debug"]),
        hotkey_enabled=bool(raw["hotkey_enabled"]),
        hotkey=str(raw["hotkey"]),
    )
