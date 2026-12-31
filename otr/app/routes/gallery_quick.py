"""快捷导入图册：批量选图/拍照 → 按用户编号标注 → 确认写入商品图册。"""

from __future__ import annotations

from flask import Blueprint, jsonify, redirect, render_template, request, url_for

from app import db
from app.i18n import flash_t, t
from app.models import Item
from app.services.access import can_quick_gallery
from app.services.gallery import save_jpeg_bytes
from app.services.quick_gallery import (
    add_uploads,
    clear_batch,
    find_image,
    get_batch,
    image_path,
    public_images,
    save_batch,
)
from app.services.undo_manager import create_undo_backup, set_last_operation_text

gallery_quick_bp = Blueprint("gallery_quick", __name__)


def _require_perm():
    if not can_quick_gallery():
        return jsonify({"ok": False, "error": t("qg.forbidden_api")}), 403
    return None


def _item_brief(item: Item) -> dict:
    return {
        "system_id": item.system_id,
        "user_code": item.user_code or "",
        "name": item.name or "（无商品名）",
        "description": item.description or "",
        "owner": item.owner or "",
        "status": item.overall_status,
    }


@gallery_quick_bp.route("/gallery-quick")
def page():
    if not can_quick_gallery():
        flash_t("qg.forbidden", "danger")
        return redirect(url_for("items.list_items"))
    batch = get_batch()
    images = public_images(batch) if batch else []
    return render_template("gallery_quick/index.html", images=images)


@gallery_quick_bp.route("/gallery-quick/upload", methods=["POST"])
def upload():
    denied = _require_perm()
    if denied:
        return denied

    files = request.files.getlist("images")
    if not files:
        single = request.files.get("image")
        files = [single] if single else []
    if not files:
        return jsonify({"ok": False, "error": t("gallery.no_file")}), 400

    saved, errors = add_uploads(files)
    batch = get_batch()
    return jsonify(
        {
            "ok": True,
            "saved_count": len(saved),
            "warnings": errors,
            "images": public_images(batch) if batch else [],
        }
    )


@gallery_quick_bp.route("/gallery-quick/lookup", methods=["POST"])
def lookup():
    denied = _require_perm()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    user_code = str(data.get("user_code") or "").strip()
    if not user_code:
        return jsonify({"ok": False, "error": t("qg.need_user_code")}), 400

    items = (
        Item.query.filter_by(is_deleted=False)
        .filter(Item.user_code == user_code)
        .order_by(Item.system_id.asc())
        .all()
    )
    if not items:
        # 宽松：忽略大小写再试一次
        items = [
            item
            for item in Item.query.filter_by(is_deleted=False).all()
            if (item.user_code or "").strip().casefold() == user_code.casefold()
        ]
        items.sort(key=lambda i: i.system_id)

    return jsonify(
        {
            "ok": True,
            "user_code": user_code,
            "count": len(items),
            "items": [_item_brief(item) for item in items],
        }
    )


@gallery_quick_bp.route("/gallery-quick/tag", methods=["POST"])
def tag():
    denied = _require_perm()
    if denied:
        return denied

    batch = get_batch()
    if not batch:
        return jsonify({"ok": False, "error": t("qg.no_pending")}), 400

    data = request.get_json(silent=True) or {}
    image_ids = data.get("image_ids") or []
    system_id = str(data.get("system_id") or "").strip()
    if not isinstance(image_ids, list) or not image_ids:
        return jsonify({"ok": False, "error": t("qg.pick_images")}), 400
    if not system_id:
        return jsonify({"ok": False, "error": t("qg.need_system_id")}), 400

    item = Item.query.filter_by(system_id=system_id, is_deleted=False).first()
    if not item:
        return jsonify({"ok": False, "error": t("qg.item_missing")}), 404

    tagged = 0
    for raw_id in image_ids:
        image_id = str(raw_id)
        row = find_image(batch, image_id)
        if not row:
            continue
        row["system_id"] = item.system_id
        row["user_code"] = item.user_code or ""
        row["item_name"] = item.name or "（无商品名）"
        tagged += 1

    save_batch(batch)
    return jsonify(
        {
            "ok": True,
            "tagged": tagged,
            "images": public_images(batch),
        }
    )


