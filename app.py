import os
import re
import time
import random
import base64
import math
import glob
import pathlib
import concurrent.futures
from io import BytesIO
from dataclasses import dataclass
from typing import Dict, List, Optional, Any, Tuple

import streamlit as st
import yaml

# --- PDF/Text processing ---
from PyPDF2 import PdfReader, PdfWriter

# Optional OCR libs (recommended on Spaces via packages.txt + requirements.txt)
try:
    import pytesseract  # type: ignore
except Exception:
    pytesseract = None

try:
    from pdf2image import convert_from_bytes  # type: ignore
except Exception:
    convert_from_bytes = None

try:
    from PIL import Image  # type: ignore
except Exception:
    Image = None

# --- AI SDKs ---
import google.generativeai as genai
from openai import OpenAI
import anthropic

try:
    from xai_sdk import Client as XAIClient  # type: ignore
    from xai_sdk.chat import user as xai_user, system as xai_system  # type: ignore
except Exception:
    XAIClient = None
    xai_user = None
    xai_system = None

# Optional: external prompt module
try:
    from prompts import BASE_SYSTEM_PROMPT  # type: ignore
except Exception:
    BASE_SYSTEM_PROMPT = ""


# =========================
# 1) CONFIG / CONSTANTS
# =========================

CORAL_COLOR = "#FF7F50"

AI_MODELS: Dict[str, List[str]] = {
    "gemini": [
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-2.5-flash-lite",
        "gemini-3-pro-preview",
    ],
    "openai": [
        "gpt-4o-mini",
        "gpt-4.1-mini",
    ],
    "anthropic": [
        # keep a few popular, user can still type custom model via advanced override if needed
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
        "claude-3-opus-20240229",
    ],
    "xai": [
        "grok-4-fast-reasoning",
        "grok-4-1-fast-non-reasoning",
    ],
}

LANG_LABELS = {"en": "English", "zh": "繁體中文"}
THEME_MODE_LABELS = {"light": "Light", "dark": "Dark"}

# 20 painter-based “WOW” themes
PAINTER_THEMES = [
    {"id": "vangogh_starry", "name_en": "Van Gogh · Starry Night", "name_zh": "梵谷·星夜",
     "primary": "#1B3B6F", "secondary": "#F4D03F", "accent": "#F39C12", "bg": "#0B1020"},
    {"id": "monet_waterlilies", "name_en": "Monet · Water Lilies", "name_zh": "莫內·睡蓮",
     "primary": "#5DADE2", "secondary": "#ABEBC6", "accent": "#F9E79F", "bg": "#F4F9FB"},
    {"id": "klimt_gold", "name_en": "Klimt · Golden Leaf", "name_zh": "克林姆·金色",
     "primary": "#D4AC0D", "secondary": "#FAD7A0", "accent": "#CD6155", "bg": "#FEF9E7"},
    {"id": "picasso_blue", "name_en": "Picasso · Blue Period", "name_zh": "畢卡索·藍色時期",
     "primary": "#154360", "secondary": "#5DADE2", "accent": "#A569BD", "bg": "#EBF5FB"},
    {"id": "hokusai_wave", "name_en": "Hokusai · Great Wave", "name_zh": "北齋·神奈川沖浪裏",
     "primary": "#154360", "secondary": "#1ABC9C", "accent": "#E67E22", "bg": "#ECF0F1"},
    {"id": "matisse_cutouts", "name_en": "Matisse · Cut-Outs", "name_zh": "馬諦斯·剪紙",
     "primary": "#E74C3C", "secondary": "#3498DB", "accent": "#F1C40F", "bg": "#FDFEFE"},
    {"id": "rothko_sunset", "name_en": "Rothko · Sunset Fields", "name_zh": "羅斯科·暮色",
     "primary": "#922B21", "secondary": "#E59866", "accent": "#AF601A", "bg": "#FDF2E9"},
    {"id": "dali_surreal", "name_en": "Dali · Surreal Sands", "name_zh": "達利·超現實",
     "primary": "#7D6608", "secondary": "#F8C471", "accent": "#1F618D", "bg": "#FEF5E7"},
    {"id": "turner_mist", "name_en": "Turner · Misty Harbor", "name_zh": "透納·迷霧港灣",
     "primary": "#566573", "secondary": "#AEB6BF", "accent": "#F7DC6F", "bg": "#F8F9F9"},
    {"id": "pollock_drip", "name_en": "Pollock · Drip Energy", "name_zh": "波洛克·飛濺",
     "primary": "#2E86C1", "secondary": "#F4D03F", "accent": "#C0392B", "bg": "#FBFCFC"},
    {"id": "seurat_pointillism", "name_en": "Seurat · Pointillism", "name_zh": "修拉·點彩",
     "primary": "#1F618D", "secondary": "#F7DC6F", "accent": "#52BE80", "bg": "#FDFEFE"},
    {"id": "frida_viva", "name_en": "Frida · Viva Color", "name_zh": "芙烈達·生命色塊",
     "primary": "#196F3D", "secondary": "#EC7063", "accent": "#F4D03F", "bg": "#FEF9E7"},
    {"id": "cezanne_mountains", "name_en": "Cézanne · Mountains", "name_zh": "塞尚·群山",
     "primary": "#2E86C1", "secondary": "#A9CCE3", "accent": "#58D68D", "bg": "#EBF5FB"},
    {"id": "bosch_fantasy", "name_en": "Bosch · Dreamscape", "name_zh": "波希·夢境",
     "primary": "#512E5F", "secondary": "#A569BD", "accent": "#F5B041", "bg": "#FDF2E9"},
    {"id": "rembrandt_chiaroscuro", "name_en": "Rembrandt · Chiaroscuro", "name_zh": "林布蘭·明暗",
     "primary": "#6E2C00", "secondary": "#CA6F1E", "accent": "#F7DC6F", "bg": "#FBEEE6"},
    {"id": "vermeer_light", "name_en": "Vermeer · Soft Light", "name_zh": "維梅爾·靜光",
     "primary": "#1F618D", "secondary": "#F7DC6F", "accent": "#A2D9CE", "bg": "#FEF9E7"},
    {"id": "kandinsky_abstract", "name_en": "Kandinsky · Abstract Rhythm", "name_zh": "康丁斯基·抽象律動",
     "primary": "#2E86C1", "secondary": "#F4D03F", "accent": "#E74C3C", "bg": "#FBFCFC"},
    {"id": "chagall_dream", "name_en": "Chagall · Midnight Dream", "name_zh": "夏卡爾·午夜夢",
     "primary": "#1A237E", "secondary": "#5C6BC0", "accent": "#FFCA28", "bg": "#E8EAF6"},
    {"id": "yayoi_polka", "name_en": "Yayoi Kusama · Polka Infinity", "name_zh": "草間彌生·圓點無限",
     "primary": "#C0392B", "secondary": "#F7DC6F", "accent": "#27AE60", "bg": "#FDEDEC"},
    {"id": "haring_pop", "name_en": "Keith Haring · Pop Lines", "name_zh": "哈林·塗鴉線條",
     "primary": "#212F3C", "secondary": "#E74C3C", "accent": "#F1C40F", "bg": "#FDFEFE"},
]

DEFAULT_MAX_TOKENS = 12000

I18N = {
    "en": {
        "title": "Agentic AI Document Intelligence Studio · Painter Edition",
        "subtitle": "Document → OCR → Organized Markdown → Agent Chains → Intelligence",
        "settings": "Settings",
        "api_keys": "API Keys (Client-Side Only)",
        "theme": "Painter Style",
        "jackpot": "Style Jackpot",
    },
    "zh": {
        "title": "Agentic AI 文件智慧工作室 · 畫家風格版",
        "subtitle": "文件 → OCR → 結構化 Markdown → 多代理鏈 → 智慧輸出",
        "settings": "設定",
        "api_keys": "API 金鑰（僅存記憶體）",
        "theme": "畫家風格",
        "jackpot": "風格轉盤",
    },
}


# =========================
# 2) DATA STRUCTURES
# =========================

@dataclass
class AgentConfig:
    id: str
    name: str
    description: str
    model: str
    max_tokens: int
    temperature: float
    system_prompt: str
    provider: str
    skills: List[str]


@dataclass
class AppState:
    language: str = "en"
    theme_mode: str = "light"
    current_theme_id: str = PAINTER_THEMES[0]["id"]
    health: int = 100
    mana: int = 100
    experience: int = 0
    level: int = 1
    api_keys: Dict[str, Optional[str]] = None


# =========================
# 3) HELPERS
# =========================

def now_ts() -> str:
    return time.strftime("%H:%M:%S")


def log_event(kind: str, msg: str):
    st.session_state.execution_log.append({"time": now_ts(), "type": kind, "msg": msg})


def clamp(n: float, a: float, b: float) -> float:
    return max(a, min(b, n))


