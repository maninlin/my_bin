"""商品全量信息格式化（/check、/search … full）。"""

from app.commands.ids import normalize_system_id
from app.models import OWNER_OPTIONS, Item


def _dash(val) -> str:
    if val is None or val == "":
        return "—"
    return str(val)


def format_item_brief(item: Item) -> str:
    """给人看的短标签：系统编号-用户编号-商品名-细节（缺省用 -）。

    例：00000008-sc12-lamy2000F-
    """
    sid = item.system_id or "-"
    user = (item.user_code or "").strip() or "-"
    name = (item.name or "").strip() or "-"
    desc = (item.description or "").strip()
    return f"{sid}-{user}-{name}-{desc}"


def format_item_brief_by_id(raw_id: str) -> str:
    """按系统编号查商品并格式化；找不到则仍返回编号骨架。"""
    sid = normalize_system_id(raw_id) or (raw_id or "").strip() or "-"
    if sid != "-":
        item = Item.query.filter_by(system_id=sid, is_deleted=False).first()
        if not item:
            item = Item.query.filter_by(system_id=sid).first()
        if item:
            return format_item_brief(item)
    return f"{sid}---"


def format_item_full(item: Item) -> str:
    owner_label = OWNER_OPTIONS.get(item.owner, item.owner) if item.owner else "—"
    lines = [
        f"系统编号: {item.system_id}",
        f"用户编号: {_dash(item.user_code)}",
        f"商品名字: {_dash(item.name)}",
        f"细节描述: {_dash(item.description)}",
        f"物品所属: {owner_label}",
        f"整体状态: {item.overall_status}",
        f"是否路上: {'是' if item.is_onway else '否'}",
        f"购入日期: {item.format_date(item.purchased_at)}",
        f"入库日期: {item.format_date(item.stocked_at)}",
        f"售出日期: {item.format_date(item.sold_at)}",
        f"发货日期: {item.format_date(item.shipped_at)}",
        f"我上架价格: {item.format_price(item.list_price)}",
        f"我拍照: {'是' if item.is_me_photo == 'yes' else ('—' if not item.is_me_photo else str(item.is_me_photo))}",
        f"是否已上架: {item.label_for('is_listed', item.is_listed)}",
        f"是否已售出: {item.label_for('is_sold', item.is_sold)}",
        f"是否已发货: {item.shipped_status_label()}",
        f"是否已成交: {item.label_for('is_deal_closed', item.is_deal_closed)}",
        f"处理方式: {item.label_for('handling_method', item.handling_method)}",
        f"其他人: {_dash(item.other_person)}",
        f"维修状态: {item.label_for('repair_status', item.repair_status)}",
        f"维修人: {_dash(item.repair_person)}",
        f"全部处理完毕: {item.label_for('is_fully_processed', item.is_fully_processed)}",
        f"搁置: {'是' if item.is_suspended else '否'}",
        f"图册图片数: {item.gallery_image_count}",
    ]
    return "\n".join(lines)


def format_items_full(items: list[Item]) -> str:
    blocks = [format_item_full(item) for item in items]
    return "\n---\n".join(blocks)


def format_id_list(items: list[Item], *, count: int | None = None) -> str:
    n = count if count is not None else len(items)
    lines = [f"count={n}"] + [item.system_id for item in items]
    return "\n".join(lines)
