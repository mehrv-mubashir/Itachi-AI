import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
import html
import io
import json
import os
import re
import subprocess
import time
import uuid

from gtts import gTTS
import streamlit as st

from gemini_helper import (
    DEFAULT_MODEL,
    chat_within_topic,
    extract_topics_from_upload,
    generate_mock_quiz,
    generate_voice_summary,
    parse_topics_for_cpp,
)

# ───────────────────────── Paths & Constants ─────────────────────────
BASE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(BASE, "itachi_logo.jpg")
TASKS_FILE = os.path.join(BASE, "saved_tasks.json")
SETTINGS_FILE = os.path.join(BASE, "user_settings.json")
ACCOUNT_FILE = os.path.join(BASE, "user_account.json")
ENGINE_EXE = os.path.join(BASE, "engine.exe")
ENGINE_IN = os.path.join(BASE, "engine_input.txt")
ENGINE_OUT = os.path.join(BASE, "engine_output.txt")
AUDIO_OUT = os.path.join(BASE, "revision_plan.mp3")

MAX_ALLOWED_FILE_MB = 20

SUPPORTED_UPLOAD_TYPES = [
    "pdf",
    "docx",
    "xlsx",
    "xls",
    "pptx",
    "ppt",
    "csv",
    "txt",
    "png",
    "jpg",
    "jpeg",
    "webp",
]

LANGUAGE_OPTIONS = [
    "Auto-detect (Match User)",
    "Roman Urdu",
    "Urdu (اردو)",
    "English",
    "Hindi (हिन्दी)",
    "Punjabi",
    "Arabic (العربية)",
    "French",
    "Spanish",
]

DEFAULT_CUSTOM_INSTRUCTIONS = (
    "Speak warmly, clearly, and supportively like a helpful study mentor. "
    "Use clear examples and give relevant references or context when helpful."
)

DEFAULT_SETTINGS = {
    "default_quiz_questions": 5,
    "default_revision_mins": 90,
    "default_confidence": 40,
    "voice_lang": "en",
    "preferred_lang": "Auto-detect (Match User)",
    "show_hero_badge": True,
    "custom_ai_instructions": DEFAULT_CUSTOM_INSTRUCTIONS,
}

SNAPSHOT_KEYS = [
    "view",
    "active_id",
    "title",
    "topics_result",
    "cpp_topics",
    "chat_messages",
    "chat_hidden",
    "focused_msg_idx",
    "quiz_result",
    "cpp_report",
    "voice_script",
    "audio_file_path",
    "forward_id",
    "selected_lang",
]

try:
    from PIL import Image

    PAGE_ICON = Image.open(LOGO_PATH) if os.path.exists(LOGO_PATH) else "✦"
except Exception:
    PAGE_ICON = "✦"

