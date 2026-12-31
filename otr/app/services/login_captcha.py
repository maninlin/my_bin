"""登录算术验证码：一位数 plus/minus 一位数，Pillow 绘制（数字扭曲 + 干扰线）。"""

from __future__ import annotations

import io
import math
import random
from secrets import randbelow

from flask import session
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SESSION_KEY = "login_captcha_answer"
SESSION_EXPR = "login_captcha_expr"


def _load_font(size: int = 36) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def issue_captcha() -> tuple[int, int, int, str]:
    """生成新验证码，写入 session，返回 (a, b, answer, op)。

    - A、B 均为 1–9（不含 0）
    - op 为 plus 或 minus
    - minus 时保证 a > b，结果为正且不为 0
    """
    op = "plus" if randbelow(2) == 0 else "minus"
    if op == "plus":
        a = 1 + randbelow(9)  # 1..9
        b = 1 + randbelow(9)  # 1..9
        answer = a + b
    else:
        # a、b ∈ 1..9 且 a > b → 结果 1..8
        a = 2 + randbelow(8)  # 2..9（至少比 1 大）
        b = 1 + randbelow(a - 1)  # 1..a-1
        answer = a - b
    session[SESSION_KEY] = answer
    session[SESSION_EXPR] = f"{a}{op}{b}"
    session.modified = True
    return a, b, answer, op


def verify_captcha(raw: str | None) -> bool:
    expected = session.pop(SESSION_KEY, None)
    session.pop(SESSION_EXPR, None)
    session.modified = True
    if expected is None:
        return False
    text = (raw or "").strip()
    if not text.isdigit():
        return False
    try:
        return int(text) == int(expected)
    except (TypeError, ValueError):
        return False


def _wave_distort(src: Image.Image) -> Image.Image:
    """对 RGBA 图做水平/垂直正弦扭曲。"""
    w, h = src.size
    amp_x = random.uniform(2.0, 5.0)
    amp_y = random.uniform(1.0, 3.0)
    period_x = random.uniform(8.0, 16.0)
    period_y = random.uniform(10.0, 20.0)
    phase = random.uniform(0, math.pi * 2)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    src_px = src.load()
    out_px = out.load()
    for y in range(h):
        for x in range(w):
            sx = int(x + amp_x * math.sin(y / period_x + phase))
            sy = int(y + amp_y * math.sin(x / period_y + phase * 0.7))
            if 0 <= sx < w and 0 <= sy < h:
                out_px[x, y] = src_px[sx, sy]
    return out


def _distort_glyph(char: str, font: ImageFont.ImageFont, fill: tuple[int, int, int]) -> Image.Image:
    """单个字符：旋转 + 仿射剪切 + 波浪扭曲。"""
    pad = 10
    tmp = Image.new("RGBA", (64, 72), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tmp)
    draw.text((pad, pad), char, font=font, fill=fill + (255,))

    angle = random.uniform(-30, 30)
    tmp = tmp.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

    shear = random.uniform(-0.22, 0.22)
    tmp = tmp.transform(
        tmp.size,
        Image.Transform.AFFINE,
        (1, shear, random.uniform(-2, 2), random.uniform(-0.1, 0.1), 1, random.uniform(-2, 2)),
        resample=Image.Resampling.BICUBIC,
    )
    tmp = _wave_distort(tmp)
    return tmp


def _parse_expr(expr: str) -> tuple[int, int, str] | None:
    text = (expr or "").strip()
    op = None
    for name in ("plus", "minus", "add"):
        if name in text:
            left, right = text.split(name, 1)
            op = "plus" if name in ("plus", "add") else "minus"
            break
    else:
        if "+" in text:
            left, right = text.split("+", 1)
            op = "plus"
        elif "-" in text:
            left, right = text.split("-", 1)
            op = "minus"
        else:
            return None
    try:
        return int(left), int(right), op
    except ValueError:
        return None


def render_captcha_png(
    a: int | None = None,
    b: int | None = None,
    op: str | None = None,
) -> bytes:
    """绘制「a plus/minus b」验证码图；画布宽度按内容裁切。"""
    if a is None or b is None or op not in ("plus", "minus"):
        parsed = _parse_expr(session.get(SESSION_EXPR) or "")
        if parsed:
            a, b, op = parsed
        else:
            a, b, _, op = issue_captcha()

    height = 56
    pad_x = 8
    digit_font = _load_font(34)
    letter_font = _load_font(22)
    op_letters = list(op)  # plus / minus
    parts: list[tuple[str, ImageFont.ImageFont]] = [(str(a), digit_font)]
    parts.extend((ch, letter_font) for ch in op_letters)
    parts.append((str(b), digit_font))

    digit_color = (random.randint(20, 90), random.randint(20, 90), random.randint(90, 160))
    letter_color = (random.randint(60, 120), random.randint(40, 100), random.randint(40, 100))
    colors = [digit_color] + [letter_color] * len(op_letters) + [
        (random.randint(20, 90), random.randint(20, 90), random.randint(90, 160))
    ]

    # 先生成全部字形，再按实际宽度建画布
    glyphs: list[tuple[Image.Image, int]] = []
    content_w = 0
    for i, ((ch, font), color) in enumerate(zip(parts, colors)):
        glyph = _distort_glyph(ch, font, color)
        bbox = glyph.getbbox()
        if bbox:
            glyph = glyph.crop(bbox)
        gap = random.randint(1, 3) if ch.isalpha() else random.randint(3, 7)
        if i == len(parts) - 1:
            gap = 0
        glyphs.append((glyph, gap))
        content_w += glyph.size[0] + gap

    width = max(content_w + pad_x * 2, 80)
    bg = (
        random.randint(230, 248),
        random.randint(230, 248),
        random.randint(230, 248),
    )
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    for _ in range(max(80, width)):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)
        draw.point(
            (x, y),
            fill=(
                random.randint(140, 210),
                random.randint(140, 210),
                random.randint(140, 210),
            ),
        )

    for _ in range(random.randint(4, 7)):
        color = (
            random.randint(80, 180),
            random.randint(80, 180),
            random.randint(80, 180),
        )
        draw.line(
            [
                (random.randint(0, width), random.randint(0, height)),
                (random.randint(0, width), random.randint(0, height)),
                (random.randint(0, width), random.randint(0, height)),
            ],
            fill=color,
            width=random.randint(1, 2),
        )

    x_cursor = pad_x
    for glyph, gap in glyphs:
        gy = max(2, (height - glyph.size[1]) // 2 + random.randint(-3, 3))
        img.paste(glyph, (x_cursor, gy), glyph)
        x_cursor += glyph.size[0] + gap

    draw = ImageDraw.Draw(img)
    for _ in range(random.randint(2, 4)):
        color = (
            random.randint(100, 190),
            random.randint(100, 190),
            random.randint(100, 190),
        )
        draw.line(
            [
                (random.randint(0, max(1, width // 3)), random.randint(0, height)),
                (random.randint(width // 2, width), random.randint(0, height)),
            ],
            fill=color,
            width=1,
        )

    img = img.filter(ImageFilter.SMOOTH)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
