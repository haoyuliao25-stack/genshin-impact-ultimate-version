"""
visual_assets.py
================
整合 `pixel_sprites.py` 16-bit Pixel Art 精靈圖與 Canvas 圖塊地圖引擎：
- 星空背景 + 參考《原神》標誌設計的流金星翼橫向主視覺封面
- 40 位角色 + 派蒙專屬「像素風精靈頭像卡」（支援已獲得全彩亮起 / 未獲得暗化剪影）
- 優化 4 類武器外觀與 5 部位聖遺物專屬圖示
- 5 大地區「16-bit 像素風格第三人稱 WASD 探索地圖」，玩家、聊天 NPC、輔助 NPC、怪物與魔王皆以像素精靈登場
"""

from __future__ import annotations

import math
import random
import tkinter as tk
from typing import Any, Callable, Dict, List, Optional, Tuple

from pixel_sprites import SPRITE_CACHE


ELEMENT_PALETTES: Dict[str, Dict[str, str]] = {
    "火": {"main": "#EF5350", "light": "#FFAB91", "dark": "#3A1314", "mid": "#7A1F1F", "glow": "#FF7043"},
    "水": {"main": "#29B6F6", "light": "#81D4FA", "dark": "#0C2136", "mid": "#14436B", "glow": "#4FC3F7"},
    "風": {"main": "#26A69A", "light": "#80CBC4", "dark": "#0D2824", "mid": "#165249", "glow": "#4DB6AC"},
    "雷": {"main": "#AB47BC", "light": "#E1BEE7", "dark": "#231033", "mid": "#4A1C6B", "glow": "#BA68C8"},
    "草": {"main": "#66BB6A", "light": "#C8E6C9", "dark": "#112915", "mid": "#215429", "glow": "#81C784"},
    "冰": {"main": "#4DD0E1", "light": "#B2EBF2", "dark": "#0F2936", "mid": "#19536B", "glow": "#80DEEA"},
    "岩": {"main": "#FFA726", "light": "#FFE082", "dark": "#2D1E08", "mid": "#6B4712", "glow": "#FFB74D"},
    "物理": {"main": "#90A4AE", "light": "#CFD8DC", "dark": "#1E252A", "mid": "#37474F", "glow": "#B0BEC5"},
}

RARITY_COLORS: Dict[int, Dict[str, str]] = {
    1: {"bg": "#E9F0F8", "border": "#7A8CA8", "accent": "#334155", "glow": "#94A3B8"},
    2: {"bg": "#E9F0F8", "border": "#7A8CA8", "accent": "#334155", "glow": "#94A3B8"},
    3: {"bg": "#DCF0FF", "border": "#0284C7", "accent": "#0369A1", "glow": "#38BDF8"},
    4: {"bg": "#F1E8FF", "border": "#9333EA", "accent": "#6B21A8", "glow": "#C084FC"},
    5: {"bg": "#FFF6DB", "border": "#D97706", "accent": "#B45309", "glow": "#F59E0B"},
}

ARTIFACT_SET_PALETTES: Dict[str, Dict[str, str]] = {
    "gladiator": {"bg": "#FDECE8", "main": "#F59E0B", "accent": "#B91C1C", "border": "#DC2626"},
    "crimson_witch": {"bg": "#FDE4E4", "main": "#EF4444", "accent": "#991B1B", "border": "#EA580C"},
    "viridescent": {"bg": "#E2F7F0", "main": "#10B981", "accent": "#047857", "border": "#059669"},
    "emblem": {"bg": "#EFE6FF", "main": "#A855F7", "accent": "#6B21A8", "border": "#9333EA"},
    "golden_troupe": {"bg": "#E3F2FD", "main": "#38BDF8", "accent": "#0369A1", "border": "#D97706"},
}


def _draw_celestia_sky(
    canvas: tk.Canvas,
    w: float,
    h: float,
    with_pillars: bool = True,
    with_floor: bool = False,
    with_gate: bool = False,
) -> None:
    """繪製附圖風格「天空島（Celestia）」淡藍天幕、像素白雲、遠景石柱與象牙大理石地台。"""
    bands = ["#A4C0FF", "#B4CDFF", "#C6DBFF", "#D9E8FF", "#EBF3FF"]
    bh = h / len(bands)
    for i, col in enumerate(bands):
        canvas.create_rectangle(0, i * bh, w, (i + 1) * bh + 1, fill=col, outline="")

    # 遠景淡藍灰天空石柱（參考附圖背景左右石柱）
    if with_pillars:
        for rx, rw, ry_top in [(0.10, 0.08, 0.24), (0.21, 0.06, 0.42), (0.74, 0.09, 0.10), (0.88, 0.07, 0.34)]:
            px0, px1 = rx * w, (rx + rw) * w
            canvas.create_rectangle(px0, ry_top * h, px1, h, fill="#CBE0FA", outline="#B5CEF2", width=1)
            canvas.create_rectangle(px0 - 4, ry_top * h, px1 + 4, ry_top * h + 6, fill="#DCEBFF", outline="")

    # 像素白雲
    for cx_r, cy_r, cw_r in [(0.18, 0.16, 0.16), (0.82, 0.18, 0.15), (0.55, 0.22, 0.11)]:
        cx, cy, cw = cx_r * w, cy_r * h, cw_r * w
        canvas.create_rectangle(cx - cw, cy, cx + cw, cy + 10, fill="#FFFFFF", outline="")
        canvas.create_rectangle(cx - cw * 0.6, cy - 6, cx + cw * 0.5, cy + 4, fill="#FFFFFF", outline="")

    # 天空島雕花石門剪影（參考附圖中央巨門）
    if with_gate:
        gx, gw = w * 0.5, min(w * 0.42, 110)
        gy_top, gy_bot = h * 0.16, h * 0.78
        canvas.create_polygon(
            gx - gw * 0.5, gy_bot, gx - gw * 0.5, gy_top + 16,
            gx, gy_top, gx + gw * 0.5, gy_top + 16, gx + gw * 0.5, gy_bot,
            fill="#F3F7F6", outline="#8CA3A0", width=2,
        )
        canvas.create_rectangle(gx - gw * 0.32, gy_top + 22, gx + gw * 0.32, gy_bot, fill="#CFDDD9", outline="#9BB1AE", width=1)
        canvas.create_line(gx, gy_top + 28, gx, gy_bot - 6, fill="#F5F9F8", width=2)
        canvas.create_oval(gx - 8, gy_top + 42, gx + 8, gy_top + 58, outline="#F5F9F8", width=2)

    # 象牙白大理石石橋地台
    if with_floor:
        fy = h * 0.72
        canvas.create_polygon(
            0, h, w * 0.08, fy, w * 0.92, fy, w, h,
            fill="#EBF3F0", outline="#8CA3A0", width=2,
        )
        canvas.create_line(0, fy + 8, w, fy + 8, fill="#CFDDD9", width=1)
        for sx in (0.28, 0.42, 0.58, 0.72):
            canvas.create_line(sx * w, fy, (sx + (sx - 0.5) * 0.25) * w, h, fill="#C5D4D0", width=1)


def draw_primogem_star(
    canvas: tk.Canvas, cx: float, cy: float, r: float, fill: str, outline: str = ""
) -> None:
    """繪製四角原石星芒。"""
    pts = [
        cx, cy - r, cx + r * 0.25, cy - r * 0.25, cx + r, cy, cx + r * 0.25, cy + r * 0.25,
        cx, cy + r, cx - r * 0.25, cy + r * 0.25, cx - r, cy, cx - r * 0.25, cy - r * 0.25,
    ]
    canvas.create_polygon(pts, fill=fill, outline=outline or fill, width=1)