st.set_page_config(
    page_title="Itachi AI",
    page_icon=PAGE_ICON,
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ───────────────────────── Clean Dark Theme + Fixed Left Rail + Pop-Out Chat Menu ─────────────────────────
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        [data-testid="stDeployButton"],
        [data-testid="stAppDeployButton"],
        .stDeployButton,
        .stAppDeployButton,
        [data-testid="stToolbarActions"],
        [data-testid="stToolbar"] > div:last-child,
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        #MainMenu,
        footer {
            display: none !important;
            visibility: hidden !important;
        }

        .stApp {
            background-color: #090A0F;
            color: #ECECEC;
            overflow-x: hidden;
        }

        .neon-bg {
            position: fixed;
            inset: 0;
            z-index: 0;
            pointer-events: none;
            overflow: hidden;
            background: radial-gradient(circle at 70% 8%, #12172A 0%, #090A0F 72%);
        }

        .neon-orb {
            position: absolute;
            border-radius: 50%;
            filter: blur(95px);
            opacity: 0.32;
            mix-blend-mode: screen;
            pointer-events: none;
        }

        .neon-orb-1 {
            width: 380px;
            height: 380px;
            background: radial-gradient(circle, #00E5FF 0%, transparent 72%);
            top: -80px;
            left: 32%;
        }

        .neon-orb-2 {
            width: 420px;
            height: 420px;
            background: radial-gradient(circle, #A855F7 0%, transparent 72%);
            bottom: -110px;
            right: 8%;
        }

        [data-testid="stAppViewContainer"] > .main {
            position: relative;
            z-index: 1;
            background: transparent;
            padding-left: 0 !important;
        }

        header[data-testid="stHeader"],
        [data-testid="stHeader"] {
            background: transparent !important;
            background-color: transparent !important;
            backdrop-filter: none !important;
            border: none !important;
            box-shadow: none !important;
        }

        .block-container {
            max-width: 100% !important;
            width: 100% !important;
            padding: 1rem 1.25rem 3rem 1.25rem;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: rgba(15, 17, 27, 0.90);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 16px;
            padding: 14px 16px;
            margin-bottom: 12px;
        }

        .left-brand-header {
            display: flex;
            align-items: center;
            gap: 10px;
            padding-bottom: 8px;
            margin-bottom: 8px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.10);
        }

        .brand-logo {
            width: 34px;
            height: 34px;
            border-radius: 50%;
            object-fit: cover;
            object-position: center 42%;
            border: 1.5px solid #FF2A6D;
            box-shadow: 0 0 12px rgba(255, 42, 109, 0.45);
            flex-shrink: 0;
        }

        .brand-name {
            font-weight: 700;
            font-size: 1.06rem;
            color: #F3F5FF;
            letter-spacing: -0.01em;
        }

        .sec-label {
            font-size: 0.72rem;
            font-weight: 600;
            color: #9A9EB2;
            margin: 0.45rem 0 0.25rem 0.2rem;
            letter-spacing: 0.06em;
            text-transform: uppercase;
        }

        .hero {
            text-align: center;
            padding-top: 4px;
            padding-bottom: 10px;
        }

        .hero .badge {
            display: inline-block;
            font-size: 0.76rem;
            color: #C4F6FF;
            border: 1px solid rgba(0, 229, 255, 0.32);
            background-color: rgba(0, 229, 255, 0.08);
            border-radius: 999px;
            padding: 0.2rem 0.8rem;
            margin-bottom: 0.55rem;
        }

        .hero h1 {
            font-size: 2rem;
            font-weight: 600;
            background: linear-gradient(90deg, #FFFFFF 0%, #D8E8FF 52%, #E9C8FF 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            letter-spacing: -0.025em;
            margin: 0;
            line-height: 1.2;
        }

        .hero p {
            color: #A2A8C2;
            font-size: 0.88rem;
            margin-top: 6px;
            margin-bottom: 4px;
        }

        .file-pill-bar {
            max-width: 720px;
            margin: 10px auto 12px auto;
            display: flex;
            align-items: center;
            justify-content: space-between;
            background-color: rgba(20, 22, 33, 0.88);
            border: 1px solid rgba(168, 85, 247, 0.35);
            border-radius: 14px;
            padding: 10px 14px;
            font-size: 0.88rem;
        }

        [data-testid="stFileUploader"] section {
            background: linear-gradient(180deg, rgba(22, 25, 38, 0.90) 0%, rgba(13, 15, 24, 0.92) 100%);
            border: 1px dashed rgba(0, 229, 255, 0.35);
            border-radius: 20px;
            padding: 12px 14px;
        }

        [data-testid="stFileUploader"] section button {
            background-color: #ECECEC !important;
            color: #090A0F !important;
            border: none !important;
            border-radius: 999px !important;
            font-weight: 600 !important;
        }

        [data-testid="stExpander"] {
            background-color: rgba(18, 20, 30, 0.82);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 14px;
            margin-bottom: 10px;
        }

        div.stButton > button[kind="primary"] {
            background: linear-gradient(90deg, #00E5FF 0%, #A855F7 100%);
            color: #07080D;
            font-weight: 700;
            border: none;
            border-radius: 999px;
            padding: 0.42rem 1.1rem;
            box-shadow: 0 0 16px rgba(0, 229, 255, 0.22);
        }

        div.stButton > button[kind="primary"]:hover {
            filter: brightness(1.08);
            color: #07080D;
        }

        div.stButton > button:not([kind="primary"]),
        .stDownloadButton > button {
            background-color: rgba(24, 27, 40, 0.86);
            color: #ECECEC;
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 999px;
            padding: 0.34rem 0.72rem;
            font-weight: 400;
            font-size: 0.84rem;
        }

        div.stButton > button:not([kind="primary"]):hover,
        .stDownloadButton > button:hover {
            background-color: rgba(36, 40, 58, 0.95);
            border-color: rgba(0, 229, 255, 0.45);
        }

        .ws-title {
            font-size: 1.5rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            background: linear-gradient(90deg, #FFFFFF 0%, #8BE9FD 55%, #D8B4FE 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 0;
            line-height: 1.25;
        }

        .chat-header-line {
            margin-top: 10px;
            margin-bottom: 10px;
            padding-bottom: 8px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        }

        .chat-header-title {
            font-size: 1.02rem;
            font-weight: 600;
            color: #F4F6FF;
            margin: 0 0 2px 0;
        }

        .chat-header-sub {
            font-size: 0.8rem;
            color: #9DA4C4;
            margin: 0;
        }

        .user-bubble-wrap {
            display: flex;
            justify-content: flex-end;
            margin: 10px 0;
        }

        .user-bubble {
            max-width: 78%;
            background: linear-gradient(135deg, rgba(0, 229, 255, 0.18), rgba(56, 189, 248, 0.10));
            border: 1px solid rgba(0, 229, 255, 0.42);
            border-radius: 16px 16px 4px 16px;
            padding: 10px 14px;
            color: #F6FCFF;
            text-align: left;
            white-space: normal !important;
            word-break: break-word;
        }

        .user-bubble-tag {
            font-size: 0.72rem;
            font-weight: 700;
            color: #67E8F9;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 5px;
        }

        .user-bubble-text {
            font-size: 0.94rem;
            color: #FFFFFF;
            line-height: 1.45;
            white-space: pre-wrap;
        }

        .ai-bubble-tag {
            font-size: 0.72rem;
            font-weight: 700;
            color: #D8B4FE;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 5px;
        }

        [data-testid="stChatInput"] > div {
            background-color: rgba(16, 19, 30, 0.90) !important;
            border: 1px solid rgba(0, 229, 255, 0.28) !important;
            border-radius: 18px !important;
        }

        [data-testid="stMetric"] {
            background-color: rgba(14, 16, 24, 0.84);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 14px;
            padding: 12px 16px;
        }

        hr {
            border-color: rgba(255, 255, 255, 0.08);
            margin: 6px 0 !important;
        }

        .st-key-left_rail {
            background: #040509 !important;
            border: 1px solid rgba(168, 85, 247, 0.28) !important;
            border-radius: 18px;
            padding: 12px 11px;
            box-shadow: 8px 0 30px rgba(0, 0, 0, 0.55);
        }

        .st-key-workspace {
            background: rgba(15, 17, 27, 0.72);
            border-radius: 18px;
            padding: 16px;
        }

        .st-key-recents [data-testid="stVerticalBlock"] {
            gap: 2px !important;
        }

        [class*="st-key-recent_"] {
            margin-bottom: 1px !important;
        }

        [class*="st-key-recent_"] [data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important;
            align-items: center;
            gap: 4px;
        }

        [class*="st-key-recent_"] [data-testid="stColumn"]:first-child {
            flex: 1 1 0 !important;
            min-width: 0 !important;
        }

        [class*="st-key-recent_"] [data-testid="stColumn"]:last-child {
            flex: 0 0 30px !important;
            min-width: 30px !important;
        }

        [class*="st-key-open_"] button {
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            text-align: left !important;
            min-height: 31px !important;
            padding: 0.24rem 0.65rem !important;
            font-size: 0.82rem !important;
        }

        [class*="st-key-recent_active_"] [class*="st-key-open_"] button {
            background: rgba(255, 255, 255, 0.11) !important;
            border-color: rgba(255, 255, 255, 0.22) !important;
            font-weight: 500 !important;
        }

        [class*="st-key-dots_"] button {
            width: 30px !important;
            height: 30px !important;
            min-height: 30px !important;
            padding: 0 !important;
            border-radius: 50% !important;
            background: transparent !important;
            border-color: transparent !important;
        }

        [class*="st-key-dots_"] button:hover {
            background: rgba(255, 255, 255, 0.08) !important;
            border-color: rgba(255, 255, 255, 0.16) !important;
        }

        /* Pop-out floating menu outside chat list so chat items never shift down */
        .st-key-recent_popup_menu {
            position: fixed !important;
            top: 215px !important;
            left: calc(clamp(260px, 21vw, 330px) + 12px) !important;
            width: 245px !important;
            z-index: 9999 !important;
            background: #1D1F24 !important;
            border: 1px solid rgba(255, 255, 255, 0.12) !important;
            border-radius: 14px !important;
            padding: 8px !important;
            margin: 0 !important;
            box-shadow: 0 18px 42px rgba(0, 0, 0, 0.88), 0 0 0 1px rgba(255, 255, 255, 0.04) !important;
        }

        .st-key-recent_popup_menu [data-testid="stVerticalBlock"] {
            gap: 2px !important;
        }

        .st-key-recent_popup_menu button {
            width: 100% !important;
            text-align: left !important;
            justify-content: flex-start !important;
            background: transparent !important;
            border: none !important;
            border-radius: 10px !important;
            padding: 0.52rem 0.78rem !important;
            min-height: 36px !important;
            font-size: 0.86rem !important;
            color: #F0F2F5 !important;
            margin-bottom: 0 !important;
        }

        .st-key-recent_popup_menu button:hover {
            background: rgba(255, 255, 255, 0.09) !important;
            color: #FFFFFF !important;
        }

        .st-key-recent_popup_menu [class*="st-key-del_"] button {
            color: #F87171 !important;
        }

        .st-key-recent_popup_menu [class*="st-key-del_"] button:hover {
            background: rgba(248, 113, 113, 0.14) !important;
            color: #FCA5A5 !important;
        }

        /* Bottom profile row: round initial avatar + username on left, gear icon on right */
        .st-key-rail_bottom_bar [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            justify-content: space-between !important;
            gap: 8px !important;
        }

        .st-key-rail_bottom_bar [data-testid="stColumn"]:first-child {
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }

        .st-key-rail_bottom_bar [data-testid="stColumn"]:last-child {
            flex: 0 0 36px !important;
            width: 36px !important;
            min-width: 36px !important;
        }

        .st-key-nav_account {
            position: relative !important;
        }

        .st-key-nav_account button {
            width: 100% !important;
            text-align: left !important;
            justify-content: flex-start !important;
            padding: 0.38rem 0.5rem 0.38rem 44px !important;
            min-height: 38px !important;
            border-radius: 999px !important;
            background: transparent !important;
            border: none !important;
            font-size: 0.92rem !important;
            font-weight: 500 !important;
            color: #E5E7EB !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
        }

        .st-key-nav_account button:hover {
            background: rgba(255, 255, 255, 0.07) !important;
            color: #FFFFFF !important;
        }

        .user-round-badge {
            position: absolute;
            left: 4px;
            top: 50%;
            transform: translateY(-50%);
            width: 32px;
            height: 32px;
            border-radius: 50%;
            background: #7A8B99;
            color: #FFFFFF;
            font-size: 0.95rem;
            font-weight: 600;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            pointer-events: none;
            z-index: 5;
            line-height: 1;
        }

        .st-key-nav_settings button {
            width: 34px !important;
            height: 34px !important;
            min-width: 34px !important;
            padding: 0 !important;
            border-radius: 50% !important;
            font-size: 1.05rem !important;
            background: transparent !important;
            border: none !important;
            color: #D1D5DB !important;
        }

        .st-key-nav_settings button:hover {
            background: rgba(255, 255, 255, 0.08) !important;
            color: #FFFFFF !important;
        }

        [class*="st-key-ai_"] {
            max-width: 88%;
            background: linear-gradient(135deg, rgba(168, 85, 247, 0.14), rgba(24, 27, 42, 0.92));
            border: 1px solid rgba(168, 85, 247, 0.34);
            border-radius: 16px 16px 16px 4px;
            padding: 12px 15px;
            margin: 10px 0;
        }

        [class*="st-key-ai_focus_"] {
            box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.65), 0 0 22px rgba(0, 229, 255, 0.25);
        }

        [class*="st-key-actions_"] [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 8px !important;
            margin-top: 8px !important;
            overflow: visible !important;
        }

        [class*="st-key-actions_"] [data-testid="stColumn"] {
            flex: 0 0 38px !important;
            width: 38px !important;
            min-width: 38px !important;
            overflow: visible !important;
        }

        [class*="st-key-actions_"] button {
            padding: 0 !important;
            width: 36px !important;
            height: 36px !important;
            min-height: 36px !important;
            min-width: 36px !important;
            border-radius: 10px !important;
            background: rgba(34, 34, 38, 0.9) !important;
            border: 1px solid rgba(255, 255, 255, 0.12) !important;
            font-size: 0.92rem !important;
            line-height: 1 !important;
        }

        [class*="st-key-actions_"] button:hover {
            background: rgba(52, 52, 60, 0.96) !important;
            border-color: rgba(255, 255, 255, 0.25) !important;
        }

        .stMarkdown table {
            display: block;
            overflow-x: auto;
        }

        @media (max-width: 900px) {
            [data-testid="stHorizontalBlock"]:has(.left-brand-header) {
                flex-wrap: wrap !important;
            }
            [data-testid="stHorizontalBlock"]:has(.left-brand-header) > [data-testid="stColumn"] {
                flex: 1 1 100% !important;
                width: 100% !important;
                min-width: 100% !important;
            }
            .st-key-recents {
                min-height: 260px;
                max-height: 420px;
                overflow-y: auto;
                flex-wrap: nowrap;
            }
            .st-key-recent_popup_menu {
                top: auto !important;
                bottom: 24px !important;
                left: 16px !important;
                right: 16px !important;
                width: auto !important;
            }
        }

        @media (max-width: 640px) {
            .block-container {
                padding: 3rem 0.6rem 2rem;
            }
            .st-key-left_rail,
            .st-key-workspace {
                padding: 10px;
            }
            .hero h1 {
                font-size: 1.55rem;
            }
            .ws-title {
                font-size: 1.2rem;
            }
            .user-bubble,
            [class*="st-key-ai_"] {
                max-width: 100%;
            }
            .file-pill-bar {
                flex-wrap: wrap;
                gap: 6px;
                word-break: break-word;
            }
        }

        @media (min-width: 901px) {
            :root {
                --rail: clamp(260px, 21vw, 330px);
            }
            .block-container {
                max-width: 100% !important;
                padding-left: 0 !important;
                padding-right: 2rem !important;
            }
            [data-testid="stColumn"]:has(.st-key-left_rail) {
                position: fixed;
                top: 0;
                left: 0;
                z-index: 100;
                width: var(--rail) !important;
                min-width: 0 !important;
                height: 100dvh;
                overflow: visible !important;
            }
            [data-testid="stColumn"]:has(.st-key-workspace) {
                margin-left: calc(var(--rail) + 1.25rem);
                flex: 1 1 0 !important;
                min-width: 0 !important;
            }
            .st-key-left_rail {
                height: 100dvh !important;
                display: flex !important;
                flex-direction: column !important;
                flex-wrap: nowrap !important;
                overflow: visible !important;
                border-radius: 0 !important;
                border-width: 0 1px 0 0 !important;
                margin: 0 !important;
            }
            .st-key-left_rail > * {
                flex-shrink: 0;
            }
            .st-key-left_rail > .st-key-recents,
            .st-key-left_rail > :has(.st-key-recents) {
                flex: 1 1 auto !important;
                min-height: 56vh !important;
                max-height: none !important;
                overflow-y: auto !important;
                overflow-x: visible !important;
                margin-bottom: 4px !important;
            }
            .st-key-rail_bottom_bar {
                margin-top: auto !important;
                padding-top: 2px;
            }
        }
    </style>
    <div class="neon-bg">
        <div class="neon-orb neon-orb-1"></div>
        <div class="neon-orb neon-orb-2"></div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ───────────────────────── JSON Persistence + Session Cache ─────────────────────────
def _load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@st.cache_data(show_spinner=False)
def get_logo_data_uri(path: str) -> str:
    if os.path.exists(path):
        with open(path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        return f"data:image/jpeg;base64,{encoded}"
    return ""


def get_settings(force_reload: bool = False) -> dict:
    if force_reload or "_cached_settings" not in st.session_state:
        merged = dict(DEFAULT_SETTINGS)
        saved = _load_json(SETTINGS_FILE, {})
        if isinstance(saved, dict):
            merged.update(saved)
        st.session_state["_cached_settings"] = merged
    return st.session_state["_cached_settings"]


def save_settings(updated: dict) -> None:
    _save_json(SETTINGS_FILE, updated)
    st.session_state["_cached_settings"] = dict(updated)


def get_tasks(force_reload: bool = False) -> list[dict]:
    if force_reload or "_cached_tasks" not in st.session_state:
        tasks = _load_json(TASKS_FILE, [])
        st.session_state["_cached_tasks"] = tasks if isinstance(tasks, list) else []
    return st.session_state["_cached_tasks"]


def save_tasks(tasks: list[dict]) -> None:
    trimmed = tasks[:25]
    _save_json(TASKS_FILE, trimmed)
    st.session_state["_cached_tasks"] = trimmed


def get_account(force_reload: bool = False) -> dict:
    if force_reload or "_cached_account" not in st.session_state:
        acc = _load_json(ACCOUNT_FILE, {"signed_in": False, "name": "", "email": ""})
        if not isinstance(acc, dict):
            acc = {"signed_in": False, "name": "", "email": ""}
        st.session_state["_cached_account"] = acc
    return st.session_state["_cached_account"]


def save_account(acc: dict) -> None:
    _save_json(ACCOUNT_FILE, acc)
    st.session_state["_cached_account"] = dict(acc)


def validate_account_credentials(name_raw: str, identifier_raw: str) -> tuple[bool, str]:
    name = " ".join((name_raw or "").strip().split())
    ident = (identifier_raw or "").strip()

    if len(name) < 2 or not re.fullmatch(r"[A-Za-z .'-]{2,60}", name):
        return (
            False,
            "Please enter a valid name (at least 2 letters; only alphabets and spaces allowed).",
        )

    words = [w.strip(".'-") for w in name.split() if w.strip(".'-")]
    if not words or all(len(w) < 2 for w in words):
        return (
            False,
            "Please enter a valid name with at least 2 letters.",
        )

    if not ident:
        return (
            False,
            "Please enter a valid Email (e.g. name@domain.com) or Roll No. (e.g. 26-se-075) to access your account.",
        )

    email_pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    roll_pattern = r"^(?=[A-Za-z0-9_-]{4,24}$)(?=.*[A-Za-z])(?=.*[0-9])[A-Za-z0-9_-]+$"

    if re.fullmatch(email_pattern, ident) or re.fullmatch(roll_pattern, ident):
        return True, ""

    return (
        False,
        "Invalid format! Please apply valid credentials: Email (e.g. student@university.edu.pk) or Roll No. containing both letters and digits (e.g. 26-se-075).",
    )


def run_cancellable(fn, **kwargs):
    """Run a slow call in a background thread so the Stop button can interrupt the wait."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn, **kwargs)
    box = st.empty()
    with box.container():
        st.button("⏹ Stop", key=f"btn_stop_task_{uuid.uuid4().hex[:6]}", on_click=lambda: st.toast("Task stopped"))
        timer = st.empty()
    started = time.time()
    try:
        while not future.done():
            timer.caption(f"Working... {int(time.time() - started)}s")
            time.sleep(0.2)
    finally:
        pool.shutdown(wait=False)
    box.empty()
    return future.result()


def build_ai_style_prompt(base_prompt: str, cfg: dict) -> str:
    custom = ((cfg.get("custom_ai_instructions") or "").strip())[:140]
    if not custom:
        return base_prompt
    return f"{base_prompt}\nStyle: {custom}"


def _clean_display_text(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = cleaned.replace('**"', '"').replace('"**', '"')
    return cleaned


# ───────────────────────── Backend Adapters ─────────────────────────
def run_cpp_engine(total_minutes: int, topics_with_conf: list[dict]) -> dict:
    if not os.path.exists(ENGINE_EXE):
        raise FileNotFoundError(
            "engine.exe not found! Run 'g++ -O2 engine.cpp -o engine.exe' in your terminal."
        )

    if os.path.exists(ENGINE_OUT):
        os.remove(ENGINE_OUT)

    with open(ENGINE_IN, "w", encoding="utf-8") as f:
        f.write(f"{int(total_minutes)} {len(topics_with_conf)}\n")
        for item in topics_with_conf:
            clean_name = (
                str(item["name"])
                .replace("\n", " ")
                .replace("\r", " ")
                .replace("|", "/")
                .strip()
            ) or "Untitled Topic"
            f.write(f"{clean_name}\n")
            f.write(f"{int(item['weight'])} {int(item['confidence'])}\n")

    result = subprocess.run(
        [ENGINE_EXE],
        cwd=BASE,
        timeout=30,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "").strip() or "engine.exe failed")

    if not os.path.exists(ENGINE_OUT):
        raise RuntimeError("C++ engine did not generate engine_output.txt.")

    readiness = 0
    rows = []
    with open(ENGINE_OUT, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split("|")]
            if parts[0] == "READINESS" and len(parts) >= 2:
                readiness = int(parts[1])
            elif len(parts) == 6:
                rows.append(
                    {
                        "Rank": int(parts[0]),
                        "Topic": parts[1],
                        "Frequency": parts[2],
                        "Confidence (%)": int(parts[3]),
                        "Urgency Score": int(parts[4]),
                        "Study Mins": int(parts[5]),
                    }
                )

    return {"readiness": readiness, "rows": rows}


# ───────────────────────── Session State & History Stack ─────────────────────────
def init_state() -> None:
    saved_cfg = get_settings()
    defaults = {
        "view": "home",
        "active_id": None,
        "open_menu_tid": None,
        "renaming_tid": None,
        "title": "",
        "topics_result": "",
        "cpp_topics": [],
        "chat_messages": [],
        "chat_hidden": False,
        "focused_msg_idx": None,
        "quiz_result": "",
        "cpp_report": None,
        "voice_script": "",
        "audio_file_path": "",
        "forward_id": None,
        "uploader_key": 0,
        "selected_lang": saved_cfg.get("preferred_lang", "Auto-detect (Match User)"),
        "pending_command": "",
        "history_stack": [],
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


init_state()
S = st.session_state
settings = get_settings()
account = get_account()


def _describe_state(snap: dict) -> str:
    v = snap.get("view", "home")
    if v == "settings":
        return "Settings"
    if v == "account":
        return "Account"
    if snap.get("topics_result"):
        return snap.get("title") or "Workspace"
    return "Home"


def push_history() -> None:
    snap = {k: deepcopy(S.get(k)) for k in SNAPSHOT_KEYS}
    stack = S.history_stack
    if stack and {k: v for k, v in stack[-1].items() if k != "_label"} == snap:
        return
    snap["_label"] = _describe_state(snap)
    stack.append(snap)
    if len(stack) > 25:
        del stack[0]


def apply_snapshot(snap: dict) -> None:
    for k in SNAPSHOT_KEYS:
        if k in snap:
            S[k] = deepcopy(snap[k])
    S.pending_command = ""


def undo_last_step() -> bool:
    while S.history_stack:
        prev = S.history_stack.pop()
        current = {k: deepcopy(S.get(k)) for k in SNAPSHOT_KEYS}
        prev_clean = {k: v for k, v in prev.items() if k != "_label"}
        if prev_clean != current:
            apply_snapshot(prev)
            return True
    return False


def jump_to_history_index(idx: int) -> None:
    if 0 <= idx < len(S.history_stack):
        target = S.history_stack[idx]
        S.history_stack = S.history_stack[:idx]
        apply_snapshot(target)


def reset_workspace(record_history: bool = True) -> None:
    if record_history:
        push_history()
    S.update(
        active_id=None,
        open_menu_tid=None,
        renaming_tid=None,
        title="",
        topics_result="",
        cpp_topics=[],
        chat_messages=[],
        chat_hidden=False,
        focused_msg_idx=None,
        quiz_result="",
        cpp_report=None,
        voice_script="",
        audio_file_path="",
        forward_id=None,
        pending_command="",
        view="home",
    )
    S.uploader_key += 1


def persist_task() -> None:
    if not S.topics_result:
        return
    if not S.active_id:
        S.active_id = uuid.uuid4().hex[:10]

    record = {
        "id": S.active_id,
        "title": S.title or "Untitled Task",
        "updated_at": datetime.now().strftime("%b %d, %I:%M %p"),
        "updated": time.time(),
        "topics_result": S.topics_result,
        "cpp_topics": S.cpp_topics,
        "chat_messages": S.chat_messages,
        "quiz_result": S.quiz_result,
        "cpp_report": S.cpp_report,
        "voice_script": S.voice_script,
    }

    tasks = list(get_tasks())
    for i, item in enumerate(tasks):
        if item.get("id") == record["id"]:
            record["unread"] = item.get("unread", False)
            tasks[i] = record
            break
    else:
        record["unread"] = False
        tasks.insert(0, record)

    save_tasks(tasks)


def open_task(task_id: str) -> None:
    tasks = list(get_tasks())
    changed = False
    for t in tasks:
        if t.get("id") == task_id:
            if t.get("unread"):
                t["unread"] = False
                changed = True
            push_history()
            S.update(
                active_id=t["id"],
                open_menu_tid=None,
                renaming_tid=None,
                title=t.get("title", "Saved Task"),
                topics_result=t.get("topics_result", ""),
                cpp_topics=t.get("cpp_topics", []),
                chat_messages=t.get("chat_messages", []),
                chat_hidden=False,
                focused_msg_idx=None,
                quiz_result=t.get("quiz_result", ""),
                cpp_report=t.get("cpp_report", None),
                voice_script=t.get("voice_script", ""),
                audio_file_path="",
                view="home",
                forward_id=None,
                pending_command="",
            )
            if changed:
                save_tasks(tasks)
            return


def move_to_top(task_id: str) -> None:
    push_history()
    tasks = list(get_tasks())
    for i, t in enumerate(tasks):
        if t.get("id") == task_id:
            t["updated"] = time.time()
            t["updated_at"] = datetime.now().strftime("%b %d, %I:%M %p")
            tasks.insert(0, tasks.pop(i))
            break
    save_tasks(tasks)
    S.open_menu_tid = None


def rename_task(task_id: str, new_title: str) -> None:
    clean = " ".join((new_title or "").strip().split())
    if not clean:
        return
    push_history()
    tasks = list(get_tasks())
    for t in tasks:
        if t.get("id") == task_id:
            t["title"] = clean
            t["updated"] = time.time()
            t["updated_at"] = datetime.now().strftime("%b %d, %I:%M %p")
            break
    save_tasks(tasks)
    if S.active_id == task_id:
        S.title = clean
    S.renaming_tid = None
    S.open_menu_tid = None


def toggle_unread(task_id: str) -> None:
    tasks = list(get_tasks())
    for t in tasks:
        if t.get("id") == task_id:
            t["unread"] = not bool(t.get("unread", False))
            break
    save_tasks(tasks)
    S.open_menu_tid = None


def duplicate_task(task_id: str) -> None:
    for t in get_tasks():
        if t.get("id") == task_id:
            push_history()
            copy_item = deepcopy(t)
            copy_item["id"] = uuid.uuid4().hex[:10]
            copy_item["title"] = f"{t.get('title', 'Task')} (copy)"
            copy_item["updated"] = time.time()
            copy_item["updated_at"] = datetime.now().strftime("%b %d, %I:%M %p")
            tasks = [copy_item] + list(get_tasks())
            save_tasks(tasks)
            S.open_menu_tid = None
            open_task(copy_item["id"])
            return


def delete_task(task_id: str) -> None:
    push_history()
    remaining = [t for t in get_tasks() if t.get("id") != task_id]
    save_tasks(remaining)
    if S.open_menu_tid == task_id:
        S.open_menu_tid = None
    if S.renaming_tid == task_id:
        S.renaming_tid = None
    if S.active_id == task_id:
        reset_workspace(record_history=False)


def build_brief(task: dict) -> str:
    lines = [f"Itachi AI — Study Brief: {task.get('title', 'Untitled Task')}"]
    if task.get("updated_at"):
        lines.append(f"Updated: {task['updated_at']}")
    report = task.get("cpp_report") or {}
    if report.get("readiness") is not None:
        lines.append(f"Exam Readiness: {report['readiness']}%")
    lines.append("")
    summary = (task.get("topics_result") or "").strip()
    lines.append(summary[:1800] if summary else "No extracted topics available.")
    return "\n".join(lines)


# ───────────────────────── Views ─────────────────────────
def view_settings() -> None:
    st.header("Settings")
    st.caption("Configure default explanation language, AI personality/instructions, quiz size, and voice coach.")

    cat = st.radio(
        "Settings category",
        ["Language & Study", "Voice & C++", "Workspace"],
        horizontal=True,
        label_visibility="collapsed",
        key="settings_category_radio",
    )

    updated = dict(settings)
    if cat == "Language & Study":
        with st.container(border=True):
            st.markdown("#### Customize AI Behavior & Tone")
            preset = st.selectbox(
                "Quick Tone Preset",
                [
                    "Keep Current Custom Instructions",
                    "Warm & Caring Mentor + References",
                    "Friendly Study Buddy (Clear & Simple)",
                    "Strict Exam Examiner & Bullet Notes",
                ],
                index=0,
                key="cfg_ai_preset",
            )
            preset_map = {
                "Warm & Caring Mentor + References": (
                    "Speak with warmth, patience, and encouragement. Cite relevant references, "
                    "concepts, or context naturally when explaining, and break tricky ideas into clear steps."
                ),
                "Friendly Study Buddy (Clear & Simple)": (
                    "Talk like a supportive friend who cares about the student's success. "
                    "Keep explanations relatable, clear, and easy to remember with real-life examples."
                ),
                "Strict Exam Examiner & Bullet Notes": (
                    "Be structured, focused, and exam-oriented. Highlight high-yield points, "
                    "definitions, past-paper angles, and crisp bullet points."
                ),
            }
            current_custom = str(updated.get("custom_ai_instructions") or DEFAULT_CUSTOM_INSTRUCTIONS)
            S.setdefault("cfg_custom_ai", current_custom)
            if preset in preset_map and S.get("_last_preset") != preset:
                S["cfg_custom_ai"] = preset_map[preset]
            S["_last_preset"] = preset

            updated["custom_ai_instructions"] = st.text_area(
                "Custom AI Instructions",
                height=110,
                key="cfg_custom_ai",
            )

        with st.container(border=True):
            st.markdown("#### Default Explanation & Chat Language")
            cur_pref = settings.get("preferred_lang", "Auto-detect (Match User)")
            idx = LANGUAGE_OPTIONS.index(cur_pref) if cur_pref in LANGUAGE_OPTIONS else 0
            chosen_pref = st.selectbox("Preferred Language", LANGUAGE_OPTIONS, index=idx, key="cfg_pref_lang")
            updated["preferred_lang"] = chosen_pref
            S.selected_lang = chosen_pref

        with st.container(border=True):
            st.markdown("#### Default Mock Quiz Questions")
            updated["default_quiz_questions"] = st.slider(
                "Questions", 3, 10, int(settings["default_quiz_questions"]), key="cfg_q"
            )

        with st.container(border=True):
            st.markdown("#### Default Topic Confidence (%)")
            updated["default_confidence"] = st.slider(
                "Confidence (%)", 0, 100, int(settings["default_confidence"]), key="cfg_c"
            )

    elif cat == "Voice & C++":
        with st.container(border=True):
            st.markdown("#### Default Revision Time (minutes)")
            updated["default_revision_mins"] = st.number_input(
                "Minutes", 15, 600, int(settings["default_revision_mins"]), step=15, key="cfg_m"
            )

        with st.container(border=True):
            st.markdown("#### Voice Coach Audio Language")
            langs = ["en", "ur"]
            cur_lang = settings["voice_lang"] if settings["voice_lang"] in langs else "en"
            updated["voice_lang"] = st.selectbox(
                "Audio Language",
                langs,
                index=langs.index(cur_lang),
                format_func=lambda code: "English" if code == "en" else "Urdu",
                key="cfg_l",
            )

    else:
        with st.container(border=True):
            st.markdown("#### Home Greeting Badge")
            updated["show_hero_badge"] = st.toggle(
                "Show home badge", value=bool(settings["show_hero_badge"]), key="cfg_badge"
            )
            if st.button("Clear all saved tasks", key="cfg_clear_tasks"):
                push_history()
                save_tasks([])
                reset_workspace(record_history=False)
                st.toast("Saved tasks cleared")
                st.rerun()

    if updated != settings:
        save_settings(updated)
        st.toast("Settings saved")


def view_account() -> None:
    st.header("Account")
    st.caption("Authentication Policy: Enter a valid Name along with a valid Email (e.g. name@domain.com) or Roll No. (e.g. 26-se-075).")
    with st.container(border=True):
        if account.get("signed_in"):
            st.markdown(f"**{account.get('name', 'Student')}**")
            if account.get("email"):
                st.caption(account.get("email"))
            if st.button("Sign out", key="btn_sign_out"):
                push_history()
                save_account({"signed_in": False, "name": "", "email": ""})
                st.rerun()
        else:
            with st.form("account_signin_form"):
                name_val = st.text_input("Student Name", value=account.get("name", ""))
                email_val = st.text_input("Email or Roll No.", value=account.get("email", ""))
                submitted = st.form_submit_button("Sign in", type="primary")
                if submitted:
                    is_valid, err_msg = validate_account_credentials(name_val, email_val)
                    if is_valid:
                        push_history()
                        save_account(
                            {
                                "signed_in": True,
                                "name": " ".join(name_val.strip().split()),
                                "email": email_val.strip(),
                            }
                        )
                        st.toast("Authentication successful! Access granted.")
                        st.rerun()
                    else:
                        st.error(err_msg)


def language_picker(label: str, key: str) -> None:
    S[key] = S.selected_lang if S.selected_lang in LANGUAGE_OPTIONS else LANGUAGE_OPTIONS[0]
    st.selectbox(label, LANGUAGE_OPTIONS, key=key, on_change=lambda: S.update(selected_lang=S[key]))


def view_empty_state() -> None:
    badge_html = (
        '<div class="badge">Itachi AI · Multi-Language Exam & Document Copilot</div>'
        if settings["show_hero_badge"]
        else ""
    )
    st.markdown(
        f"""
        <div class="hero">
            {badge_html}
            <h1>Ready when you are.</h1>
            <p>Upload PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), or images (max {MAX_ALLOWED_FILE_MB} MB)—study in Roman Urdu, Urdu, English, or any language.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, lang_col, _ = st.columns([1.2, 2.6, 1.2])
    with lang_col:
        language_picker("Explanation Language", "home_lang_picker")

    up_col, mic_col = st.columns([1.45, 1], gap="medium", vertical_alignment="top")
    with up_col:
        uploaded = st.file_uploader(
            f"📄 Upload file (Max {MAX_ALLOWED_FILE_MB} MB per file · PDF, DOCX, XLSX, PPTX, CSV, TXT, Images)",
            type=SUPPORTED_UPLOAD_TYPES,
            max_upload_size=MAX_ALLOWED_FILE_MB,
            key=f"uploader_{S.uploader_key}",
        )
    with mic_col:
        voice_cmd = st.audio_input(
            "🎤 Voice command (what do you want to do?)",
            key=f"voice_cmd_{S.uploader_key}",
        )

    text_cmd = st.text_input(
        "Optional command (or speak via voice)",
        placeholder="e.g. Explain in simple terms, create short revision notes, list important exam questions...",
        key=f"text_cmd_{S.uploader_key}",
    )

    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        size_mb = round(len(raw_bytes) / (1024 * 1024), 2)
        exceeds_limit = size_mb > MAX_ALLOWED_FILE_MB

        st.markdown(
            f"""
            <div class="file-pill-bar">
                <span><strong>{html.escape(uploaded.name)}</strong></span>
                <span style="color:{'#FCA5A5' if exceeds_limit else '#9DA3BD'};">{size_mb} MB / {MAX_ALLOWED_FILE_MB} MB max</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if exceeds_limit:
            st.error(
                f"🚨 File size limit exceeded! File {MAX_ALLOWED_FILE_MB} MB se kam honi chahiye (current size: {size_mb} MB). Analysis yahin rok diya gaya hai."
            )
            return

        if (uploaded.type or "").startswith("image/"):
            st.image(uploaded, caption=uploaded.name, use_container_width=True)

        _, center_col, _ = st.columns([2, 1.5, 2])
        with center_col:
            analyze_btn = st.button("Analyze", type="primary", use_container_width=True, key="btn_analyze")

        if analyze_btn:
            with st.spinner("Processing file & voice command..."):
                try:
                    push_history()
                    v_bytes = voice_cmd.getvalue() if voice_cmd is not None else None
                    v_mime = (getattr(voice_cmd, "type", None) or "audio/wav") if voice_cmd is not None else "audio/wav"
                    styled_instruction = build_ai_style_prompt(text_cmd or "", settings)

                    extracted, _ = run_cancellable(
                        extract_topics_from_upload,
                        file_bytes=raw_bytes,
                        filename=uploaded.name,
                        mime_type=uploaded.type or "application/octet-stream",
                        model_name=DEFAULT_MODEL,
                        preferred_lang=S.selected_lang,
                        user_instruction=styled_instruction,
                        voice_bytes=v_bytes,
                        voice_mime_type=v_mime,
                    )
                    S.active_id = uuid.uuid4().hex[:10]
                    S.title = os.path.splitext(uploaded.name)[0]
                    S.topics_result = extracted
                    S.cpp_topics = []
                    S.chat_messages = []
                    S.chat_hidden = False
                    S.focused_msg_idx = None
                    if text_cmd.strip() or v_bytes:
                        display_cmd = text_cmd.strip() or "Voice command"
                        S.chat_messages.append({"role": "user", "content": f"🎤 {display_cmd}"})
                        S.chat_messages.append({"role": "assistant", "content": _clean_display_text(extracted)})
                    S.quiz_result = ""
                    S.cpp_report = None
                    S.voice_script = ""
                    S.audio_file_path = ""
                    S.forward_id = None
                    S.pending_command = ""
                    persist_task()
                    st.rerun()
                except Exception as e:
                    st.error(f"Analysis failed: {e}")


def _handle_chat_message(user_text: str) -> None:
    clean_q = user_text.strip()
    if not clean_q:
        return

    push_history()
    S.chat_hidden = False
    scope_title = S.title or "Current Material"

    with st.spinner("Generating response..."):
        try:
            styled_q = build_ai_style_prompt(clean_q, settings)
            reply = run_cancellable(
                chat_within_topic,
                user_message=styled_q,
                topics_context=S.topics_result,
                chat_history=S.chat_messages,
                task_title=scope_title,
                model_name=DEFAULT_MODEL,
                preferred_lang=S.selected_lang,
            )
        except Exception as e:
            reply = f"Sorry, an error occurred: {e}"

    S.chat_messages.append({"role": "user", "content": clean_q})
    S.chat_messages.append({"role": "assistant", "content": _clean_display_text(reply)})
    S.focused_msg_idx = len(S.chat_messages) - 2
    persist_task()


def _speech_audio(text: str) -> bytes:
    plain = re.sub(r"[*_`#>|-]+", " ", text)
    if re.search(r"[\u0600-\u06FF]", plain):
        lang = "ur"
    elif re.search(r"[\u0900-\u097F]", plain):
        lang = "hi"
    else:
        lang = "en"
    buffer = io.BytesIO()
    gTTS(text=plain[:3000], lang=lang).write_to_fp(buffer)
    return buffer.getvalue()


def _render_actions(msg: dict, idx: int, content: str) -> None:
    action_uid = f"{S.active_id or 'chat'}_{idx}"
    with st.container(key=f"actions_{idx}"):
        like, dislike, speak, copy, branch = st.columns(5, gap="small")
        for col, value, icon, label in (
            (like, "like", "👍", "Like"),
            (dislike, "dislike", "👎", "Dislike"),
        ):
            chosen = msg.get("feedback") == value
            if col.button(
                icon,
                key=f"{value}_{action_uid}",
                help=label,
                type="primary" if chosen else "secondary",
            ):
                msg["feedback"] = None if chosen else value
                persist_task()
                st.rerun()
        read_clicked = speak.button("🔊", key=f"speak_{action_uid}", help="Read in voice")
        if copy.button("📋", key=f"copy_{action_uid}", help="Copy response"):
            st.code(content, language=None)
            st.toast("Response ready to copy")
        if branch.button("🌿", key=f"branch_{action_uid}", help="Branch in new chat"):
            push_history()
            S.chat_messages = deepcopy(S.chat_messages[: idx + 1])
            S.active_id = uuid.uuid4().hex[:10]
            S.title = f"{S.title or 'Chat'} (branch)"
            S.focused_msg_idx = None
            persist_task()
            st.rerun()
    if read_clicked:
        try:
            st.audio(
                run_cancellable(_speech_audio, text=content),
                format="audio/mp3",
                autoplay=True,
            )
        except Exception as e:
            st.error(f"Read aloud failed: {e}")


def _render_chat_bubble(msg: dict, idx: int, is_focused: bool) -> None:
    role = msg.get("role", "assistant")
    content = _clean_display_text(msg.get("content", ""))
    focus_cls = " focused-bubble" if is_focused else ""

    if role == "user":
        safe_question = html.escape(content)
        st.markdown(
            f"""
            <div id="chat_msg_{idx}" class="user-bubble-wrap">
                <div class="user-bubble{focus_cls}">
                    <div class="user-bubble-tag">👤 Your Question</div>
                    <div class="user-bubble-text">{safe_question}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        state = "focus_" if is_focused else ""
        with st.container(key=f"ai_{state}{idx}"):
            st.markdown('<div class="ai-bubble-tag">✦ Itachi AI</div>', unsafe_allow_html=True)
            st.markdown(content)
            _render_actions(msg, idx, content)


def view_workspace() -> None:
    top_left, top_right = st.columns([2.8, 1.2], vertical_alignment="center")
    with top_left:
        st.markdown(
            f'<div class="ws-title">{html.escape(S.title or "Study Workspace")}</div>',
            unsafe_allow_html=True,
        )
    with top_right:
        language_picker("Language", "ws_lang_picker")

    if S.forward_id:
        target_task = next((t for t in get_tasks() if t.get("id") == S.forward_id), None)
        if target_task:
            with st.expander("Forwarded Study Brief", expanded=True):
                brief_text = build_brief(target_task)
                st.text_area("Brief preview", brief_text, height=180, label_visibility="collapsed")
                c1, c2 = st.columns([1.4, 5])
                with c1:
                    st.download_button(
                        "Download .txt",
                        brief_text,
                        file_name="itachi_study_brief.txt",
                        mime="text/plain",
                        key="dl_brief_btn",
                    )
                with c2:
                    if st.button("Close", key="btn_close_brief"):
                        push_history()
                        S.forward_id = None
                        st.rerun()

    with st.expander("📌 Extracted Topics & Exam Frequency", expanded=False):
        st.markdown(S.topics_result)

    with st.expander("📝 Mock Quiz Generator", expanded=False):
        q_c1, q_c2 = st.columns([3, 1.2], vertical_alignment="bottom")
        with q_c1:
            num_q = st.slider(
                "Questions in quiz",
                min_value=3,
                max_value=10,
                value=int(settings["default_quiz_questions"]),
                key="quiz_count_slider",
            )
        with q_c2:
            gen_clicked = st.button("Generate Quiz", type="primary", use_container_width=True, key="btn_gen_quiz")

        if gen_clicked:
            with st.spinner("Generating quiz..."):
                try:
                    push_history()
                    style = (settings.get("custom_ai_instructions") or "").strip()[:140]
                    styled_topics = f"Style: {style}\n{S.topics_result}"
                    S.quiz_result = run_cancellable(
                        generate_mock_quiz,
                        topics_context=styled_topics,
                        num_questions=num_q,
                        model_name=DEFAULT_MODEL,
                        preferred_lang=S.selected_lang,
                    )
                    persist_task()
                except Exception as e:
                    st.error(f"Quiz generation failed: {e}")

        if S.quiz_result:
            st.divider()
            st.markdown(S.quiz_result)

    with st.expander("⚡ C++ Priority Scheduler & Voice Coach", expanded=False):
        if not S.cpp_topics:
            st.caption("Load extracted topics into the C++ engine to rank study priority and minutes.")
            if st.button("Load Topics into C++ Engine", type="primary", key="btn_load_cpp"):
                with st.spinner("Preparing topics for C++ engine..."):
                    try:
                        push_history()
                        S.cpp_topics = run_cancellable(
                            parse_topics_for_cpp,
                            topics_context=S.topics_result,
                            model_name=DEFAULT_MODEL,
                        )
                        persist_task()
                        st.rerun()
                    except Exception as e:
                        st.error(f"Could not load topics: {e}")
        else:
            total_mins = st.number_input(
                "Available revision time (minutes)",
                min_value=15,
                max_value=600,
                value=int(settings["default_revision_mins"]),
                step=15,
                key="cpp_total_mins",
            )
            freq_map = {3: "High", 2: "Medium", 1: "Low"}
            payload = []
            default_conf = int(settings["default_confidence"])

            for idx, item in enumerate(S.cpp_topics):
                weight = int(item.get("weight", 2))
                conf = st.slider(
                    f"{item['name']} · {freq_map.get(weight, 'Medium')} frequency",
                    min_value=0,
                    max_value=100,
                    value=default_conf,
                    key=f"conf_{S.active_id}_{idx}",
                )
                payload.append({"name": item["name"], "weight": weight, "confidence": conf})

            if st.button("Run Priority Engine", type="primary", key="btn_run_cpp"):
                try:
                    push_history()
                    S.cpp_report = run_cpp_engine(int(total_mins), payload)
                    S.voice_script = ""
                    S.audio_file_path = ""
                    persist_task()
                except Exception as e:
                    st.error(f"C++ engine error: {e}")

        if S.cpp_report:
            report = S.cpp_report
            rows = report.get("rows", [])
            allocated_sum = sum(int(r.get("Study Mins", 0) or 0) for r in rows)

            st.divider()
            m1, m2, m3 = st.columns(3)
            m1.metric("Readiness Score", f"{report.get('readiness', 0)}%")
            m2.metric("Topics Ranked", f"{len(rows)}")
            m3.metric("Allocated Time", f"{allocated_sum} mins")

            if rows:
                st.dataframe(rows, use_container_width=True, hide_index=True)

            if st.button("🔊 Generate Audio Plan", key="btn_gen_audio"):
                with st.spinner("Creating spoken revision plan..."):
                    try:
                        push_history()
                        script, audio_path = run_cancellable(
                            generate_voice_summary,
                            readiness=report.get("readiness", 0),
                            ranked_rows=rows,
                            output_audio_path=AUDIO_OUT,
                            model_name=DEFAULT_MODEL,
                            lang=settings.get("voice_lang", "en"),
                        )
                        S.voice_script = script
                        S.audio_file_path = audio_path
                        persist_task()
                    except Exception as e:
                        st.error(f"Audio generation failed: {e}")

            if S.audio_file_path and os.path.exists(S.audio_file_path):
                st.audio(S.audio_file_path, format="audio/mp3")
                if S.voice_script:
                    st.caption(S.voice_script)

    scope_title = S.title or "Current Material"
    hdr_c1, hdr_c2 = st.columns([4.2, 1.3], vertical_alignment="center")
    with hdr_c1:
        st.markdown(
            f"""
            <div class="chat-header-line">
                <div class="chat-header-title">💬 Study Chat · {html.escape(scope_title)}</div>
                <div class="chat-header-sub">Your questions appear on the right and Itachi AI replies on the left.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hdr_c2:
        toggle_label = "Show Chat" if S.chat_hidden else "Hide Chat"
        if st.button(toggle_label, use_container_width=True, key="btn_toggle_chat"):
            push_history()
            S.chat_hidden = not S.chat_hidden
            st.rerun()

    if S.chat_hidden:
        st.info("Chat section is hidden. Click 'Show Chat' to view it again.")
        return

    cmd1, cmd2, cmd3, cmd4 = st.columns(4, gap="small")
    with cmd1:
        if st.button("Explain simply", use_container_width=True, key="cmd_ru"):
            S.pending_command = "Explain all these topics clearly with practical examples."
    with cmd2:
        if st.button("Short revision notes", use_container_width=True, key="cmd_notes"):
            S.pending_command = "Create concise and high-yield bullet-point revision notes for the exam."
    with cmd3:
        if st.button("Most important questions", use_container_width=True, key="cmd_imp"):
            S.pending_command = "List the most important exam questions from this material along with concise answers."
    with cmd4:
        if st.button("Clear chat", use_container_width=True, key="btn_clear_chat"):
            push_history()
            S.chat_messages = []
            S.focused_msg_idx = None
            S.pending_command = ""
            persist_task()
            st.rerun()

    if S.pending_command:
        cmd_text = S.pending_command
        S.pending_command = ""
        _handle_chat_message(cmd_text)
        st.rerun()

    chat_scroll_box = st.container(height=420, border=True)
    with chat_scroll_box:
        if not S.chat_messages:
            st.caption("Ask a question or select a quick prompt—replies will appear here.")
        else:
            for idx, msg in enumerate(S.chat_messages):
                is_focus = (
                    S.focused_msg_idx is not None
                    and idx in (S.focused_msg_idx, S.focused_msg_idx + 1)
                )
                _render_chat_bubble(msg, idx, is_focus)

    user_q = st.chat_input(
        f"Ask anything about {scope_title}...",
        key="main_body_chat_input",
    )
    if user_q:
        _handle_chat_message(user_q)
        st.rerun()


# ───────────────────────── Two-Column Layout (Fixed Left Rail + Right Workspace) ─────────────────────────
left_pane, right_pane = st.columns([1.15, 2.85], gap="large")
logo_uri = get_logo_data_uri(LOGO_PATH)
logo_html = (
    f'<img src="{logo_uri}" class="brand-logo" alt="Itachi AI" />'
    if logo_uri
    else "<span>✦</span>"
)

with left_pane:
    with st.container(border=True, key="left_rail"):
        st.markdown(
            f"""
            <div class="left-brand-header">
                {logo_html}
                <span class="brand-name">Itachi AI</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("＋  New task", key="btn_new_task", type="primary", use_container_width=True):
            reset_workspace(record_history=True)
            st.rerun()

        st.markdown('<div class="sec-label">Chats & Recents</div>', unsafe_allow_html=True)
        saved_tasks = get_tasks()
        recents_box = st.container(key="recents")
        with recents_box:
            if not saved_tasks:
                st.caption("No saved chats yet.")
            else:
                for task in saved_tasks:
                    tid = task.get("id", "")
                    raw_title = task.get("title", "Untitled Task")
                    is_unread = bool(task.get("unread", False))
                    prefix = "• " if is_unread else ""
                    short_title = (
                        f"{prefix}{raw_title}"
                        if len(f"{prefix}{raw_title}") <= 24
                        else f"{prefix}{raw_title[:23]}…"
                    )
                    is_active = (
                        S.view == "home"
                        and tid == S.active_id
                        and bool(S.topics_result)
                    )
                    state = "active_" if is_active else ""
                    with st.container(key=f"recent_{state}{tid}"):
                        col_open, col_dots = st.columns([10, 2], gap="small", vertical_alignment="center")
                        with col_open:
                            if st.button(short_title, key=f"open_{tid}", use_container_width=True):
                                open_task(tid)
                                st.rerun()
                        with col_dots:
                            if st.button("⋮", key=f"dots_{tid}", help="More options"):
                                S.renaming_tid = None
                                S.open_menu_tid = None if S.open_menu_tid == tid else tid
                                st.rerun()

                    if S.renaming_tid == tid:
                        new_name = st.text_input(
                            "Rename chat",
                            value=raw_title,
                            key=f"rename_input_{tid}",
                            label_visibility="collapsed",
                        )
                        r_save, r_cancel = st.columns(2, gap="small")
                        with r_save:
                            if st.button("Save", key=f"rename_save_{tid}", type="primary", use_container_width=True):
                                rename_task(tid, new_name)
                                st.rerun()
                        with r_cancel:
                            if st.button("Cancel", key=f"rename_cancel_{tid}", use_container_width=True):
                                S.renaming_tid = None
                                st.rerun()

        if S.open_menu_tid:
            menu_tid = S.open_menu_tid
            menu_task = next((t for t in saved_tasks if t.get("id") == menu_tid), None)
            if menu_task:
                m_unread = bool(menu_task.get("unread", False))
                with st.container(key="recent_popup_menu"):
                    if st.button("↗  Share conversation", key=f"fwd_{menu_tid}", use_container_width=True):
                        push_history()
                        S.open_menu_tid = None
                        S.forward_id = menu_tid
                        S.view = "home"
                        st.rerun()
                    if st.button("📌  Pin", key=f"move_{menu_tid}", use_container_width=True):
                        move_to_top(menu_tid)
                        st.rerun()
                    if st.button("✏️  Rename", key=f"ren_{menu_tid}", use_container_width=True):
                        S.open_menu_tid = None
                        S.renaming_tid = menu_tid
                        st.rerun()
                    unread_lbl = "✓  Mark as read" if m_unread else "💬  Mark as unread"
                    if st.button(unread_lbl, key=f"unread_{menu_tid}", use_container_width=True):
                        toggle_unread(menu_tid)
                        st.rerun()
                    if st.button("📑  Duplicate", key=f"dup_{menu_tid}", use_container_width=True):
                        duplicate_task(menu_tid)
                        st.rerun()
                    if st.button("🗑️  Delete", key=f"del_{menu_tid}", use_container_width=True):
                        delete_task(menu_tid)
                        st.rerun()

        with st.container(key="rail_bottom_bar"):
            st.divider()
            acc_valid, _ = validate_account_credentials(
                account.get("name", ""), account.get("email", "")
            )
            display_name = (
                " ".join(str(account.get("name", "")).replace("*", "").split()).strip()
                if account.get("signed_in") and acc_valid
                else "Ammad Ahmad"
            )
            first_letter = html.escape(display_name[0].upper()) if display_name else "A"

            b_acc, b_gear = st.columns([6.5, 1], gap="small", vertical_alignment="center")
            with b_acc:
                with st.container(key="nav_account"):
                    st.markdown(
                        f'<span class="user-round-badge">{first_letter}</span>',
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        display_name,
                        key="btn_nav_account",
                        use_container_width=True,
                        help="Open Account",
                    ):
                        push_history()
                        S.view = "home" if S.view == "account" else "account"
                        st.rerun()
            with b_gear:
                if st.button("⚙️", key="nav_settings", help="Settings"):
                    push_history()
                    S.view = "home" if S.view == "settings" else "settings"
                    st.rerun()

with right_pane:
    with st.container(border=True, key="workspace"):
        top_nav_1, top_nav_2, top_nav_3 = st.columns([1.2, 1.2, 6.6], vertical_alignment="center")
        with top_nav_1:
            can_undo = len(S.history_stack) > 0
            if st.button("← Back", disabled=not can_undo, use_container_width=True, key="btn_undo_step"):
                if undo_last_step():
                    st.rerun()

        with top_nav_2:
            with st.popover("🕒 History", use_container_width=True):
                if not S.history_stack:
                    st.caption("No previous steps available.")
                else:
                    for idx in range(len(S.history_stack) - 1, -1, -1):
                        entry = S.history_stack[idx]
                        lbl = f"{entry.get('_label', 'Step')}"
                        if st.button(lbl, key=f"hist_jump_{idx}", use_container_width=True):
                            jump_to_history_index(idx)
                            st.rerun()

        with top_nav_3:
            user_sent_items = [
                (i, m.get("content", ""))
                for i, m in enumerate(S.chat_messages)
                if m.get("role") == "user"
            ]
            if not user_sent_items:
                st.caption("Your sent questions will appear here as quick-jump buttons.")
            else:
                st.caption("Your questions (click to highlight):")
                chip_cols = st.columns(min(len(user_sent_items), 5), gap="small")
                for c_idx, (msg_i, msg_txt) in enumerate(user_sent_items[-5:]):
                    short_q = msg_txt if len(msg_txt) <= 20 else msg_txt[:19] + "…"
                    with chip_cols[c_idx % len(chip_cols)]:
                        if st.button(f"💬 {short_q}", key=f"jump_user_q_{msg_i}", use_container_width=True):
                            S.chat_hidden = False
                            S.focused_msg_idx = msg_i
                            st.rerun()

        st.divider()

        if S.view == "settings":
            view_settings()
        elif S.view == "account":
            view_account()
        elif S.topics_result:
            view_workspace()
        else:
            view_empty_state()