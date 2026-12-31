from datetime import date, datetime

from app import db

# 上架 / 售出 / 成交 共用存储值；展示文案见各字段 STATUS_DISPLAY
TRI_STATE_OPTIONS = {
    "yes": "是",
    "no": "否",
    "no_need_me": "不需要我来上架",
    "in_repair": "正在维修",
}

LISTED_STATUS_DISPLAY = {
    "yes": "已上架",
    "no": "未上架",
    "no_need_me": "不需要我来上架",
    "in_repair": "正在维修",
}

SOLD_STATUS_DISPLAY = {
    "yes": "已售出",
    "no": "未售出",
    "in_repair": "正在维修",
}

DEAL_STATUS_DISPLAY = {
    "yes": "已成交",
    "no": "未成交",
    "in_repair": "正在维修",
}

WORKFLOW_STATUS_DISPLAY = {
    "is_listed": LISTED_STATUS_DISPLAY,
    "is_sold": SOLD_STATUS_DISPLAY,
    "is_deal_closed": DEAL_STATUS_DISPLAY,
}

WORKFLOW_STATUS_EMPTY = {
    "is_listed": "未上架",
    "is_sold": "未售出",
    "is_deal_closed": "未成交",
}

REPAIR_STATUS_OPTIONS = {
    "no_need": "不需要维修",
    "need_not_sent": "需要维修但还没寄出去修",
    "sent_repairing": "已经寄出正在维修中",
    "repair_done": "维修完毕",
}

HANDLING_METHOD_OPTIONS = {
    "me_list": "由我上架",
    "xiao_mo": "给小莫",
    "xy": "给xy",
    "other": "给其他人",
}

OWNER_OPTIONS = {
    "me": "我",
    "jin": "靳",
    "sold": "已售出",
}

DEFAULT_OWNER = "jin"

TODO_OWNER_OPTIONS = {
    "me": "我的待办",
    "jin": "靳的待办",
}

LIST_FILTER_KEYS = ("jin", "me", "repair", "suspended", "complete")

LIST_FILTER_OPTIONS = {
    "jin": "待靳填写",
    "me": "待我操作",
    "repair": "维修中",
    "suspended": "搁置",
    "complete": "已完成",
}

LIST_SORT_DEFAULT = "default"

LIST_SORT_OPTIONS = {
    "default": "默认排序",
    "updated_at": "按最后编辑日期",
    "purchased_at": "按加入日期",
}

LIST_VIEW_DEFAULT = "normal"

LIST_VIEW_OPTIONS = {
    "normal": "普通模式",
    "observe": "快捷观察模式",
    "clear": "特别清楚模式",
}

LIST_PAGE_SIZE = 100
LIST_FIRST_PAINT_SIZE = 8
LIST_CHUNK_SIZE = 16
LIST_PRELOAD_SIZE = 800
LIST_PRELOAD_BATCH = 40

# 列表排序：红 → 黄 → 橙 → 灰 → 绿
LIST_CATEGORY_SORT_ORDER = {
    "jin": 0,
    "me": 1,
    "repair": 2,
    "suspended": 3,
    "complete": 4,
}

# 黄色（待我操作）内部排序
ME_STATUS_SORT_ORDER = {
    "待由我上架": 0,
    "待寄出维修": 1,
    "我拍照未上架": 2,
    "售出待发货": 3,
    "待给xy": 4,
    "待给小莫": 5,
    "待给其他人": 6,
    "发货待成交": 7,
    "上架而待售出": 8,
}

# 红色（待靳填写）内部排序
JIN_STATUS_SORT_ORDER = {
    "路上": 0,
    "待填写价格": 1,
    "未选择处理方式": 2,
}

ME_BLUE_STATUSES = {"发货待成交", "上架而待售出"}


class IdCounter(db.Model):
    __tablename__ = "id_counter"

    id = db.Column(db.Integer, primary_key=True)
    next_id = db.Column(db.Integer, nullable=False, default=1)


