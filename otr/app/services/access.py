"""用户 access 权限：来自 pswd.json 的 access 字段。"""

from __future__ import annotations

from flask import Request, flash, jsonify, redirect, request, url_for

from app.services.auth import get_logged_in_user

# 约定级别（详见根目录「用户权限(access)说明.txt」）
ACCESS_READONLY = 1
ACCESS_QUICK_GALLERY = 4
ACCESS_FULL = 5

# access=1 允许的只读 endpoint（另允许 auth.logout POST）
READONLY_GET_ENDPOINTS = frozenset(
    {
        "items.list_items",
        "items.list_onway",
        "items.list_chunk",
        "items.list_onway_legacy_redirect",
        "items.export_yellow_items",
        "items.item_card_part",
        "items.readme_page",
        "items.gallery_list",
        "items.gallery_file",
        "observe.observe_card",
        "observe.observe_row",
        "static",
    }
)

# access=4/5：快捷导入图册相关 endpoint
QUICK_GALLERY_ENDPOINTS = frozenset(
    {
        "gallery_quick.page",
        "gallery_quick.upload",
        "gallery_quick.lookup",
        "gallery_quick.tag",
        "gallery_quick.untag",
        "gallery_quick.confirm",
        "gallery_quick.cancel",
        "gallery_quick.temp_file",
    }
)


def parse_access(account: dict | None) -> int:
    if not account:
        return 0
    raw = account.get("access", ACCESS_FULL)
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return 0


def get_request_access(req: Request | None = None) -> int:
    return parse_access(get_logged_in_user(req or request))


def has_full_access(account: dict | None = None) -> bool:
    if account is None:
        account = get_logged_in_user(request)
    return parse_access(account) == ACCESS_FULL


def can_write(account: dict | None = None) -> bool:
    """仅 access=5 可写一般数据。"""
    return has_full_access(account)


def can_quick_gallery(account: dict | None = None) -> bool:
    """access=4 或 5 可使用快捷导入图册。"""
    if account is None:
        account = get_logged_in_user(request)
    return parse_access(account) in (ACCESS_QUICK_GALLERY, ACCESS_FULL)


def can_open_nav(account: dict | None = None) -> bool:
    """完整导航（指令/备份/回收站等）。"""
    return has_full_access(account)


# access=1 不可见：给小莫 / 给xy / 给其他人（含已完成）
READONLY_HIDDEN_HANDLING = frozenset({"xiao_mo", "xy", "other"})


def is_handoff_handling(item) -> bool:
    return getattr(item, "handling_method", None) in READONLY_HIDDEN_HANDLING


def can_view_item(item, account: dict | None = None) -> bool:
    """access=5 可看全部；access<5 不可看给小莫/给xy/给其他人（含已完成）。"""
    if can_write(account):
        return True
    return not is_handoff_handling(item)


def filter_visible_items(items, account: dict | None = None):
    if can_write(account):
        return list(items)
    return [item for item in items if can_view_item(item, account)]


def _wants_json() -> bool:
    return (
        request.accept_mimetypes.best == "application/json"
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or (request.path or "").endswith(".json")
    )


def enforce_access_or_abort():
    """
    登录后按 access 拦截。
    - access=5：放行
    - access=4：商品列表 / readme / 快捷导入图册（含其写接口）
    - access=1（及其它非 4/5）：仅商品列表 / readme / 图册查看，禁止写
    """
    account = get_logged_in_user(request)
    if not account:
        return None

    level = parse_access(account)
    if level == ACCESS_FULL:
        return None

    endpoint = request.endpoint or ""
    method = (request.method or "GET").upper()

    if endpoint in ("auth.logout", "auth.update_profile") and method == "POST":
        return None

    if level == ACCESS_QUICK_GALLERY and endpoint in QUICK_GALLERY_ENDPOINTS:
        return None

    if method in ("GET", "HEAD", "OPTIONS") and endpoint in READONLY_GET_ENDPOINTS:
        return None

    from app.i18n import t

    msg = t("common.permission_denied")
    if _wants_json() or method in ("POST", "PUT", "PATCH", "DELETE"):
        return jsonify({"error": msg, "ok": False}), 403

    flash(msg, "danger")
    return redirect(url_for("items.list_items"))
