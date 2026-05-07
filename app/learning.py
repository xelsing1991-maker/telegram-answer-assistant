from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from .normalizer import normalize_local


SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def save_learned_template(
    answers_dir: Path,
    title: str,
    keywords: str,
    short: str,
    text: str,
    source_question: str,
    logger: logging.Logger,
) -> Path:
    answers_dir.mkdir(parents=True, exist_ok=True)
    clean_title = normalize_local(title, 120).strip() or "Новый ответ"
    clean_short = normalize_local(short, 500).strip() or clean_title
    clean_keywords = normalize_local(keywords, 500).strip()
    clean_text = normalize_local(text, 10000).strip()
    clean_question = normalize_local(source_question, 2000).strip()

    if not clean_text:
        raise ValueError("Полный ответ не может быть пустым")

    stem_source = transliterate_to_ascii(clean_title.lower())
    stem = SAFE_NAME_RE.sub("_", stem_source).strip("_") or "learned_answer"
    file_path = answers_dir / f"learned_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{stem[:40]}.txt"

    content = (
        f"TITLE: {clean_title}\n"
        f"KEYWORDS: {clean_keywords}\n"
        f"SHORT: {clean_short}\n\n"
        f"SOURCE_QUESTION: {clean_question}\n\n"
        "TEXT:\n"
        f"{clean_text}\n"
    )
    file_path.write_text(content, encoding="utf-8")
    logger.info("Сохранен обучающий шаблон: %s", file_path.name)
    return file_path


def transliterate_to_ascii(text: str) -> str:
    table = {
        "а": "a",
        "б": "b",
        "в": "v",
        "г": "g",
        "д": "d",
        "е": "e",
        "ё": "e",
        "ж": "zh",
        "з": "z",
        "и": "i",
        "й": "y",
        "к": "k",
        "л": "l",
        "м": "m",
        "н": "n",
        "о": "o",
        "п": "p",
        "р": "r",
        "с": "s",
        "т": "t",
        "у": "u",
        "ф": "f",
        "х": "h",
        "ц": "c",
        "ч": "ch",
        "ш": "sh",
        "щ": "sch",
        "ъ": "",
        "ы": "y",
        "ь": "",
        "э": "e",
        "ю": "yu",
        "я": "ya",
    }
    return "".join(table.get(char, char) for char in text)
