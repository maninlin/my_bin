"""
出入库 — 提示 / 反馈文案总表（中英）
====================================

【用途】
集中存放用户可见的「提示类」文案：flash、确认框、接口错误、加载中、
前端 alert 默认句等，方便补英文、统一措辞。

【如何加英文】
1. 在下方 `EN` 字典里，用与 `ZH` 相同的 key 填入英文。
2. 缺 key 时运行时会自动回退到中文，不会崩。
3. 带占位符的句子用 str.format 风格：`{name}`、`{count}` 等；
   中英文占位符名字必须一致。

【如何切换语言】
- 打开任意页加 `?lang=en` 或 `?lang=zh`（会写入 cookie `ui_lang`）
- 或直接设 cookie：`ui_lang=en`

【相关文件】
- 按钮上的文字请改 `buttons.py`（模板用 `tb(...)`，前端用 `window.tb`）。

【尚未搬进来的】
- 商品状态文案（如「待由我上架」）仍在 `models.py`，属业务状态机，
  以后若要英文界面，建议另开 `status.*` 段迁移。
- 导航栏菜单名、筛选选项等「常驻 UI 标签」可逐步加到 `ui.*` 段。
- `readme.txt` 长文档暂不纳入本表。

【命名约定】
key 用 `模块.场景` 小写点分，例如：
  auth.login_failed / backup.import_ok / undo.confirm
"""

from __future__ import annotations

DEFAULT_LOCALE = "zh"
SUPPORTED_LOCALES = ("zh", "en")