@gallery_quick_bp.route("/gallery-quick/untag", methods=["POST"])
def untag():
    denied = _require_perm()
    if denied:
        return denied

    batch = get_batch()
    if not batch:
        return jsonify({"ok": False, "error": t("qg.no_images")}), 400

    data = request.get_json(silent=True) or {}
    image_ids = data.get("image_ids") or []
    if not isinstance(image_ids, list) or not image_ids:
        return jsonify({"ok": False, "error": t("qg.pick_images")}), 400

    for raw_id in image_ids:
        row = find_image(batch, str(raw_id))
        if not row:
            continue
        row["system_id"] = None
        row["user_code"] = None
        row["item_name"] = None

    save_batch(batch)
    return jsonify({"ok": True, "images": public_images(batch)})


@gallery_quick_bp.route("/gallery-quick/confirm", methods=["POST"])
def confirm():
    denied = _require_perm()
    if denied:
        return denied

    batch = get_batch()
    if not batch:
        return jsonify({"ok": False, "error": t("qg.nothing_to_confirm")}), 400

    images = [img for img in (batch.get("images") or []) if isinstance(img, dict)]
    if not images:
        return jsonify({"ok": False, "error": t("qg.nothing_to_confirm")}), 400

    tagged = [img for img in images if img.get("system_id")]
    untagged = [img for img in images if not img.get("system_id")]

    if not tagged:
        clear_batch()
        return jsonify(
            {
                "ok": True,
                "added": 0,
                "discarded": len(untagged),
                "images": [],
                "message": "没有已标注图片，未标注图片已全部删除",
            }
        )

    create_undo_backup()
    added = 0
    errors = []
    by_item: dict[str, list] = {}
    for img in tagged:
        sid = str(img.get("system_id"))
        by_item.setdefault(sid, []).append(img)

    for system_id, rows in by_item.items():
        item = Item.query.filter_by(system_id=system_id, is_deleted=False).first()
        if not item:
            errors.append(f"{system_id}: 商品不存在")
            continue
        for row in rows:
            path = image_path(batch["batch_id"], str(row["id"]))
            if not path.is_file():
                errors.append(f"{row['id']}: 临时文件丢失")
                continue
            image, err = save_jpeg_bytes(item, path.read_bytes())
            if image:
                added += 1
            elif err:
                errors.append(f"{row['id']}: {err}")

    if added == 0 and errors:
        db.session.rollback()
        return jsonify({"ok": False, "error": errors[0], "warnings": errors}), 400

    db.session.commit()
    set_last_operation_text(f"快捷导入图册：写入 {added} 张，丢弃 {len(untagged)} 张")
    clear_batch()
    return jsonify(
        {
            "ok": True,
            "added": added,
            "discarded": len(untagged),
            "warnings": errors,
            "images": [],
            "message": f"已写入 {added} 张图片，未标注 {len(untagged)} 张已删除",
        }
    )


@gallery_quick_bp.route("/gallery-quick/cancel", methods=["POST"])
def cancel():
    denied = _require_perm()
    if denied:
        return denied
    clear_batch()
    return jsonify({"ok": True})


@gallery_quick_bp.route("/gallery-quick/temp/<image_id>")
def temp_file(image_id):
    from flask import abort, send_file

    if not can_quick_gallery():
        abort(403)
    batch = get_batch()
    if not batch or not find_image(batch, image_id):
        abort(404)
    path = image_path(batch["batch_id"], image_id)
    if not path.is_file():
        abort(404)
    return send_file(path, mimetype="image/jpeg")
