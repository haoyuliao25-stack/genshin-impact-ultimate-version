"""
pixel_sprites.py
================
16-bit SNES/GBA JRPG 風格 Pixel Art（像素風）精靈圖生成與快取引擎：
- 高精細 40×40 「半身頭像立繪」（參考原神半身像素圖與 Aether 細部網格圖：3×4 漸層反光大眼、
  腮紅鼻影、多層高光瀏海、精緻領口披肩與神之眼寶石、雙手動作與大尺寸專屬帽飾）
- 高精細 26×32 「探索地圖 Q 版角色精靈」（含四向轉頭與自動 1px 深色外框）
- 高精細 84×90 「天空島全身英雄戰鬥立繪」（以 2x 縮放呈現 168×180 細膩像素畫：柔和色相描邊、
  曲線修臉與 5×5 漸層高光大眼、層次飄逸髮絲、收腰服飾與開衩裙擺、修長雙腿與雕花長靴、
  並依裝備武器類型／星級動態呈現精緻單手劍／長槍／反曲弓／懸浮法器）
- 支援 40 位角色 + 派蒙、5 國聊天/輔助 NPC、5 種一般怪物與 4 大守護魔王
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
import tkinter as tk
from typing import Any, Dict, List, Optional, Tuple


ASSETS_DIR = Path(__file__).resolve().parent / "assets"
CUSTOM_IMAGE_EXTS = (".png", ".gif")

OUTLINE = "#1A1423"
SKIN = "#FFE3CA"
SKIN_SHADE = "#EDBA98"
BLUSH = "#F79BB5"

# 40 位角色 + 派蒙的 16-bit 像素造型定義
PIXEL_CHAR_STYLES: Dict[str, Dict[str, str]] = {
    "paimon": {"hair": "#F5F7FA", "hair_hi": "#FFFFFF", "hair_d": "#CBD5E1", "eye": "#312E81", "outfit": "#F8FAFC", "outfit_d": "#1E293B", "trim": "#F59E0B", "style": "short", "hat": "crown"},
    "traveler": {"hair": "#F6D565", "hair_hi": "#FEF9C3", "hair_d": "#D4A024", "eye": "#D97706", "outfit": "#F1F5F9", "outfit_d": "#3B82F6", "trim": "#F59E0B", "style": "long", "hat": "star"},
    "venti": {"hair": "#17253B", "hair_hi": "#2E4A6B", "hair_d": "#2DD4BF", "eye": "#14B8A6", "outfit": "#1E6F5C", "outfit_d": "#0F3D33", "trim": "#F8FAFC", "style": "braids", "hat": "beret"},
    "zhongli": {"hair": "#4A2C1D", "hair_hi": "#6E442F", "hair_d": "#D97706", "eye": "#F59E0B", "outfit": "#45271D", "outfit_d": "#26140E", "trim": "#FBBF24", "style": "short", "hat": "none"},
    "raiden": {"hair": "#5B21B6", "hair_hi": "#7C3AED", "hair_d": "#3B0764", "eye": "#A855F7", "outfit": "#6B21A8", "outfit_d": "#3B0764", "trim": "#FBBF24", "style": "long", "hat": "halo"},
    "nahida": {"hair": "#F8FAFC", "hair_hi": "#FFFFFF", "hair_d": "#86EFAC", "eye": "#22C55E", "outfit": "#ECFDF5", "outfit_d": "#16A34A", "trim": "#FACC15", "style": "long", "hat": "leaf"},
    "furina": {"hair": "#E2E8F0", "hair_hi": "#FFFFFF", "hair_d": "#38BDF8", "eye": "#0284C7", "outfit": "#1E3A8A", "outfit_d": "#0F172A", "trim": "#93C5FD", "style": "bob", "hat": "tophat"},
    "diluc": {"hair": "#DC2626", "hair_hi": "#F87171", "hair_d": "#991B1B", "eye": "#B91C1C", "outfit": "#1F2937", "outfit_d": "#111827", "trim": "#EF4444", "style": "ponytail", "hat": "none"},
    "ganyu": {"hair": "#93C5FD", "hair_hi": "#DBEAFE", "hair_d": "#3B82F6", "eye": "#7C3AED", "outfit": "#1E293B", "outfit_d": "#0F172A", "trim": "#FACC15", "style": "long", "hat": "horns"},
    "hutao": {"hair": "#4E342E", "hair_hi": "#6D4C41", "hair_d": "#EF4444", "eye": "#DC2626", "outfit": "#3E2723", "outfit_d": "#1F120F", "trim": "#F87171", "style": "twintails", "hat": "plumhat"},
    "xingqiu": {"hair": "#1E3A8A", "hair_hi": "#3B82F6", "hair_d": "#172554", "eye": "#D97706", "outfit": "#2563EB", "outfit_d": "#1E3A8A", "trim": "#FBBF24", "style": "short", "hat": "none"},
    "bennett": {"hair": "#E2E8F0", "hair_hi": "#FFFFFF", "hair_d": "#94A3B8", "eye": "#16A34A", "outfit": "#C2410C", "outfit_d": "#475569", "trim": "#FACC15", "style": "short", "hat": "goggles"},
    "kazuha": {"hair": "#F1F5F9", "hair_hi": "#FFFFFF", "hair_d": "#EF4444", "eye": "#DC2626", "outfit": "#991B1B", "outfit_d": "#1E293B", "trim": "#FDE047", "style": "short", "hat": "maple"},
    "ayaka": {"hair": "#DCE8F5", "hair_hi": "#FFFFFF", "hair_d": "#93C5FD", "eye": "#06B6D4", "outfit": "#312E81", "outfit_d": "#1E1B4B", "trim": "#F8FAFC", "style": "long", "hat": "fan"},
    "ningguang": {"hair": "#FEF9C3", "hair_hi": "#FFFFFF", "hair_d": "#EAB308", "eye": "#DC2626", "outfit": "#F59E0B", "outfit_d": "#78350F", "trim": "#FEF08A", "style": "long", "hat": "crown"},
    "yoimiya": {"hair": "#FDE047", "hair_hi": "#FEF9C3", "hair_d": "#F59E0B", "eye": "#D97706", "outfit": "#DC2626", "outfit_d": "#7F1D1D", "trim": "#FEF08A", "style": "ponytail", "hat": "ribbon"},
    "yelan": {"hair": "#1E3A8A", "hair_hi": "#2563EB", "hair_d": "#0F172A", "eye": "#06B6D4", "outfit": "#1D4ED8", "outfit_d": "#1E293B", "trim": "#F8FAFC", "style": "bob", "hat": "none"},
    "alhaitham": {"hair": "#94A3B8", "hair_hi": "#CBD5E1", "hair_d": "#14B8A6", "eye": "#0D9488", "outfit": "#1E293B", "outfit_d": "#0F172A", "trim": "#34D399", "style": "short", "hat": "earpiece"},
    "neuvillette": {"hair": "#F1F5F9", "hair_hi": "#FFFFFF", "hair_d": "#60A5FA", "eye": "#0284C7", "outfit": "#1E1B4B", "outfit_d": "#0F172A", "trim": "#93C5FD", "style": "long", "hat": "horns_blue"},
    "yae_miko": {"hair": "#F472B6", "hair_hi": "#FBCFE8", "hair_d": "#DB2777", "eye": "#9333EA", "outfit": "#BE185D", "outfit_d": "#F8FAFC", "trim": "#FACC15", "style": "long", "hat": "fox_ears"},
    "arlecchino": {"hair": "#F8FAFC", "hair_hi": "#FFFFFF", "hair_d": "#334155", "eye": "#DC2626", "outfit": "#18181B", "outfit_d": "#7F1D1D", "trim": "#EF4444", "style": "long", "hat": "none"},
    "amber": {"hair": "#78350F", "hair_hi": "#9A4A17", "hair_d": "#451A03", "eye": "#D97706", "outfit": "#DC2626", "outfit_d": "#7F1D1D", "trim": "#FBBF24", "style": "long", "hat": "bunny"},
    "jean": {"hair": "#FACC15", "hair_hi": "#FEF08A", "hair_d": "#CA8A04", "eye": "#0284C7", "outfit": "#F8FAFC", "outfit_d": "#1E3A8A", "trim": "#FBBF24", "style": "ponytail", "hat": "none"},
    "lisa": {"hair": "#D97706", "hair_hi": "#FBBF24", "hair_d": "#92400E", "eye": "#16A34A", "outfit": "#6D28D9", "outfit_d": "#3B0764", "trim": "#FBBF24", "style": "long", "hat": "witch"},
    "kaeya": {"hair": "#1D4ED8", "hair_hi": "#3B82F6", "hair_d": "#1E3A8A", "eye": "#0284C7", "outfit": "#1E40AF", "outfit_d": "#0F172A", "trim": "#F8FAFC", "style": "short", "hat": "eyepatch"},
    "noelle": {"hair": "#CBD5E1", "hair_hi": "#F1F5F9", "hair_d": "#64748B", "eye": "#16A34A", "outfit": "#1E293B", "outfit_d": "#F8FAFC", "trim": "#FBBF24", "style": "bob", "hat": "maid"},
    "barbara": {"hair": "#FDE68A", "hair_hi": "#FEF9C3", "hair_d": "#D97706", "eye": "#2563EB", "outfit": "#F8FAFC", "outfit_d": "#3B82F6", "trim": "#60A5FA", "style": "twintails", "hat": "maid"},
    "klee": {"hair": "#FDE047", "hair_hi": "#FEF9C3", "hair_d": "#CA8A04", "eye": "#DC2626", "outfit": "#DC2626", "outfit_d": "#991B1B", "trim": "#F8FAFC", "style": "twintails", "hat": "klee_hat"},
    "razor": {"hair": "#CBD5E1", "hair_hi": "#F1F5F9", "hair_d": "#64748B", "eye": "#DC2626", "outfit": "#451A03", "outfit_d": "#1E293B", "trim": "#22C55E", "style": "long", "hat": "hood"},
    "fischl": {"hair": "#FDE047", "hair_hi": "#FEF9C3", "hair_d": "#CA8A04", "eye": "#16A34A", "outfit": "#312E81", "outfit_d": "#0F172A", "trim": "#A855F7", "style": "twintails", "hat": "eyepatch"},
    "sucrose": {"hair": "#86EFAC", "hair_hi": "#DCFCE7", "hair_d": "#22C55E", "eye": "#D97706", "outfit": "#1E3A8A", "outfit_d": "#F8FAFC", "trim": "#FBBF24", "style": "bob", "hat": "cat_ears"},
    "mona": {"hair": "#1E1B4B", "hair_hi": "#4338CA", "hair_d": "#312E81", "eye": "#0D9488", "outfit": "#312E81", "outfit_d": "#1E1B4B", "trim": "#FBBF24", "style": "twintails", "hat": "witch"},
    "diona": {"hair": "#F472B6", "hair_hi": "#FBCFE8", "hair_d": "#DB2777", "eye": "#14B8A6", "outfit": "#F8FAFC", "outfit_d": "#7C2D12", "trim": "#F59E0B", "style": "bob", "hat": "cat_ears"},
    "xiao": {"hair": "#1E293B", "hair_hi": "#475569", "hair_d": "#14B8A6", "eye": "#F59E0B", "outfit": "#F8FAFC", "outfit_d": "#312E81", "trim": "#2DD4BF", "style": "short", "hat": "none"},
    "keqing": {"hair": "#C084FC", "hair_hi": "#E9D5FF", "hair_d": "#7E22CE", "eye": "#9333EA", "outfit": "#4C1D95", "outfit_d": "#1E1B4B", "trim": "#FBBF24", "style": "twintails", "hat": "cat_ears"},
    "tighnari": {"hair": "#1E293B", "hair_hi": "#334155", "hair_d": "#22C55E", "eye": "#16A34A", "outfit": "#14532D", "outfit_d": "#1E293B", "trim": "#FACC15", "style": "short", "hat": "fox_ears"},
    "cyno": {"hair": "#E2E8F0", "hair_hi": "#FFFFFF", "hair_d": "#94A3B8", "eye": "#DC2626", "outfit": "#1E1B4B", "outfit_d": "#78350F", "trim": "#FBBF24", "style": "long", "hat": "anubis"},
    "wanderer": {"hair": "#1E1B4B", "hair_hi": "#3730A3", "hair_d": "#3B82F6", "eye": "#2563EB", "outfit": "#1D4ED8", "outfit_d": "#0F172A", "trim": "#FBBF24", "style": "short", "hat": "kasa"},
    "ayato": {"hair": "#93C5FD", "hair_hi": "#DBEAFE", "hair_d": "#3B82F6", "eye": "#6D28D9", "outfit": "#F8FAFC", "outfit_d": "#1E3A8A", "trim": "#38BDF8", "style": "short", "hat": "none"},
    "navia": {"hair": "#FDE047", "hair_hi": "#FEF9C3", "hair_d": "#CA8A04", "eye": "#0284C7", "outfit": "#1E293B", "outfit_d": "#F59E0B", "trim": "#FBBF24", "style": "long", "hat": "tophat"},
    "baizhu": {"hair": "#86EFAC", "hair_hi": "#DCFCE7", "hair_d": "#16A34A", "eye": "#D97706", "outfit": "#14532D", "outfit_d": "#F8FAFC", "trim": "#FBBF24", "style": "long", "hat": "none"},
}


def _make_grid(w: int, h: int) -> List[List[Optional[str]]]:
    return [[None for _ in range(w)] for _ in range(h)]


def _set_px(grid: List[List[Optional[str]]], x: int, y: int, col: str) -> None:
    if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
        grid[y][x] = col


def _fill_rect(grid: List[List[Optional[str]]], x0: int, y0: int, x1: int, y1: int, col: str) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            _set_px(grid, x, y, col)


def _draw_line_px(grid: List[List[Optional[str]]], x0: int, y0: int, x1: int, y1: int, col: str) -> None:
    steps = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(steps + 1):
        x = int(round(x0 + (x1 - x0) * i / steps))
        y = int(round(y0 + (y1 - y0) * i / steps))
        _set_px(grid, x, y, col)


def _mix_hex(col_a: str, col_b: str, t: float) -> str:
    """線性混色工具（t=0 為 col_a，t=1 為 col_b），用於產生平滑高光、陰影與柔化色相描邊。"""
    t = max(0.0, min(1.0, t))
    ra, ga, ba = int(col_a[1:3], 16), int(col_a[3:5], 16), int(col_a[5:7], 16)
    rb, gb, bb = int(col_b[1:3], 16), int(col_b[3:5], 16), int(col_b[5:7], 16)
    r = int(round(ra + (rb - ra) * t))
    g = int(round(ga + (gb - ga) * t))
    b = int(round(ba + (bb - ba) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def _fill_ellipse(
    grid: List[List[Optional[str]]], cx: float, cy: float, rx: float, ry: float, col: str
) -> None:
    if rx <= 0 or ry <= 0:
        return
    x0 = int(cx - rx - 1)
    x1 = int(cx + rx + 1)
    y0 = int(cy - ry - 1)
    y1 = int(cy + ry + 1)
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            if dx * dx + dy * dy <= 1.0:
                _set_px(grid, x, y, col)


def _fill_trapezoid(
    grid: List[List[Optional[str]]],
    y0: int,
    y1: int,
    x0_top: float,
    x1_top: float,
    x0_bot: float,
    x1_bot: float,
    col: str,
) -> None:
    if y1 < y0:
        return
    span = max(1, y1 - y0)
    for y in range(y0, y1 + 1):
        t = (y - y0) / span
        lx = int(round(x0_top + (x0_bot - x0_top) * t))
        rx = int(round(x1_top + (x1_bot - x1_top) * t))
        if lx > rx:
            lx, rx = rx, lx
        for x in range(lx, rx + 1):
            _set_px(grid, x, y, col)


def _add_tinted_outline(grid: List[List[Optional[str]]], dark_ink: str = "#1E162B") -> None:
    """高質感色相描邊：依據相鄰像素顏色壓暗混色，避免生硬純黑粗框。"""
    h, w = len(grid), len(grid[0])
    to_outline: List[Tuple[int, int, str]] = []
    for y in range(h):
        for x in range(w):
            if grid[y][x] is not None:
                continue
            neighbor_col: Optional[str] = None
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and grid[ny][nx] is not None:
                    neighbor_col = grid[ny][nx]
                    break
            if neighbor_col is not None:
                to_outline.append((x, y, _mix_hex(neighbor_col, dark_ink, 0.72)))
    for x, y, col in to_outline:
        grid[y][x] = col


def _add_pixel_outline(grid: List[List[Optional[str]]], outline_col: str = OUTLINE) -> None:
    h, w = len(grid), len(grid[0])
    to_outline: List[Tuple[int, int]] = []
    for y in range(h):
        for x in range(w):
            if grid[y][x] is not None:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and grid[ny][nx] is not None:
                    to_outline.append((x, y))
                    break
    for x, y in to_outline:
        grid[y][x] = outline_col


def _darken_for_lock(col: str) -> str:
    if col == OUTLINE:
        return "#0B0F19"
    r = int(col[1:3], 16)
    g = int(col[3:5], 16)
    b = int(col[5:7], 16)
    lum = int(0.299 * r + 0.587 * g + 0.114 * b)
    dark = max(18, min(68, lum // 4 + 14))
    return f"#{dark:02x}{dark + 4:02x}{dark + 12:02x}"


def _grid_to_photo(grid: List[List[Optional[str]]], zoom: int = 2, unlocked: bool = True) -> tk.PhotoImage:
    h, w = len(grid), len(grid[0])
    img = tk.PhotoImage(width=w, height=h)
    for y in range(h):
        row_pixels = [
            "" if grid[y][x] is None else (grid[y][x] if unlocked else _darken_for_lock(grid[y][x]))  # type: ignore[arg-type]
            for x in range(w)
        ]
        x = 0
        while x < w:
            if not row_pixels[x]:
                x += 1
                continue
            x_start = x
            seg = []
            while x < w and row_pixels[x]:
                seg.append(row_pixels[x])
                x += 1
            img.put("{" + " ".join(seg) + "}", to=(x_start, y))
    if zoom > 1:
        img = img.zoom(zoom, zoom)
    return img


def _apply_hat_layer(g: List[List[Optional[str]]], cfg: Dict[str, str], cx: int, top_y: int) -> None:
    """共用精緻帽飾／獸耳／龍角／斗笠繪製於 26×32 與 50×54 精靈上方。"""
    hat = cfg.get("hat", "none")
    out, out_d, trim = cfg["outfit"], cfg["outfit_d"], cfg["trim"]
    hair, hair_d = cfg["hair"], cfg["hair_d"]

    if hat == "witch":
        _fill_rect(g, cx - 9, top_y + 1, cx + 9, top_y + 2, out)
        _fill_rect(g, cx - 6, top_y - 2, cx + 6, top_y, out_d)
        _fill_rect(g, cx - 3, top_y - 5, cx + 3, top_y - 2, out)
        _set_px(g, cx + 4, top_y - 4, out_d)
        _fill_rect(g, cx - 6, top_y, cx + 6, top_y, trim)
        _set_px(g, cx - 2, top_y, "#FFF8E1")
    elif hat == "kasa":
        _fill_rect(g, cx - 10, top_y + 1, cx + 10, top_y + 2, "#1E3A8A")
        _fill_rect(g, cx - 7, top_y - 1, cx + 7, top_y, "#60A5FA")
        _fill_rect(g, cx - 3, top_y - 3, cx + 3, top_y - 1, trim)
        _set_px(g, cx - 8, top_y + 3, trim)
        _set_px(g, cx + 8, top_y + 3, trim)
    elif hat == "beret":
        _fill_rect(g, cx - 6, top_y - 2, cx + 4, top_y + 1, out)
        _fill_rect(g, cx - 4, top_y - 3, cx + 2, top_y - 2, out_d)
        _set_px(g, cx + 3, top_y, "#FFFFFF")
        _set_px(g, cx + 4, top_y - 1, "#FFFFFF")
        _set_px(g, cx + 5, top_y, "#FACC15")
    elif hat == "klee_hat":
        _fill_rect(g, cx - 6, top_y - 1, cx + 6, top_y + 1, out)
        _fill_rect(g, cx - 4, top_y - 3, cx + 4, top_y - 1, out_d)
        _set_px(g, cx, top_y - 1, "#FFFFFF")
    elif hat == "plumhat":
        _fill_rect(g, cx - 7, top_y, cx + 7, top_y + 1, out)
        _fill_rect(g, cx - 4, top_y - 3, cx + 4, top_y, out_d)
        _set_px(g, cx - 2, top_y - 1, "#EF4444")
        _set_px(g, cx - 3, top_y - 1, "#FEF08A")
    elif hat == "tophat":
        _fill_rect(g, cx - 6, top_y, cx + 6, top_y + 1, out_d)
        _fill_rect(g, cx - 4, top_y - 4, cx + 4, top_y, out)
        _fill_rect(g, cx - 4, top_y, cx + 4, top_y, trim)
    elif hat == "goggles":
        _fill_rect(g, cx - 5, top_y, cx - 2, top_y + 1, "#38BDF8")
        _fill_rect(g, cx + 2, top_y, cx + 5, top_y + 1, "#38BDF8")
        _fill_rect(g, cx - 1, top_y, cx + 1, top_y, "#475569")
        _set_px(g, cx - 4, top_y, "#FFFFFF")
        _set_px(g, cx + 3, top_y, "#FFFFFF")
    elif hat == "bunny":
        _fill_rect(g, cx - 4, top_y - 4, cx - 2, top_y, "#EF4444")
        _fill_rect(g, cx + 2, top_y - 4, cx + 4, top_y, "#EF4444")
        _set_px(g, cx - 3, top_y - 2, "#FCA5A5")
        _set_px(g, cx + 3, top_y - 2, "#FCA5A5")
    elif hat == "crown":
        _fill_rect(g, cx - 4, top_y - 3, cx + 4, top_y - 1, "#F59E0B")
        _set_px(g, cx - 2, top_y - 4, "#FDE047")
        _set_px(g, cx, top_y - 5, "#FFFFFF")
        _set_px(g, cx + 2, top_y - 4, "#FDE047")
    elif hat == "maid":
        _fill_rect(g, cx - 5, top_y - 1, cx + 5, top_y, "#F8FAFC")
        _set_px(g, cx, top_y - 2, trim)
        _set_px(g, cx - 3, top_y - 2, "#FFFFFF")
        _set_px(g, cx + 3, top_y - 2, "#FFFFFF")
    elif hat == "star":
        _fill_rect(g, cx + 3, top_y - 1, cx + 4, top_y, "#FFF8E1")
        _set_px(g, cx + 5, top_y + 1, "#FACC15")
    elif hat == "leaf":
        _set_px(g, cx + 3, top_y - 2, "#86EFAC")
        _fill_rect(g, cx + 4, top_y - 1, cx + 5, top_y, "#22C55E")
    elif hat in ("horns", "horns_blue"):
        hc = "#B91C1C" if hat == "horns" else "#38BDF8"
        hc2 = "#EF4444" if hat == "horns" else "#BAE6FD"
        _fill_rect(g, cx - 6, top_y - 3, cx - 4, top_y, hc)
        _fill_rect(g, cx + 4, top_y - 3, cx + 6, top_y, hc)
        _set_px(g, cx - 6, top_y - 4, hc2)
        _set_px(g, cx + 6, top_y - 4, hc2)
    elif hat in ("cat_ears", "fox_ears"):
        ec = hair_d if hat == "cat_ears" else hair
        _fill_rect(g, cx - 6, top_y - 3, cx - 3, top_y, ec)
        _fill_rect(g, cx + 3, top_y - 3, cx + 6, top_y, ec)
        _set_px(g, cx - 4, top_y - 1, BLUSH)
        _set_px(g, cx + 4, top_y - 1, BLUSH)
    elif hat == "anubis":
        _fill_rect(g, cx - 6, top_y - 4, cx - 3, top_y + 1, "#1E1B4B")
        _fill_rect(g, cx + 3, top_y - 4, cx + 6, top_y + 1, "#1E1B4B")
        _fill_rect(g, cx - 2, top_y - 1, cx + 2, top_y, trim)
    elif hat == "maple":
        _set_px(g, cx - 3, top_y, "#EF4444")
        _set_px(g, cx - 2, top_y - 1, "#DC2626")
    elif hat == "fan":
        _fill_rect(g, cx + 3, top_y, cx + 5, top_y + 1, "#93C5FD")
        _set_px(g, cx + 4, top_y - 1, "#FFFFFF")
    elif hat == "ribbon":
        _fill_rect(g, cx - 4, top_y - 1, cx - 2, top_y, "#EF4444")
        _set_px(g, cx - 3, top_y - 2, "#FEF08A")


def _build_chibi_character_grid(style_cfg: Dict[str, str], facing: str = "down") -> List[List[Optional[str]]]:
    """建構高精細 26×32 16-bit Q 版角色像素矩陣（立體圓潤輪廓＋層次分明服飾與五官）。"""
    g = _make_grid(26, 32)
    hair = style_cfg["hair"]
    hair_hi = style_cfg["hair_hi"]
    hair_d = style_cfg["hair_d"]
    eye = style_cfg["eye"]
    out = style_cfg["outfit"]
    out_d = style_cfg["outfit_d"]
    trim = style_cfg["trim"]
    h_style = style_cfg.get("style", "short")
    hat = style_cfg.get("hat", "none")

    # 1. 後層飄逸長髮 / 雙馬尾 / 麻花辮 / 雷電光環
    if h_style == "long":
        _fill_rect(g, 7, 10, 18, 25, hair_d)
        _fill_rect(g, 8, 10, 17, 23, hair)
    elif h_style == "twintails":
        _fill_rect(g, 4, 11, 6, 22, hair_d)
        _fill_rect(g, 19, 11, 21, 22, hair_d)
        _fill_rect(g, 5, 11, 6, 18, hair)
        _fill_rect(g, 19, 11, 20, 18, hair)
    elif h_style == "ponytail":
        _fill_rect(g, 17, 8, 21, 18, hair_d)
        _fill_rect(g, 18, 9, 20, 15, hair)
    elif h_style == "bob":
        _fill_rect(g, 6, 10, 19, 17, hair_d)

    if hat == "halo":
        for x in range(8, 18):
            _set_px(g, x, 2, "#C084FC")
        for y in range(3, 14):
            _set_px(g, 5, y, "#C084FC")
            _set_px(g, 20, y, "#C084FC")

    # 2. 原神風格多層服飾、領巾披肩、寶石胸飾與長靴
    _fill_rect(g, 7, 19, 18, 22, out_d)  # 披肩外沿
    _fill_rect(g, 8, 18, 17, 25, out)    # 主衣裝
    _fill_rect(g, 8, 23, 17, 25, out_d)  # 衣擺陰影
    _fill_rect(g, 9, 18, 16, 19, trim)   # 金色領口
    _set_px(g, 12, 20, "#FFFFFF")        # 胸前神之眼高光
    _set_px(g, 13, 20, trim)
    _fill_rect(g, 8, 22, 17, 22, trim)   # 腰帶金紋
    # 手臂與袖口
    _fill_rect(g, 6, 19, 7, 22, out_d)
    _fill_rect(g, 18, 19, 19, 22, out_d)
    _set_px(g, 6, 23, SKIN)
    _set_px(g, 19, 23, SKIN)
    # 雙腿與膝靴
    _fill_rect(g, 9, 26, 11, 29, out_d)
    _fill_rect(g, 14, 26, 16, 29, out_d)
    _fill_rect(g, 9, 27, 11, 29, "#261C24")
    _fill_rect(g, 14, 27, 16, 29, "#261C24")
    _set_px(g, 10, 27, trim)
    _set_px(g, 15, 27, trim)

    # 3. 圓潤立體頭部輪廓
    _fill_rect(g, 8, 5, 17, 16, hair)
    _fill_rect(g, 7, 7, 18, 15, hair)
    _fill_rect(g, 6, 9, 19, 14, hair)
    # 呆毛 (ahoge)
    _set_px(g, 12, 4, hair_hi)
    _set_px(g, 13, 3, hair)

    if facing != "up":
        _fill_rect(g, 8, 10, 17, 16, SKIN)
        _fill_rect(g, 9, 16, 16, 17, SKIN_SHADE)
        eye_shift = 1 if facing == "right" else (-1 if facing == "left" else 0)
        for ex in (10 + eye_shift, 14 + eye_shift):
            _fill_rect(g, ex, 12, ex + 1, 13, eye)
            _fill_rect(g, ex, 12, ex + 1, 12, "#1D1624")
            _set_px(g, ex + 1, 13, "#FFFFFF")
        if hat == "eyepatch":
            _fill_rect(g, 14 + eye_shift, 12, 16 + eye_shift, 14, "#1E1B2E")
        _set_px(g, 9, 15, BLUSH)
        _set_px(g, 16, 15, BLUSH)
    else:
        _fill_rect(g, 7, 7, 18, 16, hair_d)

    # 4. 三階髮色高光 + 分層瀏海與側髮
    _fill_rect(g, 8, 5, 17, 9, hair)
    _fill_rect(g, 9, 6, 16, 7, hair_hi)
    for bx in (8, 10, 13, 15, 17):
        _set_px(g, bx, 10, hair)
    _set_px(g, 12, 11, hair_d)
    _fill_rect(g, 7, 10, 7, 15, hair_d)
    _fill_rect(g, 18, 10, 18, 15, hair_d)
    if h_style == "braids":
        _fill_rect(g, 7, 15, 7, 21, hair_d)
        _fill_rect(g, 18, 15, 18, 21, hair_d)

    _apply_hat_layer(g, style_cfg, cx=12, top_y=5)
    _add_pixel_outline(g, OUTLINE)
    return g


def _apply_bust_hat_layer(g: List[List[Optional[str]]], cfg: Dict[str, str]) -> None:
    """為 40×40 半身精細頭像繪製專屬大型帽飾、耳飾、角、光環或花飾。"""
    hat = cfg.get("hat", "none")
    out, out_d, trim = cfg["outfit"], cfg["outfit_d"], cfg["trim"]
    hair, hair_d = cfg["hair"], cfg["hair_d"]
    cx, top_y = 19, 6

    if hat == "witch":
        _fill_rect(g, 5, top_y + 2, 34, top_y + 4, out)
        _fill_rect(g, 7, top_y + 1, 32, top_y + 2, out_d)
        _fill_rect(g, 11, top_y - 3, 28, top_y + 1, out)
        _fill_rect(g, 15, top_y - 5, 25, top_y - 2, out_d)
        _fill_rect(g, 11, top_y, 28, top_y + 1, trim)
        _fill_rect(g, 16, top_y - 1, 18, top_y + 1, "#FFF8E1")
    elif hat == "kasa":
        _fill_rect(g, 4, top_y + 2, 35, top_y + 4, "#1E3A8A")
        _fill_rect(g, 8, top_y - 1, 31, top_y + 2, "#3B82F6")
        _fill_rect(g, 13, top_y - 4, 26, top_y - 1, "#60A5FA")
        _fill_rect(g, 15, top_y - 5, 24, top_y - 4, trim)
        _fill_rect(g, 6, top_y + 5, 6, top_y + 13, trim)
        _fill_rect(g, 33, top_y + 5, 33, top_y + 13, trim)
    elif hat == "beret":
        _fill_rect(g, 10, top_y - 2, 26, top_y + 2, out)
        _fill_rect(g, 12, top_y - 4, 24, top_y - 2, out_d)
        _fill_rect(g, 24, top_y - 1, 28, top_y + 2, "#FFFFFF")
        _set_px(g, 26, top_y, "#FACC15")
    elif hat == "klee_hat":
        _fill_rect(g, 10, top_y - 1, 29, top_y + 3, out)
        _fill_rect(g, 13, top_y - 4, 26, top_y - 1, out_d)
        _fill_rect(g, 18, top_y - 2, 21, top_y + 1, "#FFFFFF")
        _fill_rect(g, 27, top_y - 2, 29, top_y + 1, "#FEF08A")
    elif hat == "plumhat":
        _fill_rect(g, 9, top_y + 1, 30, top_y + 3, out)
        _fill_rect(g, 12, top_y - 3, 27, top_y + 1, out_d)
        _fill_rect(g, 13, top_y - 1, 16, top_y + 2, "#EF4444")
        _fill_rect(g, 14, top_y, 15, top_y + 1, "#FEF08A")
    elif hat == "tophat":
        _fill_rect(g, 10, top_y + 1, 29, top_y + 3, out_d)
        _fill_rect(g, 13, top_y - 4, 26, top_y + 1, out)
        _fill_rect(g, 13, top_y, 26, top_y + 1, trim)
        _set_px(g, 24, top_y - 1, "#FFFFFF")
    elif hat == "goggles":
        _fill_rect(g, 11, top_y + 1, 16, top_y + 3, "#38BDF8")
        _fill_rect(g, 23, top_y + 1, 28, top_y + 3, "#38BDF8")
        _fill_rect(g, 17, top_y + 1, 22, top_y + 2, "#475569")
        _set_px(g, 12, top_y + 1, "#FFFFFF")
        _set_px(g, 24, top_y + 1, "#FFFFFF")
    elif hat == "bunny":
        _fill_rect(g, 13, top_y - 5, 16, top_y + 1, "#EF4444")
        _fill_rect(g, 23, top_y - 5, 26, top_y + 1, "#EF4444")
        _fill_rect(g, 14, top_y - 3, 15, top_y, "#FCA5A5")
        _fill_rect(g, 24, top_y - 3, 25, top_y, "#FCA5A5")
    elif hat == "crown":
        _fill_rect(g, 13, top_y - 4, 26, top_y - 1, "#F59E0B")
        _fill_rect(g, 18, top_y - 6, 21, top_y - 4, "#FDE047")
        _set_px(g, 19, top_y - 5, "#FFFFFF")
        _set_px(g, 14, top_y - 5, "#FACC15")
        _set_px(g, 25, top_y - 5, "#FACC15")
    elif hat == "maid":
        _fill_rect(g, 11, top_y - 1, 28, top_y + 1, "#FFFFFF")
        _fill_rect(g, 14, top_y - 3, 25, top_y - 1, "#E2E8F0")
        _fill_rect(g, 18, top_y - 3, 21, top_y - 2, trim)
    elif hat == "star":
        _fill_rect(g, 25, top_y + 1, 28, top_y + 3, "#FFF8E1")
        _set_px(g, 29, top_y + 2, "#FACC15")
        _set_px(g, 27, top_y, "#38BDF8")
    elif hat == "leaf":
        _fill_rect(g, 24, top_y - 3, 26, top_y - 1, "#86EFAC")
        _fill_rect(g, 26, top_y - 1, 29, top_y + 1, "#22C55E")
    elif hat in ("horns", "horns_blue"):
        hc = "#991B1B" if hat == "horns" else "#0284C7"
        hc2 = "#EF4444" if hat == "horns" else "#7DD3FC"
        _fill_rect(g, 10, top_y - 3, 13, top_y + 2, hc)
        _fill_rect(g, 26, top_y - 3, 29, top_y + 2, hc)
        _fill_rect(g, 9, top_y - 5, 11, top_y - 2, hc2)
        _fill_rect(g, 28, top_y - 5, 30, top_y - 2, hc2)
    elif hat in ("cat_ears", "fox_ears"):
        ec = hair_d if hat == "cat_ears" else hair
        _fill_rect(g, 10, top_y - 4, 15, top_y + 1, ec)
        _fill_rect(g, 24, top_y - 4, 29, top_y + 1, ec)
        _fill_rect(g, 12, top_y - 2, 13, top_y, BLUSH)
        _fill_rect(g, 26, top_y - 2, 27, top_y, BLUSH)
    elif hat == "anubis":
        _fill_rect(g, 11, top_y - 5, 15, top_y + 2, "#1E1B4B")
        _fill_rect(g, 24, top_y - 5, 28, top_y + 2, "#1E1B4B")
        _fill_rect(g, 16, top_y - 1, 23, top_y + 1, trim)
        _set_px(g, 19, top_y, "#EF4444")
    elif hat == "maple":
        _fill_rect(g, 12, top_y + 1, 15, top_y + 3, "#EF4444")
        _set_px(g, 13, top_y, "#DC2626")
    elif hat == "fan":
        _fill_rect(g, 25, top_y + 1, 29, top_y + 3, "#93C5FD")
        _set_px(g, 27, top_y, "#FFFFFF")
    elif hat == "ribbon":
        _fill_rect(g, 11, top_y - 2, 15, top_y + 1, "#EF4444")
        _set_px(g, 13, top_y - 3, "#FEF08A")


def _build_bust_portrait_grid(style_cfg: Dict[str, str]) -> List[List[Optional[str]]]:
    """
    建構 40×40 「高精細半身頭像立繪」（參考使用者上傳之半身像素組圖與精緻大眼網格圖）：
    - 專供角色頭像卡、派蒙頭像與圖鑑使用
    - 包含完整雙肩上衣、領巾披肩、胸前神之眼、比手小動作、3×4 漸層亮點大眼、雙頰紅暈與分層長髮
    """
    g = _make_grid(40, 40)
    hair, hair_hi, hair_d = style_cfg["hair"], style_cfg["hair_hi"], style_cfg["hair_d"]
    eye = style_cfg["eye"]
    out, out_d, trim = style_cfg["outfit"], style_cfg["outfit_d"], style_cfg["trim"]
    h_style = style_cfg.get("style", "short")
    hat = style_cfg.get("hat", "none")

    # 1. 背後雷電光環 / 飄逸後層長髮 / 雙馬尾 / 側馬尾
    if hat == "halo":
        for x in range(11, 29):
            _set_px(g, x, 2, "#C084FC")
            _set_px(g, x, 3, "#E9D5FF")
        for y in range(4, 22):
            _fill_rect(g, 6, y, 7, y, "#C084FC")
            _fill_rect(g, 32, y, 33, y, "#C084FC")

    if h_style == "long":
        _fill_rect(g, 9, 13, 30, 36, hair_d)
        _fill_rect(g, 10, 14, 29, 34, hair)
    elif h_style == "twintails":
        _fill_rect(g, 4, 15, 10, 36, hair_d)
        _fill_rect(g, 29, 15, 35, 36, hair_d)
        _fill_rect(g, 5, 16, 9, 32, hair)
        _fill_rect(g, 30, 16, 34, 32, hair)
        _fill_rect(g, 7, 16, 9, 17, trim)
        _fill_rect(g, 30, 16, 32, 17, trim)
    elif h_style == "ponytail":
        _fill_rect(g, 27, 9, 35, 28, hair_d)
        _fill_rect(g, 28, 10, 34, 24, hair)
        _fill_rect(g, 27, 11, 28, 13, trim)
    elif h_style == "bob":
        _fill_rect(g, 8, 13, 31, 26, hair_d)
        _fill_rect(g, 9, 14, 30, 24, hair)

    # 2. 半身雙肩、立領披風、上衣紋路、神之眼寶石與小巧雙手
    _fill_rect(g, 8, 27, 31, 38, out_d)
    _fill_rect(g, 10, 26, 29, 38, out)
    _fill_rect(g, 11, 25, 28, 27, trim)  # 金色華麗領口/圍巾
    _fill_rect(g, 14, 27, 25, 32, "#FFFFFF")  # 胸前襯衫/褶邊領巾
    _fill_rect(g, 17, 27, 22, 37, out)
    _fill_rect(g, 18, 29, 21, 32, trim)  # 領帶或寶石框
    _set_px(g, 19, 30, eye)              # 神之眼寶石中心
    _set_px(g, 20, 30, "#FFFFFF")
    # 垂墜肩膀金飾與花邊
    _fill_rect(g, 10, 26, 12, 28, trim)
    _fill_rect(g, 27, 26, 29, 28, trim)
    # 可愛雙手（置於胸前/身側）
    _fill_rect(g, 12, 33, 14, 36, SKIN)
    _fill_rect(g, 25, 33, 27, 36, SKIN)
    _fill_rect(g, 11, 32, 14, 33, trim)
    _fill_rect(g, 25, 32, 28, 33, trim)

    # 3. 脖頸與溫潤圓臉（含下顎陰影與雙頰紅暈，去嘴設計呈現極簡像素美感）
    _fill_rect(g, 17, 23, 22, 26, SKIN_SHADE)
    _fill_rect(g, 11, 12, 28, 23, SKIN)
    _fill_rect(g, 12, 23, 27, 24, SKIN)
    _fill_rect(g, 14, 24, 25, 24, SKIN_SHADE)

    # 3×4 原神像素風精緻漸層亮眼（雙眼集中靠攏更添神韻）
    for ex in (15, 22):
        _fill_rect(g, ex, 17, ex + 2, 20, eye)
        _fill_rect(g, ex, 17, ex + 2, 17, "#1D1624")  # 上睫毛
        _fill_rect(g, ex, 18, ex + 2, 18, "#291F38")  # 上眼瞳深色帶
        _set_px(g, ex + 2, 18, "#FFFFFF")              # 右上閃亮高光
        _set_px(g, ex, 20, "#FFFFFF")                  # 左下微弱反光
    _set_px(g, 14, 17, "#1D1624")
    _set_px(g, 25, 17, "#1D1624")
    if hat == "eyepatch":
        _fill_rect(g, 21, 16, 25, 21, "#1E1B2E")
        _draw_line_px(g, 20, 15, 26, 17, trim)

    _fill_rect(g, 13, 21, 14, 21, BLUSH)
    _fill_rect(g, 25, 21, 26, 21, BLUSH)

    # 4. 立體分層頭髮、弧形天使環高光、參差瀏海與垂頰側髮
    _fill_rect(g, 11, 6, 28, 13, hair)
    _fill_rect(g, 10, 8, 29, 15, hair)
    _fill_rect(g, 9, 11, 30, 15, hair_d)
    # 頭頂兩條俏皮呆毛 (ahoge)
    _set_px(g, 19, 5, hair_hi)
    _fill_rect(g, 20, 3, 21, 5, hair)
    _set_px(g, 22, 4, hair_hi)

    # 分節高光光暈帶
    _fill_rect(g, 13, 8, 18, 9, hair_hi)
    _fill_rect(g, 21, 8, 26, 9, hair_hi)
    _set_px(g, 19, 9, hair)

    # 交錯覆蓋額頭的自然瀏海髮束
    for bx, depth in [(10, 17), (12, 16), (15, 16), (17, 15), (19, 17), (22, 16), (24, 15), (27, 16), (29, 17)]:
        _fill_rect(g, bx, 12, bx + 1, depth, hair)
        _set_px(g, bx, depth + 1, hair_d)

    # 臉頰兩側柔順長側髮／麻花辮
    _fill_rect(g, 9, 14, 11, 26, hair_d)
    _fill_rect(g, 10, 14, 11, 24, hair)
    _fill_rect(g, 28, 14, 30, 26, hair_d)
    _fill_rect(g, 28, 14, 29, 24, hair)
    if h_style == "braids":
        _fill_rect(g, 10, 25, 11, 34, hair)
        _fill_rect(g, 28, 25, 29, 34, hair)
        _set_px(g, 10, 33, trim)
        _set_px(g, 29, 33, trim)

    _apply_bust_hat_layer(g, style_cfg)
    _add_pixel_outline(g, OUTLINE)
    return g


def _apply_fullbody_hat_layer(
    g: List[List[Optional[str]]], cfg: Dict[str, str], cx: int = 39, top_y: int = 12
) -> None:
    """為 84×90 高精細全身立繪繪製專屬曲線帽飾、兔耳緞帶、獸耳、龍角、斗笠或光環。"""
    hat = cfg.get("hat", "none")
    out, out_d, trim = cfg["outfit"], cfg["outfit_d"], cfg["trim"]
    out_hi = _mix_hex(out, "#FFFFFF", 0.30)
    trim_hi = _mix_hex(trim, "#FFFFFF", 0.40)
    hair, hair_d = cfg["hair"], cfg["hair_d"]

    if hat == "bunny":
        # 安柏經典立體蝴蝶結兔耳頭飾（雙曲線弧度＋內摺陰影＋高光＋中央結）
        _fill_trapezoid(g, top_y - 1, top_y + 1, cx - 7, cx + 7, cx - 8, cx + 8, out_d)
        _fill_rect(g, cx - 6, top_y, cx + 6, top_y, out)
        # 左兔耳緞帶（略向左微傾）
        _fill_trapezoid(g, top_y - 9, top_y - 1, cx - 7, cx - 3, cx - 5, cx - 1, out)
        _fill_trapezoid(g, top_y - 8, top_y - 2, cx - 6, cx - 4, cx - 4, cx - 2, out_hi)
        _draw_line_px(g, cx - 6, top_y - 7, cx - 3, top_y - 2, "#FFE4E6")
        # 右兔耳緞帶（略向右微傾）
        _fill_trapezoid(g, top_y - 9, top_y - 1, cx + 3, cx + 7, cx + 1, cx + 5, out)
        _fill_trapezoid(g, top_y - 8, top_y - 2, cx + 4, cx + 6, cx + 2, cx + 4, out_hi)
        _draw_line_px(g, cx + 5, top_y - 7, cx + 3, top_y - 2, "#FFE4E6")
        # 中央束結與金扣點綴
        _fill_ellipse(g, cx, top_y - 1, 2.5, 2.0, out_d)
        _set_px(g, cx, top_y - 1, trim_hi)
    elif hat == "witch":
        _fill_ellipse(g, cx, top_y + 1, 14, 3.0, out)
        _fill_ellipse(g, cx, top_y, 13, 2.2, out_d)
        _fill_trapezoid(g, top_y - 9, top_y, cx - 2, cx + 3, cx - 8, cx + 8, out)
        _fill_trapezoid(g, top_y - 10, top_y - 7, cx + 2, cx + 6, cx - 1, cx + 3, out_d)
        _fill_rect(g, cx - 8, top_y - 1, cx + 8, top_y, trim)
        _set_px(g, cx - 2, top_y - 1, trim_hi)
    elif hat == "beret":
        _fill_ellipse(g, cx - 1, top_y - 2, 11, 4.5, out)
        _fill_ellipse(g, cx - 2, top_y - 3, 8, 2.8, out_hi)
        _fill_rect(g, cx - 8, top_y + 1, cx + 8, top_y + 2, trim)
        # 塞西莉亞白花點綴
        _fill_ellipse(g, cx - 6, top_y - 1, 2.2, 2.2, "#FFFFFF")
        _set_px(g, cx - 6, top_y - 1, "#FDE047")
    elif hat == "tophat":
        _fill_ellipse(g, cx + 1, top_y + 1, 11, 2.4, out_d)
        _fill_trapezoid(g, top_y - 8, top_y, cx - 6, cx + 7, cx - 7, cx + 8, out)
        _fill_rect(g, cx - 5, top_y - 7, cx - 3, top_y - 2, out_hi)
        _fill_rect(g, cx - 7, top_y - 2, cx + 7, top_y - 1, trim)
        _fill_ellipse(g, cx + 5, top_y - 3, 2.2, 1.8, "#E0F2FE")
    elif hat == "plumhat":
        _fill_ellipse(g, cx, top_y, 11, 3.8, out_d)
        _fill_ellipse(g, cx, top_y - 3, 8, 3.2, out)
        _fill_rect(g, cx - 8, top_y - 1, cx + 8, top_y, trim)
        _fill_ellipse(g, cx + 5, top_y - 2, 2.2, 2.2, "#FCA5A5")
        _set_px(g, cx + 5, top_y - 2, "#FEF08A")
    elif hat == "kasa":
        _fill_trapezoid(g, top_y - 6, top_y + 2, cx - 4, cx + 4, cx - 15, cx + 15, out)
        _fill_trapezoid(g, top_y - 6, top_y - 2, cx - 3, cx + 3, cx - 9, cx + 9, out_d)
        _draw_line_px(g, cx - 14, top_y + 2, cx + 14, top_y + 2, trim)
        _fill_rect(g, cx - 3, top_y - 6, cx + 3, top_y - 5, trim_hi)
    elif hat == "crown":
        _fill_rect(g, cx - 7, top_y - 1, cx + 7, top_y + 1, trim)
        for px in (cx - 6, cx - 2, cx + 2, cx + 6):
            _fill_trapezoid(g, top_y - 5, top_y - 1, px, px, px - 1, px + 1, trim_hi)
        _set_px(g, cx, top_y, "#38BDF8")
    elif hat == "star":
        _draw_line_px(g, cx - 6, top_y - 4, cx - 2, top_y, trim_hi)
        _draw_line_px(g, cx - 2, top_y - 4, cx - 6, top_y, trim_hi)
        _set_px(g, cx - 4, top_y - 2, "#FFFFFF")
    elif hat == "leaf":
        _fill_ellipse(g, cx + 2, top_y - 4, 3.8, 2.2, "#4ADE80")
        _draw_line_px(g, cx, top_y - 1, cx + 4, top_y - 6, "#DCFCE7")
        _fill_ellipse(g, cx - 2, top_y - 3, 2.2, 1.5, "#22C55E")
    elif hat in ("horns", "horns_blue"):
        hcol = "#38BDF8" if hat == "horns_blue" else "#DC2626"
        hhi = "#BAE6FD" if hat == "horns_blue" else "#FCA5A5"
        _draw_line_px(g, cx - 6, top_y + 1, cx - 10, top_y - 5, hcol)
        _draw_line_px(g, cx - 7, top_y + 1, cx - 11, top_y - 4, hhi)
        _draw_line_px(g, cx + 6, top_y + 1, cx + 10, top_y - 5, hcol)
        _draw_line_px(g, cx + 7, top_y + 1, cx + 11, top_y - 4, hhi)
    elif hat == "fox_ears":
        _fill_trapezoid(g, top_y - 7, top_y + 2, cx - 9, cx - 8, cx - 10, cx - 4, hair)
        _fill_trapezoid(g, top_y - 5, top_y + 1, cx - 9, cx - 8, cx - 9, cx - 6, "#FBCFE8")
        _fill_trapezoid(g, top_y - 7, top_y + 2, cx + 8, cx + 9, cx + 4, cx + 10, hair)
        _fill_trapezoid(g, top_y - 5, top_y + 1, cx + 8, cx + 9, cx + 6, cx + 9, "#FBCFE8")
    elif hat == "cat_ears":
        _fill_trapezoid(g, top_y - 6, top_y + 1, cx - 7, cx - 6, cx - 9, cx - 3, hair)
        _fill_trapezoid(g, top_y - 4, top_y, cx - 7, cx - 6, cx - 8, cx - 5, "#FBCFE8")
        _fill_trapezoid(g, top_y - 6, top_y + 1, cx + 6, cx + 7, cx + 3, cx + 9, hair)
        _fill_trapezoid(g, top_y - 4, top_y, cx + 6, cx + 7, cx + 5, cx + 8, "#FBCFE8")
    elif hat == "maid":
        _fill_ellipse(g, cx, top_y, 9, 2.6, "#FFFFFF")
        for rx in range(cx - 8, cx + 9, 3):
            _set_px(g, rx, top_y - 2, "#E2E8F0")
        _fill_rect(g, cx - 6, top_y + 1, cx + 6, top_y + 1, trim)
    elif hat == "klee_hat":
        _fill_ellipse(g, cx, top_y - 2, 10, 4.5, out)
        _fill_ellipse(g, cx - 1, top_y - 3, 7, 2.5, out_hi)
        _fill_ellipse(g, cx - 5, top_y - 2, 2.2, 2.2, "#FFFFFF")
        _fill_rect(g, cx - 8, top_y + 1, cx + 8, top_y + 2, trim)
    elif hat == "goggles":
        _fill_rect(g, cx - 8, top_y + 1, cx + 8, top_y + 2, "#78350F")
        _fill_ellipse(g, cx - 4, top_y + 1, 2.8, 2.2, "#F59E0B")
        _fill_ellipse(g, cx - 4, top_y + 1, 1.6, 1.2, "#7DD3FC")
        _fill_ellipse(g, cx + 4, top_y + 1, 2.8, 2.2, "#F59E0B")
        _fill_ellipse(g, cx + 4, top_y + 1, 1.6, 1.2, "#7DD3FC")
    elif hat == "ribbon":
        _fill_trapezoid(g, top_y - 5, top_y, cx - 8, cx - 3, cx - 4, cx - 1, out)
        _fill_trapezoid(g, top_y - 5, top_y, cx + 3, cx + 8, cx + 1, cx + 4, out)
        _fill_ellipse(g, cx, top_y - 1, 2.2, 1.8, trim_hi)
    elif hat == "fan":
        _fill_trapezoid(g, top_y - 5, top_y, cx + 2, cx + 10, cx + 4, cx + 8, "#E0F2FE")
        _draw_line_px(g, cx + 6, top_y, cx + 3, top_y - 4, "#38BDF8")
        _draw_line_px(g, cx + 6, top_y, cx + 9, top_y - 4, "#38BDF8")
    elif hat == "maple":
        _fill_ellipse(g, cx - 5, top_y - 2, 2.5, 2.0, "#EF4444")
        _set_px(g, cx - 5, top_y - 4, "#FCA5A5")
    elif hat == "anubis":
        _fill_trapezoid(g, top_y - 10, top_y + 2, cx - 8, cx - 6, cx - 9, cx - 3, out)
        _fill_trapezoid(g, top_y - 10, top_y + 2, cx + 6, cx + 8, cx + 3, cx + 9, out)
        _fill_ellipse(g, cx, top_y - 1, 7, 3.2, out_d)
        _fill_rect(g, cx - 5, top_y - 1, cx + 5, top_y, trim_hi)
    elif hat == "earpiece":
        _fill_rect(g, cx - 10, top_y + 9, cx - 8, top_y + 13, trim)
        _set_px(g, cx - 9, top_y + 11, "#34D399")
    elif hat == "hood":
        _fill_ellipse(g, cx, top_y + 1, 11, 5.0, out)
        _fill_ellipse(g, cx, top_y + 2, 9, 4.0, out_d)


def _build_full_body_hero_grid(
    style_cfg: Dict[str, str],
    weapon_type: str = "單手劍",
    weapon_colors: Tuple[str, str, str] = ("#E2E8F0", "#60A5FA", "#FBBF24"),
) -> List[List[Optional[str]]]:
    """
    建構高精細 84×90（以 zoom=2 呈現 168×180）日系動漫風格全身英雄立繪：
    - 曲線修臉與 5×5 漸層雙高光動漫大眼（無嘴設計）
    - 多層飄逸長髮／雙馬尾／高馬尾／麻花辮與天使環高光
    - 流線三階陰影大披風、立體肩甲、收腰戰服、開衩百褶裙擺與神之眼腰扣
    - 自然雙腿站姿與高光雕花長靴（告別方塊積木感）
    - 高精細反曲弓／長槍／單手劍／懸浮法器＋柔化色相描邊＋漂浮元素星輝
    """
    g = _make_grid(84, 90)
    hair, hair_hi, hair_d = style_cfg["hair"], style_cfg["hair_hi"], style_cfg["hair_d"]
    eye = style_cfg["eye"]
    out, out_d, trim = style_cfg["outfit"], style_cfg["outfit_d"], style_cfg["trim"]
    out_hi = _mix_hex(out, "#FFFFFF", 0.28)
    out_dd = _mix_hex(out_d, "#0F172A", 0.40)
    trim_hi = _mix_hex(trim, "#FFFFFF", 0.45)
    trim_d = _mix_hex(trim, "#78350F", 0.42)
    h_style = style_cfg.get("style", "short")
    hat = style_cfg.get("hat", "none")
    w_blade, w_glow, w_hilt = weapon_colors
    w_dark = _mix_hex(w_hilt, "#0F172A", 0.45)

    cx = 39

    # 1. 背景層：流線飄揚大披風（放射狀柔順布褶＋內裡反光＋金線垂飾）
    for row in range(36):
        y = 36 + row
        sway = int(round((row ** 1.12) * 0.44))
        x_left = max(10, 29 - sway)
        x_right = min(35, 34 - row // 5)
        span_w = max(1, x_right - x_left)
        for x in range(x_left, x_right + 1):
            frac = (x - x_left) / span_w
            # 放射狀垂墜布褶（從左肩散開的自然明暗波紋）
            if frac < 0.18:
                col = out_dd
            elif frac < 0.36:
                col = out
            elif frac < 0.50:
                col = out_hi if row > 6 else out
            elif frac < 0.72:
                col = out_d
            elif frac < 0.86:
                col = out
            else:
                col = out_dd
            _set_px(g, x, y, col)
        # 底部翻捲內襯與金線鑲邊
        if row in (32, 33):
            _draw_line_px(g, x_left + 1, y, x_right, y - 1, trim)
        elif row == 34:
            _draw_line_px(g, x_left + 2, y, x_right - 1, y - 1, "#FFFBEB")
    # 披風尾端飄逸流蘇絲帶
    _draw_line_px(g, 12, 71, 16, 77, trim)
    _draw_line_px(g, 13, 71, 17, 76, trim_hi)
    _draw_line_px(g, 18, 70, 22, 75, out)

    # 右後方衣襬陰影層
    _fill_trapezoid(g, 42, 66, 44, 48, 46, 54, out_dd)
    _fill_trapezoid(g, 44, 65, 45, 48, 47, 52, out_d)
    _draw_line_px(g, 46, 64, 53, 65, trim)

    # 2. 後層飄逸髮絲（長髮／雙馬尾／高馬尾／鮑伯／雷電光環）
    if h_style == "long":
        _fill_trapezoid(g, 20, 56, 28, 50, 24, 53, hair_d)
        _fill_trapezoid(g, 21, 53, 29, 49, 26, 51, hair)
        # 底部自然尖束髮尾（告別平頭矩形）
        for fx, flen in ((26, 6), (30, 8), (35, 5), (43, 6), (48, 8), (51, 5)):
            _fill_trapezoid(g, 53, 53 + flen, fx - 2, fx + 2, fx, fx, hair_d)
            _draw_line_px(g, fx, 52, fx, 52 + flen - 1, hair)
        # 髮絲光澤束
        _draw_line_px(g, 28, 35, 26, 51, hair_hi)
        _draw_line_px(g, 49, 35, 51, 50, hair_hi)
    elif h_style == "twintails":
        # 左飄逸雙馬尾
        _fill_trapezoid(g, 22, 54, 24, 29, 17, 25, hair_d)
        _fill_trapezoid(g, 23, 50, 25, 28, 19, 24, hair)
        _fill_trapezoid(g, 52, 59, 18, 24, 18, 20, hair_d)
        _draw_line_px(g, 23, 30, 20, 48, hair_hi)
        _fill_ellipse(g, 27, 23, 2.5, 2.0, trim)
        # 右飄逸雙馬尾
        _fill_trapezoid(g, 22, 54, 49, 54, 53, 60, hair_d)
        _fill_trapezoid(g, 23, 50, 50, 53, 54, 59, hair)
        _fill_trapezoid(g, 52, 59, 54, 60, 57, 59, hair_d)
        _draw_line_px(g, 54, 30, 57, 48, hair_hi)
        _fill_ellipse(g, 51, 23, 2.5, 2.0, trim)
    elif h_style == "ponytail":
        _fill_trapezoid(g, 18, 46, 22, 30, 15, 25, hair_d)
        _fill_trapezoid(g, 19, 42, 23, 29, 17, 24, hair)
        _fill_trapezoid(g, 44, 52, 16, 23, 16, 18, hair_d)
        _draw_line_px(g, 23, 24, 18, 40, hair_hi)
        _fill_ellipse(g, 28, 20, 2.4, 2.0, trim)
    elif h_style == "bob":
        _fill_ellipse(g, cx, 29, 12.5, 10.5, hair_d)
        _fill_ellipse(g, cx, 28, 11.2, 9.2, hair)

    if hat == "halo":
        import math as _m_halo
        for deg in range(0, 360, 8):
            rad = deg * 3.14159265 / 180.0
            hx = int(round(cx + 16 * _m_halo.cos(rad)))
            hy = int(round(20 + 14 * _m_halo.sin(rad)))
            if hy <= 34:
                _set_px(g, hx, hy, "#C084FC")
                _set_px(g, hx, hy - 1, "#E9D5FF")

    # 3. 英雄修長雙腿＋立體高光雕花長靴（左腳微前跨、右腳穩健支撐）
    # 左腿大腿與膝部（膚色＋柔和陰影）
    _fill_trapezoid(g, 57, 69, 32, 37, 30, 35, SKIN)
    _draw_line_px(g, 36, 58, 34, 68, SKIN_SHADE)
    _draw_line_px(g, 37, 58, 35, 68, SKIN_SHADE)
    # 右腿大腿與暗色長襪
    _fill_trapezoid(g, 57, 69, 41, 46, 43, 48, "#334155")
    _draw_line_px(g, 42, 58, 44, 68, "#475569")
    _draw_line_px(g, 46, 58, 48, 68, "#1E293B")

    # 左長靴（修長靴筒＋金色V形護膝邊＋皮革高光＋3顆金扣＋立體微翹鞋尖）
    _fill_trapezoid(g, 68, 81, 29, 36, 28, 34, "#1E293B")
    _fill_trapezoid(g, 69, 80, 30, 32, 29, 31, "#334155")  # 左側皮革反光
    _draw_line_px(g, 31, 70, 30, 79, "#475569")
    _fill_trapezoid(g, 80, 84, 26, 34, 24, 35, "#0F172A")  # 流線鞋面與鞋尖
    _fill_rect(g, 25, 84, 34, 85, "#1E293B")                # 鞋底
    _draw_line_px(g, 26, 82, 30, 81, "#334155")             # 鞋尖反光
    # 金色靴口折邊與金扣
    _fill_rect(g, 29, 67, 36, 68, trim)
    _draw_line_px(g, 30, 67, 34, 67, trim_hi)
    _set_px(g, 32, 69, trim)
    for by in (72, 75, 78):
        _set_px(g, 32, by, trim_hi)

    # 右長靴
    _fill_trapezoid(g, 68, 81, 42, 49, 44, 50, "#1E293B")
    _fill_trapezoid(g, 69, 80, 43, 45, 45, 47, "#334155")
    _draw_line_px(g, 44, 70, 46, 79, "#475569")
    _fill_trapezoid(g, 80, 84, 44, 52, 44, 54, "#0F172A")
    _fill_rect(g, 44, 84, 53, 85, "#1E293B")
    _draw_line_px(g, 48, 81, 52, 82, "#334155")
    _fill_rect(g, 42, 67, 49, 68, trim)
    _draw_line_px(g, 44, 67, 48, 67, trim_hi)
    _set_px(g, 45, 69, trim)
    for by in (72, 75, 78):
        _set_px(g, 46, by, trim_hi)

    # 4. 優雅收腰軀幹：立體肩甲、合身上衣、領巾胸針、神之眼腰帶與分叉百褶裙擺
    # 內襯暗色短褲
    _fill_trapezoid(g, 50, 60, 34, 44, 33, 45, "#1E293B")
    # 飄逸開衩百褶裙擺／燕尾戰袍（左翼與右翼帶斜向布褶與金邊）
    _fill_trapezoid(g, 50, 64, 33, 39, 27, 38, out)
    _fill_trapezoid(g, 54, 64, 30, 34, 27, 33, out_d)
    _draw_line_px(g, 35, 52, 33, 62, out_hi)
    _draw_line_px(g, 27, 63, 38, 62, trim)
    _draw_line_px(g, 28, 62, 37, 61, trim_hi)

    _fill_trapezoid(g, 50, 64, 39, 45, 40, 51, out)
    _fill_trapezoid(g, 54, 64, 43, 47, 45, 51, out_d)
    _draw_line_px(g, 42, 52, 45, 62, out_hi)
    _draw_line_px(g, 40, 62, 51, 63, trim)
    _draw_line_px(g, 41, 61, 50, 62, trim_hi)

    # 合身收腰馬甲／上衣（自然胸腰曲線）
    _fill_trapezoid(g, 35, 43, 31, 47, 32, 46, out)
    _fill_trapezoid(g, 43, 49, 32, 46, 33, 45, out)
    # 兩側立體衣身陰影與胸前受光面
    _fill_trapezoid(g, 36, 48, 31, 33, 33, 34, out_d)
    _fill_trapezoid(g, 36, 48, 45, 47, 44, 45, out_d)
    _fill_rect(g, 35, 37, 43, 41, out_hi)
    # 華麗金色雙層肩甲／披肩飾邊
    _fill_ellipse(g, 30, 36, 3.6, 2.2, trim)
    _draw_line_px(g, 28, 35, 32, 35, trim_hi)
    _fill_ellipse(g, 48, 36, 3.6, 2.2, trim)
    _draw_line_px(g, 46, 35, 50, 35, trim_hi)
    _fill_trapezoid(g, 34, 36, 33, 45, 34, 44, trim)

    # 胸前白色立領襯衫與領結寶石
    _fill_trapezoid(g, 35, 44, 36, 42, 37, 41, "#FFFFFF")
    _draw_line_px(g, 36, 36, 37, 43, "#E2E8F0")
    _draw_line_px(g, 42, 36, 41, 43, "#E2E8F0")
    _fill_rect(g, 38, 37, 40, 44, out_d)
    _fill_ellipse(g, 39, 38, 1.8, 1.6, trim_hi)
    _set_px(g, 39, 38, w_glow)

    # 精緻腰封＋閃耀神之眼腰扣＋垂墜裝飾
    _fill_rect(g, 32, 48, 46, 50, trim)
    _draw_line_px(g, 33, 48, 45, 48, trim_hi)
    _draw_line_px(g, 33, 50, 45, 50, trim_d)
    _fill_ellipse(g, 39, 49, 2.6, 2.4, w_hilt)
    _fill_ellipse(g, 39, 49, 1.8, 1.6, w_glow)
    _set_px(g, 38, 48, "#FFFFFF")
    _draw_line_px(g, 39, 52, 39, 56, trim_hi)

    # 5. 精緻動漫頭部：柔和橢圓頭型、瓜子臉頰、5×5 雙高光大眼、層次瀏海與側髮
    # 纖細脖頸與下巴投影
    _fill_rect(g, 37, 31, 41, 35, SKIN)
    _fill_rect(g, 37, 31, 41, 32, SKIN_SHADE)
    # 頭部底層髮量輪廓（圓潤流暢）
    _fill_ellipse(g, cx, 21, 10.8, 9.8, hair)
    _fill_ellipse(g, cx, 22, 11.2, 8.2, hair)
    # 頭頂俏皮呆毛 (ahoge)
    _draw_line_px(g, cx - 1, 11, cx + 1, 8, hair)
    _draw_line_px(g, cx, 11, cx + 2, 9, hair_hi)

    # 瓜子臉型（柔和雙頰＋微尖下巴，告別方塊臉）
    _fill_ellipse(g, cx, 24, 8.2, 6.8, SKIN)
    _fill_trapezoid(g, 25, 31, 31, 47, 36, 42, SKIN)
    _draw_line_px(g, 35, 30, 43, 30, SKIN_SHADE)
    _draw_line_px(g, 37, 31, 41, 31, SKIN_SHADE)
    # 兩側小耳廓
    _fill_rect(g, 30, 24, 30, 26, SKIN_SHADE)
    _fill_rect(g, 48, 24, 48, 26, SKIN_SHADE)

    # 5×5 高精細漸層動漫大眼（左眼 33..36，右眼 42..45，y=23..27）
    eye_dark = _mix_hex(eye, "#120E19", 0.50)
    eye_hi = _mix_hex(eye, "#FFFFFF", 0.58)
    lash = "#1E1628"
    for side, ex in (("L", 33), ("R", 42)):
        # 眼白底層
        _fill_rect(g, ex, 24, ex + 3, 27, "#F8FAFC")
        # 虹膜三層漸層（上深、中亮、下反光）
        ix0 = ex + 1 if side == "L" else ex
        _fill_rect(g, ix0, 24, ix0 + 2, 27, eye)
        _fill_rect(g, ix0, 24, ix0 + 2, 25, eye_dark)
        _fill_rect(g, ix0, 27, ix0 + 2, 27, eye_hi)
        _set_px(g, ix0 + 1, 25, "#140F1E")      # 瞳孔中心
        _set_px(g, ix0 + 2, 24, "#FFFFFF")      # 主高光點
        _set_px(g, ix0, 26, "#E0F2FE")          # 次高光點
        # 彎曲濃密上睫毛＋微微上翹眼尾
        _fill_rect(g, ex, 23, ex + 3, 23, lash)
        _set_px(g, ex - 1 if side == "L" else ex + 4, 24, lash)
        # 柔和細眉
        _draw_line_px(g, ex, 21, ex + 3, 21, hair_d)

    if hat == "eyepatch":
        _fill_ellipse(g, 44, 25, 2.8, 2.5, "#1E1B2E")
        _draw_line_px(g, 40, 22, 48, 25, trim)

    # 柔粉雙頰腮紅（2px 橢圓淡暈）
    _fill_rect(g, 31, 27, 32, 27, BLUSH)
    _fill_rect(g, 46, 27, 47, 27, BLUSH)

    # 上層分節天使環高光＋立體層次瀏海
    _fill_ellipse(g, cx, 16, 9.8, 5.2, hair)
    # 弧形動漫天使環反光帶
    for ax in range(cx - 7, cx + 8):
        if abs(ax - cx) in (0, 4):
            continue
        ay = 15 + (1 if abs(ax - cx) >= 5 else 0)
        _set_px(g, ax, ay, hair_hi)
        if abs(ax - cx) in (2, 3, 5):
            _set_px(g, ax, ay + 1, hair_hi)
    # 參差柔順尖束瀏海（自然垂覆額前）
    for bx, b_len in ((31, 5), (34, 4), (37, 5), (39, 6), (42, 4), (45, 5), (47, 4)):
        _fill_trapezoid(g, 18, 18 + b_len, bx - 1, bx + 1, bx, bx, hair)
        _set_px(g, bx, 18 + b_len, hair_d)
    # 垂落兩頰與鎖骨的纖細修飾側髮（自然漸層髮尾，避免生硬色塊）
    _fill_trapezoid(g, 20, 31, 28, 31, 27, 30, hair)
    _fill_trapezoid(g, 31, 38, 27, 30, 26, 28, hair_d)
    _draw_line_px(g, 29, 21, 28, 30, hair_hi)
    _fill_trapezoid(g, 20, 31, 47, 50, 48, 51, hair)
    _fill_trapezoid(g, 31, 38, 48, 51, 50, 52, hair_d)
    _draw_line_px(g, 49, 21, 50, 30, hair_hi)

    if h_style == "braids":
        for sy in range(36, 52, 3):
            _fill_ellipse(g, 28, sy, 1.8, 1.6, hair)
            _set_px(g, 28, sy + 1, hair_d)
            _fill_ellipse(g, 50, sy, 1.8, 1.6, hair)
            _set_px(g, 50, sy + 1, hair_d)
        _fill_rect(g, 27, 50, 29, 51, trim_hi)
        _fill_rect(g, 49, 50, 51, 51, trim_hi)

    _apply_fullbody_hat_layer(g, style_cfg, cx=cx, top_y=12)

    # 6. 自然修長雙臂＋戰術手套＋高精細 4 類武器外觀
    # 左臂自然垂放於腰側
    _fill_trapezoid(g, 36, 48, 27, 31, 25, 29, out)
    _draw_line_px(g, 27, 37, 25, 47, out_d)
    _fill_rect(g, 25, 47, 29, 48, trim)
    _fill_ellipse(g, 27, 51, 2.0, 2.2, "#1E293B")  # 露指手套
    _set_px(g, 27, 52, SKIN)
    # 右臂抬起自然持握武器
    _fill_trapezoid(g, 36, 42, 47, 52, 49, 55, out)
    _draw_line_px(g, 48, 37, 53, 40, out_hi)
    _fill_rect(g, 52, 39, 55, 43, trim)
    _fill_ellipse(g, 56, 41, 2.3, 2.2, "#1E293B")  # 持武右手套
    _set_px(g, 56, 40, "#475569")

    sparkles: List[Tuple[int, int, str]] = []
    if weapon_type == "長槍":
        # 修長斜持長槍（細木柄＋金屬纏繞＋柳葉雙刃槍頭＋飄逸紅纓流蘇）
        _draw_line_px(g, 15, 79, 71, 21, "#78350F")
        _draw_line_px(g, 16, 79, 72, 21, "#B45309")
        # 華麗柳葉雙刃槍頭
        for i in range(17):
            t = i / 16.0
            px = int(round(64 + 14 * t))
            py = int(round(28 - 15 * t))
            half_w = 2 if 0.15 <= t <= 0.65 else (1 if t < 0.85 else 0)
            for d in range(-half_w, half_w + 1):
                col = "#FFFFFF" if d == 0 else (w_glow if d < 0 else w_blade)
                _set_px(g, px + d, py + d, col)
        # 槍頭金飾喉箍與飄逸紅纓
        _fill_ellipse(g, 64, 29, 2.8, 2.5, w_hilt)
        _set_px(g, 64, 29, trim_hi)
        _fill_trapezoid(g, 31, 41, 61, 64, 58, 63, "#DC2626")
        _draw_line_px(g, 62, 32, 60, 40, "#F87171")
        _draw_line_px(g, 59, 41, 62, 41, "#FBBF24")
        # 槍尾配重錐
        _fill_ellipse(g, 14, 80, 2.2, 2.2, w_blade)
        _set_px(g, 13, 81, w_glow)
        sparkles = [(79, 11, "#FFFFFF"), (75, 22, w_glow), (20, 74, w_glow)]
    elif weapon_type == "弓":
        # 纖細流線反曲弓（雙 S 弧度優雅弓臂＋金飾弓梢＋繃緊弓弦＋羽箭與星輝箭頭）
        import math as _m
        for step in range(47):
            y = 18 + step
            u = (y - 41) / 23.0  # -1 .. +1
            curve = 9.5 * (1.0 - u * u) + 3.2 * _m.sin(abs(u) * 3.14159)
            bx = int(round(56 + curve))
            col_main = w_hilt if abs(u) < 0.16 else w_blade
            _set_px(g, bx - 1, y, w_dark)
            _set_px(g, bx, y, col_main)
            _set_px(g, bx + 1, y, w_glow)
        # 上下反曲弓翼飾羽與金梢
        _fill_trapezoid(g, 16, 20, 58, 63, 56, 61, w_glow)
        _set_px(g, 61, 17, "#FFFFFF")
        _fill_trapezoid(g, 62, 66, 56, 61, 58, 63, w_glow)
        _set_px(g, 61, 65, "#FFFFFF")
        # 弓把纏繞
        _fill_rect(g, 64, 39, 66, 43, w_hilt)
        # 細緻繃緊弓弦
        _draw_line_px(g, 57, 19, 55, 41, "#E0F2FE")
        _draw_line_px(g, 55, 41, 57, 63, "#E0F2FE")
        # 纖細搭弦羽箭（左側箭羽＋筆直箭桿＋銳利發光元素箭頭）
        _draw_line_px(g, 48, 41, 77, 41, w_blade)
        _draw_line_px(g, 49, 40, 76, 40, "#FFFFFF")
        # 尾羽
        _draw_line_px(g, 47, 39, 51, 40, trim_hi)
        _draw_line_px(g, 47, 43, 51, 42, trim_hi)
        # 銳利稜形元素箭頭
        _fill_trapezoid(g, 38, 41, 75, 75, 74, 80, w_glow)
        _fill_trapezoid(g, 41, 44, 74, 80, 75, 75, w_blade)
        _draw_line_px(g, 76, 41, 80, 41, "#FFFFFF")
        sparkles = [(80, 36, "#FFFFFF"), (72, 26, w_glow), (72, 55, w_glow), (63, 15, "#FFFFFF")]
    elif weapon_type == "法器":
        # 懸浮稜面奧術法典／元素晶核＋雙層微光符文環
        import math as _m
        fcx, fcy = 67, 31
        for deg in range(0, 360, 15):
            rad = deg * 3.14159265 / 180.0
            rx_p = int(round(fcx + 11 * _m.cos(rad)))
            ry_p = int(round(fcy + 11 * _m.sin(rad)))
            _set_px(g, rx_p, ry_p, w_glow if deg % 30 == 0 else w_blade)
        # 中央八角菱形水晶法器
        for dy in range(-6, 7):
            hw = 6 - abs(dy)
            for dx in range(-hw, hw + 1):
                if abs(dx) == hw:
                    col = w_hilt
                elif dx < 0 and dy < 0:
                    col = "#FFFFFF"
                elif abs(dx) <= 2 and abs(dy) <= 2:
                    col = w_glow
                else:
                    col = w_blade
                _set_px(g, fcx + dx, fcy + dy, col)
        sparkles = [(fcx, fcy - 14, "#FFFFFF"), (fcx + 13, fcy - 6, w_glow), (fcx - 12, fcy + 9, w_glow)]
    else:
        # 纖細修長單手劍：銳利斜刃＋中脊白光＋翼形金護手＋寶石劍格＋纏柄劍首
        for i in range(29):
            t = i / 28.0
            bx = int(round(56 + 22 * t))
            by = int(round(40 - 25 * t))
            _set_px(g, bx - 1, by, w_blade)
            _set_px(g, bx, by, "#FFFFFF" if t > 0.12 else w_hilt)
            _set_px(g, bx + 1, by + 1, w_glow)
            if t < 0.85:
                _set_px(g, bx - 1, by - 1, w_dark)
        # 華麗翼形護手與鑲嵌寶石
        _draw_line_px(g, 52, 36, 61, 44, w_hilt)
        _draw_line_px(g, 53, 35, 62, 43, trim_hi)
        _fill_ellipse(g, 56, 40, 1.8, 1.8, w_glow)
        _set_px(g, 56, 40, "#FFFFFF")
        # 劍柄與圓形配重劍首
        _draw_line_px(g, 55, 41, 51, 45, "#451A03")
        _fill_ellipse(g, 50, 46, 1.6, 1.6, trim_hi)
        sparkles = [(79, 13, "#FFFFFF"), (72, 24, w_glow), (64, 33, w_glow)]

    _add_tinted_outline(g, "#1E162B")
    # 最後點綴不加描邊的漂浮元素星輝，營造神聖流光質感
    for sx, sy, scol in sparkles:
        _set_px(g, sx, sy, scol)
        _set_px(g, sx + 1, sy, _mix_hex(scol, "#FFFFFF", 0.5))
    return g


def _build_npc_sprite_grid(npc_id: str, kind: str) -> List[List[Optional[str]]]:
    """
    建構高精細 52×58 專屬 NPC 像素立繪（告別通用 Q 版小人，每位 NPC 擁有專屬服飾、臉型與手持道具）：
    - 凱瑟琳 (advisor_npc)：冒險家協會翠綠金邊制服、白色蕾絲頭飾與手持委託書卷
    - 溫迪 (npc_mond_bard)：青綠雙辮、貝雷帽塞西莉亞花、飄逸綠白披風與手持黃金天空之琴
    - 田鐵嘴 (npc_liyue_storyteller)：璃月古風金紋長衫、銀灰髮髻與手持彩繪摺扇
    - 八重神子 (npc_inazuma_editor)：粉紅長髮、尖聳狐耳、紅白巫女服與手持御幣
    - 蘭那羅 (npc_sumeru_aranara)：圓潤奶綠森林精靈本體、招牌笑眼與頭頂巨型嫩葉金鈴帽
    - 楓丹評論家 (npc_fontaine_critic)：深藍禮帽羽毛、金邊禮服與手持黃銅留影機
    """
    g = _make_grid(52, 58)
    sparkles: List[Tuple[int, int, str]] = []
    cx = 25

    if npc_id == "npc_sumeru_aranara" and kind != "advisor_npc":
        # 須彌超萌蘭那羅森林精靈（圓滾滾奶綠身軀、大葉帽、金鈴與漂浮草葉微光）
        # 雙小短腳
        _fill_ellipse(g, cx - 5, 51, 3.2, 2.5, "#86EFAC")
        _fill_ellipse(g, cx + 5, 51, 3.2, 2.5, "#86EFAC")
        # 圓潤奶綠胖胖身軀＋柔和漸層陰影
        _fill_ellipse(g, cx, 38, 12, 13, "#DCFCE7")
        _fill_ellipse(g, cx, 36, 10, 10, "#F0FDF4")
        _fill_ellipse(g, cx + 3, 42, 8, 7, "#BBF7D0")
        # 葉子小披肩與雙小手臂
        _fill_trapezoid(g, 33, 41, cx - 13, cx + 13, cx - 15, cx + 15, "#22C55E")
        _fill_trapezoid(g, 34, 39, cx - 10, cx + 10, cx - 12, cx + 12, "#4ADE80")
        _fill_ellipse(g, cx - 13, 39, 3.0, 2.5, "#DCFCE7")
        _fill_ellipse(g, cx + 13, 39, 3.0, 2.5, "#DCFCE7")
        # 胸前金色小鈴鐺與紅繩
        _draw_line_px(g, cx - 6, 35, cx + 6, 35, "#EF4444")
        _fill_ellipse(g, cx, 37, 2.5, 2.5, "#FBBF24")
        _set_px(g, cx - 1, 36, "#FEF9C3")
        # 可愛臉龐（圓圓黑亮眼＋彎彎招牌微笑＋粉腮紅）
        _fill_ellipse(g, cx, 27, 9.5, 8.0, "#F0FDF4")
        _fill_ellipse(g, cx - 4, 27, 1.8, 1.8, "#14532D")
        _set_px(g, cx - 4, 26, "#FFFFFF")
        _fill_ellipse(g, cx + 4, 27, 1.8, 1.8, "#14532D")
        _set_px(g, cx + 4, 26, "#FFFFFF")
        _set_px(g, cx - 7, 29, "#F9A8B8")
        _set_px(g, cx + 7, 29, "#F9A8B8")
        _draw_line_px(g, cx - 2, 30, cx + 2, 30, "#15803D")
        # 頭頂巨型大蓮葉帽＋捲捲嫩芽天線
        _fill_ellipse(g, cx, 19, 14, 5.5, "#15803D")
        _fill_ellipse(g, cx - 1, 18, 11, 3.8, "#22C55E")
        _draw_line_px(g, cx - 9, 18, cx + 9, 18, "#86EFAC")
        _draw_line_px(g, cx, 14, cx + 4, 7, "#16A34A")
        _fill_ellipse(g, cx + 6, 7, 3.8, 2.4, "#4ADE80")
        _set_px(g, cx + 5, 6, "#DCFCE7")
        sparkles = [(10, 14, "#86EFAC"), (41, 12, "#FEF08A"), (39, 30, "#4ADE80")]
        _add_tinted_outline(g, "#14532D")
        for sx, sy, scol in sparkles:
            _set_px(g, sx, sy, scol)
        return g

    # 人形高精細 NPC 配色與造型參數
    if kind == "advisor_npc":
        hair, hair_hi, hair_d = "#1E293B", "#475569", "#0F172A"
        eye = "#0284C7"
        out, out_d, trim = "#059669", "#064E3B", "#FBBF24"
        role = "katheryne"
    elif npc_id == "npc_mond_bard":
        hair, hair_hi, hair_d = "#17253B", "#2E4A6B", "#2DD4BF"
        eye = "#14B8A6"
        out, out_d, trim = "#1E6F5C", "#0F3D33", "#FEF08A"
        role = "venti"
    elif npc_id == "npc_liyue_storyteller":
        hair, hair_hi, hair_d = "#94A3B8", "#E2E8F0", "#475569"
        eye = "#B45309"
        out, out_d, trim = "#B45309", "#78350F", "#FDE047"
        role = "storyteller"
    elif npc_id == "npc_inazuma_editor":
        hair, hair_hi, hair_d = "#F472B6", "#FBCFE8", "#DB2777"
        eye = "#9333EA"
        out, out_d, trim = "#FFFFFF", "#DC2626", "#FBBF24"
        role = "yae"
    else:
        hair, hair_hi, hair_d = "#FDE047", "#FEF9C3", "#CA8A04"
        eye = "#2563EB"
        out, out_d, trim = "#1E3A8A", "#0F172A", "#FBBF24"
        role = "critic"

    out_hi = _mix_hex(out, "#FFFFFF", 0.25)

    # 1. 後髮／披風層
    if role == "yae":
        _fill_trapezoid(g, 16, 44, cx - 10, cx + 10, cx - 12, cx + 12, hair_d)
        _fill_trapezoid(g, 17, 41, cx - 9, cx + 9, cx - 10, cx + 10, hair)
    elif role == "venti":
        _fill_trapezoid(g, 28, 48, cx - 12, cx + 9, cx - 16, cx + 10, out_d)
        _fill_trapezoid(g, 29, 45, cx - 10, cx + 7, cx - 13, cx + 8, out)
        _draw_line_px(g, cx - 15, 47, cx + 9, 47, trim)
    elif role == "katheryne":
        _fill_ellipse(g, cx, 21, 9.5, 8.5, hair_d)

    # 2. 雙腿與靴子
    _fill_trapezoid(g, 43, 52, cx - 6, cx - 2, cx - 7, cx - 3, "#1E293B")
    _fill_trapezoid(g, 43, 52, cx + 2, cx + 6, cx + 3, cx + 7, "#1E293B")
    _fill_rect(g, cx - 8, 52, cx - 2, 54, "#0F172A")
    _fill_rect(g, cx + 2, 52, cx + 8, 54, "#0F172A")

    # 3. 專屬精緻服飾軀幹與裙擺／長袍
    if role == "storyteller":
        # 璃月長衫＋金色盤扣
        _fill_trapezoid(g, 27, 50, cx - 7, cx + 7, cx - 10, cx + 10, out)
        _fill_trapezoid(g, 28, 49, cx - 5, cx + 5, cx - 8, cx + 8, out_hi)
        _draw_line_px(g, cx - 9, 49, cx + 9, 49, trim)
        _draw_line_px(g, cx, 29, cx, 46, out_d)
        for ky in (31, 35, 39):
            _set_px(g, cx, ky, trim)
    elif role == "yae":
        # 稻妻紅白巫女服＋緋紅袴裙
        _fill_trapezoid(g, 27, 37, cx - 7, cx + 7, cx - 6, cx + 6, "#FFFFFF")
        _fill_trapezoid(g, 36, 49, cx - 7, cx + 7, cx - 11, cx + 11, "#DC2626")
        _draw_line_px(g, cx - 10, 48, cx + 10, 48, trim)
        _fill_rect(g, cx - 6, 35, cx + 6, 37, "#991B1B")
        _fill_ellipse(g, cx, 36, 2.2, 1.8, trim)
    else:
        # 冒險家協會制服／吟遊詩人禮服／楓丹記者大衣
        _fill_trapezoid(g, 27, 38, cx - 7, cx + 7, cx - 6, cx + 6, out)
        _fill_trapezoid(g, 37, 47, cx - 7, cx + 7, cx - 10, cx + 10, out_d)
        _fill_trapezoid(g, 37, 45, cx - 5, cx + 5, cx - 8, cx + 8, out)
        _fill_trapezoid(g, 28, 35, cx - 3, cx + 3, cx - 2, cx + 2, "#FFFFFF")
        _fill_rect(g, cx - 6, 36, cx + 6, 38, trim)
        _draw_line_px(g, cx - 9, 46, cx + 9, 46, trim)

    # 4. 精緻頭部、4×4 亮眼、瀏海與專屬頭飾
    _fill_rect(g, cx - 2, 24, cx + 2, 27, SKIN_SHADE)
    _fill_ellipse(g, cx, 17, 8.5, 8.0, hair)
    _fill_ellipse(g, cx, 19, 6.8, 5.8, SKIN)
    _fill_trapezoid(g, 21, 25, cx - 6, cx + 6, cx - 3, cx + 3, SKIN)
    # 4×4 動漫雙眼
    eye_d = _mix_hex(eye, "#120E19", 0.45)
    for ex in (cx - 5, cx + 2):
        _fill_rect(g, ex, 19, ex + 2, 21, eye)
        _fill_rect(g, ex, 19, ex + 2, 19, "#1E1628")
        _set_px(g, ex + 2, 20, "#FFFFFF")
        _set_px(g, ex, 21, eye_d)
    _set_px(g, cx - 6, 22, BLUSH)
    _set_px(g, cx + 6, 22, BLUSH)
    if role == "storyteller":
        # 長者銀白山羊鬍
        _fill_trapezoid(g, 24, 28, cx - 3, cx + 3, cx - 1, cx + 1, "#E2E8F0")

    # 天使環高光與瀏海
    _fill_ellipse(g, cx, 13, 8.0, 4.2, hair)
    _draw_line_px(g, cx - 5, 12, cx + 5, 12, hair_hi)
    for bx in (cx - 6, cx - 3, cx, cx + 3, cx + 6):
        _draw_line_px(g, bx, 15, bx, 18, hair)
    # 兩側側髮／雙辮
    _fill_trapezoid(g, 16, 29, cx - 9, cx - 7, cx - 10, cx - 8, hair_d)
    _fill_trapezoid(g, 16, 29, cx + 7, cx + 9, cx + 8, cx + 10, hair_d)

    # 專屬頭飾
    if role == "katheryne":
        _fill_ellipse(g, cx, 10, 7.5, 2.2, "#FFFFFF")
        _fill_rect(g, cx - 5, 11, cx + 5, 11, trim)
    elif role == "venti":
        _fill_ellipse(g, cx - 1, 9, 9.5, 3.6, "#1E6F5C")
        _fill_ellipse(g, cx - 5, 10, 2.2, 2.0, "#FFFFFF")
        _set_px(g, cx - 5, 10, "#FDE047")
    elif role == "yae":
        # 粉紅狐耳＋金耳墜
        _fill_trapezoid(g, 6, 14, cx - 9, cx - 7, cx - 10, cx - 4, hair)
        _fill_trapezoid(g, 8, 13, cx - 8, cx - 7, cx - 9, cx - 6, "#FFF1F2")
        _fill_trapezoid(g, 6, 14, cx + 7, cx + 9, cx + 4, cx + 10, hair)
        _fill_trapezoid(g, 8, 13, cx + 7, cx + 8, cx + 6, cx + 9, "#FFF1F2")
        _set_px(g, cx - 9, 25, "#FBBF24")
        _set_px(g, cx + 9, 25, "#FBBF24")
    elif role == "critic":
        _fill_ellipse(g, cx, 11, 9.0, 2.0, "#0F172A")
        _fill_trapezoid(g, 4, 10, cx - 5, cx + 5, cx - 6, cx + 6, "#1E3A8A")
        _fill_rect(g, cx - 6, 9, cx + 6, 10, "#38BDF8")
        _draw_line_px(g, cx + 5, 9, cx + 9, 4, "#FDE047")
    elif role == "storyteller":
        _fill_ellipse(g, cx, 8, 3.5, 2.5, "#CBD5E1")
        _draw_line_px(g, cx - 5, 8, cx + 5, 8, "#FBBF24")

    # 5. 右手專屬道具（一眼辨識身分！）
    _fill_rect(g, cx - 9, 29, cx - 7, 36, out)
    _fill_rect(g, cx + 7, 29, cx + 11, 34, out)
    if role == "katheryne":
        # 冒險家協會任務書卷
        _fill_rect(g, cx + 10, 27, cx + 17, 36, "#FEF9C3")
        _draw_line_px(g, cx + 11, 30, cx + 16, 30, "#94A3B8")
        _draw_line_px(g, cx + 11, 33, cx + 15, 33, "#94A3B8")
        _fill_rect(g, cx + 9, 26, cx + 18, 27, "#D97706")
    elif role == "venti":
        # 黃金天空之琴
        _fill_ellipse(g, cx + 14, 31, 5.0, 5.5, "#FBBF24")
        _fill_ellipse(g, cx + 14, 30, 3.0, 3.5, "#0F3D33")
        for sx in (cx + 12, cx + 14, cx + 16):
            _draw_line_px(g, sx, 27, sx, 34, "#FEF9C3")
        sparkles = [(cx + 14, 22, "#67E8F9"), (cx + 19, 27, "#FEF08A")]
    elif role == "storyteller":
        # 璃月彩繪摺扇
        _fill_trapezoid(g, 25, 33, cx + 10, cx + 20, cx + 13, cx + 16, "#FEF3C7")
        _draw_line_px(g, cx + 11, 26, cx + 19, 26, "#DC2626")
        _draw_line_px(g, cx + 14, 33, cx + 12, 27, "#B45309")
        _draw_line_px(g, cx + 15, 33, cx + 18, 27, "#B45309")
    elif role == "yae":
        # 神社御幣神杖
        _draw_line_px(g, cx + 13, 39, cx + 15, 22, "#B45309")
        _fill_rect(g, cx + 11, 20, cx + 19, 23, "#FFFFFF")
        _fill_rect(g, cx + 12, 23, cx + 14, 27, "#F8FAFC")
        _fill_rect(g, cx + 16, 23, cx + 18, 27, "#F8FAFC")
        _set_px(g, cx + 15, 22, "#DC2626")
        sparkles = [(cx + 15, 17, "#F9A8D4"), (cx + 20, 22, "#FDE047")]
    else:
        # 楓丹蒸汽鳥報社黃銅留影機
        _fill_rect(g, cx + 10, 28, cx + 18, 35, "#78350F")
        _fill_rect(g, cx + 11, 29, cx + 17, 34, "#D97706")
        _fill_ellipse(g, cx + 14, 31, 2.4, 2.4, "#38BDF8")
        _set_px(g, cx + 13, 30, "#FFFFFF")
        sparkles = [(cx + 14, 25, "#BAE6FD")]

    _add_tinted_outline(g, "#1C152B")
    for sx, sy, scol in sparkles:
        _set_px(g, sx, sy, scol)
    return g


def _build_monster_grid(enemy_id: str, is_boss: bool) -> List[List[Optional[str]]]:
    """建構超精細 64×64《原神》怪物與四大守護魔王專屬像素模型（三階光影、銳利輪廓與元素流光）。"""
    import math as _m

    g = _make_grid(64, 64)
    sparkles: List[Tuple[int, int, str]] = []

    if not is_boss:
        if enemy_id == "mon_hilichurl":
            # 丘丘岩盔王（雕塑感肌肉、尖銳金岩肩晶、紅鬃毛、立體部落面具與巨型岩晶重拳）
            _fill_trapezoid(g, 45, 58, 17, 26, 15, 25, "#4E342E")
            _fill_trapezoid(g, 45, 58, 38, 47, 39, 49, "#4E342E")
            _fill_rect(g, 14, 55, 25, 59, "#2D1E1B")
            _fill_rect(g, 39, 55, 50, 59, "#2D1E1B")
            # 虎背熊腰軀幹＋胸肌陰影＋緋紅頸鬃
            _fill_trapezoid(g, 20, 47, 14, 50, 20, 44, "#5D4037")
            _fill_trapezoid(g, 22, 43, 18, 46, 22, 42, "#6D4C41")
            _draw_line_px(g, 25, 31, 39, 31, "#3E2723")
            _fill_ellipse(g, 32, 22, 16, 7, "#7F1D1D")
            _fill_ellipse(g, 32, 21, 13, 5, "#B91C1C")
            # 雙肩尖銳多面黃金岩晶甲
            for side in (-1, 1):
                sx = 32 + side * 17
                _fill_trapezoid(g, 17, 31, sx - 6, sx + 6, sx - 4, sx + 4, "#B45309")
                _fill_trapezoid(g, 13, 25, sx, sx, sx - 5, sx + 5, "#F59E0B")
                _draw_line_px(g, sx, 14, sx - side * 2, 24, "#FEF08A")
            # 巨型黃金岩晶拳套雙臂
            for side in (-1, 1):
                ax = 32 + side * 22
                _fill_trapezoid(g, 30, 48, ax - 5, ax + 5, ax - 7, ax + 7, "#78350F")
                _fill_trapezoid(g, 32, 46, ax - 4, ax + 4, ax - 5, ax + 5, "#D97706")
                _draw_line_px(g, ax - 2, 34, ax + 2, 44, "#FEF08A")
            # 黃金腰甲＋岩元素紋章
            _fill_rect(g, 21, 41, 43, 45, "#92400E")
            _fill_ellipse(g, 32, 43, 4.5, 3.2, "#FBBF24")
            _set_px(g, 32, 43, "#FFFFFF")
            # 彎曲雙金角＋精緻丘丘白面具
            _draw_line_px(g, 21, 15, 11, 5, "#B45309")
            _draw_line_px(g, 22, 15, 13, 5, "#FBBF24")
            _draw_line_px(g, 43, 15, 53, 5, "#B45309")
            _draw_line_px(g, 42, 15, 51, 5, "#FBBF24")
            _fill_ellipse(g, 32, 19, 9.5, 8.5, "#F8FAFC")
            _fill_ellipse(g, 32, 20, 7.5, 6.5, "#E2E8F0")
            _draw_line_px(g, 25, 14, 39, 14, "#DC2626")
            _draw_line_px(g, 32, 12, 32, 26, "#DC2626")
            _fill_rect(g, 26, 18, 29, 20, "#EF4444")
            _set_px(g, 27, 19, "#FEF08A")
            _fill_rect(g, 35, 18, 38, 20, "#EF4444")
            _set_px(g, 36, 19, "#FEF08A")
            sparkles = [(11, 3, "#FDE047"), (53, 3, "#FDE047"), (6, 33, "#FBBF24"), (58, 33, "#FBBF24")]

        elif enemy_id == "mon_ruin_guard":
            # 遺跡守衛（立體裝甲縫、紅頭飛彈艙、十字炫光獨眼核心與液壓機械腿）
            _fill_trapezoid(g, 42, 58, 17, 26, 14, 25, "#78350F")
            _fill_trapezoid(g, 42, 58, 38, 47, 39, 50, "#78350F")
            _fill_ellipse(g, 21, 47, 4.2, 3.2, "#D97706")
            _fill_ellipse(g, 43, 47, 4.2, 3.2, "#D97706")
            _fill_rect(g, 13, 55, 25, 59, "#451A03")
            _fill_rect(g, 39, 55, 51, 59, "#451A03")
            # 梯形重裝坎瑞亞銅甲＋護板分隔線
            _fill_trapezoid(g, 17, 43, 14, 50, 21, 43, "#92400E")
            _fill_trapezoid(g, 19, 40, 17, 47, 23, 41, "#B45309")
            _draw_line_px(g, 20, 32, 44, 32, "#451A03")
            _draw_line_px(g, 32, 28, 32, 42, "#451A03")
            # 雙肩飛彈艙（帶紅色彈頭點）
            for sx in (14, 50):
                _fill_ellipse(g, sx, 21, 7.5, 6.5, "#78350F")
                _fill_ellipse(g, sx, 20, 5.5, 4.5, "#D97706")
                _set_px(g, sx - 2, 19, "#EF4444")
                _set_px(g, sx + 2, 19, "#EF4444")
            # 重型機械巨臂與三指銅爪
            _fill_trapezoid(g, 25, 44, 7, 15, 5, 13, "#78350F")
            _draw_line_px(g, 11, 26, 8, 43, "#F59E0B")
            _fill_trapezoid(g, 25, 44, 49, 57, 51, 59, "#78350F")
            _draw_line_px(g, 53, 26, 56, 43, "#F59E0B")
            _fill_rect(g, 5, 44, 13, 49, "#451A03")
            _fill_rect(g, 51, 44, 59, 49, "#451A03")
            # 圓環形裝甲頭＋十字光芒獨眼核心
            _fill_ellipse(g, 32, 18, 12, 10.5, "#78350F")
            _fill_ellipse(g, 32, 18, 9.5, 8.5, "#D97706")
            _fill_ellipse(g, 32, 18, 6.8, 6.8, "#0F172A")
            _fill_ellipse(g, 32, 18, 5.2, 5.2, "#EA580C")
            _fill_ellipse(g, 32, 18, 3.2, 3.2, "#FACC15")
            _draw_line_px(g, 28, 18, 36, 18, "#FFFFFF")
            _draw_line_px(g, 32, 14, 32, 22, "#FFFFFF")
            sparkles = [(32, 5, "#FEF08A"), (12, 13, "#F97316"), (52, 13, "#F97316")]

        elif enemy_id == "mon_kairagi":
            # 海亂鬼・雷騰之刃（動態武士大鎧、金月鍬形兜、白鬼面具、飄揚緋紅羽織與雷閃大太刀）
            _fill_trapezoid(g, 27, 52, 10, 24, 5, 22, "#7F1D1D")
            _fill_trapezoid(g, 45, 58, 19, 26, 17, 25, "#1E1B4B")
            _fill_trapezoid(g, 45, 58, 36, 43, 37, 45, "#1E1B4B")
            _fill_trapezoid(g, 25, 46, 18, 44, 14, 48, "#3B0764")
            _fill_trapezoid(g, 26, 42, 20, 42, 17, 45, "#581C87")
            for ry in (31, 35, 39, 43):
                _draw_line_px(g, 17, ry, 45, ry, "#DC2626")
            for sx in (13, 49):
                _fill_trapezoid(g, 23, 36, sx - 5, sx + 5, sx - 6, sx + 6, "#4C1D95")
                _draw_line_px(g, sx - 5, 24, sx + 5, 24, "#FBBF24")
            _fill_rect(g, 19, 38, 43, 40, "#F59E0B")
            _fill_ellipse(g, 31, 17, 9.5, 7.5, "#1E1B4B")
            _fill_trapezoid(g, 17, 24, 22, 40, 24, 38, "#E2E8F0")
            _fill_rect(g, 25, 18, 28, 20, "#A855F7")
            _set_px(g, 26, 19, "#FFFFFF")
            _fill_rect(g, 34, 18, 37, 20, "#A855F7")
            _set_px(g, 35, 19, "#FFFFFF")
            _draw_line_px(g, 27, 23, 35, 23, "#DC2626")
            _draw_line_px(g, 31, 12, 20, 4, "#F59E0B")
            _draw_line_px(g, 31, 11, 21, 3, "#FEF08A")
            _draw_line_px(g, 31, 12, 42, 4, "#F59E0B")
            _draw_line_px(g, 31, 11, 41, 3, "#FEF08A")
            # 連續無縫雷電大太刀＋雙叉閃電
            _draw_line_px(g, 46, 44, 57, 9, "#E2E8F0")
            _draw_line_px(g, 47, 44, 58, 9, "#C084FC")
            _draw_line_px(g, 45, 44, 56, 10, "#FFFFFF")
            _draw_line_px(g, 43, 41, 49, 45, "#FBBF24")
            _draw_line_px(g, 51, 28, 59, 23, "#E879F9")
            _draw_line_px(g, 59, 23, 54, 17, "#FFFFFF")
            sparkles = [(58, 6, "#FFFFFF"), (60, 21, "#E879F9"), (49, 15, "#C084FC")]

        elif enemy_id == "mon_eremite":
            # 鍍金旅團・熾沙敘事人（流暢沙漠舞袍、金邊紅眼罩、彎刀與熾焰鳳凰火靈）
            _fill_trapezoid(g, 33, 58, 20, 38, 11, 47, "#7F1D1D")
            _fill_trapezoid(g, 34, 56, 22, 36, 15, 43, "#B91C1C")
            _fill_trapezoid(g, 38, 57, 26, 32, 24, 34, "#451A03")
            _draw_line_px(g, 13, 55, 45, 55, "#FBBF24")
            _draw_line_px(g, 15, 53, 43, 53, "#FEF08A")
            _fill_trapezoid(g, 22, 35, 21, 37, 22, 36, "#991B1B")
            _fill_rect(g, 22, 33, 36, 36, "#F59E0B")
            _fill_ellipse(g, 29, 34, 3.2, 2.5, "#FEF08A")
            _fill_trapezoid(g, 14, 34, 19, 39, 16, 42, "#451A03")
            _fill_ellipse(g, 29, 18, 7.8, 7.8, SKIN)
            _fill_ellipse(g, 29, 12, 8.8, 5.2, "#7F1D1D")
            _draw_line_px(g, 21, 13, 37, 13, "#FBBF24")
            _fill_rect(g, 22, 17, 36, 20, "#DC2626")
            _draw_line_px(g, 22, 17, 36, 17, "#FBBF24")
            _set_px(g, 29, 18, "#FEF08A")
            # 右側熾焰法環＋火靈コア；左手金彎刀
            for deg in range(0, 360, 18):
                rad = deg * 3.14159265 / 180.0
                fx = int(round(50 + 9 * _m.cos(rad)))
                fy = int(round(27 + 9 * _m.sin(rad)))
                _set_px(g, fx, fy, "#F97316" if deg % 36 == 0 else "#FACC15")
            _fill_ellipse(g, 50, 27, 4.8, 4.8, "#EF4444")
            _fill_ellipse(g, 50, 26, 2.6, 2.6, "#FEF08A")
            _draw_line_px(g, 9, 36, 20, 29, "#FBBF24")
            _draw_line_px(g, 10, 37, 20, 30, "#FEF08A")
            sparkles = [(50, 15, "#FEF08A"), (60, 26, "#F97316"), (8, 35, "#FDE047")]

        else:
            # 殲滅特化型・發條機關（楓丹瓷白藍金騎士機甲、露齒黃銅齒輪、荒芒晶核與雙水壓光刃）
            _fill_trapezoid(g, 42, 58, 20, 26, 18, 24, "#1E3A8A")
            _fill_trapezoid(g, 42, 58, 38, 44, 40, 46, "#1E3A8A")
            _fill_ellipse(g, 23, 45, 3.6, 3.6, "#F59E0B")
            _fill_ellipse(g, 41, 45, 3.6, 3.6, "#F59E0B")
            _fill_rect(g, 17, 55, 25, 59, "#0F172A")
            _fill_rect(g, 39, 55, 47, 59, "#0F172A")
            _fill_trapezoid(g, 21, 43, 18, 46, 23, 41, "#1D4ED8")
            _fill_trapezoid(g, 22, 40, 20, 44, 25, 39, "#F8FAFC")
            _draw_line_px(g, 19, 23, 45, 23, "#F59E0B")
            _fill_ellipse(g, 32, 31, 6.0, 6.0, "#0284C7")
            _fill_ellipse(g, 32, 31, 3.8, 3.8, "#38BDF8")
            _fill_ellipse(g, 32, 31, 2.0, 2.0, "#FFFFFF")
            _fill_ellipse(g, 32, 14, 8.0, 6.8, "#F8FAFC")
            _fill_trapezoid(g, 4, 12, 30, 34, 27, 37, "#F59E0B")
            _fill_rect(g, 26, 13, 38, 16, "#0EA5E9")
            _draw_line_px(g, 27, 14, 37, 14, "#E0F2FE")
            _fill_trapezoid(g, 24, 39, 9, 17, 7, 14, "#F59E0B")
            _draw_line_px(g, 8, 39, 4, 52, "#38BDF8")
            _draw_line_px(g, 9, 39, 5, 52, "#FFFFFF")
            _fill_trapezoid(g, 24, 39, 47, 55, 50, 57, "#F59E0B")
            _draw_line_px(g, 56, 39, 60, 52, "#38BDF8")
            _draw_line_px(g, 55, 39, 59, 52, "#FFFFFF")
            sparkles = [(32, 2, "#FEF08A"), (4, 53, "#E0F2FE"), (60, 53, "#E0F2FE")]
    else:
        if enemy_id == "boss_1":
            # 👑 魔王 #1：北風的王狼・安德留斯（威凜冰霜巨狼魔神、尖刺寒冰鬃毛、銳爪與旋風冰尾）
            # 飄揚旋風冰尾
            _fill_trapezoid(g, 19, 46, 48, 56, 41, 52, "#0E7490")
            _fill_trapezoid(g, 15, 40, 52, 58, 45, 53, "#22D3EE")
            _draw_line_px(g, 55, 16, 47, 36, "#ECFEFF")
            # 矯健狼軀與冰晶肩甲
            _fill_ellipse(g, 29, 39, 17, 12, "#155E75")
            _fill_ellipse(g, 28, 37, 14, 9, "#0891B2")
            # 修長強健前肢與三尖冰爪（告別方塊腳）
            _fill_trapezoid(g, 46, 56, 15, 22, 12, 19, "#0E7490")
            _fill_trapezoid(g, 46, 56, 33, 40, 35, 42, "#0E7490")
            for cx_p in (11, 14, 17, 36, 39, 42):
                _fill_trapezoid(g, 55, 59, cx_p, cx_p, cx_p - 1, cx_p + 1, "#E0F2FE")
            # 尖銳分層王者冰鬃
            _fill_ellipse(g, 27, 27, 17, 14, "#22D3EE")
            _fill_ellipse(g, 27, 26, 14, 11, "#67E8F9")
            for mx in (13, 18, 36, 41):
                _fill_trapezoid(g, 33, 40, mx - 2, mx + 2, mx, mx, "#67E8F9")
            _fill_ellipse(g, 27, 29, 10, 7, "#ECFEFF")
            # 尖聳冰狼雙耳＋銳利狼首＋發光威嚴冰瞳＋獠牙
            _fill_trapezoid(g, 5, 17, 13, 15, 14, 23, "#22D3EE")
            _fill_trapezoid(g, 7, 16, 14, 15, 16, 21, "#ECFEFF")
            _fill_trapezoid(g, 5, 17, 39, 41, 31, 40, "#22D3EE")
            _fill_trapezoid(g, 7, 16, 39, 40, 33, 38, "#ECFEFF")
            _fill_ellipse(g, 27, 21, 11.5, 8.8, "#E0F2FE")
            _fill_trapezoid(g, 23, 33, 21, 33, 24, 30, "#F8FAFC")
            _fill_rect(g, 25, 29, 29, 31, "#0F172A")
            # 犀利斜眉與冰藍發光雙瞳
            _draw_line_px(g, 19, 18, 24, 20, "#0369A1")
            _draw_line_px(g, 35, 18, 30, 20, "#0369A1")
            _fill_rect(g, 20, 20, 23, 22, "#0284C7")
            _set_px(g, 22, 21, "#FFFFFF")
            _fill_rect(g, 31, 20, 34, 22, "#0284C7")
            _set_px(g, 32, 21, "#FFFFFF")
            _draw_line_px(g, 27, 13, 27, 19, "#0EA5E9")
            _draw_line_px(g, 24, 15, 30, 15, "#38BDF8")
            sparkles = [(13, 3, "#FFFFFF"), (41, 3, "#FFFFFF"), (57, 14, "#67E8F9"), (7, 36, "#BAE6FD")]

        elif enemy_id == "boss_2":
            # 👑 魔王 #2：若陀龍王・岩脈甦醒（高聳稜面黃金晶柱背刺、玄岩龍甲與熾熱岩脈裂紋）
            for sx, sy, sh in ((18, 20, 14), (27, 15, 17), (37, 15, 17), (46, 20, 14)):
                _fill_trapezoid(g, sy - sh + 5, sy + 7, sx, sx, sx - 5, sx + 5, "#B45309")
                _fill_trapezoid(g, sy - sh + 7, sy + 5, sx, sx, sx - 3, sx + 3, "#FACC15")
                _draw_line_px(g, sx, sy - sh + 6, sx, sy + 3, "#FEF9C3")
            _fill_ellipse(g, 32, 38, 23, 15, "#451A03")
            _fill_ellipse(g, 32, 36, 20, 12, "#78350F")
            _fill_ellipse(g, 32, 40, 15, 8, "#92400E")
            _draw_line_px(g, 14, 35, 25, 40, "#F59E0B")
            _draw_line_px(g, 50, 35, 39, 40, "#F59E0B")
            _draw_line_px(g, 23, 43, 41, 43, "#FEF08A")
            _fill_trapezoid(g, 40, 57, 10, 23, 7, 21, "#451A03")
            _fill_trapezoid(g, 40, 57, 41, 54, 43, 57, "#451A03")
            _fill_rect(g, 12, 44, 19, 51, "#92400E")
            _fill_rect(g, 45, 44, 52, 51, "#92400E")
            for cx_claw in (8, 13, 18, 45, 50, 55):
                _fill_trapezoid(g, 55, 59, cx_claw, cx_claw, cx_claw - 1, cx_claw + 1, "#FEF08A")
            _fill_ellipse(g, 32, 27, 14, 9.5, "#78350F")
            _fill_ellipse(g, 32, 25, 11.5, 7.2, "#B45309")
            _draw_line_px(g, 21, 22, 10, 12, "#F59E0B")
            _draw_line_px(g, 22, 21, 11, 11, "#FEF08A")
            _draw_line_px(g, 43, 22, 54, 12, "#F59E0B")
            _draw_line_px(g, 42, 21, 53, 11, "#FEF08A")
            _fill_rect(g, 23, 25, 27, 27, "#FEF08A")
            _set_px(g, 25, 26, "#FFFFFF")
            _fill_rect(g, 37, 25, 41, 27, "#FEF08A")
            _set_px(g, 39, 26, "#FFFFFF")
            _fill_rect(g, 24, 31, 40, 35, "#1C1917")
            for fx in (26, 30, 34, 38):
                _set_px(g, fx, 31, "#FEF9C3")
                _set_px(g, fx, 34, "#FEF08A")
            sparkles = [(27, 2, "#FEF08A"), (37, 2, "#FEF08A"), (8, 29, "#F59E0B"), (56, 29, "#F59E0B")]

        elif enemy_id == "boss_3":
            # 👑 魔王 #3：禍津御建鳴神命・影之試煉（巨大諸願百眼之輪、精細動漫比例將軍鎧甲與雙雷巨刃）
            for deg in range(0, 360, 5):
                rad = deg * 3.14159265 / 180.0
                rx_p = int(round(32 + 23 * _m.cos(rad)))
                ry_p = int(round(29 + 23 * _m.sin(rad)))
                _set_px(g, rx_p, ry_p, "#A855F7")
                rx2 = int(round(32 + 21.5 * _m.cos(rad)))
                ry2 = int(round(29 + 21.5 * _m.sin(rad)))
                _set_px(g, rx2, ry2, "#E879F9" if deg % 30 == 0 else "#7E22CE")
            for deg in (270, 30, 150):
                rad = deg * 3.14159265 / 180.0
                _fill_ellipse(g, 32 + 23 * _m.cos(rad), 29 + 23 * _m.sin(rad), 2.8, 2.8, "#FDE047")
            # 飄逸長髮＋收腰黑紫金邊將軍鎧甲
            _fill_trapezoid(g, 16, 52, 22, 42, 16, 48, "#3B0764")
            _fill_trapezoid(g, 28, 57, 22, 42, 15, 49, "#1E1B4B")
            _fill_trapezoid(g, 29, 55, 24, 40, 19, 45, "#581C87")
            _fill_trapezoid(g, 30, 45, 27, 37, 28, 36, "#9333EA")
            _draw_line_px(g, 16, 54, 48, 54, "#FBBF24")
            _fill_ellipse(g, 21, 30, 4.8, 2.8, "#F59E0B")
            _fill_ellipse(g, 43, 30, 4.8, 2.8, "#F59E0B")
            _fill_rect(g, 25, 39, 39, 42, "#F59E0B")
            _fill_ellipse(g, 32, 40, 2.6, 2.6, "#E879F9")
            # 精緻瓜子臉與發光紫眸＋金花髮飾
            _fill_ellipse(g, 32, 19, 7.6, 7.2, SKIN)
            _fill_trapezoid(g, 21, 26, 26, 38, 29, 35, SKIN)
            _fill_ellipse(g, 32, 14, 8.8, 5.2, "#5B21B6")
            _draw_line_px(g, 26, 13, 38, 13, "#A855F7")
            for ex in (27, 34):
                _fill_rect(g, ex, 19, ex + 2, 21, "#A855F7")
                _fill_rect(g, ex, 19, ex + 2, 19, "#1E1628")
                _set_px(g, ex + 2, 20, "#FFFFFF")
            _fill_ellipse(g, 39, 14, 2.6, 2.6, "#FBBF24")
            # 雙側無縫雷霆巨刃
            _draw_line_px(g, 45, 45, 59, 8, "#C084FC")
            _draw_line_px(g, 46, 45, 60, 8, "#E879F9")
            _draw_line_px(g, 44, 44, 58, 9, "#FFFFFF")
            _draw_line_px(g, 19, 45, 5, 16, "#A855F7")
            _draw_line_px(g, 18, 45, 4, 16, "#E879F9")
            _draw_line_px(g, 19, 44, 6, 17, "#FFFFFF")
            sparkles = [(60, 6, "#FFFFFF"), (4, 14, "#FFFFFF"), (32, 4, "#FDE047"), (54, 25, "#E879F9")]

        else:
            # 👑 魔王 #4：吞星之鯨・原始胎海終局（流線深空巨鯨、螺旋晶角、星雲繁星腹紋與飄逸宇宙鰭尾）
            _fill_ellipse(g, 34, 32, 23, 13.5, "#1E1B4B")
            _fill_ellipse(g, 32, 30, 20, 10.5, "#312E81")
            _fill_ellipse(g, 28, 28, 15, 7.5, "#4338CA")
            _fill_ellipse(g, 33, 38, 17, 6.8, "#0284C7")
            _fill_ellipse(g, 32, 39, 14, 4.8, "#38BDF8")
            _fill_ellipse(g, 31, 40, 9.5, 3.0, "#BAE6FD")
            _fill_trapezoid(g, 10, 24, 32, 36, 25, 40, "#4338CA")
            _draw_line_px(g, 33, 11, 27, 23, "#60A5FA")
            _fill_trapezoid(g, 37, 55, 23, 32, 12, 25, "#1E3A8A")
            _draw_line_px(g, 25, 40, 15, 53, "#38BDF8")
            _fill_trapezoid(g, 15, 31, 55, 61, 49, 55, "#4338CA")
            _fill_trapezoid(g, 31, 47, 49, 55, 55, 61, "#312E81")
            _draw_line_px(g, 53, 25, 60, 16, "#7DD3FC")
            _draw_line_px(g, 53, 38, 60, 46, "#7DD3FC")
            # 貫穿星海的螺旋發光獨角
            _draw_line_px(g, 14, 30, 2, 21, "#38BDF8")
            _draw_line_px(g, 14, 29, 3, 20, "#E0F2FE")
            _draw_line_px(g, 15, 31, 4, 22, "#FFFFFF")
            _fill_ellipse(g, 19, 30, 2.6, 2.2, "#FACC15")
            _set_px(g, 19, 30, "#FFFFFF")
            for gx in (25, 28, 31):
                _draw_line_px(g, gx, 32, gx + 1, 37, "#7DD3FC")
            for sx, sy in ((23, 25), (30, 23), (38, 27), (45, 30), (36, 36), (27, 38)):
                _set_px(g, sx, sy, "#FEF08A")
            sparkles = [(2, 19, "#FFFFFF"), (11, 13, "#7DD3FC"), (48, 12, "#FEF08A"), (60, 31, "#E0F2FE")]

    _add_tinted_outline(g, "#161024")
    for sx, sy, scol in sparkles:
        _set_px(g, sx, sy, scol)
        _set_px(g, sx + 1, sy, _mix_hex(scol, "#FFFFFF", 0.5))
    return g


def _parse_tk_rgb(val: Any) -> Tuple[int, int, int]:
    """將 tk.PhotoImage.get(x, y) 的回傳值轉為 (r, g, b)。"""
    if isinstance(val, tuple):
        return int(val[0]), int(val[1]), int(val[2])
    if isinstance(val, str):
        parts = val.strip().split()
        if len(parts) >= 3:
            return int(parts[0]), int(parts[1]), int(parts[2])
    return 0, 0, 0


def _load_custom_photo(
    img_path: Path,
    target_w: int,
    target_h: int,
    unlocked: bool = True,
) -> Optional[tk.PhotoImage]:
    """
    載入使用者自訂 PNG/GIF 圖片並等比例縮放至 target_w × target_h 置中畫布：
    - 無需安裝 Pillow 即可支援任意大小 PNG/GIF 縮放（縮小採 2×2 超取樣平滑化）
    - 若偵測到四角為統一純色背景（例如圓形截圖底色），自動從四角洪泛去背成透明
    - 支援 unlocked=False 未獲得角色的暗化剪影
    """
    try:
        src = tk.PhotoImage(file=str(img_path))
    except Exception:
        return None

    sw, sh = src.width(), src.height()
    if sw <= 0 or sh <= 0:
        return None

    scale = min(target_w / sw, target_h / sh)
    dw = max(1, int(round(sw * scale)))
    dh = max(1, int(round(sh * scale)))
    off_x = (target_w - dw) // 2
    off_y = (target_h - dh) // 2

    # 檢查原始圖片四角是否皆為不透明且近似相同純色（圓形頭像截圖自動去背用）
    corner_bg: Optional[Tuple[int, int, int]] = None
    c_pts = ((0, 0), (sw - 1, 0), (0, sh - 1), (sw - 1, sh - 1))
    if all(not src.transparency_get(cx, cy) for cx, cy in c_pts):
        c_cols = [_parse_tk_rgb(src.get(cx, cy)) for cx, cy in c_pts]
        base = c_cols[0]
        if all(
            abs(c[0] - base[0]) + abs(c[1] - base[1]) + abs(c[2] - base[2]) <= 30
            for c in c_cols
        ):
            corner_bg = base

    # 取樣縮放到 dw × dh 像素網格（None 代表透明）
    grid: List[List[Optional[Tuple[int, int, int]]]] = [[None] * dw for _ in range(dh)]
    downsample = scale < 0.85

    for dy in range(dh):
        sy_f = (dy + 0.5) * sh / dh
        sy0 = max(0, min(sh - 1, int(sy_f)))
        for dx in range(dw):
            sx_f = (dx + 0.5) * sw / dw
            sx0 = max(0, min(sw - 1, int(sx_f)))
            if src.transparency_get(sx0, sy0):
                continue
            if downsample:
                rs = gs = bs = cnt = 0
                for oy in (-0.25, 0.25):
                    py = max(0, min(sh - 1, int(round(sy_f + oy * sh / dh))))
                    for ox in (-0.25, 0.25):
                        px = max(0, min(sw - 1, int(round(sx_f + ox * sw / dw))))
                        if not src.transparency_get(px, py):
                            r, g, b = _parse_tk_rgb(src.get(px, py))
                            rs += r
                            gs += g
                            bs += b
                            cnt += 1
                if cnt > 0:
                    grid[dy][dx] = (rs // cnt, gs // cnt, bs // cnt)
            else:
                grid[dy][dx] = _parse_tk_rgb(src.get(sx0, sy0))

    # 若四角為純色背景（例如遊戲圓形頭像裁圖），從四角向內洪泛去背，保留圓形主體內部色彩
    if corner_bg is not None and dw >= 8 and dh >= 8:
        visited = [[False] * dw for _ in range(dh)]
        q: deque[Tuple[int, int]] = deque()
        for cx, cy in ((0, 0), (dw - 1, 0), (0, dh - 1), (dw - 1, dh - 1)):
            visited[cy][cx] = True
            q.append((cx, cy))
        br, bg_c, bb = corner_bg
        while q:
            px, py = q.popleft()
            col = grid[py][px]
            if col is None:
                continue
            if abs(col[0] - br) + abs(col[1] - bg_c) + abs(col[2] - bb) > 36:
                continue
            grid[py][px] = None
            for nx, ny in ((px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)):
                if 0 <= nx < dw and 0 <= ny < dh and not visited[ny][nx]:
                    visited[ny][nx] = True
                    q.append((nx, ny))

    dst = tk.PhotoImage(width=target_w, height=target_h)
    for dy in range(dh):
        row_hex: List[str] = []
        for dx in range(dw):
            col = grid[dy][dx]
            if col is None:
                row_hex.append("")
            else:
                hex_c = f"#{col[0]:02x}{col[1]:02x}{col[2]:02x}"
                row_hex.append(hex_c if unlocked else _darken_for_lock(hex_c))
        x = 0
        while x < dw:
            if not row_hex[x]:
                x += 1
                continue
            x_start = x
            seg = []
            while x < dw and row_hex[x]:
                seg.append(row_hex[x])
                x += 1
            dst.put("{" + " ".join(seg) + "}", to=(off_x + x_start, off_y + dy))
    return dst


class PixelSpriteCache:
    """快取所有 PhotoImage 引用（優先載入 assets/ 自訂圖片，否則由內建像素模型生成）。"""

    def __init__(self) -> None:
        self._cache: Dict[Tuple[Any, ...], tk.PhotoImage] = {}

    def find_custom_sprite_path(self, category: str, char_id: str) -> Optional[Path]:
        """搜尋 assets/<category>/<char_id>.png|gif（portraits 亦相容 assets/<char_id>.png）。"""
        search_dirs = [ASSETS_DIR / category]
        if category == "portraits":
            search_dirs.append(ASSETS_DIR)
        for folder in search_dirs:
            if not folder.exists():
                continue
            for ext in CUSTOM_IMAGE_EXTS:
                candidate = folder / f"{char_id}{ext}"
                if candidate.is_file():
                    return candidate
        return None

    def has_custom_sprite(self, category: str, char_id: str) -> bool:
        return self.find_custom_sprite_path(category, char_id) is not None

    def get_character_sprite(
        self, char_id: str, zoom: int = 2, unlocked: bool = True, facing: str = "down"
    ) -> tk.PhotoImage:
        key = ("char", char_id, zoom, unlocked, facing)
        if key not in self._cache:
            custom_path = self.find_custom_sprite_path("chibi", char_id)
            img = (
                _load_custom_photo(custom_path, 26 * zoom, 32 * zoom, unlocked=unlocked)
                if custom_path is not None
                else None
            )
            if img is None:
                cfg = PIXEL_CHAR_STYLES.get(char_id, PIXEL_CHAR_STYLES["traveler"])
                grid = _build_chibi_character_grid(cfg, facing=facing)
                img = _grid_to_photo(grid, zoom=zoom, unlocked=unlocked)
            self._cache[key] = img
        return self._cache[key]

    def get_bust_portrait_sprite(
        self, char_id: str, zoom: int = 2, unlocked: bool = True
    ) -> tk.PhotoImage:
        """取得 40×40 半身頭像（優先載入 assets/portraits/<char_id>.png）。"""
        key = ("bust", char_id, zoom, unlocked)
        if key not in self._cache:
            custom_path = self.find_custom_sprite_path("portraits", char_id)
            img = (
                _load_custom_photo(custom_path, 40 * zoom, 40 * zoom, unlocked=unlocked)
                if custom_path is not None
                else None
            )
            if img is None:
                cfg = PIXEL_CHAR_STYLES.get(char_id, PIXEL_CHAR_STYLES["traveler"])
                grid = _build_bust_portrait_grid(cfg)
                img = _grid_to_photo(grid, zoom=zoom, unlocked=unlocked)
            self._cache[key] = img
        return self._cache[key]

    def get_full_body_sprite(
        self,
        char_id: str,
        weapon_type: str = "單手劍",
        rarity: int = 1,
        zoom: int = 2,
    ) -> tk.PhotoImage:
        key = ("fullbody", char_id, weapon_type, rarity, zoom)
        if key not in self._cache:
            custom_path = self.find_custom_sprite_path("fullbody", char_id)
            img = (
                _load_custom_photo(custom_path, 84 * zoom, 90 * zoom, unlocked=True)
                if custom_path is not None
                else None
            )
            if img is None:
                cfg = PIXEL_CHAR_STYLES.get(char_id, PIXEL_CHAR_STYLES["traveler"])
                rarity_pal = {
                    1: ("#CBD5E1", "#94A3B8", "#64748B"),
                    3: ("#BAE6FD", "#38BDF8", "#0284C7"),
                    4: ("#F3E8FF", "#C084FC", "#9333EA"),
                    5: ("#FEF3C7", "#FBBF24", "#D97706"),
                }.get(rarity, ("#CBD5E1", "#94A3B8", "#64748B"))
                grid = _build_full_body_hero_grid(cfg, weapon_type=weapon_type, weapon_colors=rarity_pal)
                img = _grid_to_photo(grid, zoom=zoom, unlocked=True)
            self._cache[key] = img
        return self._cache[key]

    def get_npc_sprite(self, npc_id: str, kind: str, zoom: int = 1) -> tk.PhotoImage:
        key = ("npc_hd", npc_id, kind, zoom)
        if key not in self._cache:
            grid = _build_npc_sprite_grid(npc_id, kind)
            self._cache[key] = _grid_to_photo(grid, zoom=zoom, unlocked=True)
        return self._cache[key]

    def get_enemy_sprite(self, enemy_id: str, is_boss: bool, zoom: int = 1) -> tk.PhotoImage:
        key = ("enemy", enemy_id, is_boss, zoom)
        if key not in self._cache:
            grid = _build_monster_grid(enemy_id, is_boss=is_boss)
            self._cache[key] = _grid_to_photo(grid, zoom=zoom, unlocked=True)
        return self._cache[key]

    def get_weapon_sprite(
        self,
        weapon_type: str,
        rarity: int = 1,
        is_boss_drop: bool = False,
        zoom: int = 1,
        unlocked: bool = True,
        weapon_id: Optional[str] = None,
        target_size: Optional[int] = None,
    ) -> tk.PhotoImage:
        """取得快取的像素武器圖示（優先載入 assets/weapons/<weapon_id>.png，否則使用內建 36×36 像素模型）。"""
        size_px = target_size if target_size else 44 * zoom
        key = ("weapon_px", weapon_id or "", weapon_type, rarity, is_boss_drop, size_px, unlocked)
        if key not in self._cache:
            img: Optional[tk.PhotoImage] = None
            if weapon_id:
                custom_path = self.find_custom_sprite_path("weapons", weapon_id)
                if custom_path is not None:
                    img = _load_custom_photo(custom_path, size_px, size_px, unlocked=unlocked)
            if img is None:
                grid = _build_weapon_icon_grid(weapon_type, rarity=rarity, is_boss_drop=is_boss_drop)
                img = _grid_to_photo(grid, zoom=zoom, unlocked=unlocked)
            self._cache[key] = img
        return self._cache[key]

    def get_region_map_image(
        self, region_id: str, target_w: int, target_h: int
    ) -> Optional[tk.PhotoImage]:
        """載入並以原生 Tk C-level 縮放快取 16-bit JRPG 島嶼像素世界地圖（支援滿版不卡頓）。"""
        raw_key = ("map_raw", region_id)
        if raw_key not in self._cache:
            map_path = self.find_custom_sprite_path("maps", region_id)
            if map_path is None:
                return None
            try:
                self._cache[raw_key] = tk.PhotoImage(file=str(map_path))
            except Exception:
                return None
        raw = self._cache[raw_key]
        sw, sh = raw.width(), raw.height()
        if sw <= 0 or sh <= 0:
            return None

        # 以 0.5 倍率步進（den=2）計算滿版涵蓋 target_w × target_h 的最近鄰整數縮放，保留銳利像素感
        import math as _m
        den = 2
        num_x = max(2, min(12, _m.ceil(max(1, target_w) * den / sw)))
        num_y = max(2, min(12, _m.ceil(max(1, target_h) * den / sh)))
        if num_x % 2 == 0 and num_y % 2 == 0:
            num_x //= 2
            num_y //= 2
            den = 1

        scaled_key = ("map_scaled", region_id, num_x, num_y, den)
        if scaled_key not in self._cache:
            # 清理同一地區舊尺寸快取，避免拖曳視窗時累積過多大圖
            stale = [k for k in self._cache if isinstance(k, tuple) and len(k) >= 2 and k[0] == "map_scaled" and k[1] == region_id]
            for sk in stale:
                self._cache.pop(sk, None)
            img = raw.zoom(num_x, num_y) if (num_x > 1 or num_y > 1) else raw
            if den > 1:
                img = img.subsample(den, den)
            self._cache[scaled_key] = img
        return self._cache[scaled_key]

    def get_banner_poster(self, banner_type: str) -> Optional[tk.PhotoImage]:
        """載入並快取祈願活動海報（assets/banners/char_banner.png | weapon_banner.png）。"""
        key = ("banner_poster", banner_type)
        if key not in self._cache:
            fname = "char_banner" if banner_type == "char" else "weapon_banner"
            path = self.find_custom_sprite_path("banners", fname)
            if path is None:
                return None
            try:
                self._cache[key] = tk.PhotoImage(file=str(path))
            except Exception:
                return None
        return self._cache[key]

    def get_npc_portrait(self, npc_id: str, target_size: int = 210) -> Optional[tk.PhotoImage]:
        """載入並快取對話 NPC 高精細像素立繪（assets/npcs/<npc_id>.png）。"""
        key = ("npc_portrait", npc_id, target_size)
        if key not in self._cache:
            path = self.find_custom_sprite_path("npcs", npc_id)
            if path is None:
                return None
            img = _load_custom_photo(path, target_size, target_size, unlocked=True)
            if img is None:
                return None
            self._cache[key] = img
        return self._cache[key]

    def get_full_bleed_portrait(self, char_id: str, size: int = 76) -> Optional[tk.PhotoImage]:
        """將 portraits/<char_id>.png 以滿版不裁背景方式等比縮放填滿 size × size（適用派蒙全圖頭像）。"""
        key = ("full_bleed_portrait", char_id, size)
        if key not in self._cache:
            path = self.find_custom_sprite_path("portraits", char_id)
            if path is None:
                return None
            try:
                src = tk.PhotoImage(file=str(path))
            except Exception:
                return None
            sw, sh = src.width(), src.height()
            if sw <= 0 or sh <= 0:
                return None
            dst = tk.PhotoImage(width=size, height=size)
            for dy in range(size):
                sy = max(0, min(sh - 1, int((dy + 0.5) * sh / size)))
                row_cols: List[str] = []
                for dx in range(size):
                    sx = max(0, min(sw - 1, int((dx + 0.5) * sw / size)))
                    r, g, b = _parse_tk_rgb(src.get(sx, sy))
                    row_cols.append(f"#{r:02x}{g:02x}{b:02x}")
                dst.put("{" + " ".join(row_cols) + "}", to=(0, dy))
            self._cache[key] = dst
        return self._cache[key]

    def get_enemy_artwork(self, enemy_id: str, target_size: int = 210) -> Optional[tk.PhotoImage]:
        """載入並快取魔物／魔王高精細像素大立繪（assets/enemies/<enemy_id>.png）。"""
        key = ("enemy_art", enemy_id, target_size)
        if key not in self._cache:
            path = self.find_custom_sprite_path("enemies", enemy_id)
            if path is None:
                return None
            img = _load_custom_photo(path, target_size, target_size, unlocked=True)
            if img is None:
                return None
            self._cache[key] = img
        return self._cache[key]

    def get_cover_banner(self, target_w: int = 1200, target_h: int = 380) -> Optional[tk.PhotoImage]:
        """載入並以滿版覆蓋（object-fit: cover）等比縮放快取超寬螢幕待機封面，確保四周零黑邊。"""
        raw_key = ("cover_banner_raw",)
        if raw_key not in self._cache:
            path = self.find_custom_sprite_path("banners", "cover_banner")
            if path is None:
                return None
            try:
                self._cache[raw_key] = tk.PhotoImage(file=str(path))
            except Exception:
                return None
        raw = self._cache[raw_key]
        sw, sh = raw.width(), raw.height()
        if sw <= 0 or sh <= 0:
            return None

        # CSS object-fit: cover — 確保縮放後寬高皆 >= 畫布尺寸，絕不出現左右或上下黑洞
        import math as _m
        req_scale = max(max(target_w, 400) / sw, max(target_h, 220) / sh)
        den = 4
        num = max(2, min(10, _m.ceil(req_scale * den)))
        g_div = _m.gcd(num, den)
        num //= g_div
        den //= g_div

        s_key = ("cover_banner_cover", num, den)
        if s_key not in self._cache:
            stale = [k for k in self._cache if isinstance(k, tuple) and len(k) >= 1 and k[0] == "cover_banner_cover"]
            for sk in stale:
                self._cache.pop(sk, None)
            img = raw.zoom(num, num) if num > 1 else raw
            if den > 1:
                img = img.subsample(den, den)
            self._cache[s_key] = img
        return self._cache[s_key]


def _build_weapon_icon_grid(
    weapon_type: str, rarity: int = 1, is_boss_drop: bool = False
) -> List[List[Optional[str]]]:
    """建構 36×36 高精細像素武器圖示（雙色金屬反光刃面、雕花護手寶石、流蘇槍纓、反曲弓與奧術法典）。"""
    import math as _m

    g = _make_grid(36, 36)
    if is_boss_drop:
        blade_hi, blade_mid, blade_d = "#E0F2FE", "#38BDF8", "#0369A1"
        gold_hi, gold_mid, gold_d = "#FEF9C3", "#FBBF24", "#B45309"
        gem_col, glow_col = "#7DD3FC", "#FFFFFF"
    elif rarity >= 5:
        blade_hi, blade_mid, blade_d = "#FEF9C3", "#FBBF24", "#B45309"
        gold_hi, gold_mid, gold_d = "#FFFBEB", "#F59E0B", "#78350F"
        gem_col, glow_col = "#EF4444", "#FEF08A"
    elif rarity == 4:
        blade_hi, blade_mid, blade_d = "#F3E8FF", "#C084FC", "#6B21A8"
        gold_hi, gold_mid, gold_d = "#FEF08A", "#F59E0B", "#78350F"
        gem_col, glow_col = "#E879F9", "#F5D0FE"
    elif rarity == 3:
        blade_hi, blade_mid, blade_d = "#E0F2FE", "#38BDF8", "#0369A1"
        gold_hi, gold_mid, gold_d = "#E2E8F0", "#94A3B8", "#475569"
        gem_col, glow_col = "#38BDF8", "#BAE6FD"
    else:
        blade_hi, blade_mid, blade_d = "#F8FAFC", "#CBD5E1", "#64748B"
        gold_hi, gold_mid, gold_d = "#CBD5E1", "#94A3B8", "#475569"
        gem_col, glow_col = "#94A3B8", "#E2E8F0"

    sparkles: List[Tuple[int, int, str]] = []

    if weapon_type == "單手劍":
        # 銳利斜刃單手劍（連續無縫斜切雙色刃面＋中脊白光＋翼形雕花護手＋中央寶石＋纏柄劍首）
        _draw_line_px(g, 11, 22, 30, 3, blade_hi)
        _draw_line_px(g, 12, 22, 31, 3, blade_hi)
        _draw_line_px(g, 12, 23, 31, 4, "#FFFFFF")
        _draw_line_px(g, 13, 23, 31, 5, blade_mid)
        _draw_line_px(g, 13, 24, 30, 7, blade_d)
        _set_px(g, 32, 3, "#FFFFFF")
        # 翼形護手
        _draw_line_px(g, 7, 18, 17, 28, gold_d)
        _draw_line_px(g, 8, 17, 18, 27, gold_mid)
        _draw_line_px(g, 9, 17, 16, 24, gold_hi)
        # 劍格中央寶石
        _fill_ellipse(g, 12, 23, 1.8, 1.8, gem_col)
        _set_px(g, 12, 22, "#FFFFFF")
        # 皮革纏柄與劍首配重球
        _draw_line_px(g, 11, 24, 6, 29, "#451A03")
        _draw_line_px(g, 10, 24, 6, 28, "#78350F")
        _fill_ellipse(g, 5, 30, 1.8, 1.8, gold_mid)
        _set_px(g, 5, 29, gold_hi)
        if rarity >= 4 or is_boss_drop:
            sparkles = [(32, 2, glow_col), (26, 13, glow_col), (18, 7, "#FFFFFF")]

    elif weapon_type == "長槍":
        # 長槍（螺旋金紋槍柄＋雙層緋紅流蘇＋柳葉雙刃槍頭＋配重尾錐）
        _draw_line_px(g, 4, 31, 24, 11, "#78350F")
        _draw_line_px(g, 5, 31, 25, 11, "#B45309")
        for k in (9, 14, 19):
            _set_px(g, k, 35 - k, gold_hi)
        # 緋紅流蘇槍纓
        _fill_trapezoid(g, 13, 21, 21, 24, 17, 22, "#DC2626")
        _draw_line_px(g, 22, 14, 19, 20, "#FCA5A5")
        _draw_line_px(g, 18, 21, 21, 21, gold_hi)
        # 柳葉雙刃槍頭（連續無縫寬刃）
        _draw_line_px(g, 22, 11, 30, 3, blade_hi)
        _draw_line_px(g, 23, 11, 31, 3, blade_hi)
        _draw_line_px(g, 23, 12, 32, 3, "#FFFFFF")
        _draw_line_px(g, 24, 12, 31, 5, blade_mid)
        _draw_line_px(g, 24, 13, 30, 7, blade_d)
        _fill_ellipse(g, 27, 8, 2.2, 1.8, blade_hi)
        _draw_line_px(g, 24, 11, 32, 3, "#FFFFFF")
        # 金飾喉箍與尾錐
        _fill_ellipse(g, 23, 12, 2.2, 2.2, gold_mid)
        _set_px(g, 23, 11, gem_col)
        _fill_ellipse(g, 4, 31, 1.8, 1.8, blade_mid)
        _set_px(g, 3, 32, blade_hi)
        if rarity >= 4 or is_boss_drop:
            sparkles = [(32, 2, glow_col), (28, 11, "#FFFFFF")]

    elif weapon_type == "弓":
        # 流線雙弧反曲弓＋上下金翼弓梢＋繃緊弓弦＋羽箭與發光稜形箭頭
        for step in range(27):
            y = 4 + step
            u = (y - 17) / 13.0
            curve = 7.5 * (1.0 - u * u) + 2.4 * _m.sin(abs(u) * 3.14159)
            bx = int(round(17 + curve))
            c_mid = gold_mid if abs(u) < 0.18 else blade_mid
            _set_px(g, bx - 1, y, blade_d)
            _set_px(g, bx, y, c_mid)
            _set_px(g, bx + 1, y, blade_hi)
        # 上下反曲弓翼
        _fill_trapezoid(g, 3, 6, 19, 23, 17, 21, gold_mid)
        _set_px(g, 22, 4, gold_hi)
        _fill_trapezoid(g, 29, 32, 17, 21, 19, 23, gold_mid)
        _set_px(g, 22, 31, gold_hi)
        # 弓弦
        _draw_line_px(g, 18, 5, 13, 17, "#E0F2FE")
        _draw_line_px(g, 13, 17, 18, 30, "#E0F2FE")
        # 搭弦羽箭
        _draw_line_px(g, 6, 17, 29, 17, blade_mid)
        _draw_line_px(g, 7, 16, 28, 16, "#FFFFFF")
        _draw_line_px(g, 5, 15, 9, 16, gold_hi)
        _draw_line_px(g, 5, 19, 9, 18, gold_hi)
        # 銳利元素箭頭
        _fill_trapezoid(g, 14, 17, 27, 27, 26, 32, gem_col)
        _fill_trapezoid(g, 17, 20, 26, 32, 27, 27, blade_hi)
        _set_px(g, 32, 17, "#FFFFFF")
        if rarity >= 4 or is_boss_drop:
            sparkles = [(32, 12, glow_col), (26, 8, "#FFFFFF"), (26, 26, glow_col)]

    else:
        # 法器：4★/5★ 為懸浮稜面奧術晶核＋金色符文雙翼；1★/3★ 為鎏金魔法典籍
        cx, cy = 18, 18
        if rarity >= 4 or is_boss_drop:
            for deg in range(0, 360, 20):
                rad = deg * 3.14159265 / 180.0
                rx = int(round(cx + 12 * _m.cos(rad)))
                ry = int(round(cy + 12 * _m.sin(rad)))
                _set_px(g, rx, ry, gold_hi if deg % 40 == 0 else blade_hi)
            # 兩側新月金翼
            for deg in range(-55, 56, 10):
                rad = deg * 3.14159265 / 180.0
                _set_px(g, int(round(cx + 9 * _m.cos(rad))), int(round(cy + 9 * _m.sin(rad))), gold_mid)
                _set_px(g, int(round(cx - 9 * _m.cos(rad))), int(round(cy + 9 * _m.sin(rad))), gold_mid)
            # 中央八面體菱形元素晶核
            for dy in range(-6, 7):
                hw = 6 - abs(dy)
                for dx in range(-hw, hw + 1):
                    if abs(dx) == hw:
                        col = gold_mid
                    elif dx <= 0 and dy <= 0:
                        col = "#FFFFFF"
                    elif abs(dx) <= 2 and abs(dy) <= 2:
                        col = gem_col
                    else:
                        col = blade_mid
                    _set_px(g, cx + dx, cy + dy, col)
            sparkles = [(18, 3, "#FFFFFF"), (31, 11, glow_col), (5, 25, glow_col)]
        else:
            # 精裝鎏金魔法書
            _fill_trapezoid(g, 9, 27, 8, 28, 6, 30, blade_d)
            _fill_trapezoid(g, 10, 26, 10, 26, 8, 28, blade_mid)
            _fill_rect(g, 17, 10, 19, 26, gold_d)
            _fill_rect(g, 10, 10, 26, 11, gold_hi)
            _fill_rect(g, 8, 25, 28, 26, gold_mid)
            _fill_ellipse(g, 18, 18, 3.2, 3.2, gem_col)
            _set_px(g, 18, 17, "#FFFFFF")

    _add_tinted_outline(g, "#1A1326")
    for sx, sy, scol in sparkles:
        _set_px(g, sx, sy, scol)
    return g


SPRITE_CACHE = PixelSpriteCache()