def safe_read_text(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def safe_write_text(path: str, content: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def parse_page_ranges(spec: str, max_pages: int) -> List[int]:
    """
    spec examples:
      "1-5, 10, 15-20" (1-based)
    returns 0-based sorted unique page indexes within [0, max_pages-1]
    """
    spec = (spec or "").strip()
    if not spec:
        return []
    out = set()
    parts = [p.strip() for p in spec.split(",") if p.strip()]
    for part in parts:
        m = re.match(r"^(\d+)\s*-\s*(\d+)$", part)
        if m:
            a = int(m.group(1))
            b = int(m.group(2))
            if a > b:
                a, b = b, a
            for x in range(a, b + 1):
                idx = x - 1
                if 0 <= idx < max_pages:
                    out.add(idx)
        else:
            if part.isdigit():
                idx = int(part) - 1
                if 0 <= idx < max_pages:
                    out.add(idx)
    return sorted(out)


def pdf_bytes_trim_pages(pdf_bytes: bytes, pages_0_based: List[int]) -> bytes:
    reader = PdfReader(BytesIO(pdf_bytes))
    writer = PdfWriter()
    for p in pages_0_based:
        if 0 <= p < len(reader.pages):
            writer.add_page(reader.pages[p])
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def render_pdf_viewer(uploaded_file):
    if not uploaded_file:
        return
    b64 = base64.b64encode(uploaded_file.getvalue()).decode("utf-8")
    pdf_display = (
        f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="650" '
        f'type="application/pdf"></iframe>'
    )
    st.markdown(pdf_display, unsafe_allow_html=True)


def extract_pdf_pages_text(uploaded_file, selected_pages: List[int]) -> str:
    if not uploaded_file:
        return ""
    reader = PdfReader(uploaded_file)
    texts = []
    for p in selected_pages:
        if 0 <= p < len(reader.pages):
            try:
                page_text = reader.pages[p].extract_text() or ""
            except Exception:
                page_text = ""
            texts.append(f"\n\n--- Page {p+1} ---\n{page_text}")
    return "\n".join(texts).strip()


# =========================
# 4) SKILL.md PARSING + INJECTION
# =========================

def parse_skill_sections(skill_md: str) -> Dict[str, str]:
    """
    Simple heading-based parser:
      ## skill_name
      ...content...
    returns dict skill_name -> content block (excluding heading)
    """
    if not skill_md.strip():
        return {}
    lines = skill_md.splitlines()
    sections: Dict[str, List[str]] = {}
    current = None
    for line in lines:
        m = re.match(r"^\s*##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1).strip()
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def build_system_prompt_with_skills(agent_prompt: str, agent_skills: List[str], skill_md: str) -> str:
    base = (BASE_SYSTEM_PROMPT or "").strip()
    a = (agent_prompt or "").strip()
    skills_text = ""
    sections = parse_skill_sections(skill_md)
    if agent_skills:
        picked = []
        for s in agent_skills:
            if s in sections and sections[s].strip():
                picked.append(f"## {s}\n{sections[s]}")
        if picked:
            skills_text = "\n\n".join(picked)
        else:
            # fallback: include whole SKILL.md if skills specified but headings missing
            skills_text = skill_md.strip()
    else:
        # if no skills specified, still allow global SKILL.md to act as constraints
        skills_text = skill_md.strip()

    chunks = [c for c in [base, a, skills_text] if c]
    return "\n\n".join(chunks).strip()


# =========================
# 5) agents.yaml LOAD + NORMALIZATION
# =========================

def normalize_agents_yaml(raw: Any) -> Dict[str, Any]:
    """
    Accepts flexible schemas and aligns to:
    agents:
      - id, name, description, provider, model, temperature, max_tokens, system_prompt, skills
    """
    if not isinstance(raw, dict):
        return {"agents": []}

    agents_in = raw.get("agents", raw.get("agent", raw.get("items", [])))
    if not isinstance(agents_in, list):
        agents_in = []

    out_agents = []
    for i, a in enumerate(agents_in):
        if not isinstance(a, dict):
            continue
        name = a.get("name") or a.get("title") or f"Agent {i+1}"
        aid = a.get("id") or a.get("slug") or re.sub(r"[^a-z0-9_]+", "_", str(name).lower()).strip("_") or f"agent_{i+1}"
        provider = a.get("provider") or a.get("backend") or "gemini"

        # allow "default_model" as spec mentioned
        model = a.get("model") or a.get("default_model")
        if not model:
            model = AI_MODELS.get(provider, ["gpt-4o-mini"])[0]

        max_tokens = int(a.get("max_tokens", DEFAULT_MAX_TOKENS) or DEFAULT_MAX_TOKENS)
        temperature = float(a.get("temperature", 0.2) or 0.2)

        system_prompt = a.get("system_prompt") or a.get("prompt") or a.get("system") or ""
        description = a.get("description") or a.get("role") or ""
        skills = a.get("skills") or []
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.split(",") if s.strip()]
        if not isinstance(skills, list):
            skills = []

        out_agents.append(
            {
                "id": aid,
                "name": str(name),
                "description": str(description),
                "provider": str(provider),
                "model": str(model),
                "max_tokens": int(clamp(max_tokens, 256, DEFAULT_MAX_TOKENS)),
                "temperature": float(clamp(temperature, 0.0, 1.0)),
                "system_prompt": str(system_prompt),
                "skills": skills,
            }
        )
    return {"agents": out_agents}


def load_agents_yaml(path: str) -> List[AgentConfig]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    aligned = normalize_agents_yaml(raw)
    agents: List[AgentConfig] = []
    for a in aligned.get("agents", []):
        agents.append(
            AgentConfig(
                id=a["id"],
                name=a["name"],
                description=a.get("description", ""),
                model=a.get("model", "gemini-2.5-flash"),
                max_tokens=int(a.get("max_tokens", DEFAULT_MAX_TOKENS)),
                temperature=float(a.get("temperature", 0.2)),
                system_prompt=a.get("system_prompt", ""),
                provider=a.get("provider", "gemini"),
                skills=a.get("skills", []) or [],
            )
        )
    return agents


# =========================
# 6) SESSION INIT
# =========================

def init_session_state():
    if "app_state" not in st.session_state:
        st.session_state.app_state = AppState(
            api_keys={
                "gemini": os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"),
                "openai": os.getenv("OPENAI_API_KEY"),
                "anthropic": os.getenv("ANTHROPIC_API_KEY"),
                "xai": os.getenv("XAI_API_KEY"),
            }
        )

    if "skill_md" not in st.session_state:
        st.session_state.skill_md = safe_read_text("SKILL.md")

    if "agents" not in st.session_state:
        st.session_state.agents = load_agents_yaml("agents.yaml")

    if "pipeline_results" not in st.session_state:
        st.session_state.pipeline_results = {}
    if "pipeline_inputs" not in st.session_state:
        st.session_state.pipeline_inputs = {}
    if "pipeline_view_modes" not in st.session_state:
        st.session_state.pipeline_view_modes = {}
    if "execution_log" not in st.session_state:
        st.session_state.execution_log = []
    if "metrics" not in st.session_state:
        st.session_state.metrics = {
            "total_runs": 0,
            "provider_calls": {"gemini": 0, "openai": 0, "anthropic": 0, "xai": 0},
            "tokens_used": 0,
            "last_run_duration": 0.0,
            "last_error": "",
        }
    if "agent_status" not in st.session_state:
        st.session_state.agent_status = {a.id: "idle" for a in st.session_state.agents}

    if "ocr_text" not in st.session_state:
        st.session_state.ocr_text = ""

    if "doc_workspace" not in st.session_state:
        st.session_state.doc_workspace = {
            "raw_text": "",
            "organized_md": "",
            "keywords": "Class I, Class II, Class III, 510(k), contraindication, adverse event",
        }

    if "note_content" not in st.session_state:
        st.session_state.note_content = ""

    if "toc_md" not in st.session_state:
        st.session_state.toc_md = ""

    if "uploaded_pdf_bytes" not in st.session_state:
        st.session_state.uploaded_pdf_bytes = None


# =========================
# 7) THEME & STYLING
# =========================

def get_current_theme() -> Dict[str, str]:
    theme_id = st.session_state.app_state.current_theme_id
    for theme in PAINTER_THEMES:
        if theme["id"] == theme_id:
            return theme
    return PAINTER_THEMES[0]


def inject_global_css():
    theme = get_current_theme()
    mode = st.session_state.app_state.theme_mode

    bg_color = theme["bg"] if mode == "light" else "#05080F"
    text_color = "#0B1725" if mode == "light" else "#ECF0F1"

    css = f"""
    <style>
    :root {{
        --primary: {theme["primary"]};
        --secondary: {theme["secondary"]};
        --accent: {theme["accent"]};
        --bg-color: {bg_color};
        --text-color: {text_color};
        --coral: {CORAL_COLOR};
    }}
    html, body, [class*="css"] {{
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, "Apple Color Emoji", "Segoe UI Emoji";
    }}
    body {{
        background: radial-gradient(circle at top, var(--bg-color) 0%, #02040f 100%);
        color: var(--text-color);
    }}
    .nordic-card {{
        background: rgba(255, 255, 255, 0.06);
        border-radius: 16px;
        padding: 1.0rem 1.2rem;
        border: 1px solid rgba(255,255,255,0.12);
        backdrop-filter: blur(18px);
    }}
    .nordic-badge {{
        border-radius: 999px;
        padding: 0.1rem 0.8rem;
        font-size: 0.7rem;
        border: 1px solid rgba(255,255,255,0.3);
        margin-left: .35rem;
    }}
    .mana-orb {{
        width: 76px;
        height: 76px;
        border-radius: 50%;
        background: radial-gradient(circle at 30% 30%, #ffffff, var(--accent));
        box-shadow: 0 0 22px rgba(130, 224, 170, 0.72);
        position: relative;
    }}
    .mana-orb-inner {{
        position: absolute;
        inset: 10px;
        border-radius: 50%;
        background: radial-gradient(circle at 20% 20%, rgba(255,255,255,0.8), transparent);
        animation: pulse 2.2s infinite;
    }}
    @keyframes pulse {{
        0% {{ box-shadow: 0 0 0 0 rgba(130,224,170,0.55); }}
        70% {{ box-shadow: 0 0 0 18px rgba(130,224,170,0); }}
        100% {{ box-shadow: 0 0 0 0 rgba(130,224,170,0); }}
    }}
    .status-dot {{
        height: 10px; width: 10px; border-radius: 50%;
        display: inline-block; margin-right: 6px; transform: translateY(1px);
    }}
    .status-dot-idle {{ background: #95A5A6; }}
    .status-dot-running {{ background: #F4D03F; animation: blink 1s infinite; }}
    .status-dot-success {{ background: #2ECC71; }}
    .status-dot-error {{ background: #E74C3C; }}
    @keyframes blink {{
        0% {{ opacity: 0.2; }}
        50% {{ opacity: 1; }}
        100% {{ opacity: 0.2; }}
    }}
    .coral-text {{ color: var(--coral); font-weight: 650; }}
    .mini-muted {{ opacity: .78; font-size: .86rem; }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


# =========================
# 8) API KEY HANDLING (env-first, UI fallback)
# =========================

def get_api_key(provider: str) -> Optional[str]:
    key_env = None
    if provider == "gemini":
        key_env = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
    elif provider == "openai":
        key_env = os.getenv("OPENAI_API_KEY")
    elif provider == "anthropic":
        key_env = os.getenv("ANTHROPIC_API_KEY")
    elif provider == "xai":
        key_env = os.getenv("XAI_API_KEY")

    if key_env:
        st.session_state.app_state.api_keys[provider] = key_env
        return key_env

    return st.session_state.app_state.api_keys.get(provider)


def api_key_input_ui():
    lang = st.session_state.app_state.language
    st.subheader(I18N[lang]["api_keys"])
    st.caption(
        "Env secrets are preferred on Hugging Face Spaces. "
        "If no env key exists, you can input it here; it stays in memory only."
    )

    cols = st.columns(4)
    providers = ["gemini", "openai", "anthropic", "xai"]
    labels = ["Google Gemini", "OpenAI", "Anthropic", "Grok (xAI)"]

    for col, provider, label in zip(cols, providers, labels):
        with col:
            env_present = (
                (provider == "gemini" and (os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"))) or
                (provider == "openai" and os.getenv("OPENAI_API_KEY")) or
                (provider == "anthropic" and os.getenv("ANTHROPIC_API_KEY")) or
                (provider == "xai" and os.getenv("XAI_API_KEY"))
            )
            if env_present:
                st.success(f"{label}: ●●●●●● [System Default]")
            else:
                val = st.text_input(f"{label} API Key", type="password", key=f"{provider}_manual_api_key")
                if val:
                    st.session_state.app_state.api_keys[provider] = val


# =========================
# 9) PROVIDER CALLS + RETRY
# =========================

def retry_with_backoff(fn, *, max_attempts=4, base_delay=0.8, max_delay=10.0, retry_on=(429, 500, 502, 503, 504)):
    """
    Generic jittered exponential backoff.
    - For SDKs that raise exceptions without status codes, we still retry on certain message patterns.
    """
    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            should_retry = any(x in msg for x in ["rate limit", "429", "timeout", "temporarily", "overloaded", "try again"])  # heuristic
            if not should_retry and attempt >= max_attempts:
                raise
            delay = min(max_delay, base_delay * (2 ** (attempt - 1)) + random.random() * 0.25)
            time.sleep(delay)
    raise last_err  # pragma: no cover


def call_gemini(model: str, system_prompt: str, user_input: str,
                max_tokens: int, temperature: float, api_key: str) -> str:
    genai.configure(api_key=api_key)
    model_client = genai.GenerativeModel(
        model_name=model,
        system_instruction=system_prompt or (BASE_SYSTEM_PROMPT or None),
    )

    def _go():
        return model_client.generate_content(
            [user_input],
            generation_config={"temperature": float(temperature), "max_output_tokens": int(max_tokens)},
        )

    try:
        response = retry_with_backoff(_go)
    except Exception as e:
        msg = str(e)
        upper_msg = msg.upper()
        if "SAFETY" in upper_msg or "HARM_" in upper_msg:
            return (
                "⚠️ Gemini blocked the input due to safety policy.\n"
                "Try rephrasing or use another provider for this step."
            )
        return f"⚠️ Gemini call failed: {msg}"

    try:
        return response.text
    except Exception:
        # best-effort fallback parsing
        if hasattr(response, "candidates") and response.candidates:
            parts = response.candidates[0].content.parts
            txt = "".join(getattr(p, "text", "") for p in parts if hasattr(p, "text"))
            if txt.strip():
                return txt
        return "⚠️ Unable to parse text from Gemini response."


def call_openai(model: str, system_prompt: str, user_input: str,
                max_tokens: int, temperature: float, api_key: str) -> Tuple[str, int]:
    client = OpenAI(api_key=api_key)
    sys = system_prompt.strip() if system_prompt.strip() else "You are a helpful assistant."
    messages = [{"role": "system", "content": sys}, {"role": "user", "content": user_input}]

    def _go():
        return client.chat.completions.create(
            model=model, messages=messages, max_tokens=max_tokens, temperature=temperature
        )

    resp = retry_with_backoff(_go)
    out = resp.choices[0].message.content or ""
    used = 0
    try:
        used = int(resp.usage.total_tokens or 0)
    except Exception:
        used = 0
    return out, used


def call_anthropic(model: str, system_prompt: str, user_input: str,
                   max_tokens: int, temperature: float, api_key: str) -> Tuple[str, int]:
    client = anthropic.Anthropic(api_key=api_key)

    def _go():
        return client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt if system_prompt else (BASE_SYSTEM_PROMPT or ""),
            messages=[{"role": "user", "content": user_input}],
        )

    m = retry_with_backoff(_go)
    out = "".join(block.text for block in m.content if hasattr(block, "text"))
    used = 0
    try:
        # anthropic python SDK varies; best effort:
        used = int(getattr(m, "usage", {}).get("input_tokens", 0) + getattr(m, "usage", {}).get("output_tokens", 0))  # type: ignore
    except Exception:
        used = 0
    return out, used


def call_xai(model: str, system_prompt: str, user_input: str,
             max_tokens: int, temperature: float, api_key: str) -> Tuple[str, int]:
    if XAIClient is None:
        raise RuntimeError("xai_sdk not installed. Add it to requirements.txt to use Grok models.")
    client = XAIClient(api_key=api_key, timeout=3600)
    chat = client.chat.create(model=model)
    chat.append(xai_system(system_prompt or "You are Grok, a highly intelligent, helpful AI assistant."))
    chat.append(xai_user(user_input))

    def _go():
        return chat.sample(max_output_tokens=max_tokens, temperature=temperature)

    response = retry_with_backoff(_go)
    return response.content or "", 0


def run_agent(agent: AgentConfig, input_text: str) -> str:
    provider = agent.provider
    api_key = get_api_key(provider)
    if not api_key:
        raise RuntimeError(f"No API key configured for provider '{provider}'")

    # inject SKILL.md + BASE_SYSTEM_PROMPT
    system_prompt = build_system_prompt_with_skills(agent.system_prompt, agent.skills, st.session_state.skill_md)
    model = agent.model
    t0 = time.time()
    st.session_state.agent_status[agent.id] = "running"

    out = ""
    used_tokens = 0

    if provider == "gemini":
        out = call_gemini(model, system_prompt, input_text, agent.max_tokens, agent.temperature, api_key)
    elif provider == "openai":
        out, used_tokens = call_openai(model, system_prompt, input_text, agent.max_tokens, agent.temperature, api_key)
    elif provider == "anthropic":
        out, used_tokens = call_anthropic(model, system_prompt, input_text, agent.max_tokens, agent.temperature, api_key)
    elif provider == "xai":
        out, used_tokens = call_xai(model, system_prompt, input_text, agent.max_tokens, agent.temperature, api_key)
    else:
        st.session_state.agent_status[agent.id] = "error"
        raise ValueError(f"Unsupported provider: {provider}")

    duration = time.time() - t0
    st.session_state.metrics["provider_calls"][provider] += 1
    st.session_state.metrics["total_runs"] += 1
    st.session_state.metrics["last_run_duration"] = duration
    st.session_state.metrics["tokens_used"] += int(max(0, used_tokens))

    # Gamified meters
    st.session_state.app_state.mana = max(0, st.session_state.app_state.mana - 20)
    st.session_state.app_state.experience += 10
    st.session_state.app_state.level = 1 + st.session_state.app_state.experience // 100

    st.session_state.agent_status[agent.id] = "success"
    return out


def run_ad_hoc_llm(provider: str, model: str, system_prompt: str, user_prompt: str,
                   max_tokens: int, temperature: float) -> str:
    dummy = AgentConfig(
        id="adhoc",
        name="AdHoc",
        description="",
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system_prompt=system_prompt,
        provider=provider,
        skills=[],
    )
    # For ad-hoc, don't use agent_status (keep stable)
    return run_agent(dummy, user_prompt)


# =========================
# 10) WOW STATUS + HEADER + DASH
# =========================

def wow_header():
    theme = get_current_theme()
    lang = st.session_state.app_state.language
    name = theme["name_en"] if lang == "en" else theme["name_zh"]
    st.markdown(
        f"""
        <div style="display:flex;align-items:flex-end;justify-content:space-between;margin: .6rem 0 1.0rem 0;">
          <div>
            <h1 style="margin:0;line-height:1.1;">{I18N[lang]["title"]}</h1>
            <div class="mini-muted" style="margin-top:.25rem;">
              {I18N[lang]["subtitle"]} · <span class="coral-text">{name}</span>
            </div>
          </div>
          <div style="text-align:right;">
            <span class="nordic-badge">WOW UI</span>
            <span class="nordic-badge">agents.yaml</span>
            <span class="nordic-badge">SKILL.md</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def wow_status_bar():
    app = st.session_state.app_state
    col1, col2, col3, col4 = st.columns([1, 1, 1, 2])

    with col1:
        st.markdown("**Health**")
        st.progress(app.health / 100)
    with col2:
        st.markdown("**Mana**")
        st.progress(app.mana / 100)
    with col3:
        st.metric("Level", app.level, help="Level based on cumulative XP")
        st.caption(f"XP: {app.experience}")
    with col4:
        st.markdown(
            """
            <div style="display:flex;align-items:center;gap:1rem;">
              <div class="mana-orb"><div class="mana-orb-inner"></div></div>
              <div style="flex:1;">
                <div class="mini-muted">Regulatory Load Meter</div>
            """,
            unsafe_allow_html=True,
        )
        stress = max(0, 100 - app.health)
        st.progress(stress / 100, text=f"Stress: {stress}%")
        st.markdown("</div></div>", unsafe_allow_html=True)

    unlocked = []
    if app.experience >= 50:
        unlocked.append("First Bloom Reviewer (50+ XP)")
    if app.experience >= 200:
        unlocked.append("Seasoned Reviewer (200+ XP)")
    if st.session_state.metrics["total_runs"] >= 10:
        unlocked.append("Ten Runs of Clarity (10+ AI calls)")

    if unlocked:
        st.markdown(
            "<div class='nordic-card'><strong>Achievements</strong><br>" +
            "<br>".join([f"• {x}" for x in unlocked]) +
            "</div>",
            unsafe_allow_html=True,
        )


def style_jackpot():
    lang = st.session_state.app_state.language
    if st.button(f"🎰 {I18N[lang]['jackpot']}"):
        theme = random.choice(PAINTER_THEMES)
        st.session_state.app_state.current_theme_id = theme["id"]
        st.toast(f"Theme → {theme['name_en']} / {theme['name_zh']}")


def render_agent_status_bar():
    agents = st.session_state.agents
    if not agents:
        return
    st.markdown("##### 🔄 Agent Status")
    cols = st.columns(len(agents))
    for col, agent in zip(cols, agents):
        status = st.session_state.agent_status.get(agent.id, "idle")
        with col:
            st.markdown(
                f"""
                <div style="font-size:0.8rem;">
                  <span class="status-dot status-dot-{status}"></span>
                  <strong>{agent.name}</strong><br>
                  <span class="mini-muted">{status}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )


# =========================
# 11) KEYWORD HIGHLIGHT / ORGANIZE
# =========================

def parse_keywords_csv(s: str) -> List[str]:
    if not (s or "").strip():
        return []
    return [x.strip() for x in s.split(",") if x.strip()]


def highlight_keywords_coral(md: str, keywords: List[str]) -> str:
    if not md.strip() or not keywords:
        return md
    out = md
    # naive (but predictable) highlighting; advanced users can disable by clearing keywords
    for kw in sorted(set(keywords), key=len, reverse=True):
        if not kw:
            continue
        out = out.replace(kw, f"<span style='color:{CORAL_COLOR};font-weight:650;'>{kw}</span>")
    return out


def parse_keyword_color_pairs(keyword_spec: str) -> List[Tuple[str, str]]:
    """
    Format: 'keyword1#FF0000, keyword2#00FF00, keyword3'
    If color omitted, coral is used.
    """
    pairs = []
    for part in (keyword_spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "#" in part:
            kw, color = part.split("#", 1)
            kw = kw.strip()
            color = "#" + color.strip().lstrip("#")
        else:
            kw = part
            color = CORAL_COLOR
        pairs.append((kw, color))
    return pairs


def highlight_keywords_colored(text: str, keyword_spec: str) -> str:
    if not (keyword_spec or "").strip():
        return text
    pairs = parse_keyword_color_pairs(keyword_spec)
    highlighted = text
    for kw, color in pairs:
        if not kw:
            continue
        highlighted = highlighted.replace(
            kw,
            f"<span style='color:{color};font-weight:650;'>{kw}</span>",
        )
    return highlighted


# =========================
# 12) OCR PIPELINE (Trim + OCR + Transform)
# =========================

def gemini_vision_ocr_pdf_pages_to_markdown(
    pdf_bytes: bytes,
    pages_0_based: List[int],
    model: str,
    api_key: str,
    language_hint: str = "English",
    max_tokens: int = 6000,
    temperature: float = 0.1,
) -> str:
    if convert_from_bytes is None or Image is None:
        raise RuntimeError("pdf2image/Pillow not installed. Add to requirements.txt for vision OCR.")

    genai.configure(api_key=api_key)
    m = genai.GenerativeModel(model_name=model)

    prompt = (
        "You are a high-fidelity OCR engine.\n"
        "Task: Convert the page image into clean Markdown that preserves tables, headings, bullets.\n"
        "Rules:\n"
        "- Do not invent content.\n"
        "- Keep numbers, units, and table alignment carefully.\n"
        f"- Language hint: {language_hint}\n"
        "- Output only Markdown.\n"
    )

    # convert only selected pages: easiest is to trim first, then convert all
    trimmed_bytes = pdf_bytes_trim_pages(pdf_bytes, pages_0_based)
    images = convert_from_bytes(trimmed_bytes, dpi=220)  # higher dpi for better OCR

    md_pages = []
    for i, img in enumerate(images, start=1):
        buf = BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()

        def _go():
            return m.generate_content(
                [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/png", "data": data}},
                ],
                generation_config={"temperature": float(temperature), "max_output_tokens": int(max_tokens)},
            )

        resp = retry_with_backoff(_go)
        md = getattr(resp, "text", "") or ""
        md_pages.append(f"\n\n--- OCR Page {i} ---\n\n{md}")

    return "\n".join(md_pages).strip()


def local_tesseract_ocr_pdf_pages(pdf_bytes: bytes, pages_0_based: List[int], lang_code: str = "eng") -> str:
    if pytesseract is None or convert_from_bytes is None or Image is None:
        raise RuntimeError("Local OCR requires pytesseract + pdf2image + Pillow + system tesseract.")
    trimmed_bytes = pdf_bytes_trim_pages(pdf_bytes, pages_0_based)
    images = convert_from_bytes(trimmed_bytes, dpi=250)

    texts = []
    for i, img in enumerate(images, start=1):
        text = pytesseract.image_to_string(img, lang=lang_code)  # type: ignore
        texts.append(f"\n\n--- OCR Page {i} ---\n{text}")
    return "\n".join(texts).strip()


def llm_cleanup_to_markdown(provider: str, model: str, raw_text: str, keywords: List[str]) -> str:
    sys_prompt = (
        "You are a document transformation engine.\n"
        "Convert the provided raw OCR/text into well-structured Markdown.\n"
        "- Use headings, bullets, and tables where appropriate.\n"
        "- Do not invent content.\n"
        f"- Wrap important keywords in <span style='color:{CORAL_COLOR};font-weight:650;'>keyword</span>.\n"
        f"Suggested keywords: {', '.join(keywords[:50]) if keywords else 'N/A'}\n"
        "Output only Markdown."
    )
    out = run_ad_hoc_llm(
        provider=provider,
        model=model,
        system_prompt=sys_prompt,
        user_prompt=raw_text,
        max_tokens=DEFAULT_MAX_TOKENS,
        temperature=0.2,
    )
    return out


# =========================
# 13) TAB: DOCUMENT WORKSPACE (Trim/OCR/Transform)
# =========================

def document_workspace_tab():
    st.subheader("🧠 Document Workspace · Trim + OCR + Organize Markdown")

    left, right = st.columns([2, 1])

    with left:
        st.markdown("**1) Upload PDF / Paste text**")
        up = st.file_uploader("Upload PDF", type=["pdf"], key="dw_pdf")
        pasted = st.text_area("Or paste text/markdown", height=180, key="dw_paste")

        if up is not None:
            st.session_state.uploaded_pdf_bytes = up.getvalue()

        with st.expander("Preview PDF"):
            if up is not None:
                render_pdf_viewer(up)
            else:
                st.info("Upload a PDF to preview.")

        st.markdown("---")
        st.markdown("**2) Trim + OCR**")

        pages_spec = st.text_input(
            "Page ranges (1-based): e.g. 1-5, 10, 15-20",
            value="1-3",
            key="dw_pages_spec",
        )

        ocr_mode = st.selectbox(
            "OCR mode",
            options=[
                "Text Extract (fast, digital PDFs)",
                "Local OCR (Tesseract)",
                "Vision OCR (Gemini)",
                "Hybrid (Local OCR → LLM cleanup)",
            ],
            key="dw_ocr_mode",
        )

        ocr_lang = st.selectbox(
            "OCR language hint",
            options=["English", "繁體中文 / Traditional Chinese"],
            key="dw_ocr_lang",
        )

        kw = st.text_input(
            "Keywords to highlight (comma-separated)",
            value=st.session_state.doc_workspace.get("keywords", ""),
            key="dw_keywords",
        )
        st.session_state.doc_workspace["keywords"] = kw

        run_ocr = st.button("✨ Run Trim + OCR", type="primary", key="dw_run_ocr")

        if run_ocr:
            pdf_bytes = st.session_state.uploaded_pdf_bytes
            if not pdf_bytes and not pasted.strip():
                st.error("Please upload a PDF or paste text.")
            else:
                keywords = parse_keywords_csv(kw)
                if pdf_bytes:
                    reader = PdfReader(BytesIO(pdf_bytes))
                    pages = parse_page_ranges(pages_spec, len(reader.pages))
                    if not pages:
                        st.error("No valid pages selected. Please check your page range input.")
                    else:
                        try:
                            if ocr_mode == "Text Extract (fast, digital PDFs)":
                                # use extract_text on selected pages
                                tmp_up = BytesIO(pdf_bytes)
                                tmp_reader = PdfReader(tmp_up)
                                parts = []
                                for p in pages:
                                    try:
                                        t = tmp_reader.pages[p].extract_text() or ""
                                    except Exception:
                                        t = ""
                                    parts.append(f"\n\n--- Page {p+1} ---\n{t}")
                                raw_text = "\n".join(parts).strip()

                                st.session_state.doc_workspace["raw_text"] = raw_text
                                # organize to markdown via LLM (optional) or simple highlight
                                if raw_text.strip():
                                    # quick transform: treat as markdown-ish, just highlight keywords
                                    md = highlight_keywords_coral(raw_text, keywords)
                                    st.session_state.doc_workspace["organized_md"] = md
                                    log_event("success", "Text extracted and keyword-highlighted.")
                                else:
                                    st.warning("No text extracted. Use OCR modes for image PDFs.")

                            elif ocr_mode == "Local OCR (Tesseract)":
                                lang_code = "eng"
                                if "繁體" in ocr_lang:
                                    # best-effort: 'chi_tra' if installed
                                    lang_code = "chi_tra"
                                raw_text = local_tesseract_ocr_pdf_pages(pdf_bytes, pages, lang_code=lang_code)
                                st.session_state.doc_workspace["raw_text"] = raw_text
                                log_event("success", "Local OCR completed.")
                                md = llm_cleanup_to_markdown(
                                    provider="gemini" if get_api_key("gemini") else "openai",
                                    model="gemini-2.5-flash" if get_api_key("gemini") else "gpt-4o-mini",
                                    raw_text=raw_text,
                                    keywords=keywords,
                                )
                                st.session_state.doc_workspace["organized_md"] = md
                                log_event("success", "LLM Markdown cleanup completed.")

                            elif ocr_mode == "Vision OCR (Gemini)":
                                api_key = get_api_key("gemini")
                                if not api_key:
                                    raise RuntimeError("Gemini API key required for Vision OCR.")
                                model = st.session_state.get("dw_vision_model", "gemini-2.5-flash")
                                md = gemini_vision_ocr_pdf_pages_to_markdown(
                                    pdf_bytes=pdf_bytes,
                                    pages_0_based=pages,
                                    model=model,
                                    api_key=api_key,
                                    language_hint=ocr_lang,
                                    max_tokens=6000,
                                    temperature=0.1,
                                )
                                st.session_state.doc_workspace["raw_text"] = md
                                # already markdown; apply coral highlight post-pass
                                st.session_state.doc_workspace["organized_md"] = highlight_keywords_coral(md, keywords)
                                log_event("success", "Gemini Vision OCR completed.")

                            else:  # Hybrid
                                lang_code = "eng"
                                if "繁體" in ocr_lang:
                                    lang_code = "chi_tra"
                                raw_text = local_tesseract_ocr_pdf_pages(pdf_bytes, pages, lang_code=lang_code)
                                st.session_state.doc_workspace["raw_text"] = raw_text
                                log_event("success", "Hybrid: local OCR completed.")
                                md = llm_cleanup_to_markdown(
                                    provider="gemini" if get_api_key("gemini") else "openai",
                                    model="gemini-2.5-flash" if get_api_key("gemini") else "gpt-4o-mini",
                                    raw_text=raw_text,
                                    keywords=keywords,
                                )
                                st.session_state.doc_workspace["organized_md"] = md
                                log_event("success", "Hybrid: LLM cleanup to Markdown completed.")

                        except Exception as e:
                            st.session_state.metrics["last_error"] = str(e)
                            log_event("error", f"Trim/OCR failed: {e}")
                            st.error(f"OCR pipeline failed: {e}")
                else:
                    # no pdf; just transform pasted into organized markdown + coral keywords
                    st.session_state.doc_workspace["raw_text"] = pasted
                    keywords = parse_keywords_csv(kw)
                    md = highlight_keywords_coral(pasted, keywords)
                    st.session_state.doc_workspace["organized_md"] = md
                    log_event("success", "Pasted text loaded and keyword-highlighted.")

    with right:
        st.markdown("**Gemini Vision OCR model**")
        st.selectbox(
            "Model",
            options=AI_MODELS["gemini"],
            index=0,
            key="dw_vision_model",
            help="Used only for Vision OCR mode.",
        )

        st.markdown("---")
        st.markdown("**3) Organized Markdown Editor**")
        view = st.radio(
            "View",
            options=["Edit (Markdown/Text)", "Preview (Markdown)"],
            horizontal=True,
            key="dw_view",
        )
        if view == "Edit (Markdown/Text)":
            md = st.text_area(
                "Organized Markdown (editable)",
                value=st.session_state.doc_workspace.get("organized_md", ""),
                height=520,
                key="dw_md_editor",
            )
            st.session_state.doc_workspace["organized_md"] = md
        else:
            st.markdown(st.session_state.doc_workspace.get("organized_md", "") or "_No organized markdown yet._", unsafe_allow_html=True)

        st.download_button(
            "⬇️ Download Organized Markdown",
            data=(st.session_state.doc_workspace.get("organized_md", "") or "").encode("utf-8"),
            file_name="organized.md",
            mime="text/markdown",
        )


# =========================
# 14) TAB: MULTI-AGENT PIPELINE (editable chain)
# =========================

def pipeline_tab():
    st.subheader("🔗 Multi-Agent Pipeline · Editable Inputs/Outputs · Step-by-Step or Full Chain")

    agents = st.session_state.agents
    if not agents:
        st.error("No agents loaded from agents.yaml")
        return

    render_agent_status_bar()

    st.markdown("**Global Input** (defaults to Organized Markdown from Document Workspace if available)")
    default_global = st.session_state.doc_workspace.get("organized_md", "") or ""
    global_input = st.text_area(
        "Global Case Input",
        height=180,
        value=default_global,
        key="pipeline_global_input",
    )

    run_all = st.button("🚀 Run Full Pipeline (sequential chaining)", type="primary", key="pipeline_run_all")

    if run_all:
        if st.session_state.app_state.mana < 20:
            st.error("Not enough Mana to start the pipeline (need at least 20).")
            return

        log_event("info", "Full pipeline execution started.")
        step_input = global_input or ""

        for idx, a in enumerate(agents):
            # apply UI overrides stored in session
            provider = st.session_state.get(f"provider_{a.id}", a.provider)
            model = st.session_state.get(f"model_{a.id}", a.model)
            temp = float(st.session_state.get(f"temp_{a.id}", a.temperature))
            max_tokens = int(st.session_state.get(f"max_tokens_{a.id}", a.max_tokens))
            sys_prompt = st.session_state.get(f"system_prompt_{a.id}", a.system_prompt)

            custom = AgentConfig(
                id=a.id,
                name=a.name,
                description=a.description,
                provider=provider,
                model=model,
                temperature=temp,
                max_tokens=max_tokens,
                system_prompt=sys_prompt,
                skills=a.skills,
            )

            st.session_state.agent_status[a.id] = "running"
            with st.spinner(f"Running Step {idx+1}: {a.name}…"):
                try:
                    result = run_agent(custom, step_input)
                    st.session_state.pipeline_results[a.id] = result
                    st.session_state[f"output_{a.id}"] = result
                    log_event("success", f"Agent {idx+1} ({a.name}) completed (full pipeline).")
                    step_input = st.session_state[f"output_{a.id}"]
                except Exception as e:
                    st.session_state.agent_status[a.id] = "error"
                    st.session_state.metrics["last_error"] = str(e)
                    log_event("error", f"Agent {idx+1} ({a.name}) failed: {e}")
                    st.error(f"Agent {a.name} failed: {e}")
                    break

    st.markdown("### 🧩 Per-Agent Configuration & Editable Chain")
    prev_agent_id = None

    for idx, a in enumerate(agents):
        st.markdown(f"#### Step {idx+1}: {a.name}")
        if a.description:
            st.caption(a.description)

        # config row
        cfg_cols = st.columns([1, 1, 1, 1])
        with cfg_cols[0]:
            provider = st.selectbox(
                "Provider",
                options=list(AI_MODELS.keys()),
                index=list(AI_MODELS.keys()).index(a.provider) if a.provider in AI_MODELS else 0,
                key=f"provider_{a.id}",
            )
        with cfg_cols[1]:
            model = st.selectbox(
                "Model",
                options=AI_MODELS[provider],
                index=AI_MODELS[provider].index(a.model) if a.model in AI_MODELS[provider] else 0,
                key=f"model_{a.id}",
            )
        with cfg_cols[2]:
            temp = st.slider("Temperature", 0.0, 1.0, float(a.temperature), key=f"temp_{a.id}")
        with cfg_cols[3]:
            max_tokens = st.number_input(
                "Max Tokens",
                min_value=256,
                max_value=DEFAULT_MAX_TOKENS,
                value=int(a.max_tokens) if int(a.max_tokens) <= DEFAULT_MAX_TOKENS else DEFAULT_MAX_TOKENS,
                step=256,
                key=f"max_tokens_{a.id}",
            )

        sys_prompt = st.text_area(
            "System Prompt (editable; injected with SKILL.md)",
            value=a.system_prompt,
            key=f"system_prompt_{a.id}",
            height=160,
        )

        # compute default input
        input_key = f"input_{a.id}"
        if input_key in st.session_state:
            default_input = st.session_state[input_key]
        else:
            if idx == 0:
                default_input = global_input
            else:
                prev_out_key = f"output_{prev_agent_id}"
                default_input = st.session_state.get(prev_out_key, st.session_state.pipeline_results.get(prev_agent_id, ""))

        input_text = st.text_area(
            "Input to this agent (editable; can be used for the next agent)",
            value=default_input,
            height=180,
            key=input_key,
        )

        run_step = st.button(f"▶️ Run only this step: {a.name}", key=f"run_step_{a.id}")

        if run_step:
            if st.session_state.app_state.mana < 20:
                st.error("Not enough Mana to run this agent (need at least 20).")
            else:
                st.session_state.agent_status[a.id] = "running"
                custom = AgentConfig(
                    id=a.id,
                    name=a.name,
                    description=a.description,
                    provider=provider,
                    model=model,
                    temperature=float(temp),
                    max_tokens=int(max_tokens),
                    system_prompt=sys_prompt,
                    skills=a.skills,
                )
                with st.spinner(f"Running {a.name}…"):
                    try:
                        result = run_agent(custom, input_text or "")
                        st.session_state.pipeline_results[a.id] = result
                        st.session_state[f"output_{a.id}"] = result
                        log_event("success", f"Agent {idx+1} ({a.name}) completed (single step).")
                    except Exception as e:
                        st.session_state.agent_status[a.id] = "error"
                        st.session_state.metrics["last_error"] = str(e)
                        log_event("error", f"Agent {idx+1} ({a.name}) failed (single step): {e}")
                        st.error(f"Agent {a.name} failed: {e}")

        # output area
        if a.id in st.session_state.pipeline_results:
            st.markdown("**Output of this agent**")
            view_mode = st.session_state.pipeline_view_modes.get(a.id, "Edit (Text)")
            view_mode = st.radio(
                "View mode",
                options=["Edit (Text)", "Preview (Markdown)"],
                index=0 if view_mode == "Edit (Text)" else 1,
                horizontal=True,
                key=f"view_{a.id}",
            )
            st.session_state.pipeline_view_modes[a.id] = view_mode

            output_key = f"output_{a.id}"
            if output_key not in st.session_state:
                st.session_state[output_key] = st.session_state.pipeline_results[a.id]

            if view_mode == "Edit (Text)":
                edited_output = st.text_area(
                    "Editable Output (used as potential input for next step)",
                    value=st.session_state[output_key],
                    height=240,
                    key=output_key,
                )
                st.session_state.pipeline_results[a.id] = edited_output
            else:
                st.markdown(st.session_state.pipeline_results[a.id], unsafe_allow_html=True)

            st.info("Next step defaults to the latest edited output above (unless you override the next input manually).")

        st.markdown("---")
        prev_agent_id = a.id


# =========================
# 15) TAB: TOC PIPELINE (batch summarize first pages)
# =========================

def summarize_first_page_of_pdf(path: str, provider: str, model: str, max_tokens: int, temperature: float) -> str:
    with open(path, "rb") as f:
        pdf_bytes = f.read()
    reader = PdfReader(BytesIO(pdf_bytes))
    first_text = ""
    if len(reader.pages) > 0:
        try:
            first_text = reader.pages[0].extract_text() or ""
        except Exception:
            first_text = ""

    # If no text, best-effort fallback (no OCR here to keep cost low)
    if not first_text.strip():
        first_text = "[No extractable text on first page; consider OCR for this document.]"

    sys_prompt = (
        "You are building a directory Table-of-Contents for regulatory analysts.\n"
        "Generate a ~100-word blurb summarizing what this document likely contains, "
        "based ONLY on the provided first-page text.\n"
        "Output Markdown only."
    )

    user_prompt = f"=== FILE ===\n{os.path.basename(path)}\n\n=== FIRST PAGE TEXT ===\n{first_text}"
    return run_ad_hoc_llm(
        provider=provider,
        model=model,
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        max_tokens=max_tokens,
        temperature=temperature,
    )


def toc_pipeline_tab():
    st.subheader("📚 ToC Pipeline · Directory-wide PDF First-Page Summaries")

    col_cfg, col_out = st.columns([1, 2])

    with col_cfg:
        st.markdown("**Discovery**")
        root = st.text_input("Root directory to scan", value=".", key="toc_root")
        pattern = st.text_input("Glob pattern", value="**/*.pdf", key="toc_pattern")

        st.markdown("**Model Settings**")
        provider = st.selectbox("Provider", list(AI_MODELS.keys()), key="toc_provider")
        model = st.selectbox("Model", AI_MODELS[provider], key="toc_model")
        temperature = st.slider("Temperature", 0.0, 1.0, 0.2, key="toc_temp")
        max_tokens = st.number_input("Max Tokens", min_value=256, max_value=4000, value=600, step=128, key="toc_max")

        concurrency = st.slider("Parallel workers", 1, 8, 4, key="toc_workers")
        run = st.button("🧭 Build Master ToC.md", type="primary", key="toc_run")

        st.caption("This scans the container filesystem. On Spaces, available files depend on your repo/runtime.")

    with col_out:
        if run:
            base = pathlib.Path(root).resolve()
            files = sorted([str(p) for p in base.glob(pattern)])
            if not files:
                st.warning("No PDFs found with that pattern.")
            else:
                log_event("info", f"ToC scan found {len(files)} PDFs. Starting summaries…")
                st.progress(0.0)
                results = []
                done = 0

                def worker(path):
                    try:
                        blurb = summarize_first_page_of_pdf(path, provider, model, int(max_tokens), float(temperature))
                        return (path, blurb, None)
                    except Exception as e:
                        return (path, "", str(e))

                with concurrent.futures.ThreadPoolExecutor(max_workers=int(concurrency)) as ex:
                    futs = [ex.submit(worker, p) for p in files]
                    for fut in concurrent.futures.as_completed(futs):
                        path, blurb, err = fut.result()
                        done += 1
                        st.progress(done / max(1, len(files)))
                        if err:
                            log_event("error", f"ToC summary failed for {os.path.basename(path)}: {err}")
                            results.append((path, f"⚠️ Failed: {err}"))
                        else:
                            results.append((path, blurb))

                results.sort(key=lambda x: x[0].lower())
                md = ["# Master ToC\n", f"_Generated at {time.strftime('%Y-%m-%d %H:%M:%S')}_\n"]
                for path, blurb in results:
                    rel = os.path.relpath(path, start=str(base))
                    md.append(f"## {os.path.basename(path)}\n")
                    md.append(f"- Path: `{rel}`\n")
                    md.append(blurb.strip() + "\n")

                toc_md = "\n".join(md).strip()
                st.session_state.toc_md = toc_md
                safe_write_text("Master_ToC.md", toc_md)
                log_event("success", "Master_ToC.md generated and saved to disk.")

        st.markdown("**Master ToC (editable)**")
        view = st.radio("View", ["Edit (Markdown/Text)", "Preview (Markdown)"], horizontal=True, key="toc_view")
        if view == "Edit (Markdown/Text)":
            edited = st.text_area("Master_ToC.md", value=st.session_state.toc_md, height=520, key="toc_editor")
            st.session_state.toc_md = edited
        else:
            st.markdown(st.session_state.toc_md or "_No ToC generated yet._", unsafe_allow_html=True)

        st.download_button(
            "⬇️ Download Master_ToC.md",
            data=(st.session_state.toc_md or "").encode("utf-8"),
            file_name="Master_ToC.md",
            mime="text/markdown",
        )


# =========================
# 16) NOTE KEEPER + AI MAGICS (9 total; 6 original + 3 new)
# =========================

def build_magic_prompt(magic: str) -> str:
    # Original 6
    if magic == "Structured Markdown (510(k)-aware)":
        return (
            "You are an expert regulatory scribe.\n"
            "Convert the user's raw note into clean, well-structured Markdown suitable for a 510(k) file.\n"
            "Use clear headings, bullets, and tables. Do not invent new information.\n"
            f"Highlight 10–30 important keywords by wrapping them in "
            f"<span style='color:{CORAL_COLOR};font-weight:650;'>keyword</span>.\n"
        )
    if magic == "Regulatory Entity Table (20 entities)":
        return (
            "Extract exactly 20 key regulatory entities from the note, focusing on:\n"
            "- Device identity, indications, patient population\n"
            "- Predicate devices\n"
            "- Risk controls / mitigations\n"
            "- Types of testing and main outcomes\n"
            "- Key standards/guidances cited\n"
            "Return a Markdown table:\n"
            "| # | Entity | Category | Value | Notes |\n"
            "with 20 rows."
        )
    if magic == "Risk & Mitigation Matrix":
        return (
            "From the note, extract risks and mitigations and build a Markdown table:\n"
            "| Hazard | Failure Mode / Scenario | Harm | Mitigation / Control | Residual Risk |\n"
            "Add brief text before and after the table summarizing the overall risk picture."
        )
    if magic == "Testing Coverage Map":
        return (
            "From the note, infer what testing has been done (bench, biocomp, EMC/electrical, "
            "software, shelf life, packaging, clinical, etc.) and build:\n"
            "1) A summary narrative, and\n"
            "2) A Markdown table:\n"
            "| Test Category | Standard / Method | Status | Key Results | Gaps / Comments |"
        )
    if magic == "Action Items / Deficiency List":
        return (
            "Extract all action items, open questions, and potential deficiencies from the note.\n"
            "Return:\n"
            "- A bullet list of issues, and\n"
            "- A Markdown table:\n"
            "| ID | Issue / Deficiency | Impact | Suggested Action | Owner | Due Date |"
        )
    if magic == "AI Keywords (color-customizable)":
        return (
            "You will receive user-specified keywords and colors separately. "
            "Do NOT add color markup yourself. Just leave the text as-is; "
            "color will be applied by the client."
        )

    # +++ 3 additional AI features (new)
    if magic == "PII/PHI Redactor (safe sharing)":
        return (
            "You are a compliance-minded editor.\n"
            "Redact potential PII/PHI from the note while preserving meaning.\n"
            "Replace sensitive spans with tags like [NAME], [EMAIL], [PHONE], [ADDRESS], [DOB], [MRN].\n"
            "Do not invent information. Output Markdown only.\n"
        )
    if magic == "Evidence-to-Claim Traceability Table":
        return (
            "Build a traceability table linking claims to evidence found in the note.\n"
            "Output a Markdown table:\n"
            "| Claim | Evidence Snippet | Evidence Type (test/standard/labeling/etc.) | Confidence | Gaps |\n"
            "Then add a short section 'Top 5 Gaps' as bullets.\n"
        )
    if magic == "Timeline Builder (events & deadlines)":
        return (
            "Extract a timeline from the note: dates, events, milestones, deadlines.\n"
            "Output:\n"
            "1) A concise narrative, then\n"
            "2) A Markdown table:\n"
            "| Date (or TBD) | Event | Owner | Dependency | Notes |\n"
            "Sort chronologically when possible.\n"
        )

    return "You are a helpful AI Note Keeper for regulatory workflows."


def note_keeper_tab():
    st.subheader("🧾 AI Note Keeper · Paste/Upload → Organized Markdown + AI Magics")

    col_in, col_out = st.columns([2, 2])

    with col_in:
        st.markdown("**1) Input Note (text / markdown / file)**")
        note_file = st.file_uploader(
            "Upload note (PDF / TXT / MD)",
            type=["pdf", "txt", "md", "markdown"],
            key="note_file",
        )
        raw_text = st.text_area("Or paste note here", height=220, key="note_raw_text")

        if note_file and not raw_text.strip():
            if note_file.type == "application/pdf" or note_file.name.lower().endswith(".pdf"):
                reader = PdfReader(note_file)
                text_pages = []
                for i, page in enumerate(reader.pages):
                    try:
                        t = page.extract_text() or ""
                    except Exception:
                        t = ""
                    text_pages.append(f"\n\n--- Page {i+1} ---\n{t}")
                raw_text = "\n".join(text_pages).strip()
            else:
                raw_text = note_file.getvalue().decode("utf-8", errors="ignore")

        kwords = st.text_input(
            "Keywords (comma-separated) → coral highlight in organized markdown",
            value=st.session_state.doc_workspace.get("keywords", "510(k), predicate, risk, mitigation, labeling"),
            key="note_kwords",
        )

        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("🔁 Load into Note Editor", key="note_load"):
                st.session_state.note_content = raw_text
        with col_b:
            if st.button("🧹 Auto-Organize into Markdown (with coral keywords)", type="primary", key="note_auto_org"):
                if not raw_text.strip():
                    st.error("No content to organize.")
                else:
                    keywords = parse_keywords_csv(kwords)
                    # Use LLM to organize into markdown (best), fallback to simple highlight
                    provider = "gemini" if get_api_key("gemini") else "openai"
                    model = "gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini"
                    sys = (
                        "You are an expert note organizer.\n"
                        "Transform the note into clean, organized Markdown with headings, bullets, and tables.\n"
                        "Do not invent content.\n"
                        f"Wrap important keywords with <span style='color:{CORAL_COLOR};font-weight:650;'>keyword</span>.\n"
                        f"Suggested keywords: {', '.join(keywords[:60])}\n"
                        "Output only Markdown."
                    )
                    try:
                        out = run_ad_hoc_llm(provider, model, sys, raw_text, DEFAULT_MAX_TOKENS, 0.2)
                        st.session_state.note_content = out
                        log_event("success", "Note auto-organized into Markdown.")
                    except Exception as e:
                        # fallback to simple highlight if LLM unavailable
                        st.session_state.note_content = highlight_keywords_coral(raw_text, keywords)
                        log_event("error", f"Auto-organize fallback (LLM error): {e}")
                        st.warning("LLM organize failed; applied simple keyword highlighting instead.")

        st.markdown("---")
        st.markdown("**2) AI Magics (9 features)**")
        magic = st.selectbox(
            "Choose an AI Magic",
            options=[
                "Structured Markdown (510(k)-aware)",
                "Regulatory Entity Table (20 entities)",
                "Risk & Mitigation Matrix",
                "Testing Coverage Map",
                "Action Items / Deficiency List",
                "AI Keywords (color-customizable)",
                "PII/PHI Redactor (safe sharing)",                 # new
                "Evidence-to-Claim Traceability Table",           # new
                "Timeline Builder (events & deadlines)",          # new
            ],
            key="note_magic",
        )

        provider = st.selectbox("Provider", list(AI_MODELS.keys()), key="note_provider")
        model = st.selectbox("Model", AI_MODELS[provider], key="note_model")
        temperature = st.slider("Temperature", 0.0, 1.0, 0.3, key="note_temp")
        max_tokens = st.number_input(
            "Max Tokens",
            min_value=512,
            max_value=DEFAULT_MAX_TOKENS,
            value=4000,
            step=256,
            key="note_max_tokens",
        )

        if magic == "AI Keywords (color-customizable)":
            st.markdown(
                "Enter: `keyword#FF0000, another keyword#00FF00, third keyword`.\n"
                "Keywords without color use coral by default."
            )
            keyword_spec = st.text_input("Keywords + colors", key="note_keyword_spec")
            run_magic = st.button("🎨 Apply AI Keywords (on current note)", key="note_run_kw")
        else:
            run_magic = st.button("✨ Run Selected AI Magic", type="primary", key="note_run_magic")

    with col_out:
        st.markdown("**3) Note Editor & Preview**")
        view_mode = st.radio(
            "View mode",
            options=["Edit (Markdown/Text)", "Preview (Markdown)"],
            horizontal=True,
            key="note_view_mode",
        )

        if view_mode == "Edit (Markdown/Text)":
            edited = st.text_area(
                "Working note (editable)",
                value=st.session_state.note_content,
                height=520,
                key="note_editor",
            )
            st.session_state.note_content = edited
        else:
            st.markdown(st.session_state.note_content or "_No note loaded yet._", unsafe_allow_html=True)

        if run_magic:
            if magic == "AI Keywords (color-customizable)":
                base_text = st.session_state.note_content
                spec = st.session_state.get("note_keyword_spec", "")
                st.session_state.note_content = highlight_keywords_colored(base_text, spec)
                log_event("success", "Applied client-side colored keyword highlighting.")
                st.success("Keywords highlighted with chosen colors.")
            else:
                if not st.session_state.note_content.strip():
                    st.error("Note is empty. Load or paste some content first.")
                else:
                    sys_prompt = build_magic_prompt(magic)
                    with st.spinner(f"Running Magic: {magic}…"):
                        try:
                            out = run_ad_hoc_llm(
                                provider=provider,
                                model=model,
                                system_prompt=sys_prompt,
                                user_prompt=st.session_state.note_content,
                                max_tokens=int(max_tokens),
                                temperature=float(temperature),
                            )
                            st.session_state.note_content = out
                            log_event("success", f"Magic applied: {magic}")
                            st.success("Magic applied. Check the editor/preview.")
                        except Exception as e:
                            st.session_state.metrics["last_error"] = str(e)
                            log_event("error", f"Note Magic error ({magic}): {e}")
                            st.error(f"Note Magic error: {e}")

        st.download_button(
            "⬇️ Download Note.md",
            data=(st.session_state.note_content or "").encode("utf-8"),
            file_name="note.md",
            mime="text/markdown",
        )


# =========================
# 17) TAB: AGENTS & SKILLS (edit/upload/download)
# =========================

def agents_skills_tab():
    st.subheader("🤖 Agents & Skills Configuration")

    col_agents, col_skills = st.columns(2)

    with col_agents:
        st.markdown("### agents.yaml")
        path = "agents.yaml"
        current_yaml = safe_read_text(path)
        yaml_text = st.text_area("Edit agents.yaml", value=current_yaml, height=360, key="agents_yaml_editor")

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("💾 Save agents.yaml", key="save_agents_yaml"):
                # validate + normalize before saving
                try:
                    raw = yaml.safe_load(yaml_text) or {}
                except Exception as e:
                    st.error(f"YAML parse error: {e}")
                    raw = None
                if raw is not None:
                    aligned = normalize_agents_yaml(raw)
                    safe_write_text(path, yaml.safe_dump(aligned, sort_keys=False, allow_unicode=True))
                    st.session_state.agents = load_agents_yaml(path)
                    st.session_state.agent_status = {a.id: "idle" for a in st.session_state.agents}
                    log_event("success", "agents.yaml saved, normalized, and reloaded.")
                    st.success("agents.yaml saved (normalized) and reloaded.")
        with c2:
            if st.button("🔄 Reload from disk", key="reload_agents_yaml"):
                st.session_state.agents = load_agents_yaml(path)
                st.session_state.agent_status = {a.id: "idle" for a in st.session_state.agents}
                st.rerun()
        with c3:
            st.download_button(
                "⬇️ Download agents.yaml",
                data=yaml_text.encode("utf-8"),
                file_name="agents.yaml",
                mime="text/x-yaml",
                key="dl_agents_yaml",
            )

        uploaded_yaml = st.file_uploader("Upload new agents.yaml", type=["yaml", "yml"], key="upload_agents_yaml")
        if uploaded_yaml:
            txt = uploaded_yaml.getvalue().decode("utf-8", errors="ignore")
            try:
                raw = yaml.safe_load(txt) or {}
                aligned = normalize_agents_yaml(raw)
                safe_write_text(path, yaml.safe_dump(aligned, sort_keys=False, allow_unicode=True))
                st.session_state.agents = load_agents_yaml(path)
                st.session_state.agent_status = {a.id: "idle" for a in st.session_state.agents}
                log_event("success", "Uploaded agents.yaml, normalized, and reloaded.")
                st.success("Uploaded agents.yaml (normalized) and reloaded agents.")
            except Exception as e:
                st.error(f"Upload failed: {e}")

    with col_skills:
        st.markdown("### SKILL.md")
        skill_path = "SKILL.md"
        skill_text = safe_read_text(skill_path)
        skill_editor = st.text_area("Edit SKILL.md", value=skill_text, height=360, key="skill_md_editor")

        s1, s2, s3 = st.columns(3)
        with s1:
            if st.button("💾 Save SKILL.md", key="save_skill_md"):
                safe_write_text(skill_path, skill_editor)
                st.session_state.skill_md = skill_editor
                log_event("success", "SKILL.md saved.")
                st.success("SKILL.md saved.")
        with s2:
            st.download_button(
                "⬇️ Download SKILL.md",
                data=skill_editor.encode("utf-8"),
                file_name="SKILL.md",
                mime="text/markdown",
                key="dl_skill_md",
            )
        with s3:
            uploaded_skill = st.file_uploader("Upload SKILL.md", type=["md", "markdown"], key="upload_skill_md")
            if uploaded_skill:
                txt = uploaded_skill.getvalue().decode("utf-8", errors="ignore")
                safe_write_text(skill_path, txt)
                st.session_state.skill_md = txt
                log_event("success", "Uploaded SKILL.md.")
                st.success("Uploaded and saved SKILL.md.")


# =========================
# 18) TAB: DASHBOARD (interactive)
# =========================

def dashboard_tab():
    st.subheader("📊 Interactive Dashboard · Usage · Health · Logs")

    m = st.session_state.metrics
    app = st.session_state.app_state

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total AI Calls", m["total_runs"])
    c2.metric("Tokens Used (best-effort)", m["tokens_used"])
    c3.metric("Mana", app.mana)
    c4.metric("Level", app.level)
    c5.metric("Last Run (s)", round(m["last_run_duration"], 2))

    st.markdown("#### Provider Usage")
    providers = list(m["provider_calls"].keys())
    values = list(m["provider_calls"].values())
    st.bar_chart({"providers": providers, "calls": values}, x="providers", y="calls")

    st.markdown("#### Runtime Diagnostics")
    if m.get("last_error"):
        st.error(f"Last error: {m['last_error']}")
    st.caption(
        "Tip: If OCR fails, ensure packages.txt includes `poppler-utils` + `tesseract-ocr`, "
        "and requirements.txt includes `pdf2image`, `pytesseract`, `Pillow`."
    )

    st.markdown("#### Execution Log Timeline")
    for log in reversed(st.session_state.execution_log[-80:]):
        style = {
            "info": "color:#5DADE2",
            "success": "color:#2ECC71",
            "error": "color:#E74C3C",
        }.get(log["type"], "")
        st.markdown(
            f"<span style='font-size:0.75rem;opacity:0.8;'>{log['time']}</span> "
            f"<span style='{style}'>{log['msg']}</span>",
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.markdown("#### Quick Controls")
    colx, coly, colz = st.columns(3)
    with colx:
        if st.button("🧪 Restore Mana to 100", key="dbg_mana"):
            app.mana = 100
            log_event("info", "Mana restored to 100 (manual).")
    with coly:
        if st.button("🧯 Clear logs", key="dbg_clear_logs"):
            st.session_state.execution_log = []
            log_event("info", "Logs cleared.")
    with colz:
        if st.button("♻️ Soft Reset session (keep files)", key="dbg_reset"):
            for k in ["pipeline_results", "pipeline_inputs", "pipeline_view_modes", "ocr_text", "note_content", "toc_md"]:
                if k in st.session_state:
                    st.session_state[k] = "" if isinstance(st.session_state[k], str) else {}
            log_event("info", "Soft reset done.")


# =========================
# 19) SETTINGS SIDEBAR
# =========================

def settings_sidebar():
    app = st.session_state.app_state
    lang = app.language

    with st.sidebar:
        st.markdown(f"## ⚙️ {I18N[lang]['settings']}")

        app.language = st.selectbox(
            "Language 語言",
            options=list(LANG_LABELS.keys()),
            format_func=lambda k: LANG_LABELS[k],
            index=list(LANG_LABELS.keys()).index(app.language),
            key="ui_lang",
        )
        lang = app.language

        app.theme_mode = st.selectbox(
            "Theme Mode",
            options=list(THEME_MODE_LABELS.keys()),
            format_func=lambda k: THEME_MODE_LABELS[k],
            index=list(THEME_MODE_LABELS.keys()).index(app.theme_mode),
            key="ui_theme_mode",
        )

        st.markdown(f"### 🎨 {I18N[lang]['theme']}")
        theme_ids = [t["id"] for t in PAINTER_THEMES]
        idx = theme_ids.index(app.current_theme_id) if app.current_theme_id in theme_ids else 0

        def label_func(i):
            t = PAINTER_THEMES[i]
            return t["name_en"] if lang == "en" else t["name_zh"]

        selected = st.selectbox(
            "Theme",
            options=list(range(len(PAINTER_THEMES))),
            index=idx,
            format_func=label_func,
            key="ui_painter_theme",
        )
        app.current_theme_id = PAINTER_THEMES[selected]["id"]

        style_jackpot()

        st.markdown("---")
        api_key_input_ui()

        st.markdown("---")
        st.markdown("### 🧩 Model Quick Reference")
        st.caption("Available model families are configured in app.py; extend as needed.")
        st.code("\n".join([f"{k}: {', '.join(v)}" for k, v in AI_MODELS.items()]))


# =========================
# 20) MAIN
# =========================

def main():
    st.set_page_config(
        page_title="Agentic AI Document Intelligence Studio · Painter Edition",
        page_icon="🧠",
        layout="wide",
    )

    init_session_state()
    settings_sidebar()
    inject_global_css()
    wow_header()
    wow_status_bar()

    tabs = st.tabs(
        [
            "🧠 Document Workspace",
            "🔗 Agent Pipeline",
            "📚 ToC Pipeline",
            "🧾 AI Note Keeper",
            "🤖 Agents & Skills",
            "📊 Dashboard",
        ]
    )

    with tabs[0]:
        document_workspace_tab()
    with tabs[1]:
        pipeline_tab()
    with tabs[2]:
        toc_pipeline_tab()
    with tabs[3]:
        note_keeper_tab()
    with tabs[4]:
        agents_skills_tab()
    with tabs[5]:
        dashboard_tab()


if __name__ == "__main__":
    main()
