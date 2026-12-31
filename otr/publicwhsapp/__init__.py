"""副库「我们的对外库」：仅挂载与品牌配置，业务逻辑全部复用主库 app。

访问路径：/publicwhs/
数据目录：项目根 publicwhsdata/（含独立 pswd.json、库、图册、备份等）
"""

from __future__ import annotations

from pathlib import Path

from app import create_app

# 副库专用根目录（与主库、mypen 完全隔离）
PUBLICWHS_ROOT = Path(__file__).resolve().parent.parent
PUBLICWHS_DATA = PUBLICWHS_ROOT / "publicwhsdata"

INSTANCE_KEY = "publicwhs"
URL_MOUNT = "/publicwhs"
BRAND = "我们的对外库"

INSTANCE_SPEC = {
    "data_root": str(PUBLICWHS_DATA),
    "url_mount": URL_MOUNT,
    "brand": BRAND,
}


def create_publicwhs_app():
    """创建副库 Flask 应用：功能与主库相同，数据与 Cookie 独立。"""
    PUBLICWHS_DATA.mkdir(parents=True, exist_ok=True)
    return create_app(INSTANCE_KEY, instance_spec=INSTANCE_SPEC)
