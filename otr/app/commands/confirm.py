"""写指令确认令牌：绑定用户、实例、锁定原文，一次性使用。"""

from __future__ import annotations

import hmac
import secrets
import time

from flask import current_app, has_request_context, request, session

TOKEN_TTL_SECONDS = 10 * 60
SESSION_KEY = "cmd_confirm_token"


def normalize_command_text(text: str) -> str:
    """保留换行；跳过空行和 # 注释；行内空白压成单空格。"""
    lines = []
    for ln in (text or "").splitlines():
        cleaned = " ".join(ln.strip().split())
        if cleaned and not cleaned.startswith("#"):
            lines.append(cleaned)
    if lines:
        return "\n".join(lines)
    one = " ".join((text or "").strip().split())
    if one.startswith("#"):
        return ""
    return one


def _current_user() -> str:
    if not has_request_context():
        return ""
    from app.services.auth import get_logged_in_user

    account = get_logged_in_user(request)
    if not account:
        return ""
    return str(account.get("user") or "")


def _current_instance() -> str:
    try:
        return str(current_app.config.get("INSTANCE_KEY") or "")
    except Exception:
        return ""


def issue_confirm_token(command_text: str, *, source: str) -> str:
    token = secrets.token_urlsafe(24)
    session[SESSION_KEY] = {
        "token": token,
        "user": _current_user(),
        "instance": _current_instance(),
        "text": normalize_command_text(command_text),
        "expires": time.time() + TOKEN_TTL_SECONDS,
        "source": source,
        "used": False,
    }
    return token


def clear_confirm_token() -> None:
    session.pop(SESSION_KEY, None)


def consume_confirm_token(token: str | None, command_text: str) -> tuple[bool, str]:
    data = session.get(SESSION_KEY)
    if not data:
        return False, "写指令请先确认"
    if data.get("used"):
        clear_confirm_token()
        return False, "确认令牌已使用"
    if time.time() > float(data.get("expires") or 0):
        clear_confirm_token()
        return False, "确认令牌已过期，请重新确认"
    expected = str(data.get("token") or "")
    given = str(token or "")
    if not expected or not given or not hmac.compare_digest(expected, given):
        return False, "写指令请先确认"
    if str(data.get("user") or "") != _current_user():
        clear_confirm_token()
        return False, "确认令牌与当前用户不符"
    if str(data.get("instance") or "") != _current_instance():
        clear_confirm_token()
        return False, "确认令牌与当前实例不符"
    locked = str(data.get("text") or "")
    if locked != normalize_command_text(command_text):
        return False, "确认原文已变化，请重新确认"
    clear_confirm_token()
    return True, ""


def extract_request_token() -> str:
    if not has_request_context():
        return ""
    header = (request.headers.get("X-Confirm-Token") or "").strip()
    if header:
        return header
    if request.is_json:
        data = request.get_json(silent=True) or {}
        raw = data.get("confirm_token") or data.get("token") or ""
        if raw:
            return str(raw).strip()
    form = (request.form.get("confirm_token") or request.form.get("token") or "").strip()
    return form