class Item(db.Model):
    __tablename__ = "items"

    id = db.Column(db.Integer, primary_key=True)
    system_id = db.Column(db.String(8), unique=True, nullable=False, index=True)
    user_code = db.Column(db.String(255), nullable=True)
    owner = db.Column(db.String(32), nullable=True)

    name = db.Column(db.String(255), nullable=True)
    description = db.Column(db.Text, nullable=True)

    purchased_at = db.Column(db.Date, nullable=True)
    stocked_at = db.Column(db.Date, nullable=True)
    sold_at = db.Column(db.Date, nullable=True)
    shipped_at = db.Column(db.Date, nullable=True)

    list_price = db.Column(db.Numeric(12, 2), nullable=True)
    is_listed = db.Column(db.String(32), nullable=True)
    is_me_photo = db.Column(db.String(32), nullable=True)
    is_sold = db.Column(db.String(32), nullable=True)
    is_deal_closed = db.Column(db.String(32), nullable=True)

    repair_status = db.Column(db.String(32), nullable=True)
    repair_person = db.Column(db.String(255), nullable=True)

    handling_method = db.Column(db.String(32), nullable=True)
    other_person = db.Column(db.String(255), nullable=True)

    floor_price = db.Column(db.Numeric(12, 2), nullable=True)
    is_fully_processed = db.Column(db.Boolean, nullable=True)
    is_suspended = db.Column(db.Boolean, nullable=False, default=False)
    # 路上：True=尚未入库，只出现在路上页
    onway = db.Column(db.Boolean, nullable=False, default=False)

    is_deleted = db.Column(db.Boolean, nullable=False, default=False, index=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    luxury_deleted_at = db.Column(db.DateTime, nullable=True)

    # 图册：逗号分隔的十位图片编号，如 0000000001,0000000002
    gallery_image_ids = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def label_for(self, field_name, value):
        if field_name in WORKFLOW_STATUS_DISPLAY:
            if value is None or value == "":
                return WORKFLOW_STATUS_EMPTY[field_name]
            return WORKFLOW_STATUS_DISPLAY[field_name].get(value, value)
        if value is None or value == "":
            return "未填"
        maps = {
            "repair_status": REPAIR_STATUS_OPTIONS,
            "handling_method": HANDLING_METHOD_OPTIONS,
            "owner": OWNER_OPTIONS,
        }
        if field_name in maps:
            return maps[field_name].get(value, value)
        if field_name == "is_fully_processed":
            return "是" if value else "否"
        return str(value)

    @property
    def owner_marker_category(self) -> str:
        if self.owner == "jin":
            return "jin"
        if self.owner == "me":
            return "me"
        return "other"

    @property
    def owner_marker_split_gray(self) -> bool:
        return self.card_category == "complete"

    def shipped_status_label(self) -> str:
        return "已发货" if self.shipped_at is not None else "未发货"

    def format_date(self, d: date | None) -> str:
        return d.strftime("%Y-%m-%d") if d else "未填"

    def format_price(self, p) -> str:
        if p is None:
            return "未填"
        return str(int(float(p)))

    @property
    def is_in_repair(self) -> bool:
        if self.repair_status in ("need_not_sent", "sent_repairing"):
            return True
        return (
            self.is_listed == "in_repair"
            or self.is_sold == "in_repair"
            or self.is_deal_closed == "in_repair"
        )

    @property
    def me_received(self) -> bool:
        return self.stocked_at is not None

    @property
    def is_onway(self) -> bool:
        """路上：尚未入库，只出现在路上页。搁置一律视为已入库。"""
        if self.is_suspended:
            return False
        return bool(self.onway)

    @property
    def has_list_price(self) -> bool:
        return self.list_price is not None

    @property
    def show_me_workflow(self) -> bool:
        return (
            not self.is_onway
            and self.handling_method == "me_list"
            and not self.is_in_repair
        )

    @property
    def show_me_fields(self) -> bool:
        return self.show_me_workflow and self.has_list_price

    @property
    def show_repair_fields(self) -> bool:
        return not self.is_onway and self.is_in_repair

    @property
    def show_handling_field(self) -> bool:
        return (
            not self.is_onway
            and self.handling_method is not None
            and self.handling_method != "me_list"
            and not self.is_in_repair
        )

    @property
    def needs_jin_input(self) -> bool:
        if self.is_workflow_complete or self.is_suspended:
            return False
        if self.is_onway:
            return True
        if not self.handling_method:
            return True
        if self.handling_method == "me_list" and not self.has_list_price:
            return True
        return False

    @property
    def list_category(self) -> str:
        return self.card_category

    @property
    def is_active_repair(self) -> bool:
        return self.repair_status == "sent_repairing"

    @property
    def card_category(self) -> str:
        if self.is_onway:
            return "onway"
        if self.is_workflow_complete:
            return "complete"
        if self.is_suspended:
            return "suspended"
        if self.repair_status == "need_not_sent":
            return "me"
        if self.is_active_repair:
            return "repair"
        if self.needs_jin_input:
            return "jin"
        return "me"

    @property
    def is_workflow_complete(self) -> bool:
        if self.handling_method == "me_list":
            return self.is_deal_closed == "yes"
        if self.handling_method in ("xiao_mo", "xy", "other"):
            return self.is_fully_processed is True
        return False

    @property
    def base_overall_status(self) -> str:
        if self.is_onway:
            return "路上"

        if self.is_workflow_complete:
            return "已经全部完成"

        if self.repair_status == "need_not_sent":
            return "待寄出维修"
        if self.repair_status == "sent_repairing" or (
            self.is_in_repair and self.repair_status != "repair_done"
        ):
            return "维修中"

        if not self.handling_method:
            return "未选择处理方式"

        if self.handling_method == "me_list":
            if not self.has_list_price:
                return "待填写价格"
            if self.is_listed != "yes":
                if self.is_me_photo == "yes":
                    return "我拍照未上架"
                return "待由我上架"
            if self.is_sold != "yes":
                return "上架而待售出"
            if self.shipped_at is None:
                return "售出待发货"
            if self.is_deal_closed != "yes":
                return "发货待成交"
            return "已经全部完成"

        if self.handling_method == "xy":
            return "待给xy"
        if self.handling_method == "xiao_mo":
            return "待给小莫"
        if self.handling_method == "other":
            return f"待给{self.other_person}" if self.other_person else "待给其他人"

        return "未选择处理方式"

    @property
    def overall_status(self) -> str:
        base = self.base_overall_status
        if self.is_suspended and not self.is_workflow_complete:
            return f"{base}，搁置"
        return base

    @property
    def clear_list_line(self) -> str:
        """特别清楚模式一行：基础状态 用户编号 名字 描述。"""
        parts = [self.base_overall_status]
        user = (self.user_code or "").strip()
        name = (self.name or "").strip()
        desc = (self.description or "").strip()
        if user:
            parts.append(user)
        if name:
            parts.append(name)
        if desc:
            parts.append(desc)
        return " ".join(parts)

    @property
    def me_status_sort_key(self) -> int:
        """黄色卡片内部排序；非黄色商品固定为 0。"""
        if self.list_category != "me":
            return 0
        status = self.base_overall_status
        if status in ME_STATUS_SORT_ORDER:
            return ME_STATUS_SORT_ORDER[status]
        if self.handling_method == "other" and status.startswith("待给"):
            return ME_STATUS_SORT_ORDER["待给其他人"]
        return 99

    @property
    def me_color_sort_key(self) -> int:
        """待我操作中：黄色在前，蓝色在后。"""
        if self.list_category != "me":
            return 0
        return 1 if self.base_overall_status in ME_BLUE_STATUSES else 0

    @property
    def is_me_blue_card(self) -> bool:
        return self.list_category == "me" and self.base_overall_status in ME_BLUE_STATUSES

    @property
    def is_me_deal_pending_card(self) -> bool:
        return self.list_category == "me" and self.base_overall_status == "发货待成交"

    @property
    def jin_status_sort_key(self) -> int:
        """红色卡片内部排序；非红色商品固定为 0。"""
        if self.list_category != "jin":
            return 0
        return JIN_STATUS_SORT_ORDER.get(self.base_overall_status, 99)

    @property
    def is_deal_closed_yes(self) -> bool:
        return self.is_deal_closed == "yes"

    @property
    def overall_status_variant(self) -> str:
        if self.is_suspended and not self.is_workflow_complete:
            return "suspended"
        status = self.base_overall_status
        if status == "已经全部完成":
            return "complete"
        if status in ("待寄出维修", "维修中"):
            return "repair"
        if status in ("未选择处理方式", "路上"):
            return "pending"
        return "active"

    @property
    def show_repair_actions(self) -> bool:
        return not self.is_onway and not self.is_deal_closed_yes

    def tri_is_yes(self, field: str) -> bool:
        return getattr(self, field) == "yes"

    def gallery_image_number_list(self) -> list[str]:
        if not self.gallery_image_ids:
            return []
        return [part.strip() for part in self.gallery_image_ids.split(",") if part.strip()]

    def set_gallery_image_numbers(self, numbers: list[str]) -> None:
        cleaned = [n for n in numbers if n]
        self.gallery_image_ids = ",".join(cleaned) if cleaned else None

    @property
    def gallery_image_count(self) -> int:
        return len(self.gallery_image_number_list())


class ImageIdCounter(db.Model):
    __tablename__ = "image_id_counter"

    id = db.Column(db.Integer, primary_key=True)
    next_id = db.Column(db.Integer, nullable=False, default=1)


class ItemImage(db.Model):
    __tablename__ = "item_images"

    id = db.Column(db.Integer, primary_key=True)
    system_id = db.Column(db.String(8), nullable=False, index=True)
    image_number = db.Column(db.String(10), unique=True, nullable=False, index=True)
    filename = db.Column(db.String(32), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @staticmethod
    def make_filename(image_number: str, ext: str) -> str:
        return f"img{image_number}{ext}"


class Todo(db.Model):
    __tablename__ = "todos"

    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    owner = db.Column(db.String(16), nullable=False, default="jin", index=True)  # me | jin
    is_done = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    @property
    def owner_label(self) -> str:
        return TODO_OWNER_OPTIONS.get(self.owner, self.owner)