def draw_element_symbol(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    element: str,
    radius: float = 10.0,
    with_badge: bool = True,
    badge_bg: Optional[str] = None,
    symbol_color: Optional[str] = None,
    badge_outline: str = "#FFFFFF",
) -> None:
    """
    以《原神》七大元素圖騰符號繪製向量徽章（取代單純的中文元素文字）：
    - 火：烈焰火徽　- 水：波紋水滴　- 風：雙翼旋風　- 雷：三瓣雷紋
    - 草：新芽心葉　- 冰：六角霜星　- 岩：稜柱磐岩　- 物理：菱形星芒
    """
    pal = ELEMENT_PALETTES.get(element, ELEMENT_PALETTES["物理"])
    if with_badge:
        bg = badge_bg or pal["main"]
        canvas.create_oval(
            cx - radius, cy - radius, cx + radius, cy + radius,
            fill=bg, outline=badge_outline, width=max(1, round(radius * 0.12)),
        )
        fg = symbol_color or "#FFFFFF"
        s = radius * 0.68
    else:
        fg = symbol_color or pal["main"]
        s = radius * 0.85

    lw = max(1.2, s * 0.22)

    if element == "火":
        # 原神火元素：頂尖左卷的烈焰造型 + 內焰鏤空感
        flame = [
            cx + s * 0.05, cy - s * 0.98,
            cx + s * 0.58, cy - s * 0.28,
            cx + s * 0.72, cy + s * 0.35,
            cx + s * 0.32, cy + s * 0.86,
            cx - s * 0.22, cy + s * 0.88,
            cx - s * 0.68, cy + s * 0.36,
            cx - s * 0.52, cy - s * 0.30,
            cx - s * 0.16, cy - s * 0.08,
            cx - s * 0.24, cy - s * 0.58,
        ]
        canvas.create_polygon(flame, fill=fg, outline=fg, smooth=True)
        core_col = (badge_bg or pal["main"]) if with_badge else pal["dark"]
        canvas.create_oval(cx - s * 0.24, cy + s * 0.05, cx + s * 0.24, cy + s * 0.56, fill=core_col, outline="")
    elif element == "水":
        # 原神水元素：中央水滴與左右環抱水波雙翼
        drop = [
            cx, cy - s * 0.92,
            cx + s * 0.34, cy - s * 0.10,
            cx + s * 0.28, cy + s * 0.42,
            cx, cy + s * 0.58,
            cx - s * 0.28, cy + s * 0.42,
            cx - s * 0.34, cy - s * 0.10,
        ]
        canvas.create_polygon(drop, fill=fg, outline=fg, smooth=True)
        canvas.create_arc(
            cx - s * 0.88, cy - s * 0.52, cx + s * 0.88, cy + s * 0.92,
            start=195, extent=150, style=tk.ARC, outline=fg, width=lw,
        )
        canvas.create_line(cx - s * 0.55, cy + s * 0.78, cx + s * 0.55, cy + s * 0.78, fill=fg, width=max(1.0, lw * 0.75))
    elif element == "風":
        # 原神風元素：三葉翼冠＋捲曲風尾
        for ang_deg, scale in [(-90, 0.95), (-25, 0.85), (-155, 0.85)]:
            rad = math.radians(ang_deg)
            tx = cx + s * scale * math.cos(rad)
            ty = cy + s * scale * math.sin(rad) - s * 0.08
            px = cx + s * 0.26 * math.cos(rad + 1.1)
            py = cy + s * 0.26 * math.sin(rad + 1.1)
            qx = cx + s * 0.26 * math.cos(rad - 1.1)
            qy = cy + s * 0.26 * math.sin(rad - 1.1)
            canvas.create_polygon(cx, cy - s * 0.05, px, py, tx, ty, qx, qy, fill=fg, outline=fg)
        canvas.create_arc(
            cx - s * 0.62, cy - s * 0.10, cx + s * 0.62, cy + s * 0.86,
            start=200, extent=140, style=tk.ARC, outline=fg, width=lw,
        )
        canvas.create_oval(cx - s * 0.18, cy - s * 0.20, cx + s * 0.18, cy + s * 0.16, fill=fg, outline="")
    elif element == "雷":
        # 原神雷元素：環形雷輪＋斜劈雷電勾玉
        canvas.create_oval(
            cx - s * 0.78, cy - s * 0.78, cx + s * 0.78, cy + s * 0.78,
            outline=fg, width=lw,
        )
        bolt = [
            cx + s * 0.18, cy - s * 0.88,
            cx - s * 0.42, cy + s * 0.08,
            cx + s * 0.06, cy + s * 0.08,
            cx - s * 0.22, cy + s * 0.88,
            cx + s * 0.45, cy - s * 0.10,
            cx - s * 0.04, cy - s * 0.10,
        ]
        canvas.create_polygon(bolt, fill=fg, outline=fg)
    elif element == "草":
        # 原神草元素：愛心型芽冠＋對稱螺旋葉片
        heart = [
            cx, cy + s * 0.82,
            cx - s * 0.78, cy + s * 0.05,
            cx - s * 0.62, cy - s * 0.64,
            cx, cy - s * 0.30,
            cx + s * 0.62, cy - s * 0.64,
            cx + s * 0.78, cy + s * 0.05,
        ]
        canvas.create_polygon(heart, fill=fg, outline=fg, smooth=True)
        core_col = (badge_bg or pal["main"]) if with_badge else pal["dark"]
        canvas.create_line(cx, cy - s * 0.25, cx, cy + s * 0.68, fill=core_col, width=max(1.2, lw * 0.8))
        canvas.create_polygon(cx, cy - s * 0.96, cx + s * 0.22, cy - s * 0.56, cx, cy - s * 0.36, cx - s * 0.22, cy - s * 0.56, fill=fg, outline="")
    elif element == "冰":
        # 原神冰元素：六角菱晶冰花
        for deg in range(0, 360, 60):
            rad = math.radians(deg - 90)
            ex = cx + s * 0.92 * math.cos(rad)
            ey = cy + s * 0.92 * math.sin(rad)
            canvas.create_line(cx, cy, ex, ey, fill=fg, width=lw)
            bx = cx + s * 0.52 * math.cos(rad)
            by = cy + s * 0.52 * math.sin(rad)
            for off in (-0.6, 0.6):
                canvas.create_line(
                    bx, by,
                    bx + s * 0.26 * math.cos(rad + off),
                    by + s * 0.26 * math.sin(rad + off),
                    fill=fg, width=max(1.0, lw * 0.72),
                )
        canvas.create_polygon(
            cx, cy - s * 0.36, cx + s * 0.32, cy, cx, cy + s * 0.36, cx - s * 0.32, cy,
            fill=fg, outline="",
        )
    elif element == "岩":
        # 原神岩元素：四角菱柱盾徽＋兩側方翼
        canvas.create_polygon(
            cx, cy - s * 0.92,
            cx + s * 0.62, cy - s * 0.16,
            cx + s * 0.45, cy + s * 0.62,
            cx, cy + s * 0.92,
            cx - s * 0.45, cy + s * 0.62,
            cx - s * 0.62, cy - s * 0.16,
            fill=fg, outline=fg,
        )
        core_col = (badge_bg or pal["main"]) if with_badge else pal["dark"]
        canvas.create_polygon(
            cx, cy - s * 0.46, cx + s * 0.26, cy, cx, cy + s * 0.46, cx - s * 0.26, cy,
            fill=core_col, outline="",
        )
        canvas.create_polygon(cx, cy - s * 0.22, cx + s * 0.12, cy, cx, cy + s * 0.22, cx - s * 0.12, cy, fill=fg, outline="")
    else:
        draw_primogem_star(canvas, cx, cy, s * 0.88, fg, fg)


def draw_cover_art(
    canvas: tk.Canvas, width: int = 960, height: int = 250, phase: int = 0
) -> None:
    """繪製星空背景與參考《原神》標誌風格的流金星翼橫向主視覺。"""
    canvas.delete("all")
    steps = 38
    for i in range(steps):
        t = i / max(1, steps - 1)
        r = int(4 + 13 * t)
        g = int(7 + 23 * t)
        b = int(20 + 58 * t)
        color = f"#{r:02x}{g:02x}{b:02x}"
        y0 = int(height * i / steps)
        y1 = int(height * (i + 1) / steps) + 1
        canvas.create_rectangle(0, y0, width, y1, fill=color, outline="")

    rng = random.Random(20261207)
    for idx in range(115):
        sx = rng.randint(10, width - 10)
        sy = rng.randint(8, height - 24)
        band_y = height * 0.78 - sx * 0.35
        dist = abs(sy - band_y)
        base_size = 1.1 if dist > 75 else rng.choice([1.4, 1.9, 2.5])
        twinkle = (idx + phase) % 6
        if twinkle == 0:
            col, rad = "#FFFDE7", base_size + 1.1
        elif twinkle in (1, 2):
            col, rad = "#BAE6FD", base_size
        elif twinkle == 3:
            col, rad = "#FDE68A", base_size
        else:
            col, rad = "#64748B", max(0.9, base_size - 0.3)
        canvas.create_oval(sx - rad, sy - rad, sx + rad, sy + rad, fill=col, outline="")

    for px, ph in [(90, 95), (145, 70), (width - 145, 75), (width - 90, 100)]:
        canvas.create_polygon(
            px - 16, height, px - 10, height - ph, px + 10, height - ph, px + 16, height,
            fill="#1D335B", outline="#9DB8E6", width=1,
        )
    # 底部融入天空島象牙大理石雲階輪廓
    canvas.create_polygon(
        0, height, 0, height - 24, width * 0.22, height - 52, width * 0.42, height - 30,
        width * 0.58, height - 56, width * 0.78, height - 28, width, height - 48, width, height,
        fill="#14284B", outline="#A5C0ED", width=1,
    )
    canvas.create_rectangle(width * 0.28, height - 18, width * 0.72, height, fill="#DCE8F8", outline="#9AB4E0", width=1)
    canvas.create_line(width * 0.80, 22, width * 0.67, 68, fill="#BAE6FD", width=2)
    draw_primogem_star(canvas, width * 0.67, 68, 4.5, "#FFFFFF")

    cx, cy = width / 2, height * 0.45
    canvas.create_oval(cx - 210, cy - 82, cx + 210, cy + 82, outline="#24406E", width=1, dash=(4, 4))
    canvas.create_arc(cx - 255, cy - 72, cx + 255, cy + 72, start=145, extent=70, style=tk.ARC, outline="#D4AF37", width=2)
    canvas.create_arc(cx - 255, cy - 72, cx + 255, cy + 72, start=325, extent=70, style=tk.ARC, outline="#D4AF37", width=2)

    for side in (-1, 1):
        canvas.create_polygon(
            cx + side * 125, cy - 6, cx + side * 265, cy - 22,
            cx + side * 218, cy - 2, cx + side * 248, cy + 12, cx + side * 125, cy + 8,
            fill="#172A4D", outline="#D4AF37", width=1.5,
        )
        draw_primogem_star(canvas, cx + side * 276, cy - 6, 7, "#FFD54F", "#FFF8E1")

    canvas.create_polygon(
        cx, cy - 88, cx + 28, cy - 52, cx, cy - 42, cx - 28, cy - 52,
        fill="#1E3A5F", outline="#FFD54F", width=1.5,
    )
    draw_primogem_star(canvas, cx, cy - 62, 11, "#FFF8E1", "#FFD54F")

    logo_font = ("Georgia", 34, "bold")
    for dx, dy in [(-3, 2), (3, 2), (0, 4), (-2, -2), (2, -2)]:
        canvas.create_text(cx + dx, cy - 4 + dy, text="GENSHIN IMPACT", font=logo_font, fill="#1E293B")
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        canvas.create_text(cx + dx, cy - 4 + dy, text="GENSHIN IMPACT", font=logo_font, fill="#D4AF37")
    canvas.create_text(cx, cy - 4, text="GENSHIN IMPACT", font=logo_font, fill="#FFFDF5")

    draw_primogem_star(canvas, cx - 188, cy - 22, 6, "#FFE082")
    draw_primogem_star(canvas, cx + 190, cy + 12, 6, "#FFE082")

    bar_y = cy + 52
    canvas.create_polygon(
        cx - 175, bar_y, cx - 155, bar_y - 11, cx + 155, bar_y - 11, cx + 175, bar_y,
        cx + 155, bar_y + 11, cx - 155, bar_y + 11,
        fill="#0F1C36", outline="#D4AF37", width=1.5,
    )
    canvas.create_text(cx, bar_y, text="原 神  •  提瓦特奇幻冒險 RPG", fill="#FDE68A", font=("Microsoft JhengHei UI", 10, "bold"))


def draw_character_portrait(
    canvas: tk.Canvas,
    char_data: Dict[str, Any],
    size: int = 88,
    unlocked: bool = True,
) -> None:
    """使用 40×40 高精細半身像素頭像搭配天空島象牙石框與元素符號徽章繪製角色頭像卡。"""
    canvas.delete("all")
    elem = char_data.get("element", "風")
    pal = ELEMENT_PALETTES.get(elem, ELEMENT_PALETTES["風"])
    rarity = int(char_data.get("rarity", 5))

    border_col = ("#D97706" if rarity >= 5 else "#9333EA") if unlocked else "#94A3B8"

    if unlocked:
        _draw_celestia_sky(canvas, size, size, with_pillars=True, with_floor=True, with_gate=False)
    else:
        canvas.create_rectangle(2, 2, size - 2, size - 2, fill="#CBD5E1", outline="#94A3B8", width=2)

    cx, cy = size / 2, size * 0.44
    if unlocked:
        canvas.create_oval(cx - size * 0.36, cy - size * 0.36, cx + size * 0.36, cy + size * 0.36, fill=pal["light"], outline="", stipple="gray25")

    bust_zoom = 2 if size >= 74 else 1
    photo = SPRITE_CACHE.get_bust_portrait_sprite(char_data.get("id", "traveler"), zoom=bust_zoom, unlocked=unlocked)
    img_y = size * 0.47 if bust_zoom == 2 else size * 0.44
    canvas.create_image(cx, img_y, image=photo)

    canvas.create_rectangle(2, 2, size - 2, size - 2, outline=border_col, width=2)
    if unlocked:
        for x0, y0, dx, dy in [(4, 4, 7, 7), (size - 4, 4, -7, 7), (4, size - 16, 7, -7), (size - 4, size - 16, -7, -7)]:
            canvas.create_line(x0, y0, x0 + dx, y0, fill=border_col, width=2)
            canvas.create_line(x0, y0, x0, y0 + dy, fill=border_col, width=2)

    badge_r = max(8, int(size * 0.125))
    draw_element_symbol(
        canvas,
        4 + badge_r,
        4 + badge_r,
        elem,
        radius=badge_r,
        with_badge=True,
        badge_bg=pal["main"] if unlocked else "#64748B",
        symbol_color="#FFFFFF",
    )

    canvas.create_rectangle(3, size - 15, size - 3, size - 3, fill="#EFF5FD" if unlocked else "#94A3B8", outline="")
    canvas.create_text(
        cx, size - 9,
        text=("★" * min(5, rarity)) if unlocked else "🔒 未獲得",
        fill=border_col if unlocked else "#334155",
        font=("Microsoft JhengHei UI", max(7, int(size * 0.092)), "bold"),
    )