# ---------------------------------------------------------------------------
# 中文（默认）
# ---------------------------------------------------------------------------
ZH: dict[str, str] = {
    # ----- 通用 / 权限 -----
    # 未登录访问接口
    "common.not_logged_in": "未登录",
    # access 不足（写操作或越权页面）
    "common.permission_denied": "当前账号权限不足，无法进行此操作",
    # 通用操作失败（前端 catch 兜底）
    "common.operation_failed": "操作失败",
    # 通用保存成功
    "common.saved": "已保存",
    # 加载中（导出预览等）
    "common.loading": "稍等…",
    # 处理中（Agent 提交按钮等）
    "common.processing": "处理中…",
    # 提交中（批量确认按钮）
    "common.submitting": "提交中…",

    # ----- 登录 / 账号 -----
    "auth.please_relogin": "请重新登陆吧",
    "auth.captcha_wrong": "验证码比较不正确了",
    "auth.bad_credentials": "用户名或密码有些不正确",
    "auth.login_prompt": "请输入用户名和密码",
    "auth.placeholder_username": "用户名",
    "auth.placeholder_password": "密码",
    "auth.placeholder_captcha": "计算结果",
    "auth.profile_update_failed": "修改失败",
    "auth.logout_confirm": "确实要退出访问用户吗",
    "auth.profile_confirm_title": "确定修改？",

    # ----- 确认框共用 -----
    # 各类「智慧提示」标题（撤回 / 删图 / 备份）
    "dialog.smart_title": "智慧提示",

    # ----- 撤回 -----
    "undo.confirm": "确实要撤回吗？",
    "undo.cancelled": "你取消了撤回！",
    "undo.last_op_prefix": "上一次操作：",
    "undo.last_op_none": "上一次操作：暂无记录",
    "undo.fail_no_backup": "撤回失败：这里没有可以使用的备份",
    "undo.fail_corrupt": "撤回失败：备份不正确了，损坏了",
    "undo.fail_no_items": "撤回失败：备份缺少了 items",
    "undo.fail_db": "撤回失败：恢复数据库异常",
    "undo.ok": "已撤回最近一次操作",
    "undo.none_or_expired": "现在好像没东西可以撤回",
    "undo.too_old": "撤回失败：上一操作已超过 10 分钟",

    # ----- 卡片按需加载 -----
    "card.load_edit_failed": "比较可惜了，出现了一些小失误",
    "card.load_detail_failed": "比较可惜了，出现了一些小失误",
    "card.part_unknown": "未知片段",
    "card.forbidden_view": "无权查看",
    "card.forbidden_edit": "无权编辑",
    "card.detail_saved": "详情已保存",

    # ----- 图册 -----
    "gallery.delete_confirm": "确实要删除这张图片吗？",
    "gallery.no_file": "未选择图片",
    "gallery.forbidden_item": "无权查看该商品",
    "gallery.upload_failed": "上传失败",
    "gallery.read_failed": "无法读取图片",
    "gallery.compress_too_large": "图片无法压缩到 0.2MB 以内，请换一张更小的图片",
    "gallery.file_missing": "未选择文件",
    "gallery.bad_type": "仅支持 JPG、PNG、GIF、WebP 图片",
    "gallery.file_empty": "文件为空",
    "gallery.file_too_big": "单张图片不能超过 15MB",
    "gallery.compress_failed": "图片压缩失败",
    "gallery.image_empty": "图片为空",

    # ----- 备份 -----
    "backup.pick_person": "请先选择备份人（由靳备份或由我备份）",
    "backup.saved": "线上备份已保存（备份人：{label}）",
    "backup.pick_file": "请先选择备份 txt 文件",
    "backup.bad_format": "备份文件格式错误，无法解析",
    "backup.missing_items": "备份文件缺少 items 列表",
    "backup.import_ok": "导入完成：新增 {imported} 条，去重跳过 {skipped} 条",
    "backup.restore_math_fail": "乘法验证未通过，未执行恢复",
    "backup.export_confirm": "确实要导出备份吗？",
    "backup.restore_confirm": "确实要恢复到这个备份吗？",
    # 前端动态拼日期时用
    "backup.restore_confirm_named": "确实要恢复到「{person} · {date}」这个备份吗？恢复前会自动保存当前数据。",
    "backup.not_found": "备份不存在或文件名无效",
    "backup.restored": "已恢复到备份 {name}",

    # ----- 指令面板 -----
    "cmd.need_unlock_hint": "请先完成加法并输入指定短语，才能显示确定执行按钮",
    "cmd.changed": "指令已变化，请重新点击执行指令",
    "cmd.math_wrong": "加法结果不正确",
    "cmd.phrase_wrong": "短语输入不正确",
    "cmd.unlock_ok": "验证通过，现在你可以确定执行了",
    "cmd.need_verify_first": "这个时候你需要验证一下",
    "cmd.bad_step": "执行步骤比较无效了",
    "cmd.preview_prefix": "指令预览：{preview}",

    # ----- 新增 / 批量 -----
    "item.created": "项目创建了！系统编号 {system_id}（{where}）",
    "item.where_onway": "路上",
    "item.where_stocked": "已入库",
    "batch.token_invalid": "批量提交失效或者重复了，你需要刷新页面重试",
    "batch.bad_json": "批量数据是无效的",
    "batch.empty": "好像还没有填写批量提交的项目",
    "batch.row_bad_format": "第 {idx} 行数据格式不正确",
    "batch.row_need_name": "第 {idx} 行缺少项目名字",
    "batch.row_bad_owner": "第 {idx} 行所属无效（请用 靳/j/J 或 我/L/l）",
    "batch.created": "已批量创建 {count} 件商品（{where}）",
    "batch.need_one_line": "请先输入至少一行",
    # 批量输入框上方格式说明
    "batch.format_hint": " ",
    # 批量输入框 placeholder 示例
    "batch.placeholder": "（用户编号//商品名字//细节描述//所属）。或者只写（用户编号//商品名字）-括号不要打，但是//一定要写",
    "item.moved_recycle": "项目 {system_id} 已移入回收站",

    # ----- 回收站 -----
    "recycle.to_luxury": "项目 {system_id} 已移入豪华回收站",
    "recycle.clear_confirm_hint": "请你输入「{phrase}」以确认清空",
    "recycle.cleared": "永久删除豪华回收站中的 {count} 件项目了",

    # ----- 观察页 -----
    "observe.no_next": "现在的状态没有下一步操作",
    "observe.need_unsuspend": "商品现在在搁置状态，但是这么做需要取消搁置",
    "observe.no_undo": "这里暂没有可撤回的下一步",
    "observe.undo_bad": "撤回数据无效",
    "observe.undone": "已撤回",
    "observe.expand_failed": "展开失败",
    "observe.undo_failed": "撤回失败",
    "observe.save_failed": "保存失败",

    # ----- 路上删除 -----
    "onway.delete_failed": "删除失败",

    # ----- 待办 -----
    "todo.need_content": "请填写待办内容",
    "todo.need_owner": "选择「我的待办」或「靳的待办」",
    "todo.added": "已添加{owner_label}",
    "todo.marked_done": "已标记完成",
    "todo.reopened": "已恢复为未完成",
    "todo.deleted": "已删除待办",

    # ----- 快捷导入图册 -----
    "qg.forbidden": "当前账号暂时不能使用快捷导入图册",
    "qg.forbidden_api": "暂时不能这么做",
    "qg.need_user_code": "请填写用户编号",
    "qg.no_pending": "没有待标注图片",
    "qg.pick_images": "请先选择图片",
    "qg.need_system_id": "缺少项目编号",
    "qg.item_missing": "项目不存在",
    "qg.no_images": "没有图片",
    "qg.nothing_to_confirm": "没有可确认的图片",
    "qg.done": "已完成",

    # ----- Agent -----
    "agent.run_failed": "Agent 运行失败",
    "agent.math_wrong": "乘法结果不正确",

    # ----- 黄色导出 -----
    "export.title": "黄色商品",
    "export.empty": "（暂无黄色商品）",
    "export.load_failed": "加载失败",

    # ----- 商品动作反馈（item_actions） -----
    "action.already_stocked": "已经入库",
    "action.stocked_ok": "已入库",
    "action.already_onway": "已经在路上",
    "action.returned_onway": "已返回路上",
    "action.bad_handling": "无效的处理方式",
    "action.handling_set": "处理方式已设为「{label}」",
    "action.need_me_list": "当前处理方式不是由我上架",
    "action.repair_block_price": "维修中无法填写价格",
    "action.need_price": "这个价格比较不很对了",
    "action.price_saved": "价格保存好了",
    "action.repair_block_photo": "正在维修了，无法我拍照",
    "action.already_photo": "已经我拍照",
    "action.need_price_first": "你还没有填写价格，比较需要先填写价格了",
    "action.photo_ok": "已我拍照",
    "action.repair_block_list": "维修中比较不能上架了",
    "action.already_listed": "已经上架",
    "action.listed_ok": "已上架",
    "action.cannot_sell": "当前状态比较不能售出了",
    "action.already_sold": "已经售出",
    "action.sold_ok": "已售出",
    "action.cannot_ship": "当前状态比较不能发货了",
    "action.shipped_ok": "已发货",
    "action.cannot_deal": "当前状态比较不能成交了",
    "action.already_deal": "已经成交",
    "action.deal_ok": "已成交",
    "action.cannot_handoff": "当前处理方式不支持交出",
    "action.repair_block_handoff": "维修中无法交出",
    "action.already_processed": "已经全部处理完毕啦",
    "action.handed_off": "已交给{label}",
    "action.complete_no_repair": "已完成商品比较不能标记维修了",
    "action.need_repair_person": "请填写维修人",
    "action.need_repair_ok": "已标记需要维修",
    "action.complete_no_repair2": "已完成商品比较不能维修了",
    "action.cannot_send_repair": "当前状态比较不能寄出维修了",
    "action.sent_repair": "已寄出维修",
    "action.cannot_finish_repair": "当前状态比较不能完成维修了",
    "action.repair_done": "维修完毕",
    "action.complete_no_suspend": "已完成的商品比较不能搁置了",
    "action.already_suspended": "已经搁置",
    "action.suspended_ok": "已搁置",
    "action.not_suspended": "当前没有搁置",
    "action.unsuspend_ok": "已经取消搁置",
    "action.reset_ok": "状态复原了",
    "action.not_in_recycle": "现在不在回收站",
    "action.luxury_no_restore": "豪华回收站中的商品不可以从这里返回",
    "action.restored_recycle": "已经从回收站返回",
    "action.unknown": "未知操作",

    # 动作前拦截（routes/items.item_action）
    "action.luxury_blocked": "豪华回收站中的商品比较不能在此处操作了",
    "item.in_recycle": "商品已在回收站，请先要从回收站返回",
    # 账号资料确认框摘要兜底
    "auth.save_account": "保存账号信息",
    # 待办删除 confirm()
    "todo.delete_confirm": "确定删除这条待办吗？",
    # 快捷图册前端勾选提示
    "qg.check_images": "请先勾选图片",
    # 批量粘贴解析（前端）
    "batch.row_bad_owner_js": "第 {lineNo} 行所属无效：「{ownerRaw}」",
    # 通用加载失败（多处 JS 兜底）
    "common.load_failed": "加载失败",
    "common.delete_failed": "删除失败",
}

