from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import messagebox

import customtkinter as ctk
import pyperclip

from .models import AnswerTemplate, ClassificationResult


@dataclass
class MatchViewModel:
    original_question: str
    normalized_question: str
    template: AnswerTemplate | None
    result: ClassificationResult
    excluded_files: list[str]


class AssistantGUI:
    def __init__(
        self,
        always_on_top: bool,
        logger: logging.Logger,
        find_answer_callback: Callable[[str, list[str]], MatchViewModel],
        on_answer_copied: Callable[[str], None],
        save_template_callback: Callable[[str, str, str, str, str], str],
    ) -> None:
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self.root = ctk.CTk()
        self.root.title("Telegram Answer Assistant")
        self.root.geometry("460x230")
        self.root.minsize(420, 220)
        self.root.attributes("-topmost", always_on_top)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.always_on_top = always_on_top
        self.logger = logger
        self.find_answer_callback = find_answer_callback
        self.on_answer_copied = on_answer_copied
        self.save_template_callback = save_template_callback
        self._queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._current_window: ctk.CTkToplevel | None = None

        self._build_main_window()
        self.root.after(100, self._process_queue)

    def run(self) -> None:
        self.root.mainloop()

    def close(self) -> None:
        self.logger.info("Завершение приложения")
        self.root.destroy()

    def submit_clipboard_text(self, text: str) -> None:
        threading.Thread(target=self._find_worker, args=(text, []), daemon=True).start()

    def _find_worker(self, text: str, excluded_files: list[str]) -> None:
        view_model = self.find_answer_callback(text, excluded_files)
        self._queue.put(("show_result", view_model))

    def _build_main_window(self) -> None:
        frame = ctk.CTkFrame(self.root)
        frame.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(frame, text="Telegram Answer Assistant", font=ctk.CTkFont(size=18, weight="bold")).pack(
            pady=(6, 8)
        )
        ctk.CTkLabel(
            frame,
            text="Приложение работает в фоне и анализирует новый текст в буфере обмена.",
            wraplength=390,
        ).pack()

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(pady=(18, 0))
        ctk.CTkButton(buttons, text="Ручной поиск", command=self._open_manual_search, width=160).pack(
            side="left", padx=6
        )
        ctk.CTkButton(buttons, text="Свернуть", command=self.root.iconify, width=120).pack(side="left", padx=6)

    def _process_queue(self) -> None:
        try:
            while True:
                event, payload = self._queue.get_nowait()
                if event == "show_result":
                    self._show_result(payload)  # type: ignore[arg-type]
        except queue.Empty:
            pass
        self.root.after(100, self._process_queue)

    def _show_result(self, view_model: MatchViewModel) -> None:
        if self._current_window and self._current_window.winfo_exists():
            self._current_window.destroy()

        if view_model.template is None or view_model.result.status != "match":
            self._show_no_match(view_model)
            return

        win = ctk.CTkToplevel(self.root)
        self._current_window = win
        win.title("Ответ подобран")
        win.geometry("920x780")
        win.minsize(760, 620)
        win.attributes("-topmost", self.always_on_top)
        win.bind("<Escape>", lambda _event: win.destroy())
        win.bind("<Control-Return>", lambda _event: self._copy_answer(win, view_model, close_after=True))
        self._center_window(win, 920, 780)

        outer = ctk.CTkFrame(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(outer, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        header.grid_columnconfigure(0, weight=1)

        confidence = round(view_model.result.confidence * 100)
        ctk.CTkLabel(header, text="✅ Ответ подобран", font=ctk.CTkFont(size=22, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkLabel(
            header,
            text=f"Уверенность: {confidence}%  |  Файл: {view_model.template.file_name}",
            font=ctk.CTkFont(size=13),
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        content = ctk.CTkScrollableFrame(outer)
        content.grid(row=1, column=0, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)

        self._add_text_block(content, "Вопрос клиента", view_model.original_question, 90)
        self._add_text_block(content, "Нормализовано", view_model.normalized_question, 80)
        self._add_readonly_line(content, "Шаблон", view_model.template.title)
        self._add_text_block(content, "Короткий ответ", view_model.template.short, 75)
        self._add_text_block(content, "Причина выбора", view_model.result.reason, 65)

        ctk.CTkLabel(
            content,
            text="Полный ответ клиенту",
            anchor="w",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=content.grid_size()[1], column=0, sticky="ew", pady=(12, 4))

        answer_box = ctk.CTkTextbox(content, height=260, wrap="word", font=ctk.CTkFont(size=14))
        answer_box.grid(row=content.grid_size()[1], column=0, sticky="ew", pady=(0, 8))
        answer_box.insert("1.0", view_model.template.text)
        answer_box.configure(state="disabled")

        bottom = ctk.CTkFrame(outer)
        bottom.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        bottom.grid_columnconfigure(3, weight=1)

        status_label = ctk.CTkLabel(bottom, text="Ctrl+Enter: скопировать и закрыть", anchor="w")
        status_label.grid(row=1, column=0, columnspan=5, sticky="ew", padx=8, pady=(4, 6))

        ctk.CTkButton(
            bottom,
            text="✅ Скопировать и закрыть",
            width=190,
            command=lambda: self._copy_answer(win, view_model, close_after=True),
        ).grid(row=0, column=0, padx=6, pady=(8, 2), sticky="w")
        ctk.CTkButton(
            bottom,
            text="📋 Только скопировать",
            width=170,
            command=lambda: self._copy_answer(win, view_model, close_after=False, status_label=status_label),
        ).grid(row=0, column=1, padx=6, pady=(8, 2), sticky="w")
        ctk.CTkButton(
            bottom,
            text="❌ Не то",
            width=110,
            command=lambda: self._reject_answer(win, view_model),
        ).grid(row=0, column=2, padx=6, pady=(8, 2), sticky="w")
        ctk.CTkButton(
            bottom,
            text="✍ Обучить",
            width=110,
            command=lambda: self._open_learning_window(view_model),
        ).grid(row=0, column=3, padx=6, pady=(8, 2), sticky="e")
        ctk.CTkButton(bottom, text="Отмена", width=100, command=win.destroy).grid(
            row=0, column=4, padx=6, pady=(8, 2), sticky="e"
        )

        win.focus_force()

    def _show_no_match(self, view_model: MatchViewModel) -> None:
        win = ctk.CTkToplevel(self.root)
        self._current_window = win
        win.title("Ответ не найден")
        win.geometry("540x260")
        win.minsize(500, 240)
        win.attributes("-topmost", self.always_on_top)
        self._center_window(win, 540, 260)

        frame = ctk.CTkFrame(win)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(frame, text="Ответ не найден", font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(
            frame,
            text=f"Добавьте новый шаблон в папку answers или обучите систему прямо сейчас.\n\nПричина: {view_model.result.reason}",
            wraplength=480,
            justify="left",
        ).pack(anchor="w", pady=12)

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(buttons, text="✍ Обучить", command=lambda: self._open_learning_window(view_model)).pack(
            side="left", padx=4
        )
        ctk.CTkButton(buttons, text="Закрыть", command=win.destroy).pack(side="right", padx=4)

    def _add_readonly_line(self, parent: ctk.CTkScrollableFrame, title: str, text: str) -> None:
        row = parent.grid_size()[1]
        ctk.CTkLabel(parent, text=title, anchor="w", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=row, column=0, sticky="ew", pady=(8, 2)
        )
        ctk.CTkLabel(parent, text=text or "", anchor="w", justify="left", wraplength=820).grid(
            row=row + 1, column=0, sticky="ew"
        )

    def _add_text_block(self, parent: ctk.CTkFrame | ctk.CTkScrollableFrame, title: str, text: str, height: int) -> None:
        row = parent.grid_size()[1]
        ctk.CTkLabel(parent, text=title, anchor="w", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=row, column=0, sticky="ew", pady=(8, 2)
        )
        textbox = ctk.CTkTextbox(parent, height=height, wrap="word")
        textbox.grid(row=row + 1, column=0, sticky="ew", pady=(0, 4))
        textbox.insert("1.0", text or "")
        textbox.configure(state="disabled")

    def _copy_answer(
        self,
        win: ctk.CTkToplevel,
        view_model: MatchViewModel,
        close_after: bool,
        status_label: ctk.CTkLabel | None = None,
    ) -> None:
        if view_model.template is None:
            return
        pyperclip.copy(view_model.template.text)
        self.on_answer_copied(view_model.template.text)
        self.logger.info("Ответ скопирован, файл: %s", view_model.template.file_name)
        if close_after:
            win.destroy()
        elif status_label is not None:
            status_label.configure(text="Ответ скопирован. Теперь вставьте его клиенту через Ctrl+V.")

    def _reject_answer(self, win: ctk.CTkToplevel, view_model: MatchViewModel) -> None:
        if view_model.template is None:
            win.destroy()
            return
        excluded = [*view_model.excluded_files, view_model.template.file_name]
        self.logger.info("Нажатие Не то, excluded_files: %s", excluded)
        win.destroy()
        threading.Thread(target=self._find_worker, args=(view_model.original_question, excluded), daemon=True).start()

    def _open_manual_search(self) -> None:
        win = ctk.CTkToplevel(self.root)
        win.title("Ручной поиск")
        win.geometry("620x440")
        win.minsize(520, 360)
        win.attributes("-topmost", self.always_on_top)
        self._center_window(win, 620, 440)

        frame = ctk.CTkFrame(win)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(frame, text="Вопрос клиента", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        textbox = ctk.CTkTextbox(frame, height=280, wrap="word")
        textbox.pack(fill="both", expand=True, pady=(6, 12))

        def search() -> None:
            text = textbox.get("1.0", "end").strip()
            if text:
                win.destroy()
                self.submit_clipboard_text(text)

        ctk.CTkButton(frame, text="Найти ответ", command=search).pack(anchor="e")
        textbox.focus_force()

    def _open_learning_window(self, view_model: MatchViewModel) -> None:
        win = ctk.CTkToplevel(self.root)
        win.title("Обучить ответу")
        win.geometry("720x780")
        win.minsize(640, 620)
        win.attributes("-topmost", self.always_on_top)
        self._center_window(win, 720, 780)

        frame = ctk.CTkFrame(win)
        frame.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(frame, text="Новый локальный шаблон", font=ctk.CTkFont(size=18, weight="bold")).pack(
            anchor="w"
        )
        self._add_text_block(frame, "Вопрос клиента", view_model.original_question, 80)

        title_entry = ctk.CTkEntry(frame, placeholder_text="TITLE: короткое название")
        title_entry.pack(fill="x", pady=(10, 4))
        keywords_entry = ctk.CTkEntry(frame, placeholder_text="KEYWORDS: слова и фразы через запятую")
        keywords_entry.pack(fill="x", pady=4)
        short_entry = ctk.CTkEntry(frame, placeholder_text="SHORT: короткое описание")
        short_entry.pack(fill="x", pady=4)

        ctk.CTkLabel(
            frame,
            text="TEXT: полный ответ клиенту",
            anchor="w",
            font=ctk.CTkFont(weight="bold"),
        ).pack(fill="x", pady=(10, 0))
        text_box = ctk.CTkTextbox(frame, height=320, wrap="word")
        text_box.pack(fill="both", expand=True, pady=(4, 10))

        status_label = ctk.CTkLabel(frame, text="", anchor="w", wraplength=650)
        status_label.pack(fill="x")

        def save() -> None:
            try:
                file_name = self.save_template_callback(
                    title_entry.get(),
                    keywords_entry.get(),
                    short_entry.get(),
                    text_box.get("1.0", "end").strip(),
                    view_model.original_question,
                )
            except Exception as exc:
                status_label.configure(text=f"Ошибка: {exc}")
                self.logger.exception("Ошибка обучения: %s", exc)
                return
            status_label.configure(text=f"Шаблон сохранен: {file_name}")
            messagebox.showinfo("Готово", f"Шаблон сохранен: {file_name}")
            win.destroy()
            self.submit_clipboard_text(view_model.original_question)

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(fill="x", pady=(8, 0))
        ctk.CTkButton(buttons, text="Сохранить и найти снова", command=save).pack(side="left", padx=4)
        ctk.CTkButton(buttons, text="Отмена", command=win.destroy).pack(side="right", padx=4)
        title_entry.focus_force()

    def _center_window(self, win: ctk.CTkToplevel, width: int, height: int) -> None:
        win.update_idletasks()
        x = (win.winfo_screenwidth() - width) // 2
        y = (win.winfo_screenheight() - height) // 2
        win.geometry(f"{width}x{height}+{x}+{y}")
