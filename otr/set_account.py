#!/usr/bin/env python3
"""Create the first OTR account when pswd.json has no usable login."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path


def load_accounts(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"无法读取账号文件：{path} ({exc})") from exc
    if isinstance(raw, dict):
        accounts = [raw]
    elif isinstance(raw, list):
        accounts = [item for item in raw if isinstance(item, dict)]
    else:
        return []
    usable = []
    for acc in accounts:
        user = str(acc.get("user", "")).strip()
        pswd = str(acc.get("pswd", "")).strip()
        if user and pswd:
            usable.append(acc)
    return usable


def resolve_pswd_file(data_root: str | None) -> Path:
    if data_root:
        return Path(data_root).expanduser().resolve() / "pswd.json"
    here = Path(__file__).resolve().parent
    candidates = [
        Path.cwd() / "pswd.json",
        here / "pswd.json",
        Path("/opt/otr/pswd.json"),
    ]
    for path in candidates:
        if path.is_file() or path.parent.is_dir():
            return path
    return here / "pswd.json"


def prompt_text(label: str, *, secret: bool = False) -> str:
    if secret:
        value = getpass.getpass(label)
    else:
        value = input(label)
    return (value or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="在还没有账号时，写入第一个 OTR 用户名和密码。"
    )
    parser.add_argument("--data-root", help="OTR 数据目录，默认查找当前目录或本工具所在目录")
    parser.add_argument("--user", help="用户名")
    parser.add_argument("--password", help="密码。不提供时改为交互输入")
    parser.add_argument("--access", default="5", help="权限级别，默认 5")
    args = parser.parse_args()

    path = resolve_pswd_file(args.data_root)
    existing = load_accounts(path)
    if existing:
        print(f"已有账号，未做修改：{path}")
        print("这个工具只在没有账号时使用。")
        return 1

    username = (args.user or "").strip() or prompt_text("用户名：")
    password = (args.password or "").strip() or prompt_text("密码：", secret=True)
    if not args.password:
        confirm = prompt_text("再输入一次密码：", secret=True)
        if password != confirm:
            print("两次密码不一致。")
            return 1
    access = str(args.access or "5").strip() or "5"

    if not username:
        print("用户名不能为空。")
        return 1
    if not password:
        print("密码不能为空。")
        return 1

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [{"user": username, "pswd": password, "access": access}]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入第一个账号：{username}")
    print(f"账号文件：{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
