"""写操作：/add /edit /do /zero /todo /move /clear /undo /backup。"""

from __future__ import annotations

import re
from datetime import date, datetime

from app import db
from app.commands.ids import empty_or_text, normalize_system_id, parse_bool
from app.commands.result import CommandResult
from app.models import (
    DEFAULT_OWNER,
    HANDLING_METHOD_OPTIONS,
    OWNER_OPTIONS,
    TODO_OWNER_OPTIONS,
    Item,
    Todo,
)
from app.services.id_gen import generate_system_id
from app.services.item_actions import parse_price, run_action
from app.services.undo_manager import (
    create_undo_backup,
    set_last_operation_text,
    undo_last_operation as undo_last_operation_service,
)
from app.services.user_backup import restore_online_backup, save_online_backup

# 中文 / 别名 → 处理方式代码
HANDLING_ALIASES = {
    "me_list": "me_list",
    "lin_list": "me_list",
    "xiao_mo": "xiao_mo",
    "xy": "xy",
    "other": "other",
    "由我上架": "me_list",
    "我上架": "me_list",
    "让我上架": "me_list",
    "由林上架": "me_list",
    "林上架": "me_list",
    "让林上架": "me_list",
    "给小莫": "xiao_mo",
    "交给小莫": "xiao_mo",
    "小莫": "xiao_mo",
    "给xy": "xy",
    "给XY": "xy",
    "给 xy": "xy",
    "xy处理": "xy",
    "给其他人": "other",
    "交给其他人": "other",
    "其他人": "other",
}

OWNER_ALIASES = {
    "me": "me",
    "lin": "me",
    "jin": "jin",
    "sold": "sold",
    "我": "me",
    "林": "me",
    "靳": "jin",
    "已售出": "sold",
    "售出": "sold",
}

# /edit 字段中文别名
FIELD_ALIASES = {
    "用户编号": "user_num",
    "商品名": "name",
    "商品名字": "name",
    "名字": "name",
    "描述": "desc",
    "细节": "desc",
    "细节描述": "desc",
    "所属": "owner",
    "物品所属": "owner",
    "价格": "price",
    "我上架价格": "price",
    "拍照": "photo",
    "我拍照": "photo",
    "上架": "listed",
    "售出": "sold",
    "发货": "shipped",
    "成交": "deal",
    "处理方式": "handling",
    "交出": "hand_off",
    "交给": "hand_off",
    "维修": "repair",
    "寄出维修": "repair_send",
    "维修完毕": "repair_done",
    "维修人": "repair_person",
    "搁置": "suspend",
    "删除": "delete",
    "复原": "reset",
    "状态复原": "reset",
}


