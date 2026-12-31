"""主页「快捷观察」：未处理商品的纯文本摘要与观察页。"""

from __future__ import annotations

from dataclasses import dataclass

from app.models import Item, LIST_CATEGORY_SORT_ORDER
from app.services.observe_undo import can_undo_observe_next, list_observe_undo_system_ids

# 不展示：售出待发货/成交、已寄出维修（橙色）等
_EXCLUDED_STATUSES = frozenset(
    {
        "售出待发货",
        "发货待成交",
        "维修中",
        "已经全部完成",
    }
)


@dataclass
class ObserveRow:
    system_id: str
    status: str
    line: str
    next_action: str | None
    next_label: str | None
    user_code: str
    name: str
    description: str
    list_price: str
    repair_person: str
    show_price: bool
    show_repair_person: bool
    in_observe: bool
    card_category: str
    is_me_blue_card: bool
    is_me_deal_pending_card: bool
    owner_marker_category: str
    owner_marker_split_gray: bool
    can_undo_next: bool = False
    sort_jin: int = 0
    sort_me_color: int = 0
    sort_me_status: int = 0
    updated_at: str = ""
    join_date: str = ""


def item_in_quick_observe(item: Item) -> bool:
    if item.is_deleted or item.luxury_deleted_at is not None or item.is_workflow_complete:
        return False
    if item.is_onway:
        return False
    # 搁置商品一律进入快捷观察，下一步为取消搁置
    if item.is_suspended:
        return True
    status = item.base_overall_status
    if status in _EXCLUDED_STATUSES:
        return False
    if status in {"待填写价格", "未选择处理方式"}:
        return True
    if status in {"待由我上架", "我拍照未上架", "待寄出维修", "上架而待售出"}:
        return True
    if status in {"待给xy", "待给小莫"}:
        return True
    if status.startswith("待给"):
        return True
    return False


def next_step_for_item(item: Item) -> tuple[str, str] | None:
    """返回 (action_key, 按钮文案)。"""
    if item.is_suspended and not item.is_workflow_complete:
        return ("unsuspend", "取消搁置")
    status = item.base_overall_status
    if status == "路上":
        return ("stock_in", "入库")
    if status in ("待由我上架", "我拍照未上架"):
        return ("list", "上架")
    if status == "上架而待售出":
        return ("sell", "售出")
    if status == "待给xy":
        return ("hand_off", "交给 xy")
    if status == "待给小莫":
        return ("hand_off", "交给小莫")
    if status.startswith("待给"):
        if item.handling_method == "other" and item.other_person:
            return ("hand_off", f"交给{item.other_person}")
        return ("hand_off", "交给他人")
    if status == "待寄出维修":
        return ("send_repair", "寄出维修")
    return None


def format_quick_observe_line(item: Item) -> str:
    """一行：状态 用户编号 名字 描述 [— 价格] [处理方式]。"""
    parts = [item.overall_status]

    user = (item.user_code or "").strip()
    name = (item.name or "").strip()
    desc = (item.description or "").strip()
    if user:
        parts.append(user)
    if name:
        parts.append(name)
    if desc:
        parts.append(desc)

    if item.base_overall_status in ("待由我上架", "我拍照未上架", "上架而待售出") and item.has_list_price:
        parts.append(f"— {item.format_price(item.list_price)}")
    elif item.handling_method in ("xy", "xiao_mo", "other"):
        parts.append(item.label_for("handling_method", item.handling_method))

    return " ".join(parts)


def observe_row_from_item(item: Item) -> ObserveRow:
    step = next_step_for_item(item)
    status = item.base_overall_status
    return ObserveRow(
        system_id=item.system_id,
        status=status,
        line=format_quick_observe_line(item),
        next_action=step[0] if step else None,
        next_label=step[1] if step else None,
        user_code=item.user_code or "",
        name=item.name or "",
        description=item.description or "",
        list_price=str(int(item.list_price)) if item.list_price is not None else "",
        repair_person=item.repair_person or "",
        show_price=item.show_me_workflow,
        show_repair_person=item.show_repair_fields or status == "待寄出维修",
        in_observe=item_in_quick_observe(item),
        card_category=item.card_category,
        is_me_blue_card=item.is_me_blue_card,
        is_me_deal_pending_card=item.is_me_deal_pending_card,
        owner_marker_category=item.owner_marker_category,
        owner_marker_split_gray=item.owner_marker_split_gray,
        can_undo_next=can_undo_observe_next(item.system_id),
        sort_jin=item.jin_status_sort_key,
        sort_me_color=item.me_color_sort_key,
        sort_me_status=item.me_status_sort_key,
        updated_at=item.updated_at.isoformat() if item.updated_at else "",
        join_date=(
            item.purchased_at.isoformat()
            if item.purchased_at
            else (item.created_at.date().isoformat() if item.created_at else "")
        ),
    )


def observe_row_to_dict(row: ObserveRow) -> dict:
    return {
        "system_id": row.system_id,
        "status": row.status,
        "line": row.line,
        "next_action": row.next_action,
        "next_label": row.next_label,
        "user_code": row.user_code,
        "name": row.name,
        "description": row.description,
        "list_price": row.list_price,
        "repair_person": row.repair_person,
        "show_price": row.show_price,
        "show_repair_person": row.show_repair_person,
        "in_observe": row.in_observe,
        "card_category": row.card_category,
        "is_me_blue_card": row.is_me_blue_card,
        "is_me_deal_pending_card": row.is_me_deal_pending_card,
        "owner_marker_category": row.owner_marker_category,
        "owner_marker_split_gray": row.owner_marker_split_gray,
        "can_undo_next": row.can_undo_next,
        "sort_jin": row.sort_jin,
        "sort_me_color": row.sort_me_color,
        "sort_me_status": row.sort_me_status,
        "updated_at": row.updated_at,
        "join_date": row.join_date,
    }


def _sort_key(item: Item) -> tuple:
    return (
        LIST_CATEGORY_SORT_ORDER.get(item.list_category, 99),
        item.jin_status_sort_key,
        item.me_color_sort_key,
        item.me_status_sort_key,
        -int(item.system_id),
    )


def build_quick_observe_lines(items: list[Item] | None = None) -> list[str]:
    return [row.line for row in build_quick_observe_rows(items)]


def _observe_source_items() -> list[Item]:
    return Item.query.filter_by(is_deleted=False).all()


def build_quick_observe_rows(items: list[Item] | None = None) -> list[ObserveRow]:
    if items is None:
        items = _observe_source_items()

    matched = [item for item in items if item_in_quick_observe(item)]
    matched.sort(key=_sort_key)
    return [observe_row_from_item(item) for item in matched]


def build_observe_page_rows(items: list[Item] | None = None) -> list[ObserveRow]:
    """观察页列表：进行中商品 + 已点下一步且仍可撤回的行。"""
    rows = build_quick_observe_rows(items)
    seen = {row.system_id for row in rows}
    if items is None:
        items = _observe_source_items()
    by_id = {item.system_id: item for item in items}
    for sid in list_observe_undo_system_ids():
        if sid in seen:
            continue
        item = by_id.get(sid)
        if item and not item.is_deleted and item.base_overall_status != "维修中":
            rows.append(observe_row_from_item(item))
            seen.add(sid)
    return rows
