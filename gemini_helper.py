import csv
import io
import json
import os
import re
import time
from typing import Callable, Optional

from google import genai
from google.genai import types
from gtts import gTTS

DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
]
MAX_DIRECT_FILE_MB = 20
MAX_DIRECT_FILE_BYTES = MAX_DIRECT_FILE_MB * 1024 * 1024

_CLIENT_CACHE: Optional[genai.Client] = None


class OperationCancelledError(Exception):
    """Raised when the user cancels an active command or analysis."""


def _check_cancelled(cancel_check: Optional[Callable[[], bool]]) -> None:
    if cancel_check is not None and cancel_check():
        raise OperationCancelledError("Operation cancelled by user.")


def _get_client() -> genai.Client:
    global _CLIENT_CACHE
    if _CLIENT_CACHE is not None:
        return _CLIENT_CACHE

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        try:
            import streamlit as st

            api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        except Exception:
            api_key = ""

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add GEMINI_API_KEY to your environment variables or .streamlit/secrets.toml."
        )
    _CLIENT_CACHE = genai.Client(api_key=api_key)
    return _CLIENT_CACHE


def _language_directive(preferred_lang: str) -> str:
    lang = (preferred_lang or "").strip()
    if not lang or lang.startswith("Auto-detect"):
        return "Match the user's language and script (Roman Urdu, Urdu, English, etc.). Keep answers clear and fast."
    return f"Reply in {lang}. Keep it clear and concise."


def extract_office_text(file_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower()

    if ext == ".docx":
        try:
            import docx

            doc = docx.Document(io.BytesIO(file_bytes))
            parts = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            text = "\n".join(parts).strip()
            if text:
                return text[:12000]
        except Exception:
            pass

    elif ext in (".xlsx", ".xls"):
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            lines = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                lines.append(f"[Sheet: {sheet_name}]")
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v).strip() for v in row if v is not None and str(v).strip() != ""]
                    if vals:
                        lines.append(" | ".join(vals))
            text = "\n".join(lines).strip()
            if text:
                return text[:12000]
        except Exception:
            pass

    elif ext in (".pptx", ".ppt"):
        try:
            from pptx import Presentation

            prs = Presentation(io.BytesIO(file_bytes))
            lines = []
            for idx, slide in enumerate(prs.slides, start=1):
                slide_texts = []
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False) and shape.text_frame:
                        t = shape.text_frame.text.strip()
                        if t:
                            slide_texts.append(t)
                    if getattr(shape, "has_table", False) and shape.table:
                        for row in shape.table.rows:
                            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                            if cells:
                                slide_texts.append(" | ".join(cells))
                if slide_texts:
                    lines.append(f"[Slide {idx}] " + " ; ".join(slide_texts))
            text = "\n".join(lines).strip()
            if text:
                return text[:12000]
        except Exception:
            pass

    elif ext == ".csv":
        try:
            decoded = file_bytes.decode("utf-8", errors="replace")
            reader = csv.reader(io.StringIO(decoded))
            lines = [" | ".join(c.strip() for c in r if c.strip()) for r in reader]
            text = "\n".join(x for x in lines if x).strip()
            if text:
                return text[:12000]
        except Exception:
            pass

    try:
        raw_str = file_bytes.decode("utf-8", errors="ignore")
        if ext in (".docx", ".pptx", ".xlsx"):
            xml_texts = re.findall(r"<[^>]+>([^<]+)</[^>]+>", raw_str)
            cleaned_xml = " ".join(t.strip() for t in xml_texts if t.strip())
            if cleaned_xml:
                return cleaned_xml[:12000]
        return raw_str[:12000]
    except Exception:
        return ""


def _generate_with_fallback(
    client: genai.Client,
    primary_model: str,
    contents,
    temperature: float = 0.25,
    max_output_tokens: int = 800,
    cancel_check: Optional[Callable[[], bool]] = None,
):
    _check_cancelled(cancel_check)
    cfg = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    models_to_try: list[str] = []
    for m in [primary_model] + FALLBACK_MODELS:
        m_clean = (m or "").strip()
        if m_clean and m_clean not in models_to_try:
            models_to_try.append(m_clean)

    last_err: Optional[Exception] = None
    for idx, model_name in enumerate(models_to_try):
        _check_cancelled(cancel_check)
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=cfg,
            )
            _check_cancelled(cancel_check)
            return resp
        except OperationCancelledError:
            raise
        except Exception as exc:
            last_err = exc
            err_str = str(exc).lower()
            if "1048576" in err_str or "token count exceeds" in err_str:
                raise ValueError(
                    f"File exceeds the allowed size/token limit. The file must be smaller than {MAX_DIRECT_FILE_MB} MB."
                ) from exc
            if idx == len(models_to_try) - 1:
                raise
            if "429" not in err_str and "quota" not in err_str and "not found" not in err_str:
                time.sleep(0.15)

    if last_err is not None:
        raise last_err
    raise RuntimeError("Gemini model call failed.")