def normalize_handling(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "_":
        return None
    if text in HANDLING_METHOD_OPTIONS:
        return text
    mapped = HANDLING_ALIASES.get(text) or HANDLING_ALIASES.get(text.lower())
    if mapped:
        return mapped
    compact = text.replace(" ", "").lower()
    compact_map = {k.replace(" ", "").lower(): v for k, v in HANDLING_ALIASES.items()}
    return compact_map.get(compact, text)


def normalize_owner(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "_":
        return None
    return OWNER_ALIASES.get(text) or OWNER_ALIASES.get(text.lower(), text)


def normalize_field(raw: str) -> str:
    text = (raw or "").strip().lower()
    if text in FIELD_ALIASES:
        return FIELD_ALIASES[text]
    # 保留原样小写英文字段
    return FIELD_ALIASES.get((raw or "").strip(), text)

# /edit 字段 → 需走 action 的映射（true 推进）
ACTION_TRUE_FIELDS = {
    "photo": "me_photo",
    "listed": "list",
    "sold": "sell",
    "shipped": "ship",
    "deal": "deal",
    "hand_off": "hand_off",
    "repair_send": "send_repair",
    "repair_done": "repair_done",
    "reset": "reset_status",
}

DO_ACTION_MAP = {
    "photo": "me_photo",
    "list": "list",
    "sell": "sell",
    "ship": "ship",
    "deal": "deal",
    "repair_send": "send_repair",
    "repair_done": "repair_done",
    "suspend": "suspend",
    "unsuspend": "unsuspend",
    "hand_off": "hand_off",
    "reset": "reset_status",
}


def _active_item(raw_id: str) -> tuple[Item | None, str | None]:
    sid = normalize_system_id(raw_id)
    if not sid:
        return None, f"无效系统编号：{raw_id}"
    item = Item.query.filter_by(system_id=sid, is_deleted=False).first()
    if not item:
        return None, f"找不到商品 {sid}"
    return item, None


def _commit_write(msg: str) -> CommandResult:
    db.session.commit()
    set_last_operation_text(msg)
    return CommandResult(True, msg)


def _run_item_action(item: Item, action: str, **kwargs) -> CommandResult:
    if item.is_suspended and action not in ("suspend", "unsuspend", "reset_status"):
        return CommandResult(False, "商品已搁置，请先取消搁置")
    create_undo_backup()
    ok, msg = run_action(item, action, **kwargs)
    if not ok:
        db.session.rollback()
        return CommandResult(False, msg)
    return _commit_write(f"{item.system_id}: {msg}")


def cmd_add(
    user_num: str,
    name: str,
    desc: str,
    owner: str | None,
    *,
    onway: bool = False,
) -> CommandResult:
    owner_val = DEFAULT_OWNER
    if owner is not None:
        o = normalize_owner(empty_or_text(owner) if owner.strip() != "_" else None)
        if owner.strip() == "_":
            owner_val = None
        elif o is None:
            owner_val = None
        elif o not in OWNER_OPTIONS:
            return CommandResult(False, "所属须为 me|jin|sold|我|靳|已售出|_")
        else:
            owner_val = o

    create_undo_backup()
    from app.services.onway import mark_onway, mark_stocked

    item = Item(system_id=generate_system_id(), purchased_at=date.today())
    item.user_code = empty_or_text(user_num)
    item.name = empty_or_text(name)
    item.description = empty_or_text(desc)
    item.owner = owner_val
    if onway:
        mark_onway(item)
        db.session.add(item)
        return _commit_write(f"新增路上商品 {item.system_id}")
    mark_stocked(item)
    db.session.add(item)
    return _commit_write(f"新增商品 {item.system_id}")


def cmd_zero(raw_id: str) -> CommandResult:
    item, err = _active_item(raw_id)
    if err:
        return CommandResult(False, err)
    return _run_item_action(item, "reset_status")


_TODO_OWNER_ALIASES = {
    "me": "me",
    "lin": "me",
    "jin": "jin",
    "我": "me",
    "林": "me",
    "靳": "jin",
}


def cmd_todo_add(owner_raw: str, content: str) -> CommandResult:
    """添加待办：/todo me|jin <内容>。"""
    owner_key = _TODO_OWNER_ALIASES.get((owner_raw or "").strip()) or _TODO_OWNER_ALIASES.get(
        (owner_raw or "").strip().lower()
    )
    if owner_key not in TODO_OWNER_OPTIONS:
        return CommandResult(False, "所属须为 me|jin|我|靳")
    text = (content or "").strip()
    if not text:
        return CommandResult(False, "待办内容不能为空")

    todo = Todo(content=text, owner=owner_key, is_done=False)
    db.session.add(todo)
    db.session.commit()
    label = TODO_OWNER_OPTIONS[owner_key]
    return CommandResult(True, f"已添加{label} #{todo.id}：{text}")


def _todo_by_id(todo_id: int) -> tuple[Todo | None, str | None]:
    todo = Todo.query.get(todo_id)
    if not todo:
        return None, f"找不到待办 {todo_id}"
    return todo, None


def cmd_todo_done(todo_id: int) -> CommandResult:
    todo, err = _todo_by_id(todo_id)
    if err:
        return CommandResult(False, err)
    assert todo is not None
    if todo.is_done:
        return CommandResult(False, f"待办 {todo_id} 已经完成")
    todo.is_done = True
    todo.completed_at = datetime.utcnow()
    db.session.commit()
    return CommandResult(True, f"已完成待办 {todo_id}：{todo.content}")


def cmd_todo_reopen(todo_id: int) -> CommandResult:
    todo, err = _todo_by_id(todo_id)
    if err:
        return CommandResult(False, err)
    assert todo is not None
    if not todo.is_done:
        return CommandResult(False, f"待办 {todo_id} 尚未完成")
    todo.is_done = False
    todo.completed_at = None
    db.session.commit()
    return CommandResult(True, f"已重开待办 {todo_id}：{todo.content}")


def cmd_todo_delete(todo_id: int) -> CommandResult:
    todo, err = _todo_by_id(todo_id)
    if err:
        return CommandResult(False, err)
    assert todo is not None
    content = todo.content
    db.session.delete(todo)
    db.session.commit()
    return CommandResult(True, f"已删除待办 {todo_id}：{content}")


def cmd_stock(raw_id: str) -> CommandResult:
    item, err = _active_item(raw_id)
    if err:
        return CommandResult(False, err)
    return _run_item_action(item, "stock_in")


def cmd_onway(raw_id: str) -> CommandResult:
    item, err = _active_item(raw_id)
    if err:
        return CommandResult(False, err)
    return _run_item_action(item, "return_onway")


def cmd_edit(raw_id: str, field: str, value: str, extra: list[str]) -> CommandResult:
    item, err = _active_item(raw_id)
    if err:
        return CommandResult(False, err)

    field = normalize_field(field)

    # 文本基础字段
    if field in ("user_num", "name", "desc", "other_person", "repair_person"):
        create_undo_backup()
        text = empty_or_text(value)
        if field == "user_num":
            item.user_code = text
        elif field == "name":
            item.name = text
        elif field == "desc":
            item.description = text
        elif field == "other_person":
            item.other_person = text
        else:
            item.repair_person = text
        return _commit_write(f"{item.system_id}: 已更新 {field}")

    if field == "owner":
        create_undo_backup()
        text = normalize_owner(empty_or_text(value) if value.strip() != "_" else None)
        if value.strip() == "_":
            text = None
        elif text is not None and text not in OWNER_OPTIONS:
            return CommandResult(False, "所属须为 me|jin|sold|我|靳|已售出|_")
        item.owner = text
        return _commit_write(f"{item.system_id}: 已更新 owner")

    if field == "price":
        return _run_item_action(item, "set_price", list_price=value)

    if field == "handling":
        compact = (value or "").replace(" ", "").lower()
        if compact in ("交给xy", "交出"):
            return CommandResult(
                False,
                "「交给xy」是完成交出，请用 /edit <id> hand_off true；若只是选定处理方式请用 handling xy 或 给xy",
            )
        method = normalize_handling(value)
        if method is None:
            create_undo_backup()
            item.handling_method = None
            item.other_person = None
            return _commit_write(f"{item.system_id}: 已清除处理方式")
        if method not in HANDLING_METHOD_OPTIONS:
            return CommandResult(
                False,
                "handling 须为 me_list|xiao_mo|xy|other，或中文：由我上架|给小莫|给xy|给其他人",
            )
        other = " ".join(extra) if extra else None
        return _run_item_action(item, "set_handling", handling_method=method, other_person=other)

    if field == "repair":
        flag = parse_bool(value)
        if flag is not True:
            return CommandResult(False, "repair 仅支持 true <维修人>")
        person = " ".join(extra).strip() if extra else ""
        if not person:
            return CommandResult(False, "repair true 须跟维修人")
        return _run_item_action(item, "need_repair", repair_person=person)

    if field == "suspend":
        flag = parse_bool(value)
        if flag is None:
            return CommandResult(False, "suspend 须为 true|false")
        return _run_item_action(item, "suspend" if flag else "unsuspend")

    if field == "delete":
        flag = parse_bool(value)
        if flag is not True:
            return CommandResult(False, "delete 仅支持 true")
        return cmd_delete_item(item)

    if field in ACTION_TRUE_FIELDS:
        flag = parse_bool(value)
        if flag is not True:
            return CommandResult(False, f"{field} 首期仅支持 true")
        return _run_item_action(item, ACTION_TRUE_FIELDS[field])

    return CommandResult(False, f"未知字段：{field}")


def cmd_do(raw_id: str, action: str, args: list[str]) -> CommandResult:
    item, err = _active_item(raw_id)
    if err:
        return CommandResult(False, err)

    if action == "price":
        if not args:
            return CommandResult(False, "格式：/do <id> price <价格>")
        return _run_item_action(item, "set_price", list_price=args[0])

    if action == "repair":
        person = " ".join(args).strip()
        if not person:
            return CommandResult(False, "格式：/do <id> repair <维修人>")
        return _run_item_action(item, "need_repair", repair_person=person)

    if action == "handling":
        if not args:
            return CommandResult(False, "格式：/do <id> handling <方式> [姓名]")
        compact = (args[0] or "").replace(" ", "").lower()
        if compact in ("交给xy", "交出"):
            return CommandResult(
                False,
                "「交给xy」是完成交出，请用 /do <id> hand_off；若只是选定处理方式请用 handling xy 或 给xy",
            )
        method = normalize_handling(args[0])
        other = " ".join(args[1:]) if len(args) > 1 else None
        if method is None or method not in HANDLING_METHOD_OPTIONS:
            return CommandResult(
                False,
                "handling 须为 me_list|xiao_mo|xy|other，或中文：由我上架|给小莫|给xy|给其他人",
            )
        return _run_item_action(item, "set_handling", handling_method=method, other_person=other)

    if action == "delete":
        return cmd_delete_item(item)

    if action in DO_ACTION_MAP:
        return _run_item_action(item, DO_ACTION_MAP[action])

    return CommandResult(False, f"未知动作：{action}")


def cmd_delete_item(item: Item) -> CommandResult:
    create_undo_backup()
    item.is_deleted = True
    item.deleted_at = item.deleted_at or datetime.utcnow()
    item.luxury_deleted_at = None
    return _commit_write(f"移入回收站 {item.system_id}")


def cmd_move(source: str, target: str) -> CommandResult:
    valid = {"binall", "luxbinall"}
    if source.startswith("item:"):
        item_id = source[5:]
        if not re.fullmatch(r"\d{8}", item_id):
            return CommandResult(False, "item 格式错误，应为 item:八位数字")
    elif source not in valid:
        return CommandResult(False, "来源必须是 item:xxxxx、binall 或 luxbinall")
    if target not in valid:
        return CommandResult(False, "目标必须是 binall 或 luxbinall")
    if source == target:
        return CommandResult(True, f"无需操作：来源和目标同为 {source}")

    create_undo_backup()

    if source == "binall":
        q = Item.query.filter(Item.is_deleted.is_(True), Item.luxury_deleted_at.is_(None))
        count = q.count()
        if target == "luxbinall":
            q.update({"luxury_deleted_at": datetime.utcnow()}, synchronize_session=False)
            db.session.commit()
            set_last_operation_text(f"回收站 {count} 件移入豪华回收站")
            return CommandResult(True, f"回收站 {count} 件商品移入豪华回收站")
        return CommandResult(True, "无需操作")

    if source == "luxbinall":
        q = Item.query.filter(Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None))
        count = q.count()
        if target == "binall":
            q.update({"luxury_deleted_at": None}, synchronize_session=False)
            db.session.commit()
            set_last_operation_text(f"豪华回收站 {count} 件移入回收站")
            return CommandResult(True, f"豪华回收站 {count} 件商品移入回收站")
        return CommandResult(True, "无需操作")

    system_id = source.split(":", 1)[1]
    item = Item.query.filter_by(system_id=system_id).first()
    if not item:
        return CommandResult(False, f"商品 {system_id} 不存在")
    now = datetime.utcnow()
    item.is_deleted = True
    item.deleted_at = item.deleted_at or now
    if target == "binall":
        item.luxury_deleted_at = None
        msg = f"商品 {system_id} 已移入回收站"
    else:
        item.luxury_deleted_at = now
        msg = f"商品 {system_id} 已移入豪华回收站"
    db.session.commit()
    set_last_operation_text(msg)
    return CommandResult(True, msg)


def cmd_clear_luxbinall() -> CommandResult:
    create_undo_backup()
    count = Item.query.filter(
        Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None)
    ).delete(synchronize_session=False)
    db.session.commit()
    set_last_operation_text(f"清空豪华回收站，删除 {count} 件")
    return CommandResult(True, f"已永久删除豪华回收站 {count} 件商品")


def cmd_latestfresh(version: int) -> CommandResult:
    from app.services.onway import ONWAY_DATA_VERSION, migrate_all_to_latest_onway

    if version != ONWAY_DATA_VERSION:
        return CommandResult(
            False,
            f"仅支持 /latestfresh {ONWAY_DATA_VERSION}（当前最新 onway 版本）",
        )
    create_undo_backup()
    _changed, msg = migrate_all_to_latest_onway()
    set_last_operation_text(msg)
    return CommandResult(True, msg)


def cmd_undo() -> CommandResult:
    result = undo_last_operation_service()
    if result.ok:
        set_last_operation_text("撤回最近一次操作")
    return CommandResult(result.ok, result.message)


def cmd_backup_save(who: str) -> CommandResult:
    label = "靳" if who == "jin" else "我"
    path = save_online_backup(label)
    set_last_operation_text(f"线上备份（{label}）")
    return CommandResult(True, f"已备份 {path.name}（{label}）")


def cmd_backup_restore(filename: str) -> CommandResult:
    ok, msg = restore_online_backup(filename)
    if ok:
        set_last_operation_text(f"恢复到线上备份 {filename}")
    return CommandResult(ok, msg)
