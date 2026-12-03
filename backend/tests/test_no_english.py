"""Scan customer- and studio-facing texts for typical English words.

Frontend: string literals and JSX text in frontend/src/**/*.ts(x).
Backend: app/texts.py, the prompts, the Markdown summary and the chips.

Only "visible-looking" text is checked: JSX text, string literals with a
space, or literals starting with a capital letter. Single lowercase tokens
("error", "idle", "voice") are code identifiers, not UI text. Tokens with
-, :, /, ., _ or brackets are CSS classes, URLs, keys or identifiers.
"""

from __future__ import annotations

import re
from pathlib import Path

from app import texts
from app.agents import prompts
from app.models.schemas import BookedAppointment, CollectedData
from app.services.markdown import generate_markdown_summary

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"

ENGLISH_WORDS = {
    "the", "your", "you", "please", "submit", "book", "booking", "booked",
    "appointment", "loading", "error", "click", "tap", "select", "request",
    "confirm", "cancel", "skip", "back", "send", "speak", "write", "thinking",
    "consultation", "kitchen", "connection", "conversation", "unreachable",
    "failed", "and", "with", "for", "not", "is", "are", "here", "now", "new",
    "again", "sorry", "welcome", "thank", "free", "summary", "of", "to",
    "progress", "off", "on", "reconnect", "close", "details", "style", "space",
}

# Justified exceptions (word → reason). Keep this list short.
ALLOWED: dict[str, str] = {}

# Per backend text: English JSON field names the LLM must return verbatim
# (current_topic values are CollectedData keys, read by code).
ALLOWED_IN = {
    "EXTRACTION_SYSTEM_PROMPT": {"appointment", "summary"},
}

_SKIP_TOKEN = re.compile(r"[-:/._\[\]=<>{}()$@#%&|\\]")
_STRING_LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`')
_JSX_TEXT = re.compile(r">([^<>{}]*[A-Za-z][^<>{}]*)<")


def _english_hits(text: str, allowed: set[str] | frozenset[str] = frozenset()) -> list[str]:
    hits = []
    for raw in text.split():
        if _SKIP_TOKEN.search(raw):
            continue
        word = re.sub(r"[^A-Za-zÄÖÜäöüß]", "", raw).lower()
        if word in ENGLISH_WORDS and word not in ALLOWED and word not in allowed:
            hits.append(word)
    return hits


def _visible(literal: str) -> bool:
    stripped = literal.strip()
    return bool(stripped) and (" " in stripped or stripped[:1].isupper())


def _frontend_candidates() -> list[tuple[str, int, str]]:
    found = []
    for path in sorted(FRONTEND_SRC.rglob("*.ts*")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.strip()
            if code.startswith(("import ", "//", "*", "/*")) or "console." in code:
                continue
            code = code.split(" // ")[0]
            for m in _STRING_LITERAL.finditer(code):
                literal = next(g for g in m.groups() if g is not None)
                if _visible(literal):
                    found.append((str(path.relative_to(FRONTEND_SRC)), lineno, literal))
            for m in _JSX_TEXT.finditer(code):
                found.append((str(path.relative_to(FRONTEND_SRC)), lineno, m.group(1)))
    # JSX text on its own line (between tags spanning several lines)
    for path in sorted(FRONTEND_SRC.rglob("*.tsx")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.strip()
            if (
                code
                and not code.startswith(("<", "{", "}", "//", "*", "/*", "import", "export", "return", "const", "let", "if", "?", ":", ")", "(", "&&", "||"))
                and not re.search(r"[=;(){}<>]", code)
                # a lone identifier like `thinking,` is a destructured prop
                and not re.fullmatch(r"[A-Za-z_]+,?", code)
                and re.search(r"[A-Za-z]{3,}", code)
            ):
                found.append((str(path.relative_to(FRONTEND_SRC)), lineno, code))
    return found


def test_frontend_has_no_english_ui_text():
    problems = [
        f"{path}:{lineno}: {text!r} → {hits}"
        for path, lineno, text in _frontend_candidates()
        if (hits := _english_hits(text))
    ]
    assert not problems, "English UI text found:\n" + "\n".join(problems)


def _backend_texts() -> dict[str, str]:
    values: dict[str, str] = {
        name: value
        for name, value in vars(texts).items()
        if isinstance(value, str) and not name.startswith("_")
    }
    values["booking_confirmation"] = texts.booking_confirmation("Donnerstag, 6. August um 9 Uhr", "a@b.de")
    values["rebook_failed"] = texts.rebook_failed("a@b.de")
    values["rebook_done"] = texts.rebook_done("a@b.de")
    for name in (
        "CONVERSATION_SYSTEM_PROMPT",
        "NUDGE_INSTRUCTION",
        "EXTRACTION_SYSTEM_PROMPT",
        "SUMMARY_SYSTEM_PROMPT",
        "SUMMARY_JSON_INSTRUCTION",
    ):
        values[name] = getattr(prompts, name)
    for key, cfg in prompts.TOPIC_DETECTION_MAP.items():
        values[f"topic:{key}"] = " ".join(
            [cfg["topic"]] + [o["label"] + " " + o["value"] for o in cfg["options"]]
        )
    values["markdown"] = generate_markdown_summary(
        CollectedData(
            name="Erika Muster",
            booking=BookedAppointment(uid="x", start="2026-08-06T07:00:00Z", display="Donnerstag, 6. August um 9 Uhr"),
        ),
        conversation_summary="Kurzfassung.",
        open_questions=None,
        recommended_topics=None,
        auto_submitted=True,
    )
    return values


def test_backend_texts_have_no_english():
    problems = [
        f"{name}: {sorted(set(hits))}"
        for name, value in _backend_texts().items()
        if (hits := _english_hits(value, ALLOWED_IN.get(name, frozenset())))
    ]
    assert not problems, "English text in backend:\n" + "\n".join(problems)


def test_scanner_catches_english():
    assert _english_hits("Please book your appointment") == ["please", "book", "your", "appointment"]
    assert _english_hits("Bitte buchen Sie Ihren Termin") == []
    assert _english_hits("select-none text-stone-500") == []
