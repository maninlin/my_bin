import io
from pathlib import Path

from PIL import Image, ImageOps
from werkzeug.datastructures import FileStorage

from flask import current_app

from app import db
from app.models import Item, ItemImage
from app.services.id_gen import generate_image_number
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_FILE_BYTES = 15 * 1024 * 1024
TARGET_FILE_BYTES = int(0.2 * 1024 * 1024)  # 0.2MB
STORED_EXTENSION = ".jpg"
MAX_SIDE_START = 2560
MIN_SIDE = 480


def get_img_root() -> Path:
    return Path(current_app.config["IMG_ROOT"])


def ensure_img_dir() -> Path:
    root = get_img_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _extension(filename: str) -> str | None:
    ext = Path(filename or "").suffix.lower()
    if ext == ".jpeg":
        return ".jpg"
    if ext in ALLOWED_EXTENSIONS:
        return ext
    return None


def _resize_to_max_side(img: Image.Image, max_side: int) -> Image.Image:
    width, height = img.size
    longest = max(width, height)
    if longest <= max_side:
        return img
    scale = max_side / longest
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return img.resize(new_size, Image.Resampling.LANCZOS)


def _prepare_rgb_image(file_storage: FileStorage) -> Image.Image | None:
    file_storage.stream.seek(0)
    try:
        img = Image.open(file_storage.stream)
        img.load()
    except Exception:
        return None

    if getattr(img, "is_animated", False):
        img.seek(0)

    img = ImageOps.exif_transpose(img)

    if img.mode in ("RGBA", "LA"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[-1])
        return background
    if img.mode == "P":
        if "transparency" in img.info:
            img = img.convert("RGBA")
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[-1])
            return background
        return img.convert("RGB")
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def compress_image(file_storage: FileStorage) -> tuple[bytes | None, str | None]:
    img = _prepare_rgb_image(file_storage)
    from app.i18n import t

    if img is None:
        return None, t("gallery.read_failed")

    best_data: bytes | None = None
    max_side = MAX_SIDE_START

    while max_side >= MIN_SIDE:
        candidate = _resize_to_max_side(img, max_side)
        for quality in range(90, 34, -5):
            buf = io.BytesIO()
            candidate.save(buf, format="JPEG", quality=quality, optimize=True)
            data = buf.getvalue()
            if best_data is None or len(data) < len(best_data):
                best_data = data
            if len(data) <= TARGET_FILE_BYTES:
                return data, None
        max_side = int(max_side * 0.82)

    if best_data and len(best_data) <= TARGET_FILE_BYTES:
        return best_data, None
    from app.i18n import t

    return None, t("gallery.compress_too_large")


def _next_sort_order(system_id: str) -> int:
    last = (
        ItemImage.query.filter_by(system_id=system_id)
        .order_by(ItemImage.sort_order.desc(), ItemImage.id.desc())
        .first()
    )
    if not last:
        return 0
    return last.sort_order + 1


def sync_item_gallery_ids(item: Item) -> None:
    numbers = [
        img.image_number
        for img in ItemImage.query.filter_by(system_id=item.system_id)
        .order_by(ItemImage.sort_order.asc(), ItemImage.id.asc())
        .all()
    ]
    item.set_gallery_image_numbers(numbers)


def save_upload(item: Item, file_storage: FileStorage) -> tuple[ItemImage | None, str | None]:
    from app.i18n import t

    if not file_storage or not file_storage.filename:
        return None, t("gallery.file_missing")

    ext = _extension(file_storage.filename)
    if not ext:
        return None, t("gallery.bad_type")

    file_storage.stream.seek(0, 2)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size <= 0:
        return None, t("gallery.file_empty")
    if size > MAX_FILE_BYTES:
        return None, t("gallery.file_too_big")

    compressed, err = compress_image(file_storage)
    if err:
        return None, err
    if not compressed:
        return None, t("gallery.compress_failed")

    return save_jpeg_bytes(item, compressed)


def save_jpeg_bytes(item: Item, compressed: bytes) -> tuple[ItemImage | None, str | None]:
    """将已压缩的 JPEG 字节写入商品图册。"""
    from app.i18n import t

    if not compressed:
        return None, t("gallery.image_empty")

    image_number = generate_image_number()
    stored_name = ItemImage.make_filename(image_number, STORED_EXTENSION)
    path = ensure_img_dir() / stored_name
    path.write_bytes(compressed)

    image = ItemImage(
        system_id=item.system_id,
        image_number=image_number,
        filename=stored_name,
        sort_order=_next_sort_order(item.system_id),
    )
    db.session.add(image)
    sync_item_gallery_ids(item)

    return image, None


def delete_image_record(item: Item, image: ItemImage) -> None:
    path = ensure_img_dir() / image.filename
    if path.is_file():
        path.unlink()
    db.session.delete(image)
    sync_item_gallery_ids(item)


def image_to_dict(image: ItemImage, url: str) -> dict:
    return {
        "id": image.image_number,
        "image_number": image.image_number,
        "filename": image.filename,
        "url": url,
        "created_at": image.created_at.isoformat() if image.created_at else None,
    }
