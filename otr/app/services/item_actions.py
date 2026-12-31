from datetime import date

from app import db
from app.i18n import t
from app.models import HANDLING_METHOD_OPTIONS, Item


def _today() -> date:
    return date.today()


def _set_date_once(item: Item, field: str):
    if getattr(item, field) is None:
        setattr(item, field, _today())


def _mark_in_repair(item: Item):
    for field in ("is_listed", "is_sold", "is_deal_closed"):
        if getattr(item, field) in (None, "no", "in_repair"):
            setattr(item, field, "in_repair")


def _clear_in_repair_flags(item: Item):
    for field in ("is_listed", "is_sold", "is_deal_closed"):
        if getattr(item, field) == "in_repair":
            setattr(item, field, "no")


def parse_price(value: str):
    text = str(value).strip()
    if not text:
        return None
    if not text.isdigit():
        return None
    return int(text)


def ensure_stocked_in(item: Item) -> None:
    """确保已入库：缺省 stocked_at 时用购入日或今天。"""
    if item.stocked_at is None:
        item.stocked_at = item.purchased_at or _today()
    if item.purchased_at is None:
        item.purchased_at = item.stocked_at or _today()


def action_stock_in(item: Item):
    """路上 → 入库，进入未选择处理方式。"""
    if not item.is_onway:
        return False, t("action.already_stocked")
    from app.services.onway import mark_stocked

    mark_stocked(item)
    return True, t("action.stocked_ok")


def action_return_onway(item: Item):
    """已入库 → 返回路上。"""
    if item.is_onway:
        return False, t("action.already_onway")
    from app.services.onway import mark_onway

    item.is_suspended = False
    mark_onway(item)
    return True, t("action.returned_onway")


def action_me_received(item: Item):
    return action_stock_in(item)


def action_set_handling(item: Item, method: str, other_person: str | None = None):
    if method not in HANDLING_METHOD_OPTIONS:
        return False, t("action.bad_handling")
    item.handling_method = method
    if method == "other":
        item.other_person = (other_person or "").strip() or None
    else:
        item.other_person = None
    return True, t("action.handling_set", label=HANDLING_METHOD_OPTIONS[method])


def action_set_price(item: Item, list_price: str | None = None):
    if item.handling_method != "me_list":
        return False, t("action.need_me_list")
    if item.is_in_repair:
        return False, t("action.repair_block_price")
    price = parse_price(list_price)
    if price is None:
        return False, t("action.need_price")
    item.list_price = price
    return True, t("action.price_saved")


def action_me_photo(item: Item):
    if item.handling_method != "me_list":
        return False, t("action.need_me_list")
    if item.is_in_repair:
        return False, t("action.repair_block_photo")
    if item.is_me_photo == "yes":
        return False, t("action.already_photo")
    if item.list_price is None:
        return False, t("action.need_price_first")
    item.is_me_photo = "yes"
    return True, t("action.photo_ok")


def action_list(item: Item, list_price: str | None = None):
    if item.handling_method != "me_list":
        return False, t("action.need_me_list")
    if item.is_in_repair:
        return False, t("action.repair_block_list")
    if item.is_listed == "yes":
        return False, t("action.already_listed")
    if item.list_price is None:
        return False, t("action.need_price_first")
    item.is_listed = "yes"
    item.is_me_photo = "yes"
    return True, t("action.listed_ok")


def action_sell(item: Item):
    if item.handling_method != "me_list" or item.is_in_repair:
        return False, t("action.cannot_sell")
    if item.is_sold == "yes":
        return False, t("action.already_sold")
    item.is_sold = "yes"
    _set_date_once(item, "sold_at")
    return True, t("action.sold_ok")


def action_ship(item: Item):
    if item.handling_method != "me_list" or item.is_in_repair:
        return False, t("action.cannot_ship")
    _set_date_once(item, "shipped_at")
    return True, t("action.shipped_ok")


def action_deal(item: Item):
    if item.handling_method != "me_list" or item.is_in_repair:
        return False, t("action.cannot_deal")
    if item.is_deal_closed == "yes":
        return False, t("action.already_deal")
    item.is_deal_closed = "yes"
    return True, t("action.deal_ok")


