from flask import session


def get_permission_level() -> int:
    level = session.get("permission_level", 1)
    try:
        level = int(level)
    except Exception:
        level = 1
    if level not in (1, 2, 3):
        level = 1
    session["permission_level"] = level
    return level


def cycle_permission_level() -> int:
    current = get_permission_level()
    nxt = 1 if current >= 3 else current + 1
    session["permission_level"] = nxt
    return nxt


def set_permission_level(level: int) -> int:
    try:
        level = int(level)
    except Exception:
        level = 1
    if level not in (1, 2, 3):
        level = 1
    session["permission_level"] = level
    return level


def can_use_commands(level: int) -> bool:
    return level >= 3


def can_use_agent(level: int) -> bool:
    """所有登录用户均可使用 Agent（级别 1/2/3）。"""
    return level in (1, 2, 3)


def can_move_to_recycle(level: int) -> bool:
    return level >= 3


def can_item_actions(level: int) -> bool:
    return level >= 1


def can_edit_item(level: int, item) -> bool:
    return level >= 1


def can_run_action(level: int, action: str, item=None) -> bool:
    if level >= 3:
        return True
    if level == 2:
        return True
    # 权限1：可做权限2的事，但不能执行会推进成交/完成的按钮
    blocked_actions = {"list", "me_photo", "sell", "ship", "deal", "hand_off"}
    return action not in blocked_actions
