import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DEFAULT_BRAND = "由我处理的自来水笔出入库"

# 主库内建实例：结构相同，数据互不共享
# 副库（publicwhs）不在此登记，由 publicwhsapp 传入 instance_spec
INSTANCE_SPECS = {
    "otr": {
        "data_root": BASE_DIR,  # 沿用现有根目录数据
        "url_mount": "/otr",
        "brand": DEFAULT_BRAND,
    },
    "mypen": {
        "data_root": os.path.join(BASE_DIR, "instances", "mypen"),
        "url_mount": "/mypen",
        "brand": DEFAULT_BRAND,
    },
}


def make_config(instance_key: str, spec: dict | None = None) -> dict:
    """
    生成实例配置。
    - 主库实例：从 INSTANCE_SPECS 取
    - 外部实例（如副库）：传入 spec={data_root, url_mount, brand?}
    """
    if spec is None:
        if instance_key not in INSTANCE_SPECS:
            raise ValueError(f"未知实例: {instance_key}")
        spec = INSTANCE_SPECS[instance_key]

    data_root = os.path.abspath(spec["data_root"])
    url_mount = spec["url_mount"]
    brand = (spec.get("brand") or DEFAULT_BRAND).strip() or DEFAULT_BRAND
    os.makedirs(data_root, exist_ok=True)

    return {
        "INSTANCE_KEY": instance_key,
        "INSTANCE_DATA_ROOT": data_root,
        "URL_MOUNT": url_mount,
        "APP_BRAND": brand,
        "SECRET_KEY": os.environ.get(
            f"SECRET_KEY_{instance_key.upper()}",
            os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production"),
        ),
        "SQLALCHEMY_DATABASE_URI": os.environ.get(
            f"DATABASE_URL_{instance_key.upper()}",
            f"sqlite:///{os.path.join(data_root, 'inventory.db')}",
        ),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "IMG_ROOT": os.path.join(data_root, "img"),
        "LOG_DIR": os.path.join(data_root, "logs"),
        "USER_BACKUP_DIR": os.path.join(data_root, "userbackups"),
        "UNDO_BACKUP_DIR": os.path.join(data_root, "undo_backups"),
        "LAST_OPERATION_CACHE_FILE": os.path.join(
            data_root, "undo_last_operation_cache.txt"
        ),
        "PSWD_FILE": os.path.join(data_root, "pswd.json"),
        "README_FILE": os.path.join(BASE_DIR, "README.md"),
        "DEEPSEEK_API_KEY_FILE": os.path.join(BASE_DIR, "apikey.txt"),
        "SESSION_COOKIE_NAME": f"session_{instance_key}",
        "SESSION_COOKIE_PATH": url_mount,
        "COOKIE_USER": f"{instance_key}_user",
        "COOKIE_PSWD": f"{instance_key}_pswd",
        "COOKIE_PATH": url_mount,
        "COOKIE_MAX_AGE": 30 * 24 * 60 * 60,
    }