def draw_paimon_portrait(canvas: tk.Canvas, size: int = 76) -> None:
    """繪製派蒙專屬全圖滿版頭像（無白邊與底部文字遮擋，僅保留精緻金框）。"""
    canvas.delete("all")
    cx = size / 2
    full_img = SPRITE_CACHE.get_full_bleed_portrait("paimon", size=max(32, size - 4))
    if full_img is not None:
        canvas.create_image(cx, cx, image=full_img)
        canvas.create_rectangle(1, 1, size - 1, size - 1, outline="#D97706", width=2)
    else:
        _draw_celestia_sky(canvas, size, size, with_pillars=True, with_floor=False, with_gate=False)
        bust_zoom = 2 if size >= 74 else 1
        photo = SPRITE_CACHE.get_bust_portrait_sprite("paimon", zoom=bust_zoom, unlocked=True)
        canvas.create_image(cx, cx, image=photo)
        canvas.create_rectangle(2, 2, size - 2, size - 2, outline="#D97706", width=2)


def _draw_card_gradient_frame(
    canvas: tk.Canvas,
    size: int,
    top_col: str,
    bot_col: str,
    border_col: str,
    filigree_col: str,
) -> None:
    """繪製高質感《原神》卡片漸層底板＋四角金色雕花框角。"""
    steps = 8
    for i in range(steps):
        t = i / max(1, steps - 1)
        col = _blend_hex(top_col, bot_col, t)
        y0 = 2 + int((size - 4) * i / steps)
        y1 = 2 + int((size - 4) * (i + 1) / steps) + 1
        canvas.create_rectangle(2, y0, size - 2, y1, fill=col, outline="")
    canvas.create_rectangle(2, 2, size - 2, size - 2, outline=border_col, width=2)
    # 四角精緻 L 形飾邊
    cl = max(4, int(size * 0.13))
    for x0, y0, dx, dy in (
        (4, 4, cl, cl),
        (size - 4, 4, -cl, cl),
        (4, size - 15, cl, -cl),
        (size - 4, size - 15, -cl, -cl),
    ):
        canvas.create_line(x0, y0, x0 + dx, y0, fill=filigree_col, width=1.2)
        canvas.create_line(x0, y0, x0, y0 + dy, fill=filigree_col, width=1.2)


def draw_weapon_icon(
    canvas: tk.Canvas,
    weapon_data: Optional[Dict[str, Any]],
    size: int = 64,
    unlocked: bool = True,
) -> None:
    """高質感《原神》星級武器圖示（漸層光暈卡片、雙色金屬刃面、翼形護手寶石、反曲弓與奧術晶核）。"""
    canvas.delete("all")
    if weapon_data is None:
        _draw_card_gradient_frame(canvas, size, "#F8FAFC", "#E2E8F0", "#94A3B8", "#CBD5E1")
        canvas.create_text(size / 2, size / 2, text="未裝備", fill="#64748B", font=("Microsoft JhengHei UI", 8))
        return

    rarity = int(weapon_data.get("rarity", 1))
    is_boss_drop = weapon_data.get("source") == "boss_drop"
    r_pal = RARITY_COLORS.get(rarity, RARITY_COLORS[1])

    if unlocked:
        if is_boss_drop:
            top_bg, bot_bg = "#0C2D48", "#38BDF8"
            border_col, blade_col, blade_hi, glow_col, hilt_col = "#0284C7", "#E0F2FE", "#FFFFFF", "#7DD3FC", "#F59E0B"
        elif rarity >= 5:
            top_bg, bot_bg = "#78350F", "#FDE68A"
            border_col, blade_col, blade_hi, glow_col, hilt_col = "#D97706", "#FEF3C7", "#FFFFFF", "#FBBF24", "#B45309"
        elif rarity == 4:
            top_bg, bot_bg = "#3B0764", "#E9D5FF"
            border_col, blade_col, blade_hi, glow_col, hilt_col = "#9333EA", "#F3E8FF", "#FFFFFF", "#C084FC", "#F59E0B"
        elif rarity == 3:
            top_bg, bot_bg = "#0C4A6E", "#BAE6FD"
            border_col, blade_col, blade_hi, glow_col, hilt_col = "#0284C7", "#E0F2FE", "#FFFFFF", "#38BDF8", "#0369A1"
        else:
            top_bg, bot_bg = "#334155", "#E2E8F0"
            border_col, blade_col, blade_hi, glow_col, hilt_col = "#64748B", "#F1F5F9", "#FFFFFF", "#CBD5E1", "#78350F"
    else:
        top_bg, bot_bg = "#475569", "#CBD5E1"
        border_col, blade_col, blade_hi, glow_col, hilt_col = "#64748B", "#64748B", "#94A3B8", "#94A3B8", "#334155"

    _draw_card_gradient_frame(canvas, size, top_bg, bot_bg, border_col, glow_col if unlocked else "#94A3B8")
    cx, cy = size / 2, size * 0.43

    if unlocked:
        # 柔和雙層發光星雲背光
        canvas.create_oval(cx - size * 0.34, cy - size * 0.34, cx + size * 0.34, cy + size * 0.34, fill=glow_col, outline="", stipple="gray25")
        canvas.create_oval(cx - size * 0.22, cy - size * 0.22, cx + size * 0.22, cy + size * 0.22, fill="#FFFFFF", outline="", stipple="gray12")
        if rarity >= 4 or is_boss_drop:
            draw_primogem_star(canvas, size * 0.20, size * 0.20, max(3.0, size * 0.07), "#FFFBEB", glow_col)
            draw_primogem_star(canvas, size * 0.80, size * 0.63, max(2.8, size * 0.06), "#FFFBEB", glow_col)

    w_type = weapon_data.get("weapon_type", "單手劍")
    wp_zoom = 2 if size >= 84 else 1
    wp_img = SPRITE_CACHE.get_weapon_sprite(
        weapon_type=w_type,
        rarity=rarity,
        is_boss_drop=is_boss_drop,
        zoom=wp_zoom,
        unlocked=unlocked,
        weapon_id=weapon_data.get("id"),
        target_size=max(36, int(size * 0.74)),
    )
    canvas.create_image(cx, cy, image=wp_img)

    atk_bonus = weapon_data.get("atk_bonus", 0)
    footer_bg = "#0F172A" if unlocked else "#475569"
    footer_fg = "#FEF08A" if (unlocked and (rarity >= 5 or is_boss_drop)) else ("#F8FAFC" if unlocked else "#CBD5E1")
    canvas.create_rectangle(3, size - 14, size - 3, size - 3, fill=footer_bg, outline="")
    canvas.create_text(cx, size - 8.5, text=f"★{rarity} +{atk_bonus}" if unlocked else "🔒 未獲得", fill=footer_fg, font=("Microsoft JhengHei UI", 7, "bold"))


