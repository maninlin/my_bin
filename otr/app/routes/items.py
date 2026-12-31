import re
import random
import json
import secrets
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime
from app.i18n import flash_t, t

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for

from app import db
from app.models import (
    DEAL_STATUS_DISPLAY,
    DEFAULT_OWNER,
    HANDLING_METHOD_OPTIONS,
    LISTED_STATUS_DISPLAY,
    LIST_CATEGORY_SORT_ORDER,
    LIST_FILTER_KEYS,
    LIST_FILTER_OPTIONS,
    LIST_SORT_DEFAULT,
    LIST_SORT_OPTIONS,
    LIST_PAGE_SIZE,
    LIST_FIRST_PAINT_SIZE,
    LIST_CHUNK_SIZE,
    LIST_PRELOAD_SIZE,
    LIST_PRELOAD_BATCH,
    LIST_VIEW_DEFAULT,
    LIST_VIEW_OPTIONS,
    OWNER_OPTIONS,
    REPAIR_STATUS_OPTIONS,
    SOLD_STATUS_DISPLAY,
    TRI_STATE_OPTIONS,
    IdCounter,
    Item,
    ItemImage,
)
from app.commands.confirm import consume_confirm_token, issue_confirm_token, normalize_command_text
from app.commands.describe import describe_command_text, high_risk_warnings
from app.commands.executor import PANEL_MAX_LINES, batch_kind, parse_command_lines, run_parsed_list
from app.services.user_backup import (
    build_backup_payload,
    list_online_backups,
    restore_online_backup,
    save_online_backup,
)
from app.services.gallery import delete_image_record, ensure_img_dir, image_to_dict, save_upload
from app.services.id_gen import generate_system_id
from app.services.item_actions import parse_price, run_action
from app.services.legacy_names import normalize_import_row
from app.services.undo_manager import (
    can_undo_now,
    create_undo_backup,
    delete_backup_file,
    get_last_operation_text,
    get_last_operation_updated_at,
    set_last_operation_text,
    undo_last_operation as undo_last_operation_service,
)

items_bp = Blueprint("items", __name__)
CONFIRM_EXECUTE_TEXT = "确定执行"
COMMAND_PHRASE = "我正在要求执行一个新的指令"
DATE_FIELDS = {"purchased_at", "stocked_at", "sold_at", "shipped_at"}
DATETIME_FIELDS = {"deleted_at", "luxury_deleted_at", "created_at", "updated_at"}


def _parse_bool_tri(value: str):
    if value == "yes":
        return True
    if value == "no":
        return False
    return None


def _parse_optional_enum(value: str, allowed: dict):
    if not value:
        return None
    return value if value in allowed else None


def _normalize_text(value):
    return (value or "").strip()


def _dedupe_key(user_code, name, description):
    return (_normalize_text(user_code), _normalize_text(name), _normalize_text(description))


def _serialize_item(item: Item):
    row = {}
    for col in Item.__table__.columns:
        val = getattr(item, col.name)
        if isinstance(val, (datetime, date)):
            row[col.name] = val.isoformat()
        elif isinstance(val, Decimal):
            row[col.name] = str(val)
        else:
            row[col.name] = val
    return row


def _parse_import_value(field: str, value):
    if value in ("", None):
        return None
    if field in DATE_FIELDS:
        if isinstance(value, str):
            return date.fromisoformat(value[:10])
        return None
    if field in DATETIME_FIELDS:
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        return None
    if field in {"list_price", "floor_price"}:
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            if text.isdigit():
                return int(text)
            try:
                return int(Decimal(text))
            except Exception:
                return None
        return None
    return value


def _normalize_command(command_text: str) -> str:
    """保留换行（多行指令），行内空白压成单空格。"""
    return normalize_command_text(command_text)


def _clear_cmd_session():
    session.pop("cmd_pending", None)
    session.pop("cmd_challenge_answer", None)
    session.pop("cmd_challenge_text", None)
    session.pop("cmd_unlock_ready", None)


def _command_panel_response(
    active_filters,
    *,
    pending_command="",
    command_preview="",
    command_challenge="",
    command_unlock_ready=False,
    command_result="",
    command_result_ok=None,
    command_warnings=None,
    show_ids=None,
):
    show_ids = list(show_ids or [])
    if show_ids:
        items = _items_for_show(show_ids)
        command_show_mode = True
    else:
        items = _filtered_active_items()
        command_show_mode = False
        items, _ = _paginate_items(items, _parse_page())
    return render_template(
        "items/list.html",
        items=items,
        today=date.today().strftime("%Y-%m-%d"),
        show_new_form=False,
        pagination={"enabled": False},
        **_list_context(
            active_filters,
            pending_command=pending_command,
            command_preview=command_preview,
            show_command_panel=True,
            command_challenge=command_challenge,
            command_unlock_ready=command_unlock_ready,
            command_result=command_result,
            command_result_ok=command_result_ok,
            command_warnings=command_warnings or [],
            command_show_mode=command_show_mode,
            command_show_ids=show_ids,
        ),
    )


def _items_for_show(show_ids: list[str]) -> list:
    """按 /show 给出的系统编号顺序取未删商品。"""
    from app.services.access import filter_visible_items

    items = []
    for sid in show_ids:
        item = Item.query.filter_by(system_id=sid, is_deleted=False).first()
        if item:
            items.append(item)
    return filter_visible_items(items)


def _parse_search_query() -> str:
    q = request.args.get("q") or request.form.get("q") or ""
    return q.strip()


def _parse_sort_order() -> str:
    sort = (request.args.get("sort") or request.form.get("sort") or LIST_SORT_DEFAULT).strip()
    if sort not in LIST_SORT_OPTIONS:
        return LIST_SORT_DEFAULT
    return sort


def _effective_sort_order() -> str:
    # 搜索按主页默认排序，先给出这一顺序里的第一条结果。
    if _parse_search_query():
        return LIST_SORT_DEFAULT
    return _parse_sort_order()


def _parse_list_view() -> str:
    view = (request.args.get("view") or request.form.get("view") or LIST_VIEW_DEFAULT).strip()
    if view not in LIST_VIEW_OPTIONS:
        return LIST_VIEW_DEFAULT
    return view


