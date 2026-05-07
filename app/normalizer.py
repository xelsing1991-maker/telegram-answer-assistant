from __future__ import annotations

import logging
import re

from openai import OpenAI


CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SPACES_RE = re.compile(r"[ \t]+")
NEWLINES_RE = re.compile(r"\n{3,}")


def normalize_local(text: str, max_chars: int) -> str:
    normalized = CONTROL_CHARS_RE.sub("", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = SPACES_RE.sub(" ", normalized)
    normalized = "\n".join(line.strip() for line in normalized.split("\n"))
    normalized = NEWLINES_RE.sub("\n\n", normalized)
    return normalized.strip()[:max_chars]


def normalize_question(
    question: str,
    client: OpenAI | None,
    model: str,
    max_chars: int,
    use_openai: bool,
    logger: logging.Logger,
) -> str:
    local = normalize_local(question, max_chars)
    if not use_openai or client is None or not local:
        return local

    try:
        response = client.responses.create(
            model=model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Ты нормализатор обращений клиентов. Исправь очевидные опечатки, "
                        "сделай вопрос понятным, не добавляй новых фактов, не придумывай "
                        "контекст. Верни только нормализованный текст без markdown."
                    ),
                },
                {"role": "user", "content": local},
            ],
            temperature=0,
        )
        normalized = (response.output_text or "").strip()
        if normalized:
            return normalize_local(normalized, max_chars)
    except Exception as exc:
        logger.exception("Ошибка OpenAI-нормализации: %s", exc)

    return local
