"""路上（onway）数据语义与最新版迁移。"""

from __future__ import annotations

from app import db
from app.models import Item
from app.services.item_actions import ensure_stocked_in

# /latestfresh <version>：当前最新数据版本
ONWAY_DATA_VERSION = 0


def _as_bool(value) -> bool:
    if value is None or value == "":
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    return text in ("1", "true", "yes", "y", "on", "onway")


def mark_onway(item: Item) -> None:
    """标记为路上（尚未入库）。"""
    item.onway = True
    item.stocked_at = None


def mark_stocked(item: Item) -> None:
    """标记为已入库（离开路上）。"""
    item.onway = False
    ensure_stocked_in(item)


def apply_onway_from_import_row(item: Item, row: dict | None = None) -> None:
    """导入/恢复备份时适配 onway：旧备份无字段则默认已入库。"""
    row = row or {}

    if "onway" in row:
        item.onway = _as_bool(row.get("onway"))
    elif "is_onway" in row:
        item.onway = _as_bool(row.get("is_onway"))
    elif "pending_inbound" in row:
        item.onway = _as_bool(row.get("pending_inbound"))
    elif "is_pending_inbound" in row:
        item.onway = _as_bool(row.get("is_pending_inbound"))
    elif "stocked_at" in row and row.get("stocked_at") not in (None, ""):
        item.onway = False
    else:
        # 旧备份无 onway、也无入库日期：默认已入库，不进路上
        item.onway = False

    if item.is_suspended:
        mark_stocked(item)
        return

    if item.onway:
        item.stocked_at = None
    else:
        mark_stocked(item)


def migrate_all_to_latest_onway() -> tuple[int, str]:
    """把全部商品刷到最新 onway 语义（version 0）。"""
    from app.services.schema import ensure_schema

    ensure_schema()

    changed = 0
    onway_count = 0
    stocked_count = 0

    for item in Item.query.all():
        before = (bool(item.onway), item.stocked_at, bool(item.is_suspended))

        if item.is_suspended:
            mark_stocked(item)
        elif item.onway or item.stocked_at is None:
            # onway=1 或旧数据仅靠 stocked_at 为空表示路上
            mark_onway(item)
        else:
            item.onway = False
            ensure_stocked_in(item)

        after = (bool(item.onway), item.stocked_at, bool(item.is_suspended))
        if after != before:
            changed += 1
        if item.is_onway:
            onway_count += 1
        else:
            stocked_count += 1

    db.session.commit()
    msg = (
        f"latestfresh {ONWAY_DATA_VERSION}：已刷新为最新 onway。"
        f"变更 {changed} 条，路上 {onway_count}，已入库 {stocked_count}。"
    )
    return changed, msg