def extract_topics_from_upload(
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    model_name: str = DEFAULT_MODEL,
    preferred_lang: str = "Auto-detect (Match User)",
    user_instruction: str = "",
    voice_bytes: Optional[bytes] = None,
    voice_mime_type: str = "audio/wav",
    cancel_check: Optional[Callable[[], bool]] = None,
) -> tuple[str, bool]:
    _check_cancelled(cancel_check)

    if len(file_bytes) > MAX_DIRECT_FILE_BYTES:
        actual_mb = round(len(file_bytes) / (1024 * 1024), 2)
        raise ValueError(
            f"Allowed size limit ({MAX_DIRECT_FILE_MB} MB) exceeded ({actual_mb} MB). The file must be smaller than {MAX_DIRECT_FILE_MB} MB."
        )

    client = _get_client()
    lang_rule = _language_directive(preferred_lang)
    ext = os.path.splitext(filename or "")[1].lower()
    is_office_or_text = ext in (".docx", ".xlsx", ".xls", ".pptx", ".ppt", ".csv", ".txt")

    parts = []
    extracted_doc_text = ""
    if is_office_or_text:
        extracted_doc_text = extract_office_text(file_bytes, filename)
        if not extracted_doc_text:
            raise ValueError(
                f"Could not extract text from {filename}. Please ensure the file is valid and readable."
            )
    else:
        parts.append(
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type or "application/octet-stream")
        )

    has_voice = bool(voice_bytes and len(voice_bytes) > 0)
    if has_voice and voice_bytes is not None:
        parts.append(
            types.Part.from_bytes(data=voice_bytes, mime_type=voice_mime_type or "audio/wav")
        )

    clean_text_cmd = (user_instruction or "").strip()
    has_any_cmd = bool(clean_text_cmd or has_voice)

    cmd_part = f"Instruction: {clean_text_cmd[:220]}." if clean_text_cmd else ""
    if has_voice:
        cmd_part = f"{cmd_part} Follow spoken voice command.".strip()

    content_section = f"\nContent:\n{extracted_doc_text[:8500]}" if extracted_doc_text else ""

    prompt = (
        f"Document: {filename}. {lang_rule} {cmd_part}\n"
        "List key topics with exam/study priority (High/Medium/Low) and answer any instruction concisely."
        f"{content_section}"
    )

    parts.append(prompt)
    response = _generate_with_fallback(
        client=client,
        primary_model=model_name,
        contents=parts,
        temperature=0.2,
        max_output_tokens=950,
        cancel_check=cancel_check,
    )
    _check_cancelled(cancel_check)
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise ValueError("Model returned an empty response. Please try again.")
    return text, has_any_cmd


def parse_topics_for_cpp(topics_context: str, model_name: str = DEFAULT_MODEL) -> list[dict]:
    client = _get_client()
    trimmed_ctx = (topics_context or "")[:2200]
    prompt = (
        "Extract main study topics with weight (3=High, 2=Medium, 1=Low).\n"
        'Return ONLY JSON array: [{"name": "...", "weight": 2}]\n\n'
        f"{trimmed_ctx}"
    )

    response = _generate_with_fallback(
        client=client,
        primary_model=model_name,
        contents=prompt,
        temperature=0.1,
        max_output_tokens=600,
    )
    raw = (getattr(response, "text", None) or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()

    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", raw)
        if not match:
            raise ValueError("Model could not return a valid topic JSON list.")
        items = json.loads(match.group(0))

    if not isinstance(items, list):
        raise ValueError("Model did not return a JSON list.")

    weight_text_map = {
        "high": 3,
        "h": 3,
        "3": 3,
        "medium": 2,
        "med": 2,
        "m": 2,
        "2": 2,
        "low": 1,
        "l": 1,
        "1": 1,
    }

    cleaned: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).replace("|", "/").replace("\n", " ").strip()
        raw_w = item.get("weight", 2)
        try:
            weight = int(raw_w)
        except (TypeError, ValueError):
            weight = weight_text_map.get(str(raw_w).strip().lower(), 2)
        weight = max(1, min(3, weight))
        if name:
            cleaned.append({"name": name, "weight": weight})

    if not cleaned:
        raise ValueError("No valid topics could be parsed.")

    return cleaned[:12]