def draw_artifact_icon(
    canvas: tk.Canvas,
    set_id: str,
    slot_name: str,
    size: int = 52,
) -> None:
    """繪製高精細 5 部位聖遺物珠寶圖示（雙層蓮華花瓣、流光羽翼、金框流沙漏、寶石聖杯、皇室理之冠）。"""
    canvas.delete("all")
    pal = ARTIFACT_SET_PALETTES.get(set_id, ARTIFACT_SET_PALETTES["gladiator"])
    top_col = _blend_hex(pal["accent"], "#0F172A", 0.35)
    bot_col = pal["bg"]
    hi_col = _blend_hex(pal["main"], "#FFFFFF", 0.50)
    gold_col = "#FBBF24"
    gold_hi = "#FEF3C7"

    _draw_card_gradient_frame(canvas, size, top_col, bot_col, pal["border"], gold_col)
    cx, cy = size / 2, size * 0.42
    sc = size / 52.0

    # 中央柔和神聖光暈與微星
    canvas.create_oval(cx - 16 * sc, cy - 16 * sc, cx + 16 * sc, cy + 16 * sc, fill=pal["main"], outline="", stipple="gray25")
    canvas.create_oval(cx - 10 * sc, cy - 10 * sc, cx + 10 * sc, cy + 10 * sc, fill="#FFFFFF", outline="", stipple="gray12")

    if slot_name == "生之花":
        # 雙葉底托＋外層 5 瓣＋內層旋轉 5 瓣＋稜面寶石花蕊
        canvas.create_oval(cx - 13 * sc, cy + 3 * sc, cx - 2 * sc, cy + 11 * sc, fill="#15803D", outline="#86EFAC", width=1)
        canvas.create_oval(cx + 2 * sc, cy + 3 * sc, cx + 13 * sc, cy + 11 * sc, fill="#15803D", outline="#86EFAC", width=1)
        for deg in range(0, 360, 72):
            ang = math.radians(deg - 90)
            px, py = cx + 8.5 * sc * math.cos(ang), cy + 8.5 * sc * math.sin(ang)
            canvas.create_oval(px - 5.5 * sc, py - 5.5 * sc, px + 5.5 * sc, py + 5.5 * sc, fill=pal["accent"], outline=gold_col, width=1)
        for deg in range(36, 396, 72):
            ang = math.radians(deg - 90)
            px, py = cx + 6.0 * sc * math.cos(ang), cy + 6.0 * sc * math.sin(ang)
            canvas.create_oval(px - 4.2 * sc, py - 4.2 * sc, px + 4.2 * sc, py + 4.2 * sc, fill=pal["main"], outline=hi_col, width=1)
        canvas.create_oval(cx - 4.5 * sc, cy - 4.5 * sc, cx + 4.5 * sc, cy + 4.5 * sc, fill=gold_col, outline="#FFFFFF", width=1)
        canvas.create_oval(cx - 2.2 * sc, cy - 2.2 * sc, cx + 2.2 * sc, cy + 2.2 * sc, fill="#FFFFFF", outline="")
    elif slot_name == "死之羽":
        # 雙層流線長羽＋羽片紋理＋金羽軸＋尾端寶石扣
        canvas.create_polygon(
            cx - 11 * sc, cy + 11 * sc, cx - 7 * sc, cy - 5 * sc, cx + 2 * sc, cy - 13 * sc,
            cx + 12 * sc, cy - 12 * sc, cx + 9 * sc, cy + 1 * sc, cx - 2 * sc, cy + 9 * sc,
            fill=pal["accent"], outline=gold_col, width=1.2, smooth=True,
        )
        canvas.create_polygon(
            cx - 8 * sc, cy + 8 * sc, cx - 4 * sc, cy - 4 * sc, cx + 4 * sc, cy - 10 * sc,
            cx + 9 * sc, cy - 9 * sc, cx + 5 * sc, cy + 1 * sc,
            fill=pal["main"], outline=hi_col, width=1, smooth=True,
        )
        canvas.create_line(cx - 11 * sc, cy + 12 * sc, cx + 10 * sc, cy - 11 * sc, fill=gold_hi, width=max(1.5, 2.0 * sc))
        canvas.create_oval(cx - 9 * sc, cy + 5 * sc, cx - 3 * sc, cy + 11 * sc, fill=gold_col, outline="#FFFFFF", width=1)
    elif slot_name == "時之沙":
        # 金框雙柱沙漏＋玻璃球膽＋閃耀流沙束
        canvas.create_line(cx - 9 * sc, cy - 11 * sc, cx - 9 * sc, cy + 11 * sc, fill=gold_col, width=max(1.5, 1.8 * sc))
        canvas.create_line(cx + 9 * sc, cy - 11 * sc, cx + 9 * sc, cy + 11 * sc, fill=gold_col, width=max(1.5, 1.8 * sc))
        canvas.create_polygon(
            cx - 8 * sc, cy - 10 * sc, cx + 8 * sc, cy - 10 * sc, cx + 2 * sc, cy,
            cx + 8 * sc, cy + 10 * sc, cx - 8 * sc, cy + 10 * sc, cx - 2 * sc, cy,
            fill="#E0F2FE", outline=pal["accent"], width=1.2,
        )
        # 上下發光金沙＋細流
        canvas.create_polygon(cx - 5.5 * sc, cy - 6 * sc, cx + 5.5 * sc, cy - 6 * sc, cx, cy - 1 * sc, fill=pal["main"], outline="")
        canvas.create_polygon(cx - 6.5 * sc, cy + 9 * sc, cx, cy + 3 * sc, cx + 6.5 * sc, cy + 9 * sc, fill=gold_col, outline="")
        canvas.create_line(cx, cy - 1 * sc, cx, cy + 5 * sc, fill=gold_hi, width=1.2)
        canvas.create_rectangle(cx - 11 * sc, cy - 13 * sc, cx + 11 * sc, cy - 10 * sc, fill=gold_col, outline=pal["border"])
        canvas.create_rectangle(cx - 11 * sc, cy + 10 * sc, cx + 11 * sc, cy + 13 * sc, fill=gold_col, outline=pal["border"])
    elif slot_name == "空之杯":
        # 皇室鑲寶石高腳聖杯＋金飾杯口＋立體反光＋底座
        canvas.create_polygon(
            cx - 11 * sc, cy - 11 * sc, cx + 11 * sc, cy - 11 * sc,
            cx + 8 * sc, cy + 1 * sc, cx + 3 * sc, cy + 4 * sc,
            cx - 3 * sc, cy + 4 * sc, cx - 8 * sc, cy + 1 * sc,
            fill=pal["main"], outline=gold_col, width=1.4,
        )
        canvas.create_polygon(
            cx - 8 * sc, cy - 9 * sc, cx - 3 * sc, cy - 9 * sc, cx - 4 * sc, cy + 1 * sc, cx - 7 * sc, cy - 1 * sc,
            fill=hi_col, outline="",
        )
        canvas.create_rectangle(cx - 12 * sc, cy - 12 * sc, cx + 12 * sc, cy - 9.5 * sc, fill=gold_col, outline=pal["accent"])
        canvas.create_line(cx, cy + 4 * sc, cx, cy + 11 * sc, fill=gold_col, width=max(2.0, 2.8 * sc))
        canvas.create_oval(cx - 3 * sc, cy + 5.5 * sc, cx + 3 * sc, cy + 9 * sc, fill=pal["accent"], outline=gold_hi)
        canvas.create_polygon(cx - 8 * sc, cy + 12 * sc, cx - 4 * sc, cy + 10 * sc, cx + 4 * sc, cy + 10 * sc, cx + 8 * sc, cy + 12 * sc, fill=gold_col, outline=pal["border"])
        draw_primogem_star(canvas, cx, cy - 4 * sc, max(2.8, 3.8 * sc), "#FFFFFF", gold_col)
    else:
        # 理之冠：五峰皇室雕花金冠＋深色絲絨內襯＋中央主寶石與側珠
        canvas.create_polygon(
            cx - 12 * sc, cy + 8 * sc, cx - 10 * sc, cy - 5 * sc, cx - 5 * sc, cy + 1 * sc,
            cx, cy - 12 * sc, cx + 5 * sc, cy + 1 * sc, cx + 10 * sc, cy - 5 * sc, cx + 12 * sc, cy + 8 * sc,
            fill=pal["accent"], outline=gold_col, width=1.4,
        )
        canvas.create_polygon(
            cx - 10 * sc, cy + 7 * sc, cx - 8 * sc, cy - 2 * sc, cx - 4 * sc, cy + 3 * sc,
            cx, cy - 8 * sc, cx + 4 * sc, cy + 3 * sc, cx + 8 * sc, cy - 2 * sc, cx + 10 * sc, cy + 7 * sc,
            fill=pal["main"], outline=hi_col, width=1,
        )
        canvas.create_rectangle(cx - 12 * sc, cy + 5 * sc, cx + 12 * sc, cy + 9 * sc, fill=gold_col, outline=pal["border"])
        for px, py in ((cx - 10 * sc, cy - 5 * sc), (cx, cy - 12 * sc), (cx + 10 * sc, cy - 5 * sc)):
            canvas.create_oval(px - 1.8 * sc, py - 1.8 * sc, px + 1.8 * sc, py + 1.8 * sc, fill=gold_hi, outline=gold_col)
        draw_primogem_star(canvas, cx, cy + 1 * sc, max(2.8, 4.0 * sc), "#FFFFFF", gold_col)

    canvas.create_rectangle(3, size - 13, size - 3, size - 3, fill="#0F172A", outline="")
    canvas.create_text(cx, size - 8, text=slot_name, fill=gold_hi, font=("Microsoft JhengHei UI", 7, "bold"))


def draw_full_body_pixel_showcase(
    canvas: tk.Canvas,
    char_data: Dict[str, Any],
    weapon_data: Optional[Dict[str, Any]],
    active_4pc_set_name: Optional[str] = None,
    width: int = 215,
    height: int = 235,
) -> None:
    """
    在裝備武器／聖遺物畫面顯示「天空島聖殿大型全身像素角色展示台」（參考使用者上傳之天空島像素圖）：
    - 晴朗淡紫藍天幕、像素白雲、遠景石柱與象牙大理石雕花門扉＋石橋地板
    - 若啟動聖遺物 4 件套，旁邊浮現神聖光柱與四角星芒
    - 50×54 高精細全身英雄像素立繪實際持握當前裝備武器（依武器類型與星級變色）
    """
    canvas.delete("all")
    elem = char_data.get("element", "風")
    pal = ELEMENT_PALETTES.get(elem, ELEMENT_PALETTES["風"])
    _draw_celestia_sky(canvas, width, height, with_pillars=True, with_floor=True, with_gate=True)
    canvas.create_rectangle(2, 2, width - 2, height - 2, outline="#93C5FD", width=2)

    cx, cy = width * 0.54, height * 0.45
    # 若有 4 件套效果，繪製左側神聖像素神柱與漂浮星芒
    if active_4pc_set_name:
        px0 = 16
        canvas.create_rectangle(px0, height - 152, px0 + 22, height - 48, fill="#EBF3F0", outline="#D97706", width=2)
        canvas.create_rectangle(px0 + 7, height - 148, px0 + 15, height - 50, fill=pal["main"], outline="")
        canvas.create_polygon(px0 + 3, height - 110, px0 + 11, height - 122, px0 + 19, height - 110, px0 + 11, height - 98, fill="#1E293B", outline="#FBBF24")
        draw_primogem_star(canvas, px0 + 11, height - 160, 6, "#F59E0B")

    # 石橋地面陰影
    canvas.create_oval(cx - 52, height * 0.72 - 6, cx + 52, height * 0.72 + 10, fill="#8CA3A0", outline=pal["main"], width=1)

    # 全身動態持武像素精靈（高精細 84×90，以 2x 縮放呈現 168×180）
    w_type = weapon_data["weapon_type"] if weapon_data else char_data.get("weapon_type", "單手劍")
    w_rarity = int(weapon_data["rarity"]) if weapon_data else 1
    zoom = 2 if height >= 190 else 1
    full_img = SPRITE_CACHE.get_full_body_sprite(
        char_data.get("id", "traveler"),
        weapon_type=w_type,
        rarity=w_rarity,
        zoom=zoom,
    )
    canvas.create_image(cx, height * 0.44, image=full_img)

    # 右上角原神神之眼元素符號徽章（不遮擋左側四件套光柱與中文角色名）
    draw_element_symbol(canvas, width - 19, 19, elem, radius=12, with_badge=True)

    # 底部大理石銘牌：元素圖騰＋角色名稱＋裝備武器
    wp_name = weapon_data["name"] if weapon_data else "未裝備"
    canvas.create_rectangle(3, height - 30, width - 3, height - 3, fill="#F5F9FF", outline="#9AB4E0", width=1)
    draw_element_symbol(canvas, 18, height - 21, elem, radius=6.5, with_badge=True)
    canvas.create_text(width / 2 + 6, height - 21, text=f"{char_data['name']} • {w_type}", fill="#1E293B", font=("Microsoft JhengHei UI", 8, "bold"))
    canvas.create_text(width / 2, height - 9, text=f"持武：{wp_name}", fill="#B45309", font=("Microsoft JhengHei UI", 7, "bold"))


