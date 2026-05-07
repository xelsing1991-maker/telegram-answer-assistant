from __future__ import annotations

import logging
from pathlib import Path

from .models import AnswerTemplate


def load_answer_templates(answers_dir: Path, logger: logging.Logger) -> list[AnswerTemplate]:
    templates: list[AnswerTemplate] = []
    if not answers_dir.exists():
        logger.error("Папка answers отсутствует: %s", answers_dir)
        return templates

    for path in sorted(answers_dir.glob("*.txt")):
        try:
            template = _parse_template_file(path)
        except Exception as exc:
            logger.exception("Ошибка чтения шаблона %s: %s", path.name, exc)
            continue

        if not template.text.strip():
            logger.error("Шаблон %s пропущен: пустой TEXT", path.name)
            continue
        templates.append(template)

    logger.info("Загружено шаблонов: %s", len(templates))
    return templates


def _parse_template_file(path: Path) -> AnswerTemplate:
    content = path.read_text(encoding="utf-8-sig")
    fields = {"TITLE": "", "KEYWORDS": "", "SHORT": "", "TEXT": ""}
    current_field: str | None = None
    text_lines: list[str] = []

    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        upper = line.upper()
        matched = False
        for field in fields:
            prefix = f"{field}:"
            if upper.startswith(prefix):
                current_field = field
                value = line[len(prefix) :].strip()
                if field == "TEXT":
                    text_lines = [value] if value else []
                else:
                    fields[field] = value
                matched = True
                break

        if matched:
            continue

        if current_field == "TEXT":
            text_lines.append(line)

    title = fields["TITLE"].strip() or path.stem
    keywords = [item.strip() for item in fields["KEYWORDS"].split(",") if item.strip()]
    short = fields["SHORT"].strip()
    text = "\n".join(text_lines).strip()

    return AnswerTemplate(
        file_name=path.name,
        title=title,
        keywords=keywords,
        short=short,
        text=text,
    )
