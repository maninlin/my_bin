"""快捷导入图册：临时文件批次 + session 元数据。"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from flask import current_app, session
from werkzeug.datastructures import FileStorage

from app.services.gallery import ALLOWED_EXTENSIONS, MAX_FILE_BYTES, compress_image

SESSION_KEY = "quick_gallery_batch"


def _root() -> Path:
    root = Path(current_app.config["INSTANCE_DATA_ROOT"]) / "quick_import"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _batch_dir(batch_id: str) -> Path:
    path = _root() / batch_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_batch() -> dict | None:
    data = session.get(SESSION_KEY)
    if not isinstance(data, dict):
        return None
    batch_id = str(data.get("batch_id") or "").strip()
    images = data.get("images")
    if not batch_id or not isinstance(images, list):
        return None
    return data


def save_batch(data: dict) -> None:
    session[SESSION_KEY] = data
    session.modified = True


def clear_batch() -> None:
    data = get_batch()
    if data:
        batch_id = str(data.get("batch_id") or "")
        if batch_id:
            path = _root() / batch_id
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
    session.pop(SESSION_KEY, None)
    session.modified = True


def ensure_batch() -> dict:
    data = get_batch()
    if data:
        return data
    data = {"batch_id": uuid.uuid4().hex, "images": []}
    save_batch(data)
    return data


def image_path(batch_id: str, image_id: str) -> Path:
    return _batch_dir(batch_id) / f"{image_id}.jpg"


def find_image(batch: dict, image_id: str) -> dict | None:
    for img in batch.get("images") or []:
        if isinstance(img, dict) and str(img.get("id")) == image_id:
            return img
    return None


def add_uploads(files: list[FileStorage]) -> tuple[list[dict], list[str]]:
    batch = ensure_batch()
    batch_id = batch["batch_id"]
    saved: list[dict] = []
    errors: list[str] = []

    for file_storage in files:
        if not file_storage or not file_storage.filename:
            continue
        ext = Path(file_storage.filename).suffix.lower()
        if ext == ".jpeg":
            ext = ".jpg"
        if ext not in ALLOWED_EXTENSIONS:
            errors.append(f"{file_storage.filename}: 仅支持 JPG、PNG、GIF、WebP")
            continue

        file_storage.stream.seek(0, 2)
        size = file_storage.stream.tell()
        file_storage.stream.seek(0)
        if size <= 0:
            errors.append(f"{file_storage.filename}: 文件为空")
            continue
        if size > MAX_FILE_BYTES:
            errors.append(f"{file_storage.filename}: 超过 15MB")
            continue

        compressed, err = compress_image(file_storage)
        if err or not compressed:
            errors.append(f"{file_storage.filename}: {err or '压缩失败'}")
            continue

        image_id = uuid.uuid4().hex[:12]
        path = image_path(batch_id, image_id)
        path.write_bytes(compressed)
        row = {
            "id": image_id,
            "system_id": None,
            "user_code": None,
            "item_name": None,
        }
        batch["images"].append(row)
        saved.append(row)

    save_batch(batch)
    return saved, errors


def public_images(batch: dict) -> list[dict]:
    from flask import url_for

    result = []
    for img in batch.get("images") or []:
        if not isinstance(img, dict):
            continue
        image_id = str(img.get("id") or "")
        result.append(
            {
                "id": image_id,
                "url": url_for("gallery_quick.temp_file", image_id=image_id),
                "system_id": img.get("system_id"),
                "user_code": img.get("user_code"),
                "item_name": img.get("item_name"),
                "tagged": bool(img.get("system_id")),
            }
        )
    return result