def draw_burst_cutscene_frame(
    canvas: tk.Canvas,
    char_data: Dict[str, Any],
    weapon_type: str,
    weapon_rarity: int,
    frame_idx: int,
    total_frames: int = 36,
) -> None:
    """繪製流暢 30fps《原神》風格元素爆發過場動畫（三次緩動滑入、七元素專屬動態特效、切入橫幅與終結衝擊波）。"""
    canvas.delete("all")
    w = max(620, int(canvas.cget("width")))
    h = max(260, int(canvas.cget("height")))
    elem = char_data.get("element", "風")
    pal = ELEMENT_PALETTES.get(elem, ELEMENT_PALETTES["風"])
    burst = char_data.get("burst", {"name": "元素爆發", "quote": "「元素共鳴！」"})
    t = frame_idx / max(1, total_frames - 1)

    # 三次緩動函式（絲滑不僵硬）
    def _ease_out(p: float) -> float:
        p = max(0.0, min(1.0, p))
        return 1.0 - (1.0 - p) ** 3

    # 1. 多層元素暗夜漸層底幕＋電影上下黑邊（Letterbox）
    bands = 8
    for bi in range(bands):
        bt = bi / max(1, bands - 1)
        col = _blend_hex(pal["dark"], pal["mid"], 0.55 * math.sin(bt * math.pi))
        y0 = int(h * bi / bands)
        y1 = int(h * (bi + 1) / bands) + 1
        canvas.create_rectangle(0, y0, w, y1, fill=col, outline="")

    # 2. 高速斜向動漫速度線（依影格連續無縫流動）
    for idx in range(18):
        speed = 38 + (idx % 4) * 16
        ly = (idx * 19 + frame_idx * 7) % h
        lx0 = ((idx * 97 - frame_idx * speed) % (w + 220)) - 140
        l_len = 110 + (idx % 3) * 55
        l_col = pal["glow"] if idx % 3 == 0 else pal["main"]
        canvas.create_line(lx0, ly, lx0 + l_len, ly - 16, fill=l_col, width=2.4 if idx % 4 == 0 else 1.3)

    # 3. 左側角色舞台：旋轉神之眼魔法陣＋七元素專屬動態 VFX
    cx, cy = w * 0.29, h * 0.50
    enter_p = _ease_out(min(1.0, t / 0.28))
    ring_r = int(26 + 98 * enter_p + 6 * math.sin(frame_idx * 0.45))

    # 外層旋轉光環與內層柔光核心
    canvas.create_oval(
        cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r,
        outline=pal["glow"], width=3, dash=(10, 5),
    )
    canvas.create_oval(
        cx - ring_r * 0.74, cy - ring_r * 0.74, cx + ring_r * 0.74, cy + ring_r * 0.74,
        fill=pal["mid"], outline="#FFFBEB", width=1.8, stipple="gray25",
    )
    # 環繞旋轉星點
    for k in range(6):
        ang = math.radians(k * 60 + frame_idx * 11)
        px = cx + (ring_r + 6) * math.cos(ang)
        py = cy + (ring_r + 6) * math.sin(ang)
        draw_primogem_star(canvas, px, py, 5.5, "#FFFFFF", pal["glow"])

    draw_element_symbol(canvas, cx, cy, elem, radius=max(24, ring_r * 0.45), with_badge=False, symbol_color=pal["light"])

    # 七元素專屬動態粒子特效
    if elem == "火":
        for i in range(14):
            fx = cx - 90 + (i * 29 + frame_idx * 5) % 210
            fy = h - ((frame_idx * 14 + i * 31) % (h + 30))
            fr = 4 + (i % 3) * 2
            canvas.create_oval(fx - fr, fy - fr * 1.4, fx + fr, fy + fr, fill="#FF7043" if i % 2 == 0 else "#FDE047", outline="")
    elif elem == "水":
        for i in range(12):
            bx = cx - 80 + (i * 37) % 190 + 10 * math.sin(frame_idx * 0.3 + i)
            by = h - ((frame_idx * 10 + i * 27) % h)
            br = 4 + (i % 4) * 2
            canvas.create_oval(bx - br, by - br, bx + br, by + br, outline="#E0F2FE", fill=pal["glow"], width=1.5, stipple="gray25")
    elif elem == "雷":
        for i in range(4):
            if (frame_idx + i) % 2 == 0:
                bx0 = w * (0.12 + i * 0.24)
                pts = [bx0, 12]
                cur_x, cur_y = bx0, 12.0
                for seg in range(5):
                    cur_x += (((frame_idx * 13 + i * 7 + seg * 19) % 3) - 1) * 24
                    cur_y += h / 5.5
                    pts.extend([cur_x, cur_y])
                canvas.create_line(*pts, fill="#E9D5FF", width=3.2)
                canvas.create_line(*pts, fill="#FFFFFF", width=1.4)
    elif elem == "風":
        for k in range(5):
            a0 = (frame_idx * 18 + k * 72) % 360
            ar = ring_r * (0.65 + k * 0.14)
            canvas.create_arc(cx - ar, cy - ar * 0.6, cx + ar, cy + ar * 0.6, start=a0, extent=55, style=tk.ARC, outline="#A7F3D0", width=2.5)
    elif elem == "冰":
        for k in range(8):
            ang = math.radians(k * 45 - frame_idx * 7)
            dist = 45 + 65 * enter_p
            sx = cx + dist * math.cos(ang)
            sy = cy + dist * math.sin(ang)
            canvas.create_polygon(sx, sy - 9, sx + 5, sy, sx, sy + 9, sx - 5, sy, fill="#E0F2FE", outline="#38BDF8", width=1)
    elif elem == "岩":
        for i in range(4):
            rise = _ease_out(max(0.0, min(1.0, (t - i * 0.06) / 0.35)))
            px = cx - 95 + i * 62
            ph = int(75 * rise)
            if ph > 4:
                canvas.create_polygon(px - 10, h, px - 7, h - ph, px, h - ph - 12, px + 7, h - ph, px + 10, h, fill="#B45309", outline="#FDE047", width=1.5)
    else:  # 草 / 物理
        for k in range(10):
            ang = math.radians(k * 36 + frame_idx * 9)
            dist = 38 + 70 * enter_p
            lx = cx + dist * math.cos(ang)
            ly = cy + dist * math.sin(ang)
            canvas.create_oval(lx - 6, ly - 3, lx + 6, ly + 3, fill="#86EFAC", outline="#FEF08A", width=1)

    # 4. 角色全身像素大立繪（絲滑三次緩動滑入＋微浮動呼吸感）
    hero_x = -60 + (cx + 60) * enter_p
    hero_y = cy + 4.0 * math.sin(frame_idx * 0.35)
    hero_img = SPRITE_CACHE.get_full_body_sprite(
        char_data.get("id", "traveler"),
        weapon_type=weapon_type,
        rarity=weapon_rarity,
        zoom=2,
    )
    canvas.create_image(hero_x, hero_y, image=hero_img)

    # 5. 右側動漫斜切金框招式橫幅（由右側同步緩動切入）
    banner_p = _ease_out(min(1.0, max(0.0, (t - 0.08) / 0.28)))
    bx = w * 1.25 - (w * 0.57) * banner_p
    canvas.create_polygon(
        bx - 185, cy - 52, bx + 185, cy - 62, bx + 168, cy + 52, bx - 202, cy + 62,
        fill="#080D1A", outline="#FBBF24", width=2.5,
    )
    canvas.create_polygon(
        bx - 180, cy - 46, bx + 180, cy - 55, bx + 176, cy - 39, bx - 184, cy - 30,
        fill=pal["main"], outline="", stipple="gray50",
    )
    draw_element_symbol(canvas, bx - 112, cy - 26, elem, radius=11, with_badge=True)
    canvas.create_text(bx + 12, cy - 26, text="✦ 元素爆發・終極奧義 ✦", fill="#FEF08A", font=("Microsoft JhengHei UI", 10, "bold"))
    canvas.create_text(bx, cy + 6, text=burst["name"], fill="#FFFFFF", font=("Microsoft JhengHei UI", 17, "bold"))
    canvas.create_text(bx, cy + 36, text=burst.get("quote", ""), fill=pal["light"], font=("Microsoft JhengHei UI", 10, "italic"))

    # 6. 高潮終結斬擊光束＋擴張衝擊波＋瞬白閃光（t >= 0.60）
    if t >= 0.60:
        imp_t = _ease_out((t - 0.60) / 0.40)
        imp_x = w * 0.68
        imp_r = int(20 + 185 * imp_t)
        canvas.create_oval(imp_x - imp_r, cy - imp_r, imp_x + imp_r, cy + imp_r, outline="#FFFFFF", width=max(1.5, 5.5 * (1.0 - imp_t)))
        canvas.create_oval(imp_x - imp_r * 0.72, cy - imp_r * 0.72, imp_x + imp_r * 0.72, cy + imp_r * 0.72, outline=pal["glow"], width=3)
        # 斜向能量斬擊光帶
        slash_w = max(2, int(22 * (1.0 - imp_t)))
        canvas.create_line(w * 0.15, h * 0.85, w * 0.92, h * 0.12, fill="#FFFFFF", width=slash_w, capstyle=tk.ROUND)
        canvas.create_line(w * 0.15, h * 0.85, w * 0.92, h * 0.12, fill=pal["glow"], width=max(1, slash_w // 2), capstyle=tk.ROUND)
        for ang_deg in range(0, 360, 36):
            rad = math.radians(ang_deg + frame_idx * 12)
            sx = imp_x + imp_r * 0.82 * math.cos(rad)
            sy = cy + imp_r * 0.82 * math.sin(rad)
            draw_primogem_star(canvas, sx, sy, max(4.0, 10.0 * (1.0 - imp_t * 0.5)), "#FFFFFF", pal["light"])
        # 瞬間高能白光（第 1~2 影格）
        if 0.60 <= t <= 0.68:
            canvas.create_rectangle(0, 0, w, h, fill="#FFFFFF", outline="", stipple="gray25")

    # 電影上下金邊框
    canvas.create_rectangle(0, 0, w, 10, fill="#050810", outline="")
    canvas.create_rectangle(0, h - 10, w, h, fill="#050810", outline="")
    canvas.create_line(0, 10, w, 10, fill="#FBBF24", width=2)
    canvas.create_line(0, h - 10, w, h - 10, fill="#FBBF24", width=2)


def draw_enemy_portrait(
    canvas: tk.Canvas, enemy_data: Dict[str, Any], is_boss: bool = False, size: int = 92
) -> None:
    """繪製 16-bit Pixel Art 怪物或守護魔王頭像（搭配元素符號徽章）。"""
    canvas.delete("all")
    elem = enemy_data.get("element", "物理")
    pal = ELEMENT_PALETTES.get(elem, ELEMENT_PALETTES["物理"])
    border_col = "#DC2626" if is_boss else "#0284C7"

    _draw_celestia_sky(canvas, size, size, with_pillars=False, with_floor=True, with_gate=False)
    cx, cy = size / 2, size * 0.46
    canvas.create_oval(cx - size * 0.34, cy - size * 0.34, cx + size * 0.34, cy + size * 0.34, fill=pal["light"], outline="", stipple="gray25")

    enemy_id = enemy_data.get("id", "mon_hilichurl")
    custom_art = SPRITE_CACHE.get_enemy_artwork(enemy_id, target_size=max(56, int(size * 0.82)))
    if custom_art is not None:
        canvas.create_image(cx, cy, image=custom_art)
    else:
        zoom = 2 if size >= 116 else 1
        photo = SPRITE_CACHE.get_enemy_sprite(enemy_id, is_boss=is_boss, zoom=zoom)
        canvas.create_image(cx, cy, image=photo)

    canvas.create_rectangle(2, 2, size - 2, size - 2, outline=border_col, width=2)
    draw_element_symbol(canvas, 13, 13, elem, radius=9, with_badge=True)

    tag = f"BOSS #{enemy_data.get('order', '')}" if is_boss else "區域強敵"
    canvas.create_rectangle(3, size - 15, size - 3, size - 3, fill="#FFFFFF", outline="")
    canvas.create_text(cx, size - 9, text=tag, fill=border_col, font=("Microsoft JhengHei UI", 7, "bold"))


# =============================================================================
# 五大區域精美第三人稱 WASD 探索地圖配置（含天際線、山巒、水岸、石橋與專屬地標）
# =============================================================================
REGION_WORLD_THEMES: Dict[str, Dict[str, Any]] = {
    "mondstadt_windrise": {
        "sky_top": "#7DD3FC",
        "sky_bot": "#DBEAFE",
        "mountain_far": "#6FA3C7",
        "mountain_near": "#4D8B6F",
        "tile_a": "#4E9456",
        "tile_b": "#43854B",
        "ground_hi": "#63AB67",
        "path": "#D6BE92",
        "path_edge": "#9C8258",
        "water": "#2B88B8",
        "water_deep": "#1D6A96",
        "water_foam": "#BAE6FD",
        "tree_a": "#246B3E",
        "tree_b": "#4ADE80",
        "tree_hi": "#86EFAC",
        "flower": "#FEF08A",
        "flower_alt": "#FBCFE8",
        "lantern": "#FEF08A",
        "landmark": "七天神像與風起地巨樹",
        "statue_element": "風",
        "statue": (0.42, 0.48),
        "spawn": (0.16, 0.72),
        "chat_npc": (0.28, 0.34),
        "advisor_npc": (0.45, 0.68),
        "monster": (0.64, 0.36),
        "boss": (0.86, 0.56),
    },
    "liyue_guyun": {
        "sky_top": "#F59E0B",
        "sky_bot": "#FEF3C7",
        "mountain_far": "#B48253",
        "mountain_near": "#8C5E35",
        "tile_a": "#8C6F47",
        "tile_b": "#7C603B",
        "ground_hi": "#A68657",
        "path": "#DFC597",
        "path_edge": "#9A7C4F",
        "water": "#1B7A94",
        "water_deep": "#13586E",
        "water_foam": "#BAE6FD",
        "tree_a": "#B45309",
        "tree_b": "#F59E0B",
        "tree_hi": "#FDE047",
        "flower": "#FDE68A",
        "flower_alt": "#FCA5A5",
        "lantern": "#FBBF24",
        "landmark": "孤雲閣岩槍海灣與石橋",
        "statue_element": "岩",
        "statue": (0.42, 0.48),
        "spawn": (0.14, 0.65),
        "chat_npc": (0.30, 0.42),
        "advisor_npc": (0.44, 0.74),
        "monster": (0.65, 0.32),
        "boss": (0.86, 0.52),
    },
    "inazuma_tenshukaku": {
        "sky_top": "#4C1D95",
        "sky_bot": "#C084FC",
        "mountain_far": "#5B3B8C",
        "mountain_near": "#3F2B63",
        "tile_a": "#4A3A69",
        "tile_b": "#3E3059",
        "ground_hi": "#5C4980",
        "path": "#8B81A8",
        "path_edge": "#534A6E",
        "water": "#2A4380",
        "water_deep": "#1D2F5E",
        "water_foam": "#DDD6FE",
        "tree_a": "#BE185D",
        "tree_b": "#F472B6",
        "tree_hi": "#FCE7F3",
        "flower": "#FBCFE8",
        "flower_alt": "#C4B5FD",
        "lantern": "#E9D5FF",
        "landmark": "天守閣櫻庭與朱紅鳥居",
        "statue_element": "雷",
        "statue": (0.42, 0.48),
        "spawn": (0.15, 0.72),
        "chat_npc": (0.27, 0.35),
        "advisor_npc": (0.46, 0.70),
        "monster": (0.64, 0.38),
        "boss": (0.86, 0.48),
    },
    "sumeru_avidya": {
        "sky_top": "#0EA5E9",
        "sky_bot": "#CCFBF1",
        "mountain_far": "#2B7A6B",
        "mountain_near": "#1E604B",
        "tile_a": "#2E7349",
        "tile_b": "#25633E",
        "ground_hi": "#3D8C5B",
        "path": "#B59A6E",
        "path_edge": "#755F3E",
        "water": "#168F7A",
        "water_deep": "#0E6959",
        "water_foam": "#99F6E4",
        "tree_a": "#0F766E",
        "tree_b": "#34D399",
        "tree_hi": "#A7F3D0",
        "flower": "#A7F3D0",
        "flower_alt": "#FDE047",
        "lantern": "#6EE7B7",
        "landmark": "護世森雨林與發光巨蕈",
        "statue_element": "草",
        "statue": (0.42, 0.48),
        "spawn": (0.16, 0.66),
        "chat_npc": (0.32, 0.32),
        "advisor_npc": (0.50, 0.72),
        "monster": (0.76, 0.45),
        "boss": None,
    },
    "fontaine_court": {
        "sky_top": "#3B82F6",
        "sky_bot": "#E0F2FE",
        "mountain_far": "#648BC2",
        "mountain_near": "#466899",
        "tile_a": "#3A557D",
        "tile_b": "#31496E",
        "ground_hi": "#4D6C99",
        "path": "#A9BDD6",
        "path_edge": "#647B99",
        "water": "#0E7CC2",
        "water_deep": "#095B91",
        "water_foam": "#E0F2FE",
        "tree_a": "#1D4ED8",
        "tree_b": "#38BDF8",
        "tree_hi": "#BAE6FD",
        "flower": "#E0F2FE",
        "flower_alt": "#FDE68A",
        "lantern": "#BAE6FD",
        "landmark": "楓丹廷噴泉與原海裂隙",
        "statue_element": "水",
        "statue": (0.42, 0.48),
        "spawn": (0.15, 0.68),
        "chat_npc": (0.28, 0.34),
        "advisor_npc": (0.45, 0.74),
        "monster": (0.65, 0.36),
        "boss": (0.86, 0.54),
    },
}


def get_region_entities(state: Any, region_id: str) -> List[Dict[str, Any]]:
    """取得指定區域地圖上的所有互動實體座標與資料（七天神像、聊天 NPC、輔助 NPC、一般怪物、魔王）。"""
    reg = state.db.region_by_id[region_id]
    theme = REGION_WORLD_THEMES[region_id]
    entities: List[Dict[str, Any]] = [
        {
            "kind": "statue",
            "id": f"statue_{region_id}",
            "name": "七天神像",
            "label": "🗿 七天神像(回血魔)",
            "pos": theme.get("statue", (0.42, 0.48)),
            "element": theme.get("statue_element", "風"),
            "data": {"region_id": region_id, "element": theme.get("statue_element", "風")},
        },
        {
            "kind": "chat_npc",
            "id": reg["chat_npc"]["id"],
            "name": reg["chat_npc"]["name"],
            "label": f"💬 {reg['chat_npc']['name']}",
            "pos": theme["chat_npc"],
            "data": reg["chat_npc"],
        },
        {
            "kind": "advisor_npc",
            "id": reg["advisor_npc"]["id"],
            "name": reg["advisor_npc"]["name"],
            "label": f"📚 {reg['advisor_npc']['name']}",
            "pos": theme["advisor_npc"],
            "data": reg["advisor_npc"],
        },
    ]
    mon = state.db.monster_by_id[reg["normal_monster_id"]]
    entities.append(
        {
            "kind": "monster",
            "id": mon["id"],
            "name": mon["name"],
            "label": f"⚔️ {mon['name']}",
            "pos": theme["monster"],
            "data": mon,
        }
    )
    if reg.get("boss_id") and theme.get("boss"):
        boss = state.db.boss_by_id[reg["boss_id"]]
        defeated = boss["id"] in state.defeated_boss_ids
        entities.append(
            {
                "kind": "boss",
                "id": boss["id"],
                "name": boss["name"],
                "label": f"{'✅' if defeated else '👑'} {boss['name']}",
                "pos": theme["boss"],
                "data": boss,
                "defeated": defeated,
            }
        )
    return entities


def _blend_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"


def _draw_scenic_tree(
    canvas: tk.Canvas,
    x: float,
    y: float,
    dark_c: str,
    bright_c: str,
    hi_c: str,
    scale: float = 1.0,
    is_sakura: bool = False,
) -> None:
    """繪製多層立體景觀樹（柔和落地影、錐形樹幹、三層蓬鬆樹冠與光斑）。"""
    s = scale
    # 地面柔和樹影
    canvas.create_oval(x - 18 * s, y + 4 * s, x + 18 * s, y + 15 * s, fill="#0F172A", outline="", stipple="gray50")
    # 錐形樹幹與樹根
    canvas.create_polygon(
        x - 4 * s, y - 6 * s, x + 4 * s, y - 6 * s,
        x + 6 * s, y + 10 * s, x - 6 * s, y + 10 * s,
        fill="#5D4037", outline="#3E2723", width=1,
    )
    canvas.create_line(x - 1 * s, y - 4 * s, x - 2 * s, y + 8 * s, fill="#8D6E63", width=max(1, int(2 * s)))
    # 底層深影樹冠
    canvas.create_oval(x - 20 * s, y - 24 * s, x + 20 * s, y - 1 * s, fill=dark_c, outline="")
    # 中層豐盈葉團（三團交疊）
    canvas.create_oval(x - 18 * s, y - 28 * s, x + 4 * s, y - 8 * s, fill=bright_c, outline="")
    canvas.create_oval(x - 4 * s, y - 26 * s, x + 18 * s, y - 7 * s, fill=bright_c, outline="")
    canvas.create_oval(x - 12 * s, y - 34 * s, x + 12 * s, y - 14 * s, fill=bright_c, outline="")
    # 頂部受光高光葉冠
    canvas.create_oval(x - 9 * s, y - 32 * s, x + 6 * s, y - 20 * s, fill=hi_c, outline="")
    if is_sakura:
        for px, py in ((-11, -18), (7, -23), (-2, -28), (11, -12), (-15, 3), (14, 6)):
            canvas.create_oval(x + px * s, y + py * s, x + (px + 3) * s, y + (py + 2.5) * s, fill="#FFF1F2", outline="")


def _draw_map_lantern(canvas: tk.Canvas, x: float, y: float, glow_col: str) -> None:
    """繪製路旁溫馨發光石燈籠／提瓦特路燈。"""
    canvas.create_oval(x - 11, y - 15, x + 11, y + 5, fill=glow_col, outline="", stipple="gray25")
    canvas.create_rectangle(x - 2, y - 6, x + 2, y + 6, fill="#475569", outline="#1E293B")
    canvas.create_rectangle(x - 4, y - 11, x + 4, y - 5, fill=glow_col, outline="#334155")
    canvas.create_polygon(x - 6, y - 11, x, y - 16, x + 6, y - 11, fill="#334155", outline="")


def _draw_nation_backdrop_and_landmarks(
    canvas: tk.Canvas, rid: str, theme: Dict[str, Any], w: int, h: int
) -> None:
    """繪製五國專屬遠景天際線、山巒剪影與特色建築地標。"""
    # 1. 漸層遠景天空帶 (y = 32..82)
    sky_h = 50
    for i in range(10):
        t = i / 9.0
        col = _blend_hex(theme["sky_top"], theme["sky_bot"], t)
        y0 = 32 + int(sky_h * i / 10)
        y1 = 32 + int(sky_h * (i + 1) / 10) + 1
        canvas.create_rectangle(0, y0, w, y1, fill=col, outline="")

    # 天空耀日／暮月光暈＋遠飛飛鳥
    sun_x = w * (0.86 if rid != "inazuma_tenshukaku" else 0.20)
    sun_y = 48
    sun_col = "#FEF08A" if rid != "inazuma_tenshukaku" else "#F5D0FE"
    canvas.create_oval(sun_x - 24, sun_y - 24, sun_x + 24, sun_y + 24, fill=sun_col, outline="", stipple="gray25")
    canvas.create_oval(sun_x - 11, sun_y - 11, sun_x + 11, sun_y + 11, fill="#FFFFFF", outline="")
    for bx_r, by in ((0.33, 44), (0.36, 48), (0.64, 42)):
        bx = bx_r * w
        canvas.create_line(bx - 5, by, bx, by - 3, bx + 5, by, fill="#334155", width=1.2, smooth=True)

    # 漂浮柔雲
    for cx_r, cy_r, cw in ((0.14, 46, 48), (0.48, 43, 62), (0.82, 49, 50)):
        cx = cx_r * w
        canvas.create_oval(cx - cw / 2, cy_r - 6, cx + cw / 2, cy_r + 7, fill="#FFFFFF", outline="", stipple="gray50")
        canvas.create_oval(cx - cw * 0.3, cy_r - 10, cx + cw * 0.25, cy_r + 4, fill="#FFFFFF", outline="", stipple="gray50")

    # 2. 遠近雙層山巒剪影＋山腳柔和薄霧帶
    canvas.create_polygon(
        0, 86,
        w * 0.08, 56, w * 0.18, 70, w * 0.30, 50, w * 0.44, 72,
        w * 0.58, 54, w * 0.72, 68, w * 0.86, 48, w, 66, w, 86,
        fill=theme["mountain_far"], outline="",
    )
    canvas.create_polygon(
        0, 88,
        w * 0.12, 68, w * 0.24, 78, w * 0.38, 64, w * 0.54, 79,
        w * 0.68, 63, w * 0.82, 76, w * 0.94, 65, w, 74, w, 88,
        fill=theme["mountain_near"], outline="",
    )
    canvas.create_rectangle(0, 77, w, 87, fill=theme["sky_bot"], outline="", stipple="gray25")

    # 3. 國家專屬遠景地標剪影（天際線上）
    if rid == "mondstadt_windrise":
        # 蒙德遠景風車塔
        mx, my = w * 0.22, 68
        canvas.create_polygon(mx - 6, my + 12, mx - 3, my - 10, mx + 3, my - 10, mx + 6, my + 12, fill="#E2E8F0", outline="#64748B")
        canvas.create_polygon(mx - 5, my - 10, mx, my - 17, mx + 5, my - 10, fill="#B91C1C", outline="")
        for ang in (30, 120, 210, 300):
            rad = math.radians(ang)
            canvas.create_line(mx, my - 8, mx + 13 * math.cos(rad), my - 8 + 13 * math.sin(rad), fill="#FFFBEB", width=2)
    elif rid == "liyue_guyun":
        # 璃月孤雲閣石槍群峰＋遠方群玉閣剪影
        for rx, rh in ((0.16, 26), (0.35, 30), (0.76, 32)):
            px = rx * w
            canvas.create_polygon(px - 10, 84, px - 2, 84 - rh, px + 4, 84 - rh + 4, px + 11, 84, fill="#78350F", outline="#D97706")
        jx, jy = w * 0.58, 48
        canvas.create_polygon(jx - 16, jy + 5, jx + 16, jy + 5, jx + 8, jy + 10, jx - 8, jy + 10, fill="#B45309", outline="#FDE047")
        canvas.create_polygon(jx - 12, jy + 5, jx, jy - 4, jx + 12, jy + 5, fill="#FDE047", outline="")
    elif rid == "inazuma_tenshukaku":
        # 稻妻天守閣重簷飛閣剪影
        tx, ty = w * 0.78, 68
        canvas.create_rectangle(tx - 16, ty - 2, tx + 16, ty + 14, fill="#1E1B4B", outline="#A855F7")
        canvas.create_polygon(tx - 24, ty, tx, ty - 12, tx + 24, ty, fill="#312E81", outline="#E9D5FF")
        canvas.create_polygon(tx - 16, ty - 9, tx, ty - 20, tx + 16, ty - 9, fill="#4C1D95", outline="#FDE047")
    elif rid == "sumeru_avidya":
        # 須彌淨善宮巨樹穹頂
        sx, sy = w * 0.52, 68
        canvas.create_oval(sx - 28, sy - 18, sx + 28, sy + 12, fill="#065F46", outline="#6EE7B7")
        canvas.create_oval(sx - 16, sy - 12, sx + 16, sy + 6, fill="#10B981", outline="")
    elif rid == "fontaine_court":
        # 楓丹廷歐庇克萊歌劇院拱頂與高架水道橋
        fx, fy = w * 0.50, 70
        canvas.create_arc(fx - 26, fy - 18, fx + 26, fy + 16, start=0, extent=180, fill="#DBEAFE", outline="#1D4ED8", width=1.5)
        for ax in range(int(w * 0.10), int(w * 0.36), 24):
            canvas.create_rectangle(ax, 66, ax + 6, 84, fill="#CBD5E1", outline="#64748B")
            canvas.create_arc(ax + 4, 66, ax + 22, 80, start=0, extent=180, style=tk.ARC, outline="#CBD5E1", width=3)


def _draw_nation_foreground_props(
    canvas: tk.Canvas, rid: str, theme: Dict[str, Any], w: int, h: int
) -> None:
    """繪製國家專屬地面特色地標（朱紅鳥居、發光巨蕈、楓丹噴泉、蒙德巨樹、璃月石燈）。"""
    if rid == "inazuma_tenshukaku":
        # 朱紅鳥居（橫跨通往天守閣石道）
        tx, ty = w * 0.54, h * 0.54
        canvas.create_rectangle(tx - 18, ty - 22, tx - 13, ty + 8, fill="#DC2626", outline="#7F1D1D")
        canvas.create_rectangle(tx + 13, ty - 22, tx + 18, ty + 8, fill="#DC2626", outline="#7F1D1D")
        canvas.create_rectangle(tx - 24, ty - 26, tx + 24, ty - 20, fill="#EF4444", outline="#1E1B4B", width=1.5)
        canvas.create_rectangle(tx - 19, ty - 16, tx + 19, ty - 12, fill="#DC2626", outline="#7F1D1D")
        canvas.create_rectangle(tx - 3, ty - 21, tx + 3, ty - 13, fill="#1E1B4B", outline="#FBBF24")
    elif rid == "sumeru_avidya":
        # 須彌發光巨蕈（雙色夜光傘蓋）
        for mx, my, ms in ((0.18, 0.44, 1.0), (0.60, 0.78, 0.85)):
            px, py = mx * w, my * h
            canvas.create_oval(px - 18 * ms, py + 2 * ms, px + 18 * ms, py + 12 * ms, fill="#064E3B", outline="", stipple="gray50")
            canvas.create_rectangle(px - 5 * ms, py - 8 * ms, px + 5 * ms, py + 8 * ms, fill="#D1FAE5", outline="#047857")
            canvas.create_oval(px - 19 * ms, py - 24 * ms, px + 19 * ms, py - 4 * ms, fill="#0D9488", outline="#5EEAD4", width=1.5)
            for dx, dy in ((-8, -16), (4, -19), (9, -12), (-2, -10)):
                canvas.create_oval(px + dx * ms, py + dy * ms, px + (dx + 4) * ms, py + (dy + 3) * ms, fill="#FEF08A", outline="")
    elif rid == "fontaine_court":
        # 楓丹露景泉大理石噴泉池
        fx, fy = w * 0.24, h * 0.52
        canvas.create_oval(fx - 26, fy - 12, fx + 26, fy + 16, fill="#E2E8F0", outline="#64748B", width=2)
        canvas.create_oval(fx - 20, fy - 8, fx + 20, fy + 12, fill="#0EA5E9", outline="#BAE6FD", width=1.5)
        canvas.create_oval(fx - 8, fy - 3, fx + 8, fy + 5, fill="#F8FAFC", outline="#94A3B8")
        for dx in (-10, 0, 10):
            canvas.create_line(fx, fy - 2, fx + dx, fy - 14, fill="#E0F2FE", width=2)
    elif rid == "mondstadt_windrise":
        # 風起地遠古斷柱與蒲公英
        rx, ry = w * 0.76, h * 0.76
        canvas.create_rectangle(rx - 14, ry - 14, rx - 6, ry + 6, fill="#E2E8F0", outline="#64748B")
        canvas.create_rectangle(rx + 4, ry - 8, rx + 12, ry + 6, fill="#CBD5E1", outline="#64748B")
    elif rid == "liyue_guyun":
        # 璃月朱紅燈柱石碑
        lx, ly = w * 0.56, h * 0.62
        canvas.create_rectangle(lx - 4, ly - 16, lx + 4, ly + 8, fill="#991B1B", outline="#450A0A")
        canvas.create_oval(lx - 8, ly - 22, lx + 8, ly - 10, fill="#FBBF24", outline="#DC2626", width=1.5)


def draw_regional_third_person_map(
    canvas: tk.Canvas,
    state: Any,
    player_pos: Tuple[float, float],
    facing: str = "down",
    nearby_entity_id: Optional[str] = None,
) -> None:
    """繪製高質感《原神》RPG 風格第三人稱區域探索地圖（遠景天際線、山巒、水岸石橋、地標與精靈）。"""
    canvas.delete("all")
    actual_w = canvas.winfo_width()
    actual_h = canvas.winfo_height()
    w = actual_w if actual_w > 100 else max(400, int(canvas.cget("width")))
    h = actual_h if actual_h > 100 else max(260, int(canvas.cget("height")))
    rid = state.current_region_id
    reg = state.db.region_by_id[rid]
    theme = REGION_WORLD_THEMES[rid]

    # 1. 優先渲染 16-bit JRPG 像素島嶼世界地圖（assets/maps/<region_id>.png），滿版鋪設且保留銳利像素感
    map_bg = SPRITE_CACHE.get_region_map_image(rid, w, max(120, h - 32))
    rng = random.Random(rid)
    if map_bg is not None:
        canvas.create_rectangle(0, 32, w, h, fill=theme["water_deep"], outline="")
        canvas.create_image(w / 2, 32 + (h - 32) / 2, image=map_bg, anchor="center")
        # 國家專屬飄浮氛圍微粒（蒲公英／金光／櫻瓣／螢火／泡泡），點綴生命力而不遮蔽島嶼細節
        amb_col = {
            "mondstadt_windrise": "#FFFFFF",
            "liyue_guyun": "#FDE047",
            "inazuma_tenshukaku": "#FBCFE8",
            "sumeru_avidya": "#6EE7B7",
            "fontaine_court": "#BAE6FD",
        }.get(rid, "#FFFFFF")
        for _ in range(10):
            ax = rng.randint(18, max(20, w - 18))
            ay = rng.randint(44, max(48, h - 22))
            canvas.create_rectangle(ax - 1, ay - 1, ax + 2, ay + 2, fill=amb_col, outline="")
    else:
        # 備援：程序化柔和漸層地貌基底
        ground_y0 = 80
        ground_h = max(1, h - ground_y0)
        for i in range(14):
            t = i / 13.0
            c = _blend_hex(theme["ground_hi"], theme["tile_b"], t * 0.85)
            y0 = ground_y0 + int(ground_h * i / 14)
            y1 = ground_y0 + int(ground_h * (i + 1) / 14) + 1
            canvas.create_rectangle(0, y0, w, y1, fill=c, outline="")

        for _ in range(14):
            ox = rng.randint(20, w - 20)
            oy = rng.randint(ground_y0 + 14, h - 18)
            rx = rng.randint(28, 66)
            ry = rng.randint(12, 26)
            patch_col = theme["tile_a"] if rng.random() < 0.55 else theme["ground_hi"]
            canvas.create_oval(ox - rx, oy - ry, ox + rx, oy + ry, fill=patch_col, outline="", stipple="gray50")

        _draw_nation_backdrop_and_landmarks(canvas, rid, theme, w, h)

        river_pts = [
            0, h * 0.45,
            w * 0.16, h * 0.48,
            w * 0.30, h * 0.56,
            w * 0.42, h * 0.78,
            w * 0.54, h + 10,
            w * 0.37, h + 10,
            w * 0.25, h * 0.64,
            w * 0.12, h * 0.56,
            0, h * 0.54,
        ]
        canvas.create_polygon(*river_pts, fill=theme["path_edge"], outline="", smooth=True)
        canvas.create_polygon(*river_pts, fill=theme["water"], outline=theme["water_foam"], width=2, smooth=True)
        canvas.create_line(
            w * 0.03, h * 0.50, w * 0.22, h * 0.56, w * 0.36, h * 0.76, w * 0.46, h * 0.96,
            fill=theme["water_deep"], width=12, smooth=True, capstyle=tk.ROUND,
        )
        for wx, wy, wl in ((0.08, 0.49, 16), (0.20, 0.55, 18), (0.31, 0.68, 14), (0.41, 0.85, 20)):
            canvas.create_line(wx * w, wy * h, wx * w + wl, wy * h, fill=theme["water_foam"], width=2, capstyle=tk.ROUND)

        pts_path = [
            (0.15 * w, 0.72 * h),
            (0.28 * w, 0.40 * h),
            (0.42 * w, 0.54 * h),
            (0.46 * w, 0.68 * h),
            (0.64 * w, 0.40 * h),
            (0.86 * w, 0.53 * h),
        ]
        flat_path = [coord for pt in pts_path for coord in pt]
        canvas.create_line(*flat_path, fill=theme["path_edge"], width=28, capstyle=tk.ROUND, joinstyle=tk.ROUND, smooth=True)
        canvas.create_line(*flat_path, fill=theme["path"], width=20, capstyle=tk.ROUND, joinstyle=tk.ROUND, smooth=True)
        stone_hi = _blend_hex(theme["path"], "#FFFFFF", 0.35)
        for i in range(len(pts_path) - 1):
            x0, y0 = pts_path[i]
            x1, y1 = pts_path[i + 1]
            for step in range(1, 5):
                t = step / 5.0
                sx = x0 + (x1 - x0) * t
                sy = y0 + (y1 - y0) * t
                canvas.create_oval(sx - 4, sy - 2.5, sx + 4, sy + 2.5, fill=stone_hi, outline="")

        br_x, br_y = w * 0.22, h * 0.55
        canvas.create_rectangle(br_x - 20, br_y + 7, br_x + 20, br_y + 16, fill="#0F172A", outline="", stipple="gray50")
        canvas.create_rectangle(br_x - 20, br_y - 12, br_x + 20, br_y + 11, fill="#92400E", outline="#451A03", width=1.5)
        for bx_off in range(-16, 18, 5):
            canvas.create_line(br_x + bx_off, br_y - 11, br_x + bx_off, br_y + 10, fill="#B45309", width=1.4)
        canvas.create_line(br_x - 20, br_y - 12, br_x + 20, br_y - 12, fill="#FDE68A", width=2.2)
        canvas.create_line(br_x - 20, br_y + 11, br_x + 20, br_y + 11, fill="#FDE68A", width=2.2)

        _draw_nation_foreground_props(canvas, rid, theme, w, h)
        is_sakura = rid == "inazuma_tenshukaku"
        for sx_r, sy_r, sc in ((0.07, 0.34, 1.15), (0.49, 0.27, 0.92), (0.72, 0.80, 1.05), (0.19, 0.88, 0.95), (0.93, 0.32, 0.88)):
            _draw_scenic_tree(canvas, sx_r * w, sy_r * h, theme["tree_a"], theme["tree_b"], theme["tree_hi"], scale=sc, is_sakura=is_sakura)

    # 魔王魔法結界祭壇（未擊敗為紅金警戒魔法陣，擊敗後轉為金色凱旋封印）
    if theme.get("boss"):
        bx, by = theme["boss"][0] * w, theme["boss"][1] * h
        boss_id = reg.get("boss_id")
        is_defeated = boss_id in state.defeated_boss_ids
        ring_col = "#FBBF24" if is_defeated else "#EF4444"
        fill_col = "#1E293B" if is_defeated else "#3B0D18"
        canvas.create_oval(bx - 42, by - 25, bx + 42, by + 29, fill=fill_col, outline=ring_col, width=2, dash=(5, 3), stipple="gray25")
        canvas.create_oval(bx - 30, by - 17, bx + 30, by + 21, outline="#FDE047" if is_defeated else "#FCA5A5", width=1.5)

    # 5. Y 軸景深排序繪製精靈與七天神像（NPC、怪物、魔王與玩家）
    draw_queue: List[Tuple[float, str, Any]] = []
    for ent in get_region_entities(state, rid):
        draw_queue.append((ent["pos"][1], ent["kind"], ent))
    draw_queue.append((player_pos[1], "player", None))
    draw_queue.sort(key=lambda item: item[0])

    leader_id = state.active_party[0] if state.active_party else "traveler"

    for _y, kind, ent in draw_queue:
        if kind == "player":
            px, py = player_pos[0] * w, player_pos[1] * h
            canvas.create_oval(px - 20, py + 14, px + 20, py + 27, fill="#FDE047", outline="", stipple="gray25")
            canvas.create_oval(px - 15, py + 16, px + 15, py + 25, fill="#090D16", outline="#FBBF24", width=2)
            p_sprite = SPRITE_CACHE.get_character_sprite(leader_id, zoom=2, unlocked=True, facing=facing)
            canvas.create_image(px, py - 4, image=p_sprite)
            canvas.create_rectangle(px - 44, py - 45, px + 44, py - 30, fill="#0F172A", outline="#FBBF24", width=1.5)
            canvas.create_text(px, py - 37.5, text=f"★{state.player_name}", fill="#FEF08A", font=("Microsoft JhengHei UI", 8, "bold"))
        else:
            ex, ey = ent["pos"][0] * w, ent["pos"][1] * h
            is_near = ent["id"] == nearby_entity_id
            tag = f"entity_{ent['kind']}"

            canvas.create_oval(ex - 16, ey + 15, ex + 16, ey + 24, fill="#090D16", outline="", stipple="gray50", tags=(tag,))
            if is_near:
                canvas.create_oval(ex - 28, ey - 33, ex + 28, ey + 26, outline="#FEF08A", width=2.5, dash=(4, 2), tags=(tag,))

            if kind == "statue":
                s_elem = ent.get("element", "風")
                s_pal = ELEMENT_PALETTES.get(s_elem, ELEMENT_PALETTES["風"])
                # 神聖象牙石壇＋元素靈氣光環
                canvas.create_oval(ex - 32, ey + 4, ex + 32, ey + 28, fill="#E0F2FE", outline=s_pal["glow"], width=2, stipple="gray25", tags=(tag,))
                canvas.create_oval(ex - 22, ey + 8, ex + 22, ey + 24, fill="#F8FAFC", outline="#94A3B8", width=1, tags=(tag,))
                canvas.create_rectangle(ex - 16, ey + 8, ex + 16, ey + 17, fill="#CBD5E1", outline="#334155", width=1.5, tags=(tag,))
                canvas.create_rectangle(ex - 12, ey + 2, ex + 12, ey + 9, fill="#E2E8F0", outline="#475569", width=1.5, tags=(tag,))
                canvas.create_line(ex - 12, ey + 5, ex + 12, ey + 5, fill="#F59E0B", width=1.5, tags=(tag,))
                canvas.create_polygon(
                    ex - 9, ey + 2, ex - 6, ey - 16, ex, ey - 23, ex + 6, ey - 16, ex + 9, ey + 2,
                    fill="#F8FAFC", outline="#475569", width=1.5, tags=(tag,),
                )
                canvas.create_polygon(
                    ex - 13, ey - 8, ex - 6, ey - 15, ex - 6, ey - 5,
                    fill="#BAE6FD", outline="#38BDF8", width=1, tags=(tag,),
                )
                canvas.create_polygon(
                    ex + 13, ey - 8, ex + 6, ey - 15, ex + 6, ey - 5,
                    fill="#BAE6FD", outline="#38BDF8", width=1, tags=(tag,),
                )
                draw_element_symbol(canvas, ex, ey - 28, s_elem, radius=9.5, with_badge=True)
                draw_primogem_star(canvas, ex + 14, ey - 22, 4.5, "#FDE047")
            elif kind in ("chat_npc", "advisor_npc"):
                n_sprite = SPRITE_CACHE.get_npc_sprite(ent["id"], kind, zoom=1)
                canvas.create_image(ex, ey - 4, image=n_sprite, tags=(tag,))
                badge_bg = "#7E22CE" if kind == "chat_npc" else "#0284C7"
                canvas.create_oval(ex + 10, ey - 34, ex + 25, ey - 19, fill=badge_bg, outline="#FFFFFF", tags=(tag,))
                canvas.create_text(ex + 17.5, ey - 26.5, text="💬" if kind == "chat_npc" else "📚", fill="#FFFFFF", font=("Microsoft JhengHei UI", 7), tags=(tag,))
            else:
                e_sprite = SPRITE_CACHE.get_enemy_sprite(ent["id"], is_boss=(kind == "boss"), zoom=1)
                canvas.create_image(ex, ey - 4, image=e_sprite, tags=(tag,))

            short_name = ent["name"].split("・")[0]
            prefix = "🗿" if kind == "statue" else ("💬" if kind == "chat_npc" else ("📚" if kind == "advisor_npc" else ("⚔️" if kind == "monster" else ("✅" if ent.get("defeated") else "👑"))))
            canvas.create_rectangle(ex - 45, ey + 22, ex + 45, ey + 36, fill="#0F172A", outline="#64748B" if not is_near else "#FDE047", width=1.5 if is_near else 1, tags=(tag,))
            canvas.create_text(ex, ey + 29, text=f"{prefix}{short_name}", fill="#F8FAFC" if not is_near else "#FEF08A", font=("Microsoft JhengHei UI", 7, "bold"), tags=(tag,))

    # 6. 頂部高質感地圖狀態橫幅＋右下角精緻羅盤
    canvas.create_rectangle(0, 0, w, 32, fill="#0F172A", outline="")
    canvas.create_line(0, 32, w, 32, fill="#C98D26", width=2)
    draw_element_symbol(canvas, 18, 16, theme.get("statue_element", "風"), radius=9, with_badge=True)
    canvas.create_text(34, 16, anchor="w", text=f"{reg['name']} — {theme['landmark']}", fill="#FEF08A", font=("Microsoft JhengHei UI", 9, "bold"))
    canvas.create_text(w - 12, 16, anchor="e", text="[WASD] 移動  ｜  [E] 或點擊目標互動", fill="#BAE6FD", font=("Microsoft JhengHei UI", 8, "bold"))

    # 右下角迷你羅盤 (Compass Rose)
    cpx, cpy = w - 24, h - 24
    canvas.create_oval(cpx - 15, cpy - 15, cpx + 15, cpy + 15, fill="#0F172A", outline="#C98D26", width=1.5)
    canvas.create_polygon(cpx, cpy - 10, cpx + 3.5, cpy, cpx, cpy + 10, cpx - 3.5, cpy, fill="#CBD5E1", outline="")
    canvas.create_polygon(cpx, cpy - 10, cpx + 3.5, cpy, cpx - 3.5, cpy, fill="#EF4444", outline="")
    canvas.create_text(cpx, cpy - 11, text="N", fill="#FEF08A", font=("Microsoft JhengHei UI", 6, "bold"))