def _parse_page() -> int:
    raw = request.args.get("page") or request.form.get("page") or "1"
    try:
        page = int(str(raw).strip())
    except (TypeError, ValueError):
        page = 1
    return max(1, page)


def _paginate_items(items: list, page: int, *, page_size: int = LIST_PAGE_SIZE):
    total = len(items)
    total_pages = max(1, (total + page_size - 1) // page_size) if total else 1
    page = min(max(1, page), total_pages)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    return page_items, {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "start_index": start + 1 if total else 0,
        "end_index": start + len(page_items),
    }


def _list_page_url(page: int) -> str:
    args = request.args.to_dict(flat=True)
    # 翻页是主动导航，不应再次跳到上次操作的商品。
    for key in ("expand", "edit", "full", "new"):
        args.pop(key, None)
    if page <= 1:
        args.pop("page", None)
    else:
        args["page"] = str(page)
    endpoint = request.endpoint or "items.list_items"
    return url_for(endpoint, **args)


def _item_join_date(item: Item):
    if item.purchased_at is not None:
        return item.purchased_at
    if item.created_at is not None:
        return item.created_at.date()
    return date.min


def _active_filter_params():
    params = {}
    for key in LIST_FILTER_KEYS:
        if request.args.get(f"f_{key}") == "1" or request.form.get(f"f_{key}") == "1":
            params[f"f_{key}"] = "1"
    q = _parse_search_query()
    if q:
        params["q"] = q
    sort = _parse_sort_order()
    if sort != LIST_SORT_DEFAULT:
        params["sort"] = sort
    view = _parse_list_view()
    if view != LIST_VIEW_DEFAULT:
        params["view"] = view
    return params


def _parse_active_filters():
    selected = [key for key in LIST_FILTER_KEYS if f"f_{key}" in _active_filter_params()]
    return selected or list(LIST_FILTER_KEYS)


def _item_matches_search(item: Item, search_query: str) -> bool:
    keywords = [part.lower() for part in search_query.split() if part.strip()]
    if not keywords:
        return True
    haystack = f"{item.user_code or ''} {item.name or ''} {item.overall_status}".lower()
    return all(keyword in haystack for keyword in keywords)


def _filter_items(
    items,
    active_filters,
    search_query: str = "",
    sort: str = LIST_SORT_DEFAULT,
    *,
    onway_only: bool = False,
):
    from app.services.access import filter_visible_items

    items = filter_visible_items(items)
    if onway_only:
        items = [item for item in items if item.is_onway]
        # 路上页不按主页分类筛选（全部都是路上）
        filtered = items
    else:
        items = [item for item in items if not item.is_onway]
        if not active_filters:
            filtered = items
        else:
            allowed = set(active_filters)
            filtered = [item for item in items if item.list_category in allowed]

    q = (search_query or "").strip()
    if q:
        filtered = [item for item in filtered if _item_matches_search(item, q)]

    if sort == "updated_at":
        return sorted(
            filtered,
            key=lambda item: item.updated_at or datetime.min,
            reverse=True,
        )

    if sort == "purchased_at":
        return sorted(
            filtered,
            key=lambda item: (_item_join_date(item), int(item.system_id)),
            reverse=True,
        )

    return sorted(
        filtered,
        key=lambda item: (
            LIST_CATEGORY_SORT_ORDER.get(item.list_category, 99),
            item.jin_status_sort_key,
            item.me_color_sort_key,
            item.me_status_sort_key,
            -int(item.system_id),
        ),
    )


def _filtered_active_items(*, onway_only: bool = False):
    return _filter_items(
        _build_list_query(recycle_mode="active").all(),
        _parse_active_filters(),
        _parse_search_query(),
        _effective_sort_order(),
        onway_only=onway_only,
    )


def _search_candidates(*, onway_only: bool = False):
    """搜索候选：先按主页默认排序排好，再逐条匹配。"""
    return _filter_items(
        _build_list_query(recycle_mode="active").all(),
        _parse_active_filters(),
        "",
        LIST_SORT_DEFAULT,
        onway_only=onway_only,
    )


def _scan_search_matches(candidates, search_query: str, start: int, limit: int):
    matches = []
    index = max(0, start)
    total = len(candidates)
    while index < total and len(matches) < limit:
        item = candidates[index]
        index += 1
        if _item_matches_search(item, search_query):
            matches.append(item)
    return matches, index, index >= total


def _list_redirect(
    system_id: str | None = None,
    edit: bool = False,
    full: bool = False,
):
    next_url = (request.form.get("next") or "").strip()
    if next_url.startswith("/") and not next_url.startswith("//") and "://" not in next_url:
        return redirect(next_url)

    params = dict(_active_filter_params())
    if system_id:
        params["expand"] = system_id
    if edit:
        params["edit"] = "1"
    if full:
        params["full"] = "1"
    return redirect(url_for("items.list_items", **params))


def _apply_summary_edit(item: Item):
    item.user_code = request.form.get("user_code", "").strip() or None
    item.name = request.form.get("name", "").strip() or None
    item.description = request.form.get("description", "").strip() or None
    item.owner = _parse_optional_enum(request.form.get("owner", ""), OWNER_OPTIONS)

    if item.show_me_workflow:
        price = parse_price(request.form.get("list_price", ""))
        if price is not None:
            item.list_price = price
    if item.show_me_fields:
        for field in ("is_listed", "is_sold", "is_deal_closed"):
            val = _parse_optional_enum(request.form.get(field, ""), TRI_STATE_OPTIONS)
            if val is not None:
                setattr(item, field, val)

    if item.show_repair_fields:
        item.repair_person = request.form.get("repair_person", "").strip() or None
        val = _parse_optional_enum(request.form.get("repair_status", ""), REPAIR_STATUS_OPTIONS)
        if val is not None:
            item.repair_status = val


def _apply_full_edit(item: Item):
    item.owner = _parse_optional_enum(request.form.get("owner", ""), OWNER_OPTIONS)
    item.description = request.form.get("description", "").strip() or None
    price = parse_price(request.form.get("floor_price", ""))
    if price is not None or request.form.get("floor_price", "") == "":
        item.floor_price = price
    if item.handling_method == "other":
        item.other_person = request.form.get("other_person", "").strip() or None


def _build_list_query(recycle_mode: str = "active"):
    q = Item.query
    if recycle_mode == "active":
        q = q.filter_by(is_deleted=False).order_by(Item.system_id.desc())
    elif recycle_mode == "recycle":
        q = (
            q.filter_by(is_deleted=True)
            .filter(Item.luxury_deleted_at.is_(None))
            .order_by(Item.deleted_at.desc())
        )
    elif recycle_mode == "luxury":
        q = (
            q.filter_by(is_deleted=True)
            .filter(Item.luxury_deleted_at.isnot(None))
            .order_by(Item.luxury_deleted_at.desc())
        )
    else:
        q = q.filter_by(is_deleted=False).order_by(Item.system_id.desc())
    return q


def _list_context(
    active_filters,
    command_preview="",
    pending_command="",
    show_command_panel=False,
    command_challenge="",
    command_unlock_ready=False,
    command_result="",
    command_result_ok=None,
    command_warnings=None,
    command_show_mode=False,
    command_show_ids=None,
    search_query="",
):
    return {
        "tri_state_options": TRI_STATE_OPTIONS,
        "listed_status_options": LISTED_STATUS_DISPLAY,
        "sold_status_options": SOLD_STATUS_DISPLAY,
        "deal_status_options": DEAL_STATUS_DISPLAY,
        "repair_status_options": REPAIR_STATUS_OPTIONS,
        "handling_method_options": HANDLING_METHOD_OPTIONS,
        "owner_options": OWNER_OPTIONS,
        "default_owner": DEFAULT_OWNER,
        "list_filter_options": LIST_FILTER_OPTIONS,
        "list_sort_options": LIST_SORT_OPTIONS,
        "list_view_options": LIST_VIEW_OPTIONS,
        "active_filters": active_filters,
        "active_sort": _effective_sort_order(),
        "list_view": _parse_list_view(),
        "search_query": search_query,
        "command_preview": command_preview,
        "pending_command": pending_command,
        "show_command_panel": show_command_panel,
        "confirm_execute_text": CONFIRM_EXECUTE_TEXT,
        "command_phrase": COMMAND_PHRASE,
        "command_challenge": command_challenge,
        "command_unlock_ready": command_unlock_ready,
        "command_result": command_result,
        "command_result_ok": command_result_ok,
        "command_warnings": command_warnings or [],
        "command_show_mode": command_show_mode,
        "command_show_ids": command_show_ids or [],
    }


def _item_card_context():
    return {
        "tri_state_options": TRI_STATE_OPTIONS,
        "listed_status_options": LISTED_STATUS_DISPLAY,
        "sold_status_options": SOLD_STATUS_DISPLAY,
        "deal_status_options": DEAL_STATUS_DISPLAY,
        "repair_status_options": REPAIR_STATUS_OPTIONS,
        "handling_method_options": HANDLING_METHOD_OPTIONS,
        "owner_options": OWNER_OPTIONS,
        "default_owner": DEFAULT_OWNER,
    }


def _is_onway_request() -> bool:
    next_url = (request.form.get("next") or "").strip()
    if "/onway" in next_url:
        return True
    path = (request.path or "").rstrip("/")
    if path.endswith("/onway"):
        return True
    return "/onway" in (request.referrer or "")


def _render_item_card(item: Item, *, onway_page: bool | None = None) -> str:
    return render_template(
        "items/_item_card.html",
        item=item,
        list_view=_parse_list_view(),
        onway_page=_is_onway_request() if onway_page is None else onway_page,
        **_item_card_context(),
    )


def _wants_json_response() -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _item_action_json(
    item: Item,
    ok: bool,
    msg: str,
    *,
    edit: bool = False,
    full: bool = False,
    action: str | None = None,
):
    if not ok:
        return jsonify({"ok": False, "error": msg}), 400
    payload = {
        "ok": True,
        "message": msg,
        "system_id": item.system_id,
        "html": _render_item_card(item),
        "edit": edit,
        "full": full,
    }
    if action in ("stock_in", "me_received") and not item.is_onway:
        payload["left_onway"] = True
        from app.services.quick_observe import observe_row_from_item, observe_row_to_dict

        payload["row"] = observe_row_to_dict(observe_row_from_item(item))
    if action == "return_onway" and item.is_onway:
        payload["returned_onway"] = True
        from app.services.quick_observe import observe_row_from_item, observe_row_to_dict

        payload["row"] = observe_row_to_dict(observe_row_from_item(item))
    return jsonify(payload)


def _render_list_page(*, onway_page: bool = False):
    from app.services.access import can_write

    active_filters = _parse_active_filters()
    search_query = _parse_search_query()
    write_ok = can_write()
    show_command_panel = (
        write_ok and not onway_page and request.args.get("cmd") == "1"
    )

    # ?show=00000015+00000016 或空格分隔：指令展示模式（仅主页）
    show_raw = (request.args.get("show") or "").strip()
    show_ids: list[str] = []
    if show_raw and not onway_page:
        from app.commands.ids import normalize_system_id

        for part in show_raw.replace(",", " ").split():
            sid = normalize_system_id(part)
            if sid and sid not in show_ids:
                show_ids.append(sid)
        if write_ok:
            show_command_panel = True

    if show_ids:
        page = 1
        items = _items_for_show(show_ids)
        command_show_mode = True
        pending = f"/show {' '.join(show_ids)}"
        command_result = f"OK count={len(items)}\nshow={' '.join(show_ids)}"
        pagination = {
            "page": 1,
            "page_size": LIST_PAGE_SIZE,
            "total": len(items),
            "total_pages": 1,
            "has_prev": False,
            "has_next": False,
            "start_index": 1 if items else 0,
            "end_index": len(items),
            "enabled": False,
        }
    else:
        command_show_mode = False
        pending = ""
        command_result = ""
        page = _parse_page()
        search_progressive = False
        search_cursor = 0
        expand_sid = (request.args.get("expand") or "").strip()
        if search_query and page <= 1 and not expand_sid:
            candidates = _search_candidates(onway_only=onway_page)
            items, search_cursor, search_done = _scan_search_matches(
                candidates, search_query, 0, 1
            )
            search_progressive = not search_done
            pagination = {
                "page": 1,
                "page_size": LIST_PAGE_SIZE,
                "total": len(items),
                "total_pages": 1,
                "has_prev": False,
                "has_next": False,
                "start_index": 1 if items else 0,
                "end_index": len(items),
                "enabled": False,
            }
        else:
            items = _filtered_active_items(onway_only=onway_page)
            # 只有刚跳到某个商品、且地址里还没有页码时，才自动落到它所在页。
            # 用户点了翻页后，page 必须优先，否则 expand 会把页码拽回去。
            page_explicit = "page" in request.args or "page" in request.form
            if expand_sid and not page_explicit:
                for idx, item in enumerate(items):
                    if item.system_id == expand_sid:
                        page = idx // LIST_PAGE_SIZE + 1
                        break
            items, pagination = _paginate_items(items, page)
            pagination["enabled"] = pagination["total_pages"] > 1 or pagination["total"] > 0
            pagination["prev_url"] = _list_page_url(pagination["page"] - 1) if pagination["has_prev"] else ""
            pagination["next_url"] = _list_page_url(pagination["page"] + 1) if pagination["has_next"] else ""

    page_item_count = len(items)
    first_paint_count = page_item_count
    if search_query and page <= 1 and not (request.args.get("expand") or "").strip() and not command_show_mode:
        first_paint_count = page_item_count
    elif not command_show_mode and page_item_count > LIST_FIRST_PAINT_SIZE:
        first_paint_count = LIST_FIRST_PAINT_SIZE
        expand_sid = (request.args.get("expand") or "").strip()
        if expand_sid:
            for idx, item in enumerate(items):
                if item.system_id == expand_sid:
                    first_paint_count = max(first_paint_count, idx + 1)
                    break
        items = items[:first_paint_count]
    list_deferred = max(0, page_item_count - len(items))

    list_view = _parse_list_view()
    observe_rows = []
    if list_view == "observe":
        from app.services.quick_observe import observe_row_from_item

        observe_rows = [observe_row_from_item(item) for item in items]

    batch_submit_token = ""
    if write_ok:
        batch_submit_token = secrets.token_urlsafe(16)
        session["batch_submit_token"] = batch_submit_token

    return render_template(
        "items/list.html",
        items=items,
        observe_rows=observe_rows,
        today=date.today().strftime("%Y-%m-%d"),
        show_new_form=write_ok,
        expand_system_id=(request.args.get("expand") or "").strip(),
        onway_page=onway_page,
        batch_submit_token=batch_submit_token,
        pagination=pagination,
        list_deferred=0 if search_query and not command_show_mode and _parse_page() <= 1 and not (request.args.get("expand") or "").strip() else list_deferred,
        list_chunk_offset=len(items),
        list_page_count=page_item_count,
        search_progressive=bool(search_query) and not command_show_mode and _parse_page() <= 1 and not (request.args.get("expand") or "").strip() and locals().get("search_progressive", False),
        search_cursor=locals().get("search_cursor", 0),
        **_list_context(
            active_filters,
            show_command_panel=show_command_panel,
            search_query=search_query,
            pending_command=pending,
            command_result=command_result,
            command_result_ok=True if show_ids else None,
            command_show_mode=command_show_mode,
            command_show_ids=show_ids,
        ),
    )


@items_bp.route("/")
def list_items():
    return _render_list_page(onway_page=False)


@items_bp.route("/onway")
def list_onway():
    return _render_list_page(onway_page=True)


def _list_chunk_items(*, onway_page: bool):
    items = _filtered_active_items(onway_only=onway_page)
    page_items, _pagination = _paginate_items(items, _parse_page())
    return page_items


def _render_list_chunk_html(items, *, onway_page: bool) -> str:
    list_view = _parse_list_view()
    if list_view == "observe":
        from app.services.quick_observe import observe_row_from_item

        return "".join(
            render_template(
                "observe/_row.html",
                row=observe_row_from_item(item),
                onway_page=onway_page,
            )
            for item in items
        )
    return "".join(_render_item_card(item, onway_page=onway_page) for item in items)


@items_bp.route("/search-more")
def search_more():
    onway_page = request.args.get("onway") == "1" or _is_onway_request()
    search_query = _parse_search_query()
    if not search_query:
        return jsonify({"ok": False, "error": "缺少搜索词"}), 400
    try:
        cursor = max(0, int(request.args.get("cursor") or 0))
    except (TypeError, ValueError):
        cursor = 0
    try:
        found = max(0, int(request.args.get("found") or 0))
    except (TypeError, ValueError):
        found = 0
    count_only = request.args.get("count") == "1"
    room = max(0, LIST_PAGE_SIZE - found)
    limit = 0 if count_only or room <= 0 else 1
    candidates = _search_candidates(onway_only=onway_page)
    if count_only or room <= 0:
        extra = 0
        index = cursor
        while index < len(candidates):
            if _item_matches_search(candidates[index], search_query):
                extra += 1
            index += 1
        total = found + extra
        return jsonify(
            {
                "ok": True,
                "html": "",
                "cursor": index,
                "done": True,
                "found": found,
                "total": total,
                "has_next": total > LIST_PAGE_SIZE,
            }
        )
    matches, next_cursor, done = _scan_search_matches(
        candidates, search_query, cursor, limit
    )
    found_now = found + len(matches)
    page_full = found_now >= LIST_PAGE_SIZE
    return jsonify(
        {
            "ok": True,
            "html": _render_list_chunk_html(matches, onway_page=onway_page),
            "cursor": next_cursor,
            "done": done or page_full,
            "scan_done": done,
            "found": found_now,
            "total": found_now if done else None,
            "has_next": (not done) and page_full,
        }
    )


def _recent_preload_items(*, onway_page: bool):
    from app.services.access import can_view_item

    items = _build_list_query(recycle_mode="active").all()
    visible = []
    for item in items:
        if not can_view_item(item):
            continue
        if onway_page and not item.is_onway:
            continue
        if not onway_page and item.is_onway:
            continue
        visible.append(item)
    visible.sort(
        key=lambda item: (item.updated_at or datetime.min, int(item.system_id or 0)),
        reverse=True,
    )
    return visible[:LIST_PRELOAD_SIZE]


def _preload_item_payload(item: Item, *, onway_page: bool) -> dict:
    from app.services.access import can_write

    list_view = _parse_list_view()
    ctx = {
        "item": item,
        "list_view": list_view,
        "onway_page": onway_page,
        **_item_card_context(),
    }
    payload = {
        "system_id": item.system_id,
        "html": _render_list_chunk_html([item], onway_page=onway_page),
    }
    if list_view == "observe":
        payload["observe"] = render_template(
            "observe/_item_card.html",
            item=item,
            **_item_card_context(),
        )
        return payload
    payload["full"] = render_template(
        "items/_card_part_full.html",
        editing=False,
        readonly=not can_write(),
        **ctx,
    )
    if can_write():
        payload["edit"] = render_template("items/_card_part_summary_edit.html", **ctx)
        payload["full_edit"] = render_template(
            "items/_card_part_full.html",
            editing=True,
            readonly=False,
            **ctx,
        )
    return payload


@items_bp.route("/list-preload")
def list_preload():
    onway_page = request.args.get("onway") == "1"
    try:
        offset = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    try:
        limit = int(request.args.get("limit") or LIST_PRELOAD_BATCH)
    except (TypeError, ValueError):
        limit = LIST_PRELOAD_BATCH
    limit = min(max(1, limit), LIST_PRELOAD_BATCH)
    items = _recent_preload_items(onway_page=onway_page)
    chunk = items[offset : offset + limit]
    next_offset = offset + len(chunk)
    return jsonify(
        {
            "ok": True,
            "items": [_preload_item_payload(item, onway_page=onway_page) for item in chunk],
            "offset": offset,
            "next_offset": next_offset,
            "done": next_offset >= len(items),
            "total": len(items),
        }
    )


@items_bp.route("/list-chunk")
def list_chunk():
    onway_page = request.args.get("onway") == "1" or _is_onway_request()
    try:
        offset = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    try:
        limit = int(request.args.get("limit") or LIST_CHUNK_SIZE)
    except (TypeError, ValueError):
        limit = LIST_CHUNK_SIZE
    limit = min(max(1, limit), LIST_PAGE_SIZE)
    page_items = _list_chunk_items(onway_page=onway_page)
    chunk = page_items[offset : offset + limit]
    next_offset = offset + len(chunk)
    return jsonify(
        {
            "ok": True,
            "html": _render_list_chunk_html(chunk, onway_page=onway_page),
            "offset": offset,
            "next_offset": next_offset,
            "done": next_offset >= len(page_items),
            "page_count": len(page_items),
        }
    )


@items_bp.route("/pending-inbound")
def list_onway_legacy_redirect():
    return redirect(url_for("items.list_onway", **request.args))


def _build_yellow_export_text() -> tuple[str, str, int]:
    """返回 (内容, 文件名, 条数)。"""
    from app.services.access import filter_visible_items
    from app.services.quick_observe import format_quick_observe_line

    items = Item.query.filter_by(is_deleted=False).all()
    items = filter_visible_items(items)
    yellow = [
        item
        for item in items
        if (not item.is_onway)
        and item.list_category == "me"
        and not item.is_me_blue_card
    ]
    yellow.sort(
        key=lambda item: (
            item.me_status_sort_key,
            -int(item.system_id),
        )
    )
    lines = [format_quick_observe_line(item) for item in yellow]
    content = "\n".join(lines)
    if content:
        content += "\n"
    filename = f"yellow_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    return content, filename, len(yellow)


@items_bp.route("/export/yellow")
def export_yellow_items():
    """黄色商品 txt：?preview=1 返回 JSON；否则直接下载附件。"""
    content, filename, count = _build_yellow_export_text()
    if request.args.get("preview") == "1":
        return jsonify({"ok": True, "content": content, "filename": filename, "count": count})
    return Response(
        content,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@items_bp.route("/readme")
def readme_page():
    from flask import current_app

    readme_path = Path(current_app.config["README_FILE"])
    content = readme_path.read_text(encoding="utf-8") if readme_path.exists() else "README.md 不存在"
    return render_template("readme.html", readme_content=content)


@items_bp.route("/undo", methods=["POST"])
def undo_last_operation():
    result = undo_last_operation_service()
    if result.ok:
        set_last_operation_text("撤回最近一次操作")
    flash(result.message, "success" if result.ok else "danger")
    return redirect(request.referrer or url_for("items.list_items"))


@items_bp.route("/undo/status", methods=["GET"])
def undo_status():
    # 返回当前是否允许撤回（距离上一操作 < 10 分钟且备份存在）
    return Response(
        json.dumps(
            {
                "can": bool(can_undo_now()),
                "last_operation": get_last_operation_text(),
                "last_operation_time": get_last_operation_updated_at(),
            }
        ),
        mimetype="application/json",
    )


@items_bp.route("/backup")
def backup_page():
    return render_template(
        "backup.html",
        online_backups=list_online_backups(),
        show_import_panel=request.args.get("show_import") == "1",
    )


@items_bp.route("/backup/online", methods=["POST"])
def create_online_backup():
    backup_by = request.form.get("backup_by", "").strip()
    if backup_by not in ("jin", "me", "lin"):
        flash_t("backup.pick_person", "danger")
        return redirect(url_for("items.backup_page"))
    label = "靳" if backup_by == "jin" else "我"
    save_online_backup(label)
    set_last_operation_text(f"线上备份（{label}）")
    flash_t("backup.saved", "success", label=label)
    return redirect(url_for("items.backup_page"))


@items_bp.route("/backup/export")
def export_backup():
    payload = build_backup_payload()
    content = json.dumps(payload, ensure_ascii=False, indent=2)
    filename = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    return Response(
        content,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@items_bp.route("/backup/import", methods=["GET", "POST"])
def import_backup():
    if request.method == "GET":
        return redirect(url_for("items.backup_page", show_import=1))

    create_undo_backup()
    file = request.files.get("backup_file")
    if not file or not file.filename:
        flash_t("backup.pick_file", "danger")
        return redirect(url_for("items.backup_page", show_import=1))
    try:
        raw = file.read().decode("utf-8")
        payload = json.loads(raw)
    except Exception:
        flash_t("backup.bad_format", "danger")
        return redirect(url_for("items.backup_page", show_import=1))

    rows = payload.get("items")
    if not isinstance(rows, list):
        flash_t("backup.missing_items", "danger")
        return redirect(url_for("items.backup_page", show_import=1))

    existing_keys = {_dedupe_key(i.user_code, i.name, i.description) for i in Item.query.all()}
    imported = 0
    skipped = 0
    mutable_fields = {c.name for c in Item.__table__.columns} - {"id", "system_id"}

    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            continue
        row = normalize_import_row(row)
        key = _dedupe_key(row.get("user_code"), row.get("name"), row.get("description"))
        if key in existing_keys:
            skipped += 1
            continue
        item = Item(system_id=generate_system_id())
        for field in mutable_fields:
            if field in row:
                try:
                    setattr(item, field, _parse_import_value(field, row[field]))
                except Exception:
                    pass
        from app.services.onway import apply_onway_from_import_row

        apply_onway_from_import_row(item, row)
        db.session.add(item)
        existing_keys.add(key)
        imported += 1

    db.session.commit()
    set_last_operation_text(f"导入备份：新增 {imported} 条，跳过 {skipped} 条")
    flash_t("backup.import_ok", "success", imported=imported, skipped=skipped)
    return redirect(url_for("items.backup_page"))


@items_bp.route("/backup/restore/<filename>", methods=["POST"])
def restore_online_backup_route(filename):
    answer = request.form.get("challenge_answer", "").strip()
    expected = request.form.get("challenge_expected", "").strip()
    if not answer or not expected or answer != expected:
        flash_t("backup.restore_math_fail", "danger")
        return redirect(url_for("items.backup_page"))

    ok, msg = restore_online_backup(filename)
    if ok:
        set_last_operation_text(f"恢复到线上备份 {Path(filename).name}")
        flash(msg, "success")
    else:
        flash(msg, "danger")
    return redirect(url_for("items.backup_page"))


@items_bp.route("/commands/run", methods=["POST"])
def run_command():
    active_filters = _parse_active_filters()
    command_text = _normalize_command(request.form.get("command_text", ""))
    step = request.form.get("step", "prepare")
    challenge_answer = request.form.get("challenge_answer", "").strip()
    phrase_text = request.form.get("phrase_text", "").strip()

    parsed_list, err = parse_command_lines(command_text, max_lines=PANEL_MAX_LINES)
    if err:
        _clear_cmd_session()
        flash(err, "danger")
        return _command_panel_response(active_filters, pending_command=command_text)

    assert parsed_list is not None
    kind = batch_kind(parsed_list)
    preview = describe_command_text(parsed_list)
    warnings = high_risk_warnings(parsed_list)

    if kind == "mixed":
        _clear_cmd_session()
        flash("查找和修改请分开提交。混合批不会执行。", "danger")
        return _command_panel_response(active_filters, pending_command=command_text)

    # 只读：直接执行，无需安全验证
    if kind == "readonly":
        _clear_cmd_session()
        result = run_parsed_list(parsed_list, source="panel", command_text=command_text)
        return _command_panel_response(
            active_filters,
            pending_command=command_text,
            command_result=result.as_response(),
            command_result_ok=result.ok,
            show_ids=result.show_ids,
        )

    if step == "prepare":
        a = random.randint(10, 99)
        b = random.randint(10, 99)
        session["cmd_pending"] = command_text
        session["cmd_challenge_answer"] = str(a + b)
        session["cmd_challenge_text"] = f"{a} + {b} = ?"
        session["cmd_unlock_ready"] = False
        flash_t("cmd.preview_prefix", "danger", preview=preview)
        flash_t("cmd.need_unlock_hint", "danger")
        return _command_panel_response(
            active_filters,
            pending_command=command_text,
            command_preview=preview,
            command_challenge=session.get("cmd_challenge_text", ""),
            command_warnings=warnings,
        )

    if step == "unlock":
        if session.get("cmd_pending") != command_text:
            flash_t("cmd.changed", "danger")
            session.pop("cmd_unlock_ready", None)
            return _command_panel_response(
                active_filters,
                pending_command=command_text,
                command_preview=preview,
                command_challenge=session.get("cmd_challenge_text", ""),
                command_warnings=warnings,
            )
        if challenge_answer != session.get("cmd_challenge_answer", ""):
            flash_t("cmd.math_wrong", "danger")
            return _command_panel_response(
                active_filters,
                pending_command=command_text,
                command_preview=preview,
                command_challenge=session.get("cmd_challenge_text", ""),
                command_warnings=warnings,
            )
        if phrase_text != COMMAND_PHRASE:
            flash_t("cmd.phrase_wrong", "danger")
            return _command_panel_response(
                active_filters,
                pending_command=command_text,
                command_preview=preview,
                command_challenge=session.get("cmd_challenge_text", ""),
                command_warnings=warnings,
            )
        session["cmd_unlock_ready"] = True
        flash_t("cmd.unlock_ok", "success")
        return _command_panel_response(
            active_filters,
            pending_command=command_text,
            command_preview=preview,
            command_challenge=session.get("cmd_challenge_text", ""),
            command_unlock_ready=True,
            command_warnings=warnings,
        )

    if step == "confirm":
        if session.get("cmd_pending") != command_text or not session.get("cmd_unlock_ready"):
            flash_t("cmd.need_verify_first", "danger")
            return _command_panel_response(
                active_filters,
                pending_command=command_text,
                command_preview=preview,
                command_challenge=session.get("cmd_challenge_text", ""),
                command_warnings=warnings,
            )
        token = issue_confirm_token(command_text, source="panel")
        ok, token_err = consume_confirm_token(token, command_text)
        if not ok:
            flash(token_err or "写指令请先确认", "danger")
            return _command_panel_response(
                active_filters,
                pending_command=command_text,
                command_preview=preview,
                command_challenge=session.get("cmd_challenge_text", ""),
                command_warnings=warnings,
            )
        result = run_parsed_list(parsed_list, source="panel", command_text=command_text)
        _clear_cmd_session()
        if result.ok:
            flash(result.as_response(), "success")
            return redirect(url_for("items.list_items", cmd="1", **_active_filter_params()))
        flash(result.as_response(), "danger")
        return _command_panel_response(
            active_filters,
            pending_command=command_text,
            command_result=result.as_response(),
            command_result_ok=False,
        )

    flash_t("cmd.bad_step", "danger")
    return _command_panel_response(active_filters, pending_command=command_text)


def _form_wants_onway() -> bool:
    return (request.form.get("onway") or "").strip() in ("1", "true", "yes", "on")


def _new_item_redirect(*, as_onway: bool, **extra):
    params = dict(_active_filter_params())
    params.update(extra)
    endpoint = "items.list_onway" if as_onway else "items.list_items"
    return redirect(url_for(endpoint, **params))


@items_bp.route("/items/new", methods=["GET", "POST"])
def new_item():
    if request.method == "GET":
        return redirect(url_for("items.list_items", new="1"))

    create_undo_backup()
    from app.services.onway import mark_onway, mark_stocked

    as_onway = _form_wants_onway()
    item = Item(system_id=generate_system_id(), purchased_at=date.today())
    item.user_code = request.form.get("user_code", "").strip() or None
    item.name = request.form.get("name", "").strip() or None
    item.description = request.form.get("description", "").strip() or None
    item.owner = _parse_optional_enum(request.form.get("owner", ""), OWNER_OPTIONS) or DEFAULT_OWNER
    if as_onway:
        mark_onway(item)
    else:
        mark_stocked(item)
    db.session.add(item)
    db.session.commit()
    set_last_operation_text(f"新增商品 {item.system_id}")
    where = t("item.where_onway") if as_onway else t("item.where_stocked")
    flash_t("item.created", "success", system_id=item.system_id, where=where)
    return _new_item_redirect(as_onway=as_onway, expand=item.system_id)


_BATCH_OWNER_ALIASES = {
    "靳": "jin",
    "j": "jin",
    "J": "jin",
    "jin": "jin",
    "我": "me",
    "林": "me",
    "L": "me",
    "l": "me",
    "me": "me",
    "lin": "me",
}


def _parse_batch_owner(raw: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return DEFAULT_OWNER
    return _BATCH_OWNER_ALIASES.get(text) or _BATCH_OWNER_ALIASES.get(text.lower())


@items_bp.route("/items/new-batch", methods=["POST"])
def new_items_batch():
    as_onway = _form_wants_onway()
    # 一次性令牌：防止慢网连点 / 浏览器重复提交导致整批商品翻倍
    token = (request.form.get("batch_token") or "").strip()
    expected = session.pop("batch_submit_token", None)
    token_ok = (
        bool(expected)
        and bool(token)
        and len(token) == len(expected)
        and secrets.compare_digest(token, expected)
    )
    if not token_ok:
        flash_t("batch.token_invalid", "danger")
        return _new_item_redirect(as_onway=as_onway, new="1")

    raw = request.form.get("batch_json", "").strip()
    try:
        rows = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        flash_t("batch.bad_json", "danger")
        return _new_item_redirect(as_onway=as_onway, new="1")

    if not isinstance(rows, list) or not rows:
        flash_t("batch.empty", "danger")
        return _new_item_redirect(as_onway=as_onway, new="1")

    parsed = []
    for idx, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            flash_t("batch.row_bad_format", "danger", idx=idx)
            return _new_item_redirect(as_onway=as_onway, new="1")
        name = str(row.get("name") or "").strip()
        if not name:
            flash_t("batch.row_need_name", "danger", idx=idx)
            return _new_item_redirect(as_onway=as_onway, new="1")
        owner = _parse_batch_owner(str(row.get("owner") or ""))
        if owner not in OWNER_OPTIONS:
            flash_t("batch.row_bad_owner", "danger", idx=idx)
            return _new_item_redirect(as_onway=as_onway, new="1")
        user_code = str(row.get("user_code") if row.get("user_code") is not None else "-").strip() or "-"
        description = str(row.get("description") if row.get("description") is not None else "-").strip() or "-"
        parsed.append({
            "user_code": user_code,
            "name": name,
            "description": description,
            "owner": owner,
        })

    create_undo_backup()
    from app.services.onway import mark_onway, mark_stocked

    created_ids = []
    for row in parsed:
        item = Item(system_id=generate_system_id(), purchased_at=date.today())
        item.user_code = row["user_code"]
        item.name = row["name"]
        item.description = row["description"]
        item.owner = row["owner"]
        if as_onway:
            mark_onway(item)
        else:
            mark_stocked(item)
        db.session.add(item)
        created_ids.append(item.system_id)
    db.session.commit()

    set_last_operation_text(f"批量新增 {len(created_ids)} 件商品")
    where = t("item.where_onway") if as_onway else t("item.where_stocked")
    flash_t("batch.created", "success", count=len(created_ids), where=where)
    expand = created_ids[-1] if created_ids else None
    return _new_item_redirect(as_onway=as_onway, expand=expand)


@items_bp.route("/items/<system_id>/card-part/<part>")
def item_card_part(system_id, part):
    """按需返回卡片编辑区 / 详情区 HTML（首屏不预渲染）。"""
    from app.services.access import can_view_item, can_write

    part = (part or "").strip()
    if part not in ("edit", "full", "full-edit"):
        return jsonify({"ok": False, "error": t("card.part_unknown")}), 404

    item = Item.query.filter_by(system_id=system_id).first_or_404()
    if not can_view_item(item):
        return jsonify({"ok": False, "error": t("card.forbidden_view")}), 403

    write_ok = can_write()
    if part in ("edit", "full-edit") and not write_ok:
        return jsonify({"ok": False, "error": t("card.forbidden_edit")}), 403

    ctx = {
        "item": item,
        "list_view": _parse_list_view(),
        "onway_page": _is_onway_request(),
        **_item_card_context(),
    }
    if part == "edit":
        html = render_template("items/_card_part_summary_edit.html", **ctx)
    elif part == "full":
        html = render_template(
            "items/_card_part_full.html",
            editing=False,
            readonly=not write_ok,
            **ctx,
        )
    else:
        html = render_template(
            "items/_card_part_full.html",
            editing=True,
            readonly=False,
            **ctx,
        )
    return jsonify({"ok": True, "html": html, "part": part})


@items_bp.route("/items/<system_id>/edit", methods=["POST"])
def edit_item(system_id):
    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    create_undo_backup()
    _apply_summary_edit(item)
    db.session.commit()
    set_last_operation_text(f"编辑商品摘要 {item.system_id}")
    if _wants_json_response():
        return _item_action_json(item, True, "已保存", edit=True, full=False)
    flash_t("common.saved", "success")
    return _list_redirect(system_id)


@items_bp.route("/items/<system_id>/save-full", methods=["POST"])
def save_full(system_id):
    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    create_undo_backup()
    _apply_full_edit(item)
    db.session.commit()
    set_last_operation_text(f"编辑商品详情 {item.system_id}")
    full = request.form.get("_full", "") == "1"
    edit = request.form.get("_edit", "") == "1"
    if _wants_json_response():
        return _item_action_json(item, True, "详情已保存", edit=edit, full=full)
    flash_t("card.detail_saved", "success")
    return _list_redirect(system_id, edit=edit, full=full)


@items_bp.route("/items/<system_id>/action/<action>", methods=["POST"])
def item_action(system_id, action):
    item = Item.query.filter_by(system_id=system_id).first_or_404()
    if item.luxury_deleted_at is not None:
        msg = t("action.luxury_blocked")
        if _wants_json_response():
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return _list_redirect()
    full = request.form.get("_full", "") == "1"
    edit = request.form.get("_edit", "") == "1"
    wants_json = _wants_json_response()

    if item.is_deleted and action != "restore_recycle":
        msg = t("item.in_recycle")
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return _list_redirect()
    if item.is_suspended and action not in (
        "suspend",
        "unsuspend",
        "reset_status",
        "restore_recycle",
        "return_onway",
    ):
        msg = t("observe.need_unsuspend")
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return _list_redirect(system_id, edit=edit, full=full)
    backup_path = create_undo_backup()
    ok, msg = run_action(
        item,
        action,
        handling_method=request.form.get("handling_method", ""),
        other_person=request.form.get("other_person", ""),
        list_price=request.form.get("list_price", ""),
        repair_person=request.form.get("repair_person", ""),
    )
    if ok:
        db.session.commit()
        set_last_operation_text(f"执行商品操作 {item.system_id}：{msg}")
        if wants_json:
            return _item_action_json(
                item, True, msg, edit=edit, full=full, action=action
            )
        flash(msg, "success")
        if action in ("stock_in", "me_received") and not item.is_onway:
            next_url = (request.form.get("next") or "").strip()
            if "/onway" in next_url:
                return redirect(url_for("items.list_onway"))
            return redirect(url_for("items.list_items", expand=item.system_id, **_active_filter_params()))
    else:
        db.session.rollback()
        if backup_path:
            delete_backup_file(backup_path.name)
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")

    return _list_redirect(system_id, edit=edit, full=full)


@items_bp.route("/items/<system_id>/gallery")
def gallery_list(system_id):
    from app.services.access import can_view_item

    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    if not can_view_item(item):
        return jsonify({"error": t("gallery.forbidden_item")}), 403
    images = (
        ItemImage.query.filter_by(system_id=system_id)
        .order_by(ItemImage.sort_order.asc(), ItemImage.id.asc())
        .all()
    )
    payload = [
        image_to_dict(
            img,
            url_for("items.gallery_file", filename=img.filename),
        )
        for img in images
    ]
    return jsonify({"images": payload, "gallery_image_ids": item.gallery_image_ids or ""})


@items_bp.route("/items/<system_id>/gallery", methods=["POST"])
def gallery_upload(system_id):
    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    files = request.files.getlist("images")
    if not files:
        single = request.files.get("image")
        files = [single] if single else []
    if not files:
        return jsonify({"error": t("gallery.no_file")}), 400

    create_undo_backup()
    saved = []
    errors = []
    for file_storage in files:
        image, err = save_upload(item, file_storage)
        if image:
            saved.append(image)
        elif err:
            errors.append(err)

    if not saved:
        db.session.rollback()
        return jsonify({"error": errors[0] if errors else t("gallery.upload_failed")}), 400

    db.session.commit()
    set_last_operation_text(f"图册上传 {item.system_id}（{len(saved)} 张）")
    payload = [
        image_to_dict(
            img,
            url_for("items.gallery_file", filename=img.filename),
        )
        for img in saved
    ]
    return jsonify({
        "images": payload,
        "warnings": errors,
        "gallery_image_ids": item.gallery_image_ids or "",
    })


@items_bp.route("/items/<system_id>/gallery/<image_number>", methods=["DELETE"])
def gallery_delete(system_id, image_number):
    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    image = ItemImage.query.filter_by(
        system_id=system_id, image_number=image_number
    ).first_or_404()
    create_undo_backup()
    delete_image_record(item, image)
    db.session.commit()
    set_last_operation_text(f"图册删除 {item.system_id}：{image_number}")
    return jsonify({"ok": True, "gallery_image_ids": item.gallery_image_ids or ""})


@items_bp.route("/img/<filename>")
def gallery_file(filename):
    from app.services.access import can_view_item

    safe_name = Path(filename).name
    if safe_name != filename or ".." in filename:
        return ("Not Found", 404)
    if not re.match(r"^img\d{10}\.(jpg|jpeg|png|gif|webp)$", safe_name, re.I):
        return ("Not Found", 404)
    image = ItemImage.query.filter(
        db.func.lower(ItemImage.filename) == safe_name.lower()
    ).first()
    if image is None:
        return ("Not Found", 404)
    item = Item.query.filter_by(system_id=image.system_id, is_deleted=False).first_or_404()
    if not can_view_item(item):
        return ("Forbidden", 403)
    path = ensure_img_dir() / image.filename
    if not path.is_file():
        return ("Not Found", 404)
    return send_from_directory(ensure_img_dir(), image.filename)


@items_bp.route("/items/<system_id>/delete", methods=["POST"])
def delete_item(system_id):
    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()
    create_undo_backup()
    item.is_deleted = True
    item.deleted_at = datetime.utcnow()
    db.session.commit()
    set_last_operation_text(f"移入回收站 {item.system_id}")
    if _wants_json_response():
        from app.services.quick_observe import observe_row_from_item, observe_row_to_dict

        return jsonify(
            {
                "ok": True,
                "message": f"商品 {item.system_id} 已移入回收站",
                "system_id": item.system_id,
                "deleted": True,
                "row": observe_row_to_dict(observe_row_from_item(item)),
                "html": _render_item_card(item),
            }
        )
    flash_t("item.moved_recycle", "success", system_id=item.system_id)
    return _list_redirect()
