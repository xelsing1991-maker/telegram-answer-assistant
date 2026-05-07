from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from app.answer_loader import load_answer_templates
from app.clipboard_watcher import ClipboardWatcher
from app.config import load_config
from app.gui import AssistantGUI, MatchViewModel
from app.learning import save_learned_template
from app.logger import setup_logger
from app.models import AnswerTemplate, ClassificationResult
from app.normalizer import normalize_question
from app.openai_classifier import OpenAIClassifier


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    load_dotenv(project_dir / ".env")
    config = load_config(project_dir / "config.json")
    logger = setup_logger(config.logs_dir, config.debug)
    logger.info("Старт приложения")
    logger.info("Конфиг загружен")

    if not config.openai_api_key:
        logger.error("OpenAI API key не найден")

    client = OpenAI(api_key=config.openai_api_key) if config.openai_api_key else None
    templates = load_answer_templates(config.answers_dir, logger)
    classifier = OpenAIClassifier(client, config.openai_model, config.confidence_threshold, logger)

    watcher: ClipboardWatcher | None = None

    def reload_templates() -> list[AnswerTemplate]:
        return load_answer_templates(config.answers_dir, logger)

    def find_answer(question: str, excluded_files: list[str]) -> MatchViewModel:
        current_templates = reload_templates()
        if not config.openai_api_key:
            return MatchViewModel(
                question,
                question,
                None,
                ClassificationResult("no_match", None, 0.0, "OpenAI API key не найден. Укажите OPENAI_API_KEY."),
                excluded_files,
            )
        if not current_templates:
            return MatchViewModel(
                question,
                question,
                None,
                ClassificationResult("no_match", None, 0.0, "Нет загруженных шаблонов"),
                excluded_files,
            )

        normalized = normalize_question(
            question,
            client,
            config.openai_model,
            config.max_question_chars,
            config.normalize_with_openai,
            logger,
        )
        logger.info("Нормализованный вопрос: %s", normalized)
        result = classifier.classify_question(normalized, current_templates, excluded_files)
        logger.info(
            "Результат классификации: file=%s confidence=%s reason=%s",
            result.file,
            result.confidence,
            result.reason,
        )
        template = next((item for item in current_templates if item.file_name == result.file), None)
        return MatchViewModel(question, normalized, template, result, excluded_files)

    gui = AssistantGUI(
        always_on_top=config.window_always_on_top,
        logger=logger,
        find_answer_callback=find_answer,
        on_answer_copied=lambda text: watcher.ignore_next_text(text) if watcher else None,
        save_template_callback=lambda title, keywords, short, text, question: save_learned_template(
            config.answers_dir,
            title,
            keywords,
            short,
            text,
            question,
            logger,
        ).name,
    )

    watcher = ClipboardWatcher(
        interval_ms=config.clipboard_check_interval_ms,
        min_chars=config.ignore_text_less_than_chars,
        on_text=gui.submit_clipboard_text,
        logger=logger,
    )
    watcher.start()

    try:
        gui.run()
    finally:
        watcher.stop()
        logger.info("Завершение приложения")
    return 0


if __name__ == "__main__":
    sys.exit(main())