# ---------------------------------------------------------------------------
# English
# 与 ZH 使用同一套 key；未写的 key 运行时回退中文。
# 占位符名称必须与中文一致，例如 {system_id}、{count}。
# ---------------------------------------------------------------------------
EN: dict[str, str] = {
    "common.not_logged_in": "Not logged in",
    "common.permission_denied": "Your account does not have permission for this action",
    "common.operation_failed": "Operation failed",
    "common.saved": "Saved",
    "common.loading": "Loading…",
    "common.processing": "Processing…",
    "common.submitting": "Submitting…",

    "auth.please_relogin": "Please sign in again",
    "auth.captcha_wrong": "Incorrect captcha",
    "auth.bad_credentials": "Incorrect username or password",
    "auth.login_prompt": "Enter username and password",
    "auth.placeholder_username": "Username",
    "auth.placeholder_password": "Password",
    "auth.placeholder_captcha": "Result",
    "auth.profile_update_failed": "Update failed",
    "auth.logout_confirm": "Sign out this user?",
    "auth.profile_confirm_title": "Confirm changes?",

    "dialog.smart_title": "Notice",

    "undo.confirm": "Undo the last change?",
    "undo.cancelled": "Undo cancelled.",
    "undo.last_op_prefix": "Last operation: ",
    "undo.last_op_none": "Last operation: none",
    "undo.fail_no_backup": "Undo failed: backup missing",
    "undo.fail_corrupt": "Undo failed: backup corrupted",
    "undo.fail_no_items": "Undo failed: backup has no items",
    "undo.fail_db": "Undo failed: could not restore database",
    "undo.ok": "Last operation undone",
    "undo.none_or_expired": "Nothing to undo (or it expired)",
    "undo.too_old": "Undo failed: last change is older than 10 minutes",

    "card.load_edit_failed": "Failed to load editor",
    "card.load_detail_failed": "Failed to load details",
    "card.part_unknown": "Unknown part",
    "card.forbidden_view": "View not allowed",
    "card.forbidden_edit": "Edit not allowed",
    "card.detail_saved": "Details saved",

    "gallery.delete_confirm": "Delete this image?",
    "gallery.no_file": "No image selected",
    "gallery.forbidden_item": "Not allowed to view this item",
    "gallery.upload_failed": "Upload failed",
    "gallery.read_failed": "Cannot read image",
    "gallery.compress_too_large": "Could not compress below 0.2MB; try a smaller image",
    "gallery.file_missing": "No file selected",
    "gallery.bad_type": "Only JPG, PNG, GIF, WebP are supported",
    "gallery.file_empty": "File is empty",
    "gallery.file_too_big": "Each image must be under 15MB",
    "gallery.compress_failed": "Image compression failed",
    "gallery.image_empty": "Image is empty",

    "backup.pick_person": "Choose who is making the backup (Jin or Me)",
    "backup.saved": "Online backup saved (by {label})",
    "backup.pick_file": "Choose a backup .txt file first",
    "backup.bad_format": "Backup file could not be parsed",
    "backup.missing_items": "Backup file has no items list",
    "backup.import_ok": "Import done: {imported} added, {skipped} skipped as duplicates",
    "backup.restore_math_fail": "Multiplication check failed; restore cancelled",
    "backup.export_confirm": "Export a backup?",
    "backup.restore_confirm": "Restore this backup?",
    "backup.restore_confirm_named": "Restore backup “{person} · {date}”? Current data will be backed up first.",
    "backup.not_found": "Backup missing or invalid filename",
    "backup.restored": "Restored backup {name}",

    "cmd.need_unlock_hint": "Solve the sum and enter the phrase to unlock Confirm",
    "cmd.changed": "Command changed; click Run again",
    "cmd.math_wrong": "Incorrect sum",
    "cmd.phrase_wrong": "Incorrect phrase",
    "cmd.unlock_ok": "Verified — you can confirm execution",
    "cmd.need_verify_first": "Complete verification first",
    "cmd.bad_step": "Invalid step",
    "cmd.preview_prefix": "Preview: {preview}",

    "item.created": "Created item {system_id} ({where})",
    "item.where_onway": "on the way",
    "item.where_stocked": "in stock",
    "batch.token_invalid": "Batch submit expired or duplicated; refresh and try again",
    "batch.bad_json": "Invalid batch data",
    "batch.empty": "No batch items to submit",
    "batch.row_bad_format": "Row {idx}: bad format",
    "batch.row_need_name": "Row {idx}: name required",
    "batch.row_bad_owner": "Row {idx}: invalid owner (use Jin/j/J or Me/L/l)",
    "batch.created": "Created {count} items ({where})",
    "batch.need_one_line": "Enter at least one line",
    "batch.format_hint": "One item per line, fields separated by //: user code//name//description//owner (Jin/Me, optional). Name alone is OK.",
    "batch.placeholder": "e.g. A01//pen//blue//Me",
    "item.moved_recycle": "Item {system_id} moved to recycle bin",

    "recycle.to_luxury": "Item {system_id} moved to luxury recycle bin",
    "recycle.clear_confirm_hint": "Type “{phrase}” to confirm clearing",
    "recycle.cleared": "Permanently deleted {count} items from luxury recycle bin",

    "observe.no_next": "No next step for this status",
    "observe.need_unsuspend": "Item is suspended; unsuspend first",
    "observe.no_undo": "No next-step undo for this row",
    "observe.undo_bad": "Invalid undo data",
    "observe.undone": "Undone",
    "observe.expand_failed": "Failed to expand",
    "observe.undo_failed": "Undo failed",
    "observe.save_failed": "Save failed",
    "onway.delete_failed": "Delete failed",

    "todo.need_content": "Enter todo text",
    "todo.need_owner": "Choose Me’s or Jin’s todo",
    "todo.added": "Added {owner_label}",
    "todo.marked_done": "Marked done",
    "todo.reopened": "Reopened",
    "todo.deleted": "Todo deleted",

    "qg.forbidden": "No permission for quick gallery import",
    "qg.forbidden_api": "Permission denied",
    "qg.need_user_code": "Enter a user code",
    "qg.no_pending": "No images waiting to tag",
    "qg.pick_images": "Select images first",
    "qg.need_system_id": "Missing item id",
    "qg.item_missing": "Item not found",
    "qg.no_images": "No images",
    "qg.nothing_to_confirm": "Nothing to confirm",
    "qg.done": "Done",

    "agent.run_failed": "Agent failed",
    "agent.math_wrong": "Incorrect multiplication result",

    "export.title": "Yellow items",
    "export.empty": "(No yellow items)",
    "export.load_failed": "Failed to load",

    "action.already_stocked": "Already in stock",
    "action.stocked_ok": "Stocked in",
    "action.already_onway": "Already on the way",
    "action.returned_onway": "Returned to on the way",
    "action.bad_handling": "Invalid handling method",
    "action.handling_set": "Handling set to “{label}”",
    "action.need_me_list": "Handling is not “list by Me”",
    "action.repair_block_price": "Cannot set price while in repair",
    "action.need_price": "Enter a valid price",
    "action.price_saved": "Price saved",
    "action.repair_block_photo": "Cannot mark photo while in repair",
    "action.already_photo": "Photo already marked",
    "action.need_price_first": "Set price first",
    "action.photo_ok": "Photo marked",
    "action.repair_block_list": "Cannot list while in repair",
    "action.already_listed": "Already listed",
    "action.listed_ok": "Listed",
    "action.cannot_sell": "Cannot mark sold in this status",
    "action.already_sold": "Already sold",
    "action.sold_ok": "Sold",
    "action.cannot_ship": "Cannot ship in this status",
    "action.shipped_ok": "Shipped",
    "action.cannot_deal": "Cannot close deal in this status",
    "action.already_deal": "Deal already closed",
    "action.deal_ok": "Deal closed",
    "action.cannot_handoff": "This handling cannot be handed off",
    "action.repair_block_handoff": "Cannot hand off while in repair",
    "action.already_processed": "Already fully processed",
    "action.handed_off": "Handed to {label}",
    "action.complete_no_repair": "Completed items cannot be marked for repair",
    "action.need_repair_person": "Enter repair person",
    "action.need_repair_ok": "Marked as needs repair",
    "action.complete_no_repair2": "Completed items cannot go to repair",
    "action.cannot_send_repair": "Cannot send to repair in this status",
    "action.sent_repair": "Sent to repair",
    "action.cannot_finish_repair": "Cannot finish repair in this status",
    "action.repair_done": "Repair done",
    "action.complete_no_suspend": "Completed items cannot be suspended",
    "action.already_suspended": "Already suspended",
    "action.suspended_ok": "Suspended",
    "action.not_suspended": "Not suspended",
    "action.unsuspend_ok": "Unsuspended",
    "action.reset_ok": "Status reset",
    "action.not_in_recycle": "Not in recycle bin",
    "action.luxury_no_restore": "Cannot restore from luxury recycle bin here",
    "action.restored_recycle": "Restored from recycle bin",
    "action.unknown": "Unknown action",

    "action.luxury_blocked": "Luxury recycle items cannot be changed here",
    "item.in_recycle": "Item is in recycle bin; restore it first",
    "auth.save_account": "Save account info",
    "todo.delete_confirm": "Delete this todo?",
    "qg.check_images": "Select images first",
    "batch.row_bad_owner_js": "Row {lineNo}: invalid owner “{ownerRaw}”",
    "common.load_failed": "Failed to load",
    "common.delete_failed": "Delete failed",
}


def catalog_for(locale: str) -> dict[str, str]:
    if locale == "en":
        return EN
    return ZH
