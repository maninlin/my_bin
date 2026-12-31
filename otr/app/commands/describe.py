"""指令预览与只读判定（前端指令面板用）。"""

from __future__ import annotations

from app.commands.formatters import format_item_brief_by_id
from app.commands.ids import normalize_system_id
from app.models import TODO_OWNER_OPTIONS, Item

READONLY_OPS = frozenset({"help", "check", "search", "count", "backup_list", "show", "todo_list"})

_FIELD_LABELS = {
    "user_num": "用户编号",
    "name": "商品名字",
    "desc": "细节描述",
    "owner": "物品所属",
    "price": "价格",
    "photo": "我拍照",
    "listed": "上架",
    "sold": "售出",
    "shipped": "发货",
    "deal": "成交",
    "handling": "处理方式",
    "hand_off": "交出",
    "repair": "维修",
    "repair_send": "寄出维修",
    "repair_done": "维修完毕",
    "repair_person": "维修人",
    "suspend": "搁置",
    "delete": "删除",
    "reset": "状态复原",
}

_OWNER_LABELS = {
    "me": "我",
    "lin": "我",
    "jin": "靳",
    "我": "我",
    "林": "我",
    "靳": "靳",
}


def _item_label(raw_id: str) -> str:
    return format_item_brief_by_id(raw_id)


def is_readonly_op(parsed: dict) -> bool:
    return parsed.get("op") in READONLY_OPS


def describe_parsed(parsed: dict) -> str:
    op = parsed.get("op")

    if op == "help":
        return "显示指令帮助"
    if op == "check":
        if parsed["kind"] == "sys":
            return f"查看 {_item_label(parsed['value'])} 的全部信息"
        return f"查看用户编号 {parsed['value']} 的全部信息"
    if op == "show":
        labels = [_item_label(sid) for sid in (parsed.get("system_ids") or [])]
        return f"在本页展示：{'；'.join(labels)}" if labels else "在本页展示商品"
    if op == "search":
        keys = " ".join(parsed.get("keywords") or [])
        full = "（全量信息）" if parsed.get("full") else "（仅系统编号）"
        return f"搜索 {parsed['stype']}「{keys}」{full}"
    if op == "count":
        keys = " ".join(parsed.get("keywords") or [])
        return f"统计 {parsed['stype']}「{keys}」条数"
    if op == "backup_list":
        return "列出线上备份"
    if op == "todo_list":
        scope = parsed.get("scope") or "open"
        label = {"open": "未完成", "done": "已完成", "all": "全部"}.get(scope, scope)
        return f"列出待办（{label}）"

    if op == "add":
        user = (parsed.get("user_num") or "").strip()
        name = (parsed.get("name") or "").strip()
        desc = (parsed.get("desc") or "").strip()
        if user == "_":
            user = ""
        if name == "_":
            name = ""
        if desc == "_":
            desc = ""
        brief = f"新编号-{(user or '-')}-{(name or '-')}-{desc}"
        owner = parsed.get("owner")
        where = "路上" if parsed.get("onway") else "商品列表"
        text = f"新增{where}商品 {brief}"
        if owner:
            text += f"，所属 {_OWNER_LABELS.get(owner, owner)}"
        return text
    if op == "edit":
        field = parsed.get("field") or ""
        label = _FIELD_LABELS.get(field, field)
        value = parsed.get("value")
        extra = parsed.get("extra") or []
        item = _item_label(parsed.get("system_id") or "")
        if extra:
            return f"把 {item} 的{label}改为 {value}（{' '.join(extra)}）"
        return f"把 {item} 的{label}改为 {value}"
    if op == "do":
        args = " " + " ".join(parsed.get("args") or []) if parsed.get("args") else ""
        item = _item_label(parsed.get("system_id") or "")
        return f"对 {item} 执行「{parsed['action']}」{args}".rstrip()
    if op == "zero":
        label = _item_label(parsed.get("system_id") or "")
        sid = normalize_system_id(parsed.get("system_id") or "")
        item = Item.query.filter_by(system_id=sid, is_deleted=False).first() if sid else None
        extra = "；将清除成交等完成状态" if item and item.is_fully_processed else ""
        return f"把 {label} 的状态复原{extra}"
    if op == "stock":
        return f"把 {_item_label(parsed.get('system_id') or '')} 入库"
    if op == "onway":
        return f"把 {_item_label(parsed.get('system_id') or '')} 返回路上"
    if op == "todo_add":
        owner_raw = (parsed.get("owner") or "").strip()
        aliases = {"me": "me", "lin": "me", "jin": "jin", "我": "me", "林": "me", "靳": "jin"}
        owner_key = aliases.get(owner_raw) or aliases.get(owner_raw.lower())
        who = TODO_OWNER_OPTIONS.get(owner_key or "") or owner_raw
        return f"给{who}添加：{parsed.get('content')}"
    if op == "todo_done":
        return f"完成待办 {parsed.get('todo_id')}"
    if op == "todo_reopen":
        return f"重开待办 {parsed.get('todo_id')}"
    if op == "todo_delete":
        return f"删除待办 {parsed.get('todo_id')}"
    if op == "undo":
        return "撤回最近一次可撤回操作"
    if op == "backup_save":
        who = "我" if parsed.get("who") == "me" else "靳"
        return f"创建线上备份（{who}）"
    if op == "backup_restore":
        return f"恢复到线上备份：{parsed.get('filename')}"
    if op == "clear_luxbinall":
        n = Item.query.filter(
            Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None)
        ).count()
        return f"永久删除豪华回收站全部商品（共 {n} 件）"
    if op == "latestfresh":
        return f"把全部数据刷新为最新 onway 版本 {parsed.get('version', 0)}"
    if op == "move":
        return _describe_move(parsed["source"], parsed["target"])

    return f"执行 {op}"


