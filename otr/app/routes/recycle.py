from datetime import datetime

from flask import Blueprint, redirect, render_template, request, url_for

from app import db
from app.i18n import flash_t
from app.models import (
    DEAL_STATUS_DISPLAY,
    HANDLING_METHOD_OPTIONS,
    LISTED_STATUS_DISPLAY,
    OWNER_OPTIONS,
    REPAIR_STATUS_OPTIONS,
    SOLD_STATUS_DISPLAY,
    TRI_STATE_OPTIONS,
    Item,
)
from app.routes.items import _build_list_query
from app.services.undo_manager import create_undo_backup, set_last_operation_text

recycle_bp = Blueprint("recycle", __name__)

LUXURY_CLEAR_CONFIRM_TEXT = "确定删除"


def _recycle_context(items):
    return {
        "items": items,
        "tri_state_options": TRI_STATE_OPTIONS,
        "listed_status_options": LISTED_STATUS_DISPLAY,
        "sold_status_options": SOLD_STATUS_DISPLAY,
        "deal_status_options": DEAL_STATUS_DISPLAY,
        "repair_status_options": REPAIR_STATUS_OPTIONS,
        "handling_method_options": HANDLING_METHOD_OPTIONS,
        "owner_options": OWNER_OPTIONS,
    }


@recycle_bp.route("/recycle")
def list_recycle():
    items = _build_list_query(recycle_mode="recycle").all()
    return render_template("recycle/list.html", **_recycle_context(items))


@recycle_bp.route("/recycle/<system_id>/to-luxury", methods=["POST"])
def to_luxury(system_id):
    create_undo_backup()
    item = Item.query.filter_by(
        system_id=system_id, is_deleted=True, luxury_deleted_at=None
    ).first_or_404()
    item.luxury_deleted_at = datetime.utcnow()
    db.session.commit()
    set_last_operation_text(f"移入豪华回收站 {item.system_id}")
    flash_t("recycle.to_luxury", "success", system_id=item.system_id)
    return redirect(url_for("recycle.list_luxury_recycle"))


@recycle_bp.route("/luxury-recycle")
def list_luxury_recycle():
    items = _build_list_query(recycle_mode="luxury").all()
    return render_template(
        "recycle/luxury_list.html",
        confirm_text=LUXURY_CLEAR_CONFIRM_TEXT,
        **_recycle_context(items),
    )


@recycle_bp.route("/luxury-recycle/clear", methods=["POST"])
def clear_luxury_recycle():
    if request.form.get("confirm_text", "").strip() != LUXURY_CLEAR_CONFIRM_TEXT:
        flash_t("recycle.clear_confirm_hint", "danger", phrase=LUXURY_CLEAR_CONFIRM_TEXT)
        return redirect(url_for("recycle.list_luxury_recycle"))
    create_undo_backup()

    count = Item.query.filter(
        Item.is_deleted.is_(True), Item.luxury_deleted_at.isnot(None)
    ).delete(synchronize_session=False)
    db.session.commit()
    set_last_operation_text(f"清空豪华回收站，删除 {count} 件商品")
    flash_t("recycle.cleared", "success", count=count)
    return redirect(url_for("recycle.list_luxury_recycle"))
