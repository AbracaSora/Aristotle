"""Generation model selection is public to admins. Credentials and hosts stay server-side."""

import os
from pathlib import Path

from .db import SystemSetting


def credential(prefix):
    direct = os.getenv(prefix + "_API_KEY", "").strip()
    path = os.getenv(prefix + "_API_KEY_FILE")
    if direct or not path:
        return direct
    try:
        with Path(path).expanduser().open(encoding="utf-8") as source:
            value = source.read(4097).strip()
    except (OSError, UnicodeError):
        return ""
    return value if value.isascii() and len(value) <= 4096 and value.isprintable() else ""


def generation_options():
    default = os.getenv("ARISTOTLE_LLM_MODEL", "").strip()
    names = [default, *os.getenv("ARISTOTLE_LLM_MODELS", "").split(",")]
    return list(dict.fromkeys(name.strip() for name in names if name.strip()))


def selected_model(db, prefix):
    default = os.getenv(prefix + "_MODEL", "").strip()
    if db is None or prefix != "ARISTOTLE_LLM":
        return default
    row = db.get(SystemSetting, "provider", populate_existing=True)
    selected = row.data.get("generation_model") if row else None
    if not selected:
        return default
    if selected not in generation_options():
        raise ValueError("Selected model is no longer enabled")
    return selected