def action_hand_off(item: Item):
    labels = {
        "xiao_mo": "小莫",
        "xy": "xy",
        "other": item.other_person or "其他人",
    }
    method = item.handling_method
    if method not in labels:
        return False, t("action.cannot_handoff")
    if item.is_in_repair:
        return False, t("action.repair_block_handoff")
    if item.is_fully_processed:
        return False, t("action.already_processed")
    item.is_fully_processed = True
    return True, t("action.handed_off", label=labels[method])


def action_need_repair(item: Item, repair_person: str | None = None):
    if item.is_workflow_complete:
        return False, t("action.complete_no_repair")
    person = (repair_person or "").strip()
    if not person:
        return False, t("action.need_repair_person")
    item.repair_status = "need_not_sent"
    item.repair_person = person
    _mark_in_repair(item)
    return True, t("action.need_repair_ok")


def action_send_repair(item: Item, repair_person: str | None = None):
    if item.is_workflow_complete:
        return False, t("action.complete_no_repair2")
    if item.repair_status != "need_not_sent":
        return False, t("action.cannot_send_repair")
    item.repair_status = "sent_repairing"
    return True, t("action.sent_repair")


def action_repair_done(item: Item):
    if item.is_workflow_complete:
        return False, t("action.complete_no_repair2")
    if item.repair_status != "sent_repairing":
        return False, t("action.cannot_finish_repair")
    item.repair_status = "repair_done"
    _clear_in_repair_flags(item)
    return True, t("action.repair_done")


def action_suspend(item: Item):
    if item.is_workflow_complete:
        return False, t("action.complete_no_suspend")
    if item.is_suspended:
        return False, t("action.already_suspended")
    from app.services.onway import mark_stocked

    mark_stocked(item)
    item.is_suspended = True
    return True, t("action.suspended_ok")


def action_unsuspend(item: Item):
    if not item.is_suspended:
        return False, t("action.not_suspended")
    item.is_suspended = False
    return True, t("action.unsuspend_ok")


def reset_item_status(item: Item):
    # 状态复原回到「未选择处理方式」，不退回路上
    from app.services.onway import mark_stocked

    mark_stocked(item)
    item.sold_at = None
    item.shipped_at = None
    item.list_price = None
    item.is_listed = None
    item.is_me_photo = None
    item.is_sold = None
    item.is_deal_closed = None
    item.repair_status = None
    item.repair_person = None
    item.handling_method = None
    item.other_person = None
    item.is_fully_processed = None
    item.is_suspended = False


def action_reset_status(item: Item):
    reset_item_status(item)
    return True, t("action.reset_ok")


def action_restore_recycle(item: Item):
    if not item.is_deleted:
        return False, t("action.not_in_recycle")
    if item.luxury_deleted_at is not None:
        return False, t("action.luxury_no_restore")
    item.is_deleted = False
    item.deleted_at = None
    return True, t("action.restored_recycle")


ACTIONS = {
    "stock_in": lambda item, **kw: action_stock_in(item),
    "return_onway": lambda item, **kw: action_return_onway(item),
    "me_received": lambda item, **kw: action_me_received(item),
    "set_handling": lambda item, **kw: action_set_handling(
        item, kw.get("handling_method", ""), kw.get("other_person")
    ),
    "set_price": lambda item, **kw: action_set_price(item, kw.get("list_price")),
    "me_photo": lambda item, **kw: action_me_photo(item),
    "list": lambda item, **kw: action_list(item),
    "sell": lambda item, **kw: action_sell(item),
    "ship": lambda item, **kw: action_ship(item),
    "deal": lambda item, **kw: action_deal(item),
    "hand_off": lambda item, **kw: action_hand_off(item),
    "need_repair": lambda item, **kw: action_need_repair(item, kw.get("repair_person")),
    "send_repair": lambda item, **kw: action_send_repair(item),
    "repair_done": lambda item, **kw: action_repair_done(item),
    "suspend": lambda item, **kw: action_suspend(item),
    "unsuspend": lambda item, **kw: action_unsuspend(item),
    "reset_status": lambda item, **kw: action_reset_status(item),
    "restore_recycle": lambda item, **kw: action_restore_recycle(item),
}


def run_action(item: Item, action: str, **kwargs):
    handler = ACTIONS.get(action)
    if not handler:
        return False, t("action.unknown")
    return handler(item, **kwargs)
