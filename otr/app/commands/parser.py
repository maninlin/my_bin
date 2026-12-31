"""解析一行斜杠指令为结构化 dict。"""

from __future__ import annotations

import re
import shlex


def normalize_line(text: str) -> str:
    return " ".join((text or "").strip().split())


def tokenize(line: str) -> list[str]:
    """空白分词；支持双引号包裹含空格文本。"""
    text = (line or "").strip()
    if not text:
        return []
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


def parse_command(line: str) -> tuple[dict | None, str | None]:
    """
    成功返回 (parsed, None)；失败返回 (None, err)。
    parsed 至少含 op；其余字段按指令类型不同。
    """
    raw = normalize_line(line)
    if not raw:
        return None, "请输入指令"
    if raw.startswith("#"):
        return None, "注释行不能单独作为指令"
    if not raw.startswith("/"):
        return None, "指令必须以 / 开头"

    tokens = tokenize(raw)
    if not tokens:
        return None, "请输入指令"

    op = tokens[0].lower()
    args = tokens[1:]

    if op == "/help":
        topic = (args[0].lower() if args else "all")
        return {"op": "help", "topic": topic}, None

    if op == "/check":
        if len(args) < 2:
            return None, "格式：/check sys|user <编号>"
        kind = args[0].lower()
        if kind not in ("sys", "user"):
            return None, "check 类型须为 sys 或 user"
        return {"op": "check", "kind": kind, "value": args[1]}, None

    if op == "/show":
        if not args:
            return None, "格式：/show <系统编号> [系统编号…]"
        return {"op": "show", "system_ids": args}, None

    if op in ("/search", "/count"):
        if not args:
            return None, f"格式：{op} <类型> <关键词…> [full]"
        want_full = False
        if args and args[-1].lower() == "full":
            want_full = True
            args = args[:-1]
        if not args:
            return None, f"格式：{op} <类型> <关键词…> [full]"
        stype = args[0].lower()
        if stype not in ("item_name", "user_num", "status", "any", "id"):
            return None, "search/count 类型须为 item_name|user_num|status|any|id"
        keywords = args[1:]
        if not keywords:
            return None, "请提供关键词"
        return {
            "op": op[1:],  # search | count
            "stype": stype,
            "keywords": keywords,
            "full": want_full and op == "/search",
        }, None

    if op == "/add":
        onway = False
        rest = list(args)
        if rest and rest[0].lower() == "onway":
            onway = True
            rest = rest[1:]
        if len(rest) < 3:
            if onway:
                return None, "格式：/add onway <用户编号> <商品名> <细节> [所属]"
            return None, "格式：/add <用户编号> <商品名> <细节> [所属]"
        owner = rest[3] if len(rest) >= 4 else None
        return {
            "op": "add",
            "user_num": rest[0],
            "name": rest[1],
            "desc": rest[2],
            "owner": owner,
            "onway": onway,
        }, None

    if op == "/edit":
        if len(args) < 3:
            return None, "格式：/edit <系统编号> <字段> <值> [附加…]"
        return {
            "op": "edit",
            "system_id": args[0],
            "field": args[1].lower(),
            "value": args[2],
            "extra": args[3:],
        }, None

    if op == "/do":
        if len(args) < 2:
            return None, "格式：/do <系统编号> <动作> [参数…]"
        return {
            "op": "do",
            "system_id": args[0],
            "action": args[1].lower(),
            "args": args[2:],
        }, None

    if op == "/zero":
        if len(args) != 1:
            return None, "格式：/zero <系统编号>"
        return {"op": "zero", "system_id": args[0]}, None

    if op == "/stock":
        if len(args) != 1:
            return None, "格式：/stock <系统编号>"
        return {"op": "stock", "system_id": args[0]}, None

    if op == "/onway":
        if len(args) != 1:
            return None, "格式：/onway <系统编号>"
        return {"op": "onway", "system_id": args[0]}, None

    if op == "/todo":
        if not args:
            return None, "格式：/todo me|jin <内容> 或 /todo list [open|done|all] 或 /todo done|reopen|delete <待办编号>"
        sub = args[0].lower()
        if sub in ("list", "ls"):
            scope = (args[1].lower() if len(args) >= 2 else "open")
            if scope not in ("open", "done", "all"):
                return None, "todo list 范围须为 open|done|all"
            return {"op": "todo_list", "scope": scope}, None
        if sub in ("done", "reopen", "delete"):
            if len(args) != 2 or not str(args[1]).isdigit():
                return None, f"格式：/todo {sub} <待办编号>"
            return {"op": f"todo_{sub}", "todo_id": int(args[1])}, None
        owner_raw = args[0]
        content_parts = args[1:]
        if not content_parts:
            return None, "格式：/todo me|jin <内容>"
        return {
            "op": "todo_add",
            "owner": owner_raw,
            "content": " ".join(content_parts),
        }, None

    if op == "/undo":
        if args:
            return None, "格式：/undo"
        return {"op": "undo"}, None

    if op == "/backup":
        if not args:
            return None, "格式：/backup list|me|jin|restore <文件名>"
        sub = args[0].lower()
        if sub == "list":
            return {"op": "backup_list"}, None
        if sub in ("me", "lin", "jin"):
            return {"op": "backup_save", "who": "me" if sub == "lin" else sub}, None
        if sub == "restore":
            if len(args) < 2:
                return None, "格式：/backup restore <文件名>"
            return {"op": "backup_restore", "filename": args[1]}, None
        return None, "backup 子命令须为 list|me|jin|restore"

    if op == "/move":
        # /move a to b
        joined = " ".join(tokens)
        m = re.fullmatch(r"/move\s+(\S+)\s+to\s+(\S+)", joined, flags=re.IGNORECASE)
        if not m:
            return None, "格式：/move <来源> to <目标>"
        return {"op": "move", "source": m.group(1), "target": m.group(2)}, None

    if op == "/clear":
        joined = " ".join(tokens).lower()
        if joined != "/clear luxbinall":
            return None, "仅支持 /clear luxbinall"
        return {"op": "clear_luxbinall"}, None

    if op == "/latestfresh":
        if len(args) != 1 or args[0] != "0":
            return None, "格式：/latestfresh 0"
        return {"op": "latestfresh", "version": 0}, None

    return None, f"未知指令：{op}"
