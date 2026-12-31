"""读取 apikey.txt 并调用 DeepSeek Chat Completions。"""

from __future__ import annotations

from pathlib import Path

from flask import current_app

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
MODEL_FLASH = "deepseek-v4-flash"
MODEL_PRO = "deepseek-v4-pro"


def _api_key_path() -> Path:
    """优先读配置；云上若还是旧 config（无 DEEPSEEK_API_KEY_FILE），回退到项目根 apikey.txt。"""
    configured = current_app.config.get("DEEPSEEK_API_KEY_FILE")
    if configured:
        return Path(configured)
    readme = current_app.config.get("README_FILE")
    if readme:
        return Path(readme).resolve().parent / "apikey.txt"
    return Path(__file__).resolve().parents[2] / "apikey.txt"


def load_api_key() -> str:
    path = _api_key_path()
    if not path.is_file():
        raise ValueError(f"找不到 API Key 文件：{path}（请在项目根目录创建 apikey.txt）")
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        return line
    raise ValueError("apikey.txt 中没有有效的 API Key（请写在非注释行）")


def resolve_model(choice: str) -> str:
    c = (choice or "flash").strip().lower()
    if c == "pro":
        return MODEL_PRO
    return MODEL_FLASH


def get_openai_client():
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("未安装 openai 包，请执行：pip install openai") from exc
    return OpenAI(api_key=load_api_key(), base_url=DEEPSEEK_BASE_URL)