def chat_within_topic(
    user_message: str,
    topics_context: str,
    chat_history: list[dict],
    task_title: str = "Current Material",
    model_name: str = DEFAULT_MODEL,
    preferred_lang: str = "Auto-detect (Match User)",
    cancel_check: Optional[Callable[[], bool]] = None,
) -> str:
    _check_cancelled(cancel_check)
    client = _get_client()
    lang_rule = _language_directive(preferred_lang)

    recent_turns = chat_history[-2:] if chat_history else []
    history_lines = []
    for turn in recent_turns:
        role = "U" if turn.get("role") == "user" else "AI"
        content = ((turn.get("content") or "").strip())[:180]
        if content:
            history_lines.append(f"{role}: {content}")
    history_block = " | ".join(history_lines) if history_lines else "None"

    trimmed_topics = (topics_context or "")[:1900]

    prompt = (
        f"Study Material Title: {task_title}. {lang_rule} Be direct, helpful, and structured.\n"
        f"Study Material Context:\n{trimmed_topics}\n\n"
        f"Recent Chat: {history_block}\n"
        f"User Query: {user_message}\n\n"
        "Instructions:\n"
        "1. If the user's query is related to the uploaded study material, its topics, or exam preparation, answer it thoroughly based on the context.\n"
        "2. If the user's query is NOT related to the uploaded study topic or exam preparation (off-topic / general chat), STILL provide a helpful, accurate answer tailored to what the user asked, and then at the very end add a polite closing note on a new line matching the user's language."
    )

    response = _generate_with_fallback(
        client=client,
        primary_model=model_name,
        contents=prompt,
        temperature=0.25,
        max_output_tokens=750,
        cancel_check=cancel_check,
    )
    _check_cancelled(cancel_check)
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise ValueError("Model returned an empty response. Please try again.")
    return text


def generate_mock_quiz(
    topics_context: str,
    num_questions: int = 5,
    model_name: str = DEFAULT_MODEL,
    preferred_lang: str = "Auto-detect (Match User)",
) -> str:
    client = _get_client()
    lang_rule = _language_directive(preferred_lang)
    q_count = max(3, min(10, int(num_questions)))
    trimmed_topics = (topics_context or "")[:2200]

    prompt = (
        f"Create a concise {q_count}-question quiz with an Answer Key at the end.\n"
        f"{lang_rule}\n\n{trimmed_topics}"
    )

    response = _generate_with_fallback(
        client=client,
        primary_model=model_name,
        contents=prompt,
        temperature=0.3,
        max_output_tokens=950,
    )
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise ValueError("Quiz generation returned an empty response. Please try again.")
    return text


def generate_voice_summary(
    readiness: int,
    ranked_rows: list[dict],
    output_audio_path: str,
    model_name: str = DEFAULT_MODEL,
    lang: str = "en",
) -> tuple[str, str]:
    client = _get_client()
    tts_lang = "ur" if (lang or "").lower().startswith("ur") else "en"
    lang_label = "Urdu" if tts_lang == "ur" else "English"

    top_summary = ", ".join(
        f"{r.get('Topic')} ({r.get('Study Mins')}m)"
        for r in ranked_rows[:4]
    )

    prompt = (
        f"Write 3 short sentences in {lang_label} (plain text only). "
        f"Readiness {readiness}%. Focus on: {top_summary}."
    )

    response = _generate_with_fallback(
        client=client,
        primary_model=model_name,
        contents=prompt,
        temperature=0.25,
        max_output_tokens=200,
    )
    script = (getattr(response, "text", None) or "").strip()
    script = re.sub(r"[*_`#>-]+", " ", script)
    script = re.sub(r"\s+", " ", script).strip()

    if not script:
        script = f"Your readiness is {readiness} percent. Start with top priority topics first."

    tts = gTTS(text=script, lang=tts_lang)
    tts.save(output_audio_path)
    return script, output_audio_path