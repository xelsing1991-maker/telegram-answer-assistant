from __future__ import annotations

import json
import logging

from openai import OpenAI

from .models import AnswerTemplate, ClassificationResult


SYSTEM_PROMPT = """Ты классификатор обращений клиентов службы поддержки.

Твоя задача — выбрать самый подходящий локальный шаблон ответа из списка.

Правила:
- Не пиши ответ клиенту.
- Не придумывай новый шаблон.
- Выбирай только из переданных файлов.
- Если подходящего шаблона нет, верни no_match.
- Если файл есть в excluded_files, выбирать его запрещено.
- Учитывай смысл вопроса, а не только совпадение слов.
- Если уверенность низкая, верни no_match.
- Ответ верни строго JSON без markdown."""


class OpenAIClassifier:
    def __init__(self, client: OpenAI | None, model: str, confidence_threshold: float, logger: logging.Logger) -> None:
        self.client = client
        self.model = model
        self.confidence_threshold = confidence_threshold
        self.logger = logger

    def classify_question(
        self,
        question: str,
        templates: list[AnswerTemplate],
        excluded_files: list[str],
    ) -> ClassificationResult:
        if self.client is None:
            return ClassificationResult("no_match", None, 0.0, "OpenAI API key не найден")

        available = [template for template in templates if template.file_name not in excluded_files]
        if not available:
            return ClassificationResult("no_match", None, 0.0, "Больше нет доступных шаблонов")

        known_files = {template.file_name for template in available}
        prompt = self._build_user_prompt(question, available, excluded_files)

        for attempt in range(2):
            try:
                raw = self._request(prompt)
                result = self._parse_result(raw)
                if result.status != "match":
                    return ClassificationResult("no_match", None, 0.0, result.reason or "Нет подходящего шаблона")
                validated = self._validate_result(result, known_files, set(excluded_files))
                if validated.status == "match" or attempt == 1:
                    return validated
                self.logger.warning("OpenAI вернул некорректный файл, повтор классификации: %s", validated.reason)
            except Exception as exc:
                self.logger.exception("Ошибка OpenAI-классификации: %s", exc)
                if attempt == 1:
                    return ClassificationResult("no_match", None, 0.0, f"Ошибка OpenAI: {exc}")

        return ClassificationResult("no_match", None, 0.0, "Нет подходящего шаблона")

    def _request(self, prompt: str) -> str:
        response = self.client.responses.create(
            model=self.model,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )
        return (response.output_text or "").strip()

    def _parse_result(self, raw: str) -> ClassificationResult:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.removeprefix("json").strip()
        data = json.loads(cleaned)
        return ClassificationResult(
            status=str(data.get("status", "no_match")),
            file=data.get("file"),
            confidence=float(data.get("confidence", 0.0)),
            reason=str(data.get("reason", "")),
        )

    def _validate_result(
        self,
        result: ClassificationResult,
        known_files: set[str],
        excluded_files: set[str],
    ) -> ClassificationResult:
        if result.status != "match":
            return ClassificationResult("no_match", None, 0.0, result.reason or "Нет подходящего шаблона")
        if not result.file or result.file not in known_files:
            return ClassificationResult("no_match", None, 0.0, "OpenAI выбрал неизвестный файл")
        if result.file in excluded_files:
            return ClassificationResult("no_match", None, 0.0, "OpenAI выбрал исключенный файл")
        if result.confidence < self.confidence_threshold:
            return ClassificationResult("no_match", None, result.confidence, "Уверенность ниже порога")
        return result

    @staticmethod
    def _build_user_prompt(
        question: str,
        templates: list[AnswerTemplate],
        excluded_files: list[str],
    ) -> str:
        templates_json = json.dumps(
            [
                {
                    "file_name": template.file_name,
                    "title": template.title,
                    "keywords": template.keywords,
                    "short": template.short,
                }
                for template in templates
            ],
            ensure_ascii=False,
            indent=2,
        )
        excluded_json = json.dumps(excluded_files, ensure_ascii=False)
        return f"""Вопрос клиента:
{question}

Исключенные файлы:
{excluded_json}

Доступные шаблоны:
{templates_json}

Верни JSON строго в таком формате:

{{
  "status": "match",
  "file": "file_name.txt",
  "confidence": 0.92,
  "reason": "Коротко почему выбран этот шаблон"
}}

Или:

{{
  "status": "no_match",
  "file": null,
  "confidence": 0.0,
  "reason": "Нет подходящего шаблона"
}}"""
