"""多语言文案入口。

提示类（flash / 确认说明 / 报错）→ `messages.py`，用 `t` / `flash_t`
按钮文字 → `buttons.py`，用 `tb`

用法：
- Python：`from app.i18n import t, tb, flash_t`
- 模板：`{{ t('auth.please_relogin') }}` / `{{ tb('common.save') }}`
- 前端：`window.t('undo.confirm')` / `window.tb('common.edit')`（base.html 注入）

语言切换（任选）：
- URL：`?lang=en` / `?lang=zh`（会写入 cookie `ui_lang`）
- Cookie：`ui_lang=en`
默认：`zh`
"""

from __future__ import annotations

from flask import flash, has_request_context, request

from app.i18n import buttons as buttons_mod
from app.i18n.messages import DEFAULT_LOCALE, SUPPORTED_LOCALES, catalog_for

_LOCALE_COOKIE = "ui_lang"


def get_locale() -> str:
    if not has_request_context():
        return DEFAULT_LOCALE
    raw = (request.args.get("lang") or request.cookies.get(_LOCALE_COOKIE) or "").strip().lower()
    if raw in SUPPORTED_LOCALES:
        return raw
    return DEFAULT_LOCALE


def _lookup(catalog_zh: dict[str, str], catalog_cur: dict[str, str], key: str, kwargs: dict) -> str:
    text = catalog_cur.get(key)
    if text is None:
        text = catalog_zh.get(key)
    if text is None:
        text = key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, ValueError, IndexError):
            return text
    return text


def t(key: str, **kwargs) -> str:
    """提示 / 反馈文案（messages.py）。"""
    locale = get_locale()
    return _lookup(catalog_for(DEFAULT_LOCALE), catalog_for(locale), key, kwargs)


def tb(key: str, **kwargs) -> str:
    """按钮文字（buttons.py）。"""
    locale = get_locale()
    return _lookup(
        buttons_mod.catalog_for(DEFAULT_LOCALE),
        buttons_mod.catalog_for(locale),
        key,
        kwargs,
    )


def flash_t(key: str, category: str = "message", **kwargs) -> None:
    flash(t(key, **kwargs), category)


def messages_for_js(locale: str | None = None) -> dict[str, str]:
    """提示文案整包给前端。"""
    loc = locale or get_locale()
    out = dict(catalog_for(DEFAULT_LOCALE))
    out.update(catalog_for(loc))
    return out


def buttons_for_js(locale: str | None = None) -> dict[str, str]:
    """按钮文案整包给前端。"""
    loc = locale or get_locale()
    out = dict(buttons_mod.catalog_for(DEFAULT_LOCALE))
    out.update(buttons_mod.catalog_for(loc))
    return out


def locale_cookie_name() -> str:
    return _LOCALE_COOKIE
