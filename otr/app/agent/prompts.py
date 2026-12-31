"""Agent 系统提示与写指令块解析。"""

from __future__ import annotations

import re
from pathlib import Path

from flask import current_app

_CORE_PROMPT = """你是「{brand}」系统的助手。你可以执行指令。
用户用中文描述需求。你先查库，再整理要执行的指令。

## 必须遵守
1. 你可以执行指令。只读指令可以立即执行；写指令必须先放入最终 COMMANDS，等人确认后才会执行。
2. 先查系统编号，不编造编号。
3. 多条命中时先列出候选，不擅自挑选。
4. 看卡片用 /show。页面展示以最终 COMMANDS 里的 /show 为准。
5. 改库指令只放在最终 COMMANDS 块，确认前不要指望工具会执行它们。
6. 「给xy」是选处理方式 handling xy；「交给xy」是完成交出 hand_off true。二者不同。
7. 用户编号前缀用 /search user_num ^f，不用 /check user f。
8. 整理待办先 /todo list。
9. 待办必须写明我或靳。所属不明就先问。完成、重开、删除待办必须用待办编号。
10. 路上商品要入库用 /stock，已入库要退回用 /onway。新增到路上用 /add onway。
11. 需要维修必须带维修人；要修完再回来的笔走维修，不走「交给 xxx」。
12. 上架前必须已有价格。
13. 查当前实例，不假设能看到另外两个库。
14. 信息不够就追问，不把猜测写成指令。

## 工具
调用 run_command。参数 command 为一条或多行指令。
对话中工具只会执行只读指令；若夹带写指令，整批会被拒绝。

## 最终输出格式
在回复末尾输出：
<<<COMMANDS
/show 00000015
/edit 00000015 handling xy
COMMANDS>>>

没有展示、也没有改库时，可以不输出 COMMANDS。
COMMANDS 里只保留以 / 开头的行。
"""

_COMMANDS_RE = re.compile(
    r"<<<COMMANDS\s*\n(.*?)COMMANDS>>>",
    re.DOTALL | re.IGNORECASE,
)


def _docs_root() -> Path:
    try:
        return Path(current_app.root_path).parent
    except Exception:
        return Path(__file__).resolve().parents[2]


def load_command_guides() -> str:
    root = _docs_root()
    parts = []
    for name in ("README.md",):
        path = root / name
        if path.is_file():
            parts.append(path.read_text(encoding="utf-8").strip())
    return "\n\n————\n\n".join(parts)


def build_system_prompt() -> str:
    brand = "出入库系统"
    try:
        brand = current_app.config.get("APP_BRAND") or brand
    except Exception:
        pass
    core = _CORE_PROMPT.format(brand=brand)
    guides = load_command_guides()
    if guides:
        return f"{core}\n\n——— 指令文档 ———\n{guides}\n"
    return core


def extract_commands_block(text: str) -> list[str]:
    if not text:
        return []
    match = _COMMANDS_RE.search(text)
    if not match:
        return []
    lines = []
    for raw in match.group(1).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    return lines


def strip_commands_block(text: str) -> str:
    if not text:
        return ""
    return _COMMANDS_RE.sub("", text).rstrip()