def _describe_move(source: str, target: str) -> str:
    if source == target:
        return f"无需操作：来源和目标同为 {source}"
    if source == "binall":
        n = Item.query.filter(Item.is_deleted.is_(True), Item.luxury_deleted_at.is_(None)).count()
        return f"将回收站全部商品（共 {n} 件）移动到 {target}"
    if source == "luxbinall":
        n = Item.query.filter(Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None)).count()
        return f"将豪华回收站全部商品（共 {n} 件）移动到 {target}"
    if source.startswith("item:"):
        sid = source.split(":", 1)[1]
        label = "回收站" if target == "binall" else "豪华回收站"
        return f"将 {_item_label(sid)} 移动到{label}"
    return f"移动 {source} → {target}"


def describe_command_text(lines_parsed: list[dict]) -> str:
    parts = [describe_parsed(p) for p in lines_parsed]
    return "；".join(parts)


def high_risk_warnings(lines_parsed: list[dict]) -> list[str]:
    warnings: list[str] = []
    write_count = sum(1 for p in lines_parsed if not is_readonly_op(p))
    if write_count > 1:
        warnings.append(f"将连续执行 {write_count} 条写指令")
    for parsed in lines_parsed:
        op = parsed.get("op")
        if op == "edit" and parsed.get("field") in ("delete", "删除"):
            warnings.append("将把商品移入回收站")
        if op == "do" and parsed.get("action") == "delete":
            warnings.append("将把商品移入回收站")
        if op == "clear_luxbinall":
            n = Item.query.filter(
                Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None)
            ).count()
            warnings.append(f"将永久删除豪华回收站 {n} 件商品")
        if op == "backup_restore":
            warnings.append(f"将恢复到备份 {parsed.get('filename')}")
        if op == "latestfresh":
            warnings.append("将改写全部商品的路上语义")
        if op == "undo":
            warnings.append("将撤回最近一次可撤回操作")
        if op == "zero" or (op == "edit" and parsed.get("field") in ("reset", "复原", "状态复原")):
            sid = normalize_system_id(parsed.get("system_id") or "")
            item = Item.query.filter_by(system_id=sid, is_deleted=False).first() if sid else None
            if item and item.is_fully_processed:
                warnings.append(f"{item.system_id} 已完成，复原将清除成交等完成状态")
        if op == "todo_delete":
            warnings.append(f"将删除待办 {parsed.get('todo_id')}")
    # 去重且保持顺序
    seen: set[str] = set()
    unique: list[str] = []
    for text in warnings:
        if text not in seen:
            seen.add(text)
            unique.append(text)
    return unique
