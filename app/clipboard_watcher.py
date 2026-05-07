from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import pyperclip


class ClipboardWatcher:
    def __init__(
        self,
        interval_ms: int,
        min_chars: int,
        on_text: Callable[[str], None],
        logger: logging.Logger,
    ) -> None:
        self.interval = max(interval_ms, 100) / 1000
        self.min_chars = min_chars
        self.on_text = on_text
        self.logger = logger
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_text = ""
        self._ignored_text: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="ClipboardWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=1)

    def ignore_next_text(self, text: str) -> None:
        self._ignored_text = text
        self._last_text = text

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                text = pyperclip.paste()
            except Exception as exc:
                self.logger.warning("Ошибка доступа к буферу обмена: %s", exc)
                time.sleep(self.interval)
                continue

            if not isinstance(text, str):
                time.sleep(self.interval)
                continue

            stripped = text.strip()
            if not stripped or len(stripped) < self.min_chars:
                time.sleep(self.interval)
                continue
            if stripped == self._last_text:
                time.sleep(self.interval)
                continue
            if self._ignored_text and stripped == self._ignored_text.strip():
                self.logger.info("Пропущен текст, скопированный приложением")
                self._last_text = stripped
                self._ignored_text = None
                time.sleep(self.interval)
                continue

            self._last_text = stripped
            self.logger.info("Новый текст из буфера: %s", stripped[:300])
            self.on_text(stripped)
            time.sleep(self.interval)
