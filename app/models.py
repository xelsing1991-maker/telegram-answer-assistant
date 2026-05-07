from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AnswerTemplate:
    file_name: str
    title: str
    keywords: list[str]
    short: str
    text: str


@dataclass
class ClassificationResult:
    status: str
    file: str | None
    confidence: float
    reason: str
