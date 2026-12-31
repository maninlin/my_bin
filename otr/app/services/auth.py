import json
from pathlib import Path

from flask import Request, current_app

COOKIE_MAX_AGE = 30 * 24 * 60 * 60
COOKIE_MAX_AGE_LIMITED = 24 * 60 * 60  # access < 5：登录有效 24 小时


def _pswd_file() -> Path:
    return Path(current_app.config["PSWD_FILE"])


def _cookie_user_name() -> str:
    return current_app.config["COOKIE_USER"]


def _cookie_pswd_name() -> str:
    return current_app.config["COOKIE_PSWD"]


def _cookie_path() -> str:
    return current_app.config.get("COOKIE_PATH", "/")


def ensure_pswd_file() -> None:
    path = _pswd_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        return
    # Do not ship default credentials. Use set_account.py when no account exists.
    default_accounts = []
    path.write_text(
        json.dumps(default_accounts, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_accounts() -> list[dict]:
    ensure_pswd_file()
    try:
        raw = json.loads(_pswd_file().read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(raw, dict):
        accounts = [raw]
    elif isinstance(raw, list):
        accounts = [acc for acc in raw if isinstance(acc, dict)]
    else:
        return []
    # 缺省 access 视为 5，兼容旧配置；新账号请显式写 access
    for acc in accounts:
        if "access" not in acc or str(acc.get("access", "")).strip() == "":
            acc["access"] = "5"
    return accounts


def save_accounts(accounts: list[dict]) -> None:
    path = _pswd_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(accounts, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def update_own_account(
    current_user: str,
    current_pswd: str,
    new_user: str,
    new_pswd: str,
) -> tuple[dict | None, str]:
    """
    当前登录用户修改自己的用户名/密码。
    new_pswd 为空则保留原密码。成功返回 (更新后的账号, "")。
    """
    current = find_account(current_user, current_pswd)
    if not current:
        return None, "登录已失效，请重新登录"

    user_name = (new_user or "").strip()
    if not user_name:
        return None, "用户名不能为空"

    password = (new_pswd or "").strip()
    keep_password = not password
    if keep_password:
        password = str(current.get("pswd", ""))

    old_key = str(current.get("user", "")).strip().casefold()
    new_key = user_name.casefold()
    accounts = load_accounts()
    target_idx = None
    current_password = str(current.get("pswd", ""))
    for idx, acc in enumerate(accounts):
        if str(acc.get("user", "")).strip().casefold() != old_key:
            continue
        if str(acc.get("pswd", "")) == current_password:
            target_idx = idx
            break

    if target_idx is None:
        return None, "找不到当前账号"

    for idx, acc in enumerate(accounts):
        if idx == target_idx:
            continue
        if str(acc.get("user", "")).strip().casefold() == new_key:
            return None, "该用户名已被占用"

    old_user = str(accounts[target_idx].get("user", ""))
    old_pswd = str(accounts[target_idx].get("pswd", ""))
    if old_user == user_name and old_pswd == password:
        return None, "比较都一样了"

    accounts[target_idx]["user"] = user_name
    accounts[target_idx]["pswd"] = password
    save_accounts(accounts)
    return accounts[target_idx], ""


def find_account(username: str, password: str) -> dict | None:
    """按用户名（不区分大小写）+ 密码匹配。"""
    user = (username or "").strip()
    pswd = (password or "").strip()
    if not user or not pswd:
        return None
    user_key = user.casefold()
    for acc in load_accounts():
        if str(acc.get("user", "")).strip().casefold() != user_key:
            continue
        if str(acc.get("pswd", "")) == pswd:
            return acc
    return None


def find_account_by_password(password: str) -> dict | None:
    """兼容旧逻辑：仅密码匹配（登录已改为用户名+密码，一般不再使用）。"""
    text = (password or "").strip()
    if not text:
        return None
    for acc in load_accounts():
        if str(acc.get("pswd", "")) == text:
            return acc
    return None


def find_account_by_cookie(user: str, pswd: str) -> dict | None:
    return find_account(user, pswd)


def is_authenticated(request: Request) -> bool:
    return get_logged_in_user(request) is not None


def get_logged_in_user(request: Request) -> dict | None:
    user = request.cookies.get(_cookie_user_name(), "")
    pswd = request.cookies.get(_cookie_pswd_name(), "")
    if not user or not pswd:
        return None
    return find_account(user, pswd)


def set_auth_cookies(response, account: dict, max_age: int | None = None):
    if max_age is None:
        max_age = current_app.config.get("COOKIE_MAX_AGE", COOKIE_MAX_AGE)
    path = _cookie_path()
    response.set_cookie(
        _cookie_user_name(),
        str(account.get("user", "")),
        max_age=max_age,
        httponly=True,
        samesite="Lax",
        path=path,
    )
    response.set_cookie(
        _cookie_pswd_name(),
        str(account.get("pswd", "")),
        max_age=max_age,
        httponly=True,
        samesite="Lax",
        path=path,
    )
    return response


def clear_auth_cookies(response):
    path = _cookie_path()
    response.set_cookie(
        _cookie_user_name(), "", max_age=0, httponly=True, samesite="Lax", path=path
    )
    response.set_cookie(
        _cookie_pswd_name(), "", max_age=0, httponly=True, samesite="Lax", path=path
    )
    return response
