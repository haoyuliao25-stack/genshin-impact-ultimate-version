"""
gui_app.py
==========
《提瓦特奇幻冒險 RPG》升級版視窗介面（Tkinter）：
1. 星空背景 + 參考《原神》標誌的待機封面（可輸入玩家名稱、讀取存檔、領取新手 50 金幣禮包）
2. 圍繞式精美主視窗佈局：
   - 上方資訊列：玩家名稱、區域、金幣、魔王進度、儲存進度按鈕、Task 4 結算按鈕
   - 左側邊欄：出戰隊伍角色頭像、武器外觀圖示、雙人元素反應、派蒙嚮導快捷卡
   - 右側邊欄：五大地區地圖快速切換欄（點擊即切換對應區域地圖）+ Task 2《旅行者見聞錄》
   - 中央主舞台：5 大區域第三人稱 WASD 探索地圖（含玩家、NPC、怪物與魔王）、NPC 對話、派蒙嚮導、亮暗角色武器圖鑑、回合制戰鬥競技場、雙祈願池與聖遺物圖示管理
"""

from __future__ import annotations

import math
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext
from typing import Any, Dict, List, Optional, Tuple

from combat_engine import (
    ELEMENT_REACTIONS_CATALOG,
    BattleSession,
    build_paimon_context,
    compute_character_stats,
    heal_party_at_statue,
    resolve_elemental_reaction,
)
from gacha_system import (
    COMPANION_BOND_ATK_BONUS,
    COMPANION_BOND_STEP,
    COMPANION_BOND_THRESHOLD,
    CONSOLATION_COINS,
    MAX_NPC_REWARD_CHATS_PER_CYCLE,
    NPC_CHAT_REWARD_COINS,
    PULL_HIT_RATE,
    SAVES_DIR,
    SINGLE_PULL_COST,
    STARTER_COINS,
    TEN_PULL_COST,
    GameDatabase,
    GameState,
    list_save_slots,
)
from llm_engine import LLMEngine
from pixel_sprites import SPRITE_CACHE
from visual_assets import (
    ARTIFACT_SET_PALETTES,
    ELEMENT_PALETTES,
    REGION_WORLD_THEMES,
    draw_artifact_icon,
    draw_burst_cutscene_frame,
    draw_character_portrait,
    draw_cover_art,
    draw_element_symbol,
    draw_enemy_portrait,
    draw_full_body_pixel_showcase,
    draw_paimon_portrait,
    draw_regional_third_person_map,
    draw_weapon_icon,
    get_region_entities,
)

# 現代星穹深邃玻璃擬態 × 香檳流金現代遊戲 UI 主題（HoYo / Modern RPG Aesthetic）
BG_DARK = "#0B1120"
BG_PANEL = "#11192E"
BG_CARD = "#19243E"
BG_CARD_ALT = "#213052"
BG_TEXTBOX = "#0D1426"
BORDER_GOLD = "#E2B55A"
BORDER_SLATE = "#2B3C63"
TEXT_MAIN = "#F1F5F9"
TEXT_MUTED = "#94A3B8"
TEXT_GOLD = "#F5CE7A"
TEXT_TEAL = "#34D399"
TEXT_SKY = "#38BDF8"
TEXT_ROSE = "#FB7185"
BTN_PRIMARY = "#2563EB"
BTN_GOLD = "#D99B26"
BTN_DANGER = "#E11D48"
BTN_SUCCESS = "#059669"

FONT_TITLE = ("Microsoft JhengHei UI", 20, "bold")
FONT_H1 = ("Microsoft JhengHei UI", 13, "bold")
FONT_H2 = ("Microsoft JhengHei UI", 11, "bold")
FONT_BODY = ("Microsoft JhengHei UI", 10)
FONT_SMALL = ("Microsoft JhengHei UI", 9)


class TeyvatRPGApp:
    """提瓦特奇幻冒險 RPG 主視窗控制器。"""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("《原神：提瓦特奇幻冒險 RPG》— 第三人稱探索 × Lab 2.2 四任務鏈")
        self.root.geometry("1320x800")
        self.root.minsize(1160, 700)
        self.root.configure(bg=BG_DARK)

        self.db = GameDatabase()
        self.state = GameState(self.db)
        self.llm = LLMEngine()

        self.llm_busy = False
        self.burst_animating = False
        self.current_center_tab = "hub"
        self.battle_session: Optional[BattleSession] = None
        self.battle_actor_idx = 0
        self.chat_history_lines: List[str] = []
        self.paimon_history_lines: List[str] = []
        self.cover_phase = 0
        self.cover_anim_job: Optional[str] = None
        self._cover_canvas: Optional[tk.Canvas] = None
        self._world_canvas: Optional[tk.Canvas] = None
        self._nearby_banner_var = tk.StringVar(value="")
        self._nearby_entity: Optional[Dict[str, Any]] = None
        self.player_facing = "down"
        self.auto_save_enabled = True
        self.saves_dir: Optional[Path] = None
        self._last_autosave_time = ""
        self.lbl_autosave: Optional[tk.Label] = None
        self._in_game_session = False

        self.main_container = tk.Frame(self.root, bg=BG_DARK)
        self.main_container.pack(fill=tk.BOTH, expand=True)

        # 全域 WASD / 方向鍵 / E 鍵監聽（輸入框聚焦時自動放行文字輸入）
        self.root.bind("<KeyPress>", self._on_global_keypress)
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)

        self.show_cover_screen()

    def _auto_save(self) -> Optional[Path]:
        """靜默自動存檔至 saves/<玩家名稱>.json，並更新上方狀態徽章。"""
        if not self.auto_save_enabled:
            return None
        try:
            target_dir = self.saves_dir if self.saves_dir is not None else SAVES_DIR
            save_path = self.state.auto_save(llm_engine=self.llm, saves_dir=target_dir)
            self._last_autosave_time = datetime.now().strftime("%H:%M:%S")
            if self.lbl_autosave is not None and self.lbl_autosave.winfo_exists():
                self.lbl_autosave.config(text=f"☁️ 自動存檔 {self._last_autosave_time}", fg=TEXT_TEAL)
            return save_path
        except Exception:
            return None

    def _on_window_close(self) -> None:
        if self._in_game_session and self.auto_save_enabled:
            try:
                self._auto_save()
                self.state.save_outputs(self.llm)
            except Exception:
                pass
        self.root.destroy()

    def _bind_mousewheel_scroll(self, canvas: tk.Canvas, hover_widget: tk.Widget) -> None:
        """讓滑鼠滾輪在游標移入捲動區域時可流暢上下滑動（固定 28px 步進避免延遲）。"""
        canvas.configure(yscrollincrement=28)

        def _on_wheel(event: Any) -> None:
            if not canvas.winfo_exists():
                return
            delta = int(-1 * (event.delta / 120)) if getattr(event, "delta", 0) else 0
            if delta != 0:
                canvas.yview_scroll(delta * 2, "units")

        hover_widget.bind("<Enter>", lambda _e: self.root.bind_all("<MouseWheel>", _on_wheel))
        hover_widget.bind("<Leave>", lambda _e: self.root.unbind_all("<MouseWheel>"))

    def _bind_hover(self, btn: tk.Button, normal_bg: str, hover_bg: str) -> None:
        """為現代平面按鈕加上流暢游標懸停變色回饋。"""
        btn.bind("<Enter>", lambda _e: btn.config(bg=hover_bg) if btn.winfo_exists() else None)
        btn.bind("<Leave>", lambda _e: btn.config(bg=normal_bg) if btn.winfo_exists() else None)

    def _clear_container(self) -> None:
        if self.cover_anim_job is not None:
            try:
                self.root.after_cancel(self.cover_anim_job)
            except Exception:
                pass
            self.cover_anim_job = None
        self._cover_canvas = None
        self._world_canvas = None
        for child in self.main_container.winfo_children():
            child.destroy()

    def _make_element_badge(
        self, parent: tk.Widget, element: str, bg: str = BG_CARD, size: int = 20
    ) -> tk.Canvas:
        """建立內嵌式《原神》元素符號向量徽章（取代中文屬性文字）。"""
        cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0)
        draw_element_symbol(cv, size / 2, size / 2, element, radius=max(6.0, size * 0.42), with_badge=True)
        return cv

    # =========================================================================
    # 1. 待機封面（寬螢幕像素星空主視覺＋動態流星／星芒動畫＋電競斜切角青光框）
    # =========================================================================
    def _make_chamfered_gaming_card(
        self,
        parent: tk.Widget,
        tab_title: str,
        accent_mint: str = "#2EE8C5",
        accent_sky: str = "#38BDF8",
        body_bg: str = "#111E38",
        pad_x: int = 16,
        pad_y: int = 10,
    ) -> Tuple[tk.Frame, tk.Frame]:
        """建立仿附圖電競斜切角青光邊框卡片（左上青翠斜切標籤條＋左下／右上斜切倒角＋立體底緣）。"""
        holder = tk.Frame(parent, bg=BG_DARK)
        bg_cv = tk.Canvas(holder, bg=BG_DARK, highlightthickness=0, bd=0)
        bg_cv.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        # 預留頂部斜切標籤高度與底部立體邊緣
        content = tk.Frame(holder, bg=body_bg, padx=pad_x, pady=pad_y)
        content.pack(fill=tk.BOTH, expand=True, padx=8, pady=(26, 10))

        def _redraw(_e: Any = None) -> None:
            bg_cv.delete("all")
            w = bg_cv.winfo_width()
            h = bg_cv.winfo_height()
            if w < 60 or h < 48:
                return
            cut = 14
            x0, y0, x1, y1 = 2, 2, w - 2, h - 6

            # 底部 3D 立體青藍底緣（仿附圖立體陰影條）
            lip_pts = [
                x0 + cut + 2, y1,
                x1 - 2, y1,
                x1 - 6, y1 + 4,
                x0 + cut + 6, y1 + 4,
            ]
            bg_cv.create_polygon(*lip_pts, fill="#0284C7", outline="#7DD3FC", width=1)

            # 主體斜切角六邊形面板（右上斜切＋左下斜切）
            body_pts = [
                x0, y0,
                x1 - cut, y0,
                x1, y0 + cut,
                x1, y1,
                x0 + cut, y1,
                x0, y1 - cut,
            ]
            bg_cv.create_polygon(*body_pts, fill=body_bg, outline="#7DD3FC", width=2)

            # 左上青翠漸層斜切標題條（仿附圖 Monday/Tuesday 青光標籤）
            tab_w = min(max(130, int(w * 0.54)), w - cut - 14)
            tab_h = 22
            tab_pts = [
                x0 + 1, y0 + 1,
                x0 + tab_w, y0 + 1,
                x0 + tab_w - 14, y0 + tab_h,
                x0 + 1, y0 + tab_h,
            ]
            bg_cv.create_polygon(*tab_pts, fill=accent_mint, outline="")
            # 右側細亮藍裝飾條
            bg_cv.create_polygon(
                x0 + tab_w + 6, y0 + 2,
                x1 - cut - 2, y0 + 2,
                x1 - 3, y0 + cut + 1,
                x1 - 3, y0 + 9,
                x1 - cut - 5, y0 + 7,
                x0 + tab_w + 2, y0 + 7,
                fill=accent_sky, outline="",
            )
            # 標題文字（深海軍藍高對比字體在青光條上）
            bg_cv.create_text(
                x0 + 12, y0 + tab_h / 2 + 1,
                anchor="w", text=tab_title,
                fill="#071324", font=("Microsoft JhengHei UI", 9, "bold"),
            )
            # 左下斜切青光高光線
            bg_cv.create_line(x0 + 2, y1 - cut - 2, x0 + 2, y0 + tab_h + 1, fill=accent_mint, width=3)

        bg_cv.bind("<Configure>", _redraw)
        return holder, content

    def show_cover_screen(self) -> None:
        self._in_game_session = False
        self.lbl_autosave = None
        self._clear_container()
        cover = tk.Frame(self.main_container, bg=BG_DARK)
        cover.pack(fill=tk.BOTH, expand=True, padx=26, pady=12)

        # 上半部：寬螢幕像素星空主視覺＋可動流星與閃爍星芒動畫
        art_holder = tk.Frame(cover, bg="#080F20", highlightbackground="#38BDF8", highlightthickness=2)
        art_holder.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        art_canvas = tk.Canvas(art_holder, width=1160, height=360, bg="#080F20", highlightthickness=0)
        art_canvas.pack(fill=tk.BOTH, expand=True)
        self._cover_canvas = art_canvas
        self._cover_banner_img = SPRITE_CACHE.get_cover_banner(1160, 360)

        # 初始化流星與閃爍星芒狀態
        self._cover_meteors = [
            {"x": 0.18, "y": 0.08, "vx": 0.015, "vy": 0.016, "len": 48, "col": "#BAE6FD"},
            {"x": 0.72, "y": 0.04, "vx": -0.014, "vy": 0.015, "len": 56, "col": "#FEF08A"},
            {"x": 0.45, "y": 0.12, "vx": 0.012, "vy": 0.013, "len": 40, "col": "#5EEAD4"},
        ]
        self._cover_stars = [
            (0.08, 0.18, 0), (0.14, 0.34, 2), (0.24, 0.14, 4), (0.33, 0.26, 1),
            (0.42, 0.10, 3), (0.58, 0.12, 5), (0.67, 0.24, 2), (0.76, 0.16, 0),
            (0.85, 0.30, 4), (0.92, 0.14, 1), (0.29, 0.48, 3), (0.79, 0.44, 5),
        ]
        self._cover_tick = 0

        def _draw_cover_base(_e: Any = None) -> None:
            if self._cover_canvas is None or not self._cover_canvas.winfo_exists():
                return
            cw = max(640, self._cover_canvas.winfo_width())
            ch = max(320, self._cover_canvas.winfo_height())
            self._cover_banner_img = SPRITE_CACHE.get_cover_banner(cw, ch)
            self._cover_canvas.delete("base")
            if self._cover_banner_img is not None:
                self._cover_canvas.create_image(cw / 2, ch / 2, image=self._cover_banner_img, anchor="center", tags=("base",))
            else:
                draw_cover_art(self._cover_canvas, width=cw, height=ch, phase=self.cover_phase)
            self._cover_canvas.tag_lower("base")

        art_canvas.bind("<Configure>", _draw_cover_base)
        _draw_cover_base()
        self._schedule_cover_twinkle()

        # 下半部：電競斜切角青光框操作與介紹區
        lower = tk.Frame(cover, bg=BG_DARK)
        lower.pack(fill=tk.X)

        api_badge = (
            f"🤖 LLM 模型：{self.llm.model}（OpenAI API 已連線）   ｜   🎁 新手禮包：開局贈送 {STARTER_COINS} 金幣！"
            if self.llm.is_live_api_ready
            else f"🤖 LLM 模型：{self.llm.model}（離線敘事 Fallback）   ｜   🎁 新手禮包：開局贈送 {STARTER_COINS} 金幣！"
        )
        tk.Label(
            lower, text=api_badge, font=FONT_SMALL,
            fg="#5EEAD4" if self.llm.is_live_api_ready else TEXT_GOLD,
            bg="#0F1D36", padx=18, pady=5, highlightbackground="#38BDF8", highlightthickness=1,
        ).pack(pady=(0, 8))

        # 斜切角青光框：旅行者名稱輸入
        name_holder, name_inner = self._make_chamfered_gaming_card(
            lower, "✨ TRAVELER PROFILE・旅行者登錄", accent_mint="#2EE8C5", accent_sky="#38BDF8", pad_x=18, pad_y=8
        )
        name_holder.pack(pady=(0, 10))
        name_row = tk.Frame(name_inner, bg="#111E38")
        name_row.pack()
        tk.Label(name_row, text="請輸入你的旅行者名稱：", font=FONT_H2, fg="#E0F2FE", bg="#111E38").pack(side=tk.LEFT, padx=(0, 10))
        self.cover_name_entry = tk.Entry(
            name_row, font=("Microsoft JhengHei UI", 12, "bold"),
            width=18, bg="#081124", fg="#FEF08A", insertbackground="#2EE8C5",
            highlightbackground="#2EE8C5", highlightthickness=1, relief=tk.FLAT, justify=tk.CENTER,
        )
        self.cover_name_entry.insert(0, "旅行者")
        self.cover_name_entry.pack(side=tk.LEFT, ipady=4, padx=(0, 10))
        tk.Label(name_row, text="（顯示於地圖銘牌、存檔與回顧報）", font=FONT_SMALL, fg="#94A3B8", bg="#111E38").pack(side=tk.LEFT)

        # 四大特色：電競斜切角青光卡片（等寬滿版 4 欄對齊）
        cards_row = tk.Frame(lower, bg=BG_DARK)
        cards_row.pack(fill=tk.X, pady=(0, 12), padx=12)
        features = [
            ("🗺️ 5 國像素地圖", "WASD 自由探索五國島嶼\nNPC・魔物・魔王即時互動"),
            ("⚔️ AI 自由輸入判招", "40 位角色專屬技能與大招\n自由描述攻擊由 AI 自動判招"),
            ("✨ 派蒙隨行顧問", "即時分析隊伍、弱點與裝備\n量身指引如何快速變更強"),
            (f"💾 自動存檔 & {STARTER_COINS} 金幣", f"開局 {STARTER_COINS} 金幣暢抽雙祈願池\n支援自動存檔與隨時讀檔續玩"),
        ]
        for idx_f, (title, desc) in enumerate(features):
            cards_row.grid_columnconfigure(idx_f, weight=1, uniform="cover_feat")
            c_holder, c_inner = self._make_chamfered_gaming_card(
                cards_row, title,
                accent_mint="#2EE8C5" if idx_f % 2 == 0 else "#38BDF8",
                accent_sky="#38BDF8" if idx_f % 2 == 0 else "#818CF8",
                pad_x=12, pad_y=8,
            )
            c_holder.grid(row=0, column=idx_f, padx=6, sticky="nsew")
            tk.Label(c_inner, text=desc, font=FONT_SMALL, fg="#CBD5E1", bg="#111E38", justify=tk.LEFT, anchor="w").pack(fill=tk.BOTH, expand=True)

        # 底部操作按鈕列
        btn_row = tk.Frame(lower, bg=BG_DARK)
        btn_row.pack(pady=(2, 4))
        b_start = tk.Button(
            btn_row, text=f"✨ 啟程進入提瓦特（領取 {STARTER_COINS} 金幣開局）",
            font=("Microsoft JhengHei UI", 11, "bold"),
            bg="#2EE8C5", fg="#071324", activebackground="#5EEAD4", activeforeground="#071324",
            padx=24, pady=10, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self._start_new_adventure_from_cover,
        )
        b_start.pack(side=tk.LEFT, padx=8)
        self._bind_hover(b_start, "#2EE8C5", "#5EEAD4")

        b_load = tk.Button(
            btn_row, text="📂 讀取存檔繼續冒險",
            font=FONT_H2, bg=BTN_PRIMARY, fg="#FFFFFF", activebackground="#3B82F6", activeforeground="#FFFFFF",
            padx=18, pady=10, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self._open_load_save_dialog,
        )
        b_load.pack(side=tk.LEFT, padx=8)
        self._bind_hover(b_load, BTN_PRIMARY, "#3B82F6")

        b_guide = tk.Button(
            btn_row, text="📖 玩法說明",
            font=FONT_H2, bg=BG_CARD_ALT, fg=TEXT_MAIN, activebackground="#2E406B", activeforeground="#FFFFFF",
            padx=16, pady=10, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self._show_guide_popup,
        )
        b_guide.pack(side=tk.LEFT, padx=8)
        self._bind_hover(b_guide, BG_CARD_ALT, "#2E406B")

        b_exit = tk.Button(
            btn_row, text="🚪 離開",
            font=FONT_H2, bg=BG_CARD, fg=TEXT_MUTED, activebackground="#334155", activeforeground="#FFFFFF",
            padx=14, pady=10, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self.root.destroy,
        )
        b_exit.pack(side=tk.LEFT, padx=8)
        self._bind_hover(b_exit, BG_CARD, "#334155")

    def _schedule_cover_twinkle(self) -> None:
        if self._cover_canvas is None or not self._cover_canvas.winfo_exists():
            return
        cv = self._cover_canvas
        cw = max(640, cv.winfo_width())
        ch = max(210, cv.winfo_height())
        self._cover_tick = getattr(self, "_cover_tick", 0) + 1
        t = self._cover_tick

        cv.delete("fx")

        # 1. 閃爍四角星芒（平滑脈動大小與亮暗）
        for sx_r, sy_r, ph in getattr(self, "_cover_stars", []):
            pulse = 0.5 + 0.5 * math.sin(t * 0.22 + ph)
            r = 2.0 + pulse * 5.2
            sx, sy = sx_r * cw, sy_r * ch
            col = "#FFFFFF" if pulse > 0.65 else ("#FEF08A" if ph % 2 == 0 else "#7DD3FC")
            cv.create_line(sx - r, sy, sx + r, sy, fill=col, width=1.4, tags=("fx",))
            cv.create_line(sx, sy - r, sx, sy + r, fill=col, width=1.4, tags=("fx",))
            if pulse > 0.55:
                cv.create_oval(sx - 1.5, sy - 1.5, sx + 1.5, sy + 1.5, fill="#FFFFFF", outline="", tags=("fx",))

        # 2. 動態劃過夜空的發光流星（尾跡漸細＋明亮星頭）
        for m in getattr(self, "_cover_meteors", []):
            m["x"] += m["vx"]
            m["y"] += m["vy"]
            if m["x"] < -0.15 or m["x"] > 1.15 or m["y"] > 0.78:
                m["x"] = 0.10 + ((t * 37 + int(m["len"])) % 80) / 100.0
                m["y"] = -0.04
            hx, hy = m["x"] * cw, m["y"] * ch
            norm = max(0.001, math.hypot(m["vx"] * cw, m["vy"] * ch))
            ux, uy = (m["vx"] * cw) / norm, (m["vy"] * ch) / norm
            tail = m["len"]
            tx, ty = hx - ux * tail, hy - uy * tail
            mx, my = hx - ux * (tail * 0.45), hy - uy * (tail * 0.45)
            cv.create_line(tx, ty, mx, my, fill=m["col"], width=1.5, capstyle=tk.ROUND, tags=("fx",))
            cv.create_line(mx, my, hx, hy, fill="#FFFFFF", width=2.6, capstyle=tk.ROUND, tags=("fx",))
            cv.create_oval(hx - 2.6, hy - 2.6, hx + 2.6, hy + 2.6, fill="#FFFFFF", outline=m["col"], width=1, tags=("fx",))

        self.cover_anim_job = self.root.after(55, self._schedule_cover_twinkle)

    def _start_new_adventure_from_cover(self) -> None:
        name = self.cover_name_entry.get().strip() or "旅行者"
        self.state = GameState(self.db, player_name=name)
        self.llm = LLMEngine()
        self.battle_session = None
        self.chat_history_lines.clear()
        self.paimon_history_lines.clear()
        self._auto_save()
        self.enter_game_window()

    def _open_load_save_dialog(self) -> None:
        target_dir = self.saves_dir if self.saves_dir is not None else SAVES_DIR
        slots = list_save_slots(self.db, saves_dir=target_dir)
        if not slots:
            messagebox.showinfo("尚無存檔", "目前 saves/ 目錄下尚未有任何存檔紀錄，請先建立新冒險並儲存進度！")
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("📂 讀取提瓦特冒險存檔")
        dlg.geometry("560x400")
        dlg.configure(bg=BG_DARK)
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text="選擇要繼續的旅行者存檔：", font=FONT_H1, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", padx=16, pady=12)
        list_frame = tk.Frame(dlg, bg=BG_DARK)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 12))

        for slot in slots:
            card = tk.Frame(list_frame, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=10, pady=8)
            card.pack(fill=tk.X, pady=4)
            info = (
                f"👤 {slot['player_name']}   ｜   📍 {slot['region_name']}\n"
                f"🪙 金幣：{slot['coins']}   👑 魔王：{slot['bosses_count']}/4   👥 角色：{slot['chars_count']}/{len(self.db.characters)}   🕒 {slot['saved_at']}"
            )
            tk.Label(card, text=info, font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD, justify=tk.LEFT).pack(side=tk.LEFT)

            def load_chosen(s: Dict[str, Any] = slot) -> None:
                raw = s["raw_data"]
                self.state = GameState.from_save_dict(self.db, raw)
                self.llm = LLMEngine()
                self.llm.task_logs = list(raw.get("llm_task_logs", []))
                self.llm.total_prompt_tokens = int(raw.get("llm_prompt_tokens", 0))
                self.llm.total_completion_tokens = int(raw.get("llm_completion_tokens", 0))
                self.battle_session = None
                self.chat_history_lines.clear()
                self.paimon_history_lines.clear()
                dlg.destroy()
                self.enter_game_window()

            tk.Button(card, text="讀取", font=FONT_SMALL, bg=BTN_SUCCESS, fg="#FFFFFF", padx=14, pady=5, cursor="hand2", command=load_chosen).pack(side=tk.RIGHT)

    def _show_guide_popup(self) -> None:
        messagebox.showinfo(
            "提瓦特奇幻冒險 RPG — 操作指南",
            f"1. 開局贈送新手禮包 {STARTER_COINS} 金幣，可直接進行十連抽招募夥伴！\n"
            "2. 在中央「🗺️ 探索地圖」使用 W / A / S / D（或方向鍵）第三人稱操控角色移動，靠近 NPC、怪物或魔王按 [E] 或直接點擊即可互動。\n"
            "3. 右側為「五大地區地圖切換面板」，點擊即可瞬間切換蒙德、璃月、稻妻、須彌、楓丹地圖。\n"
            "4. 左側常駐展示 2 位出戰角色的精緻頭像、武器外觀、元素反應與派蒙嚮導。\n"
            "5. 上方隨時可點擊「💾 儲存進度」保存至 saves/，下次可從封面讀檔續玩！",
        )

    # =========================================================================
    # 2. 主遊戲視窗（圍繞式 HUD + 五國第三人稱地圖主舞台）
    # =========================================================================
    def enter_game_window(self) -> None:
        self._in_game_session = True
        self._clear_container()

        # --- 上方資訊列 ---
        self.top_bar = tk.Frame(self.main_container, bg=BG_PANEL, height=58, highlightbackground=BORDER_GOLD, highlightthickness=1)
        self.top_bar.pack(fill=tk.X, side=tk.TOP)
        self.top_bar.pack_propagate(False)

        self.lbl_top_region = tk.Label(self.top_bar, text="", font=FONT_H1, fg=TEXT_GOLD, bg=BG_PANEL)
        self.lbl_top_region.pack(side=tk.LEFT, padx=(14, 10))

        stats_pill = tk.Frame(self.top_bar, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=10, pady=4)
        stats_pill.pack(side=tk.LEFT, padx=6)
        self.lbl_top_stats = tk.Label(stats_pill, text="", font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD)
        self.lbl_top_stats.pack()

        b_end = tk.Button(
            self.top_bar, text="📰 結算冒險報", font=("Microsoft JhengHei UI", 9, "bold"),
            bg=BTN_DANGER, fg="#FFFFFF", activebackground="#BE123C", activeforeground="#FFFFFF",
            padx=14, pady=6, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self.on_manual_finish,
        )
        b_end.pack(side=tk.RIGHT, padx=(4, 12))
        self._bind_hover(b_end, BTN_DANGER, "#F43F5E")

        b_save = tk.Button(
            self.top_bar, text="💾 立即存檔", font=("Microsoft JhengHei UI", 9, "bold"),
            bg=BTN_SUCCESS, fg="#FFFFFF", activebackground="#047857", activeforeground="#FFFFFF",
            padx=14, pady=6, cursor="hand2", relief=tk.FLAT, bd=0,
            command=self.on_manual_save,
        )
        b_save.pack(side=tk.RIGHT, padx=4)
        self._bind_hover(b_save, BTN_SUCCESS, "#10B981")

        autosave_pill = tk.Frame(self.top_bar, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=9, pady=4)
        autosave_pill.pack(side=tk.RIGHT, padx=4)
        self.lbl_autosave = tk.Label(
            autosave_pill,
            text=f"☁️ 自動存檔 {self._last_autosave_time}" if self._last_autosave_time else "☁️ 自動存檔 已啟用",
            font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_TEAL, bg=BG_CARD,
        )
        self.lbl_autosave.pack()

        self.lbl_llm_status = tk.Label(self.top_bar, text="", font=FONT_SMALL, fg=TEXT_TEAL, bg=BG_PANEL)
        self.lbl_llm_status.pack(side=tk.RIGHT, padx=6)

        # --- 下方三欄主體 ---
        body = tk.Frame(self.main_container, bg=BG_DARK)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        self.left_panel = tk.Frame(body, bg=BG_PANEL, width=312, highlightbackground=BORDER_SLATE, highlightthickness=1)
        self.left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
        self.left_panel.pack_propagate(False)

        self.right_panel = tk.Frame(body, bg=BG_PANEL, width=302, highlightbackground=BORDER_SLATE, highlightthickness=1)
        self.right_panel.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        self.right_panel.pack_propagate(False)

        self.center_panel = tk.Frame(body, bg=BG_PANEL, highlightbackground=BORDER_SLATE, highlightthickness=1)
        self.center_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.nav_bar = tk.Frame(self.center_panel, bg=BG_CARD, pady=7, padx=6)
        self.nav_bar.pack(fill=tk.X, side=tk.TOP)
        tk.Frame(self.center_panel, bg=BORDER_GOLD, height=2).pack(fill=tk.X, side=tk.TOP)

        nav_items = [
            ("hub", "🗺️ 探索地圖"),
            ("chat", "💬 NPC對話"),
            ("companion", "💖 夥伴聊天"),
            ("paimon", "✨ 派蒙嚮導"),
            ("codex", "📖 萬象圖鑑"),
            ("advisor", "📚 情報攻略"),
            ("battle", "⚔️ 戰鬥場"),
            ("gacha", "🌟 祈願"),
            ("gear", "🎒 隊伍裝備"),
        ]
        self.nav_buttons: Dict[str, tk.Button] = {}
        for tab_id, label in nav_items:
            btn = tk.Button(
                self.nav_bar, text=label, font=("Microsoft JhengHei UI", 9, "bold"),
                bg=BG_CARD_ALT, fg=TEXT_MAIN, padx=7, pady=5, cursor="hand2", relief=tk.FLAT,
                command=lambda t=tab_id: self.switch_center_tab(t),
            )
            btn.pack(side=tk.LEFT, padx=3)
            self.nav_buttons[tab_id] = btn

        self.center_stage = tk.Frame(self.center_panel, bg=BG_PANEL)
        self.center_stage.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        self.refresh_surrounding_hud()
        self.switch_center_tab("hub")

    def on_manual_save(self) -> None:
        target_dir = self.saves_dir if self.saves_dir is not None else SAVES_DIR
        save_path = self.state.save_to_slot(llm_engine=self.llm, saves_dir=target_dir)
        self._last_autosave_time = datetime.now().strftime("%H:%M:%S")
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        messagebox.showinfo(
            "存檔成功",
            f"旅人「{self.state.player_name}」的冒險進度已儲存至：\n{save_path}\n（系統亦會於冒險過程中自動存檔，下次可於封面讀檔續玩）",
        )

    # =========================================================================
    # 3. 圍繞視窗 HUD 更新（上方、左側頭像武器派蒙、右側五地區切換+見聞錄）
    # =========================================================================
    def refresh_surrounding_hud(self) -> None:
        region = self.state.db.region_by_id[self.state.current_region_id]
        next_boss = self.state.get_next_boss()
        next_str = f"目標：#{next_boss['order']} {next_boss['name']}" if next_boss else "全魔王已擊敗！"

        self.lbl_top_region.config(text=f"👤 {self.state.player_name} ｜ 📍 {region['name']}")
        self.lbl_top_stats.config(
            text=f"🪙 金幣：{self.state.format_coins()}   ｜   👑 魔王：{len(self.state.defeated_boss_ids)}/4（{next_str}）   ｜   👥 角色：{len(self.state.owned_characters)}/{len(self.db.characters)}"
        )
        if self.llm_busy:
            self.lbl_llm_status.config(text="⏳ AI 運算中...", fg=TEXT_GOLD)
        else:
            mode_tag = "API" if self.llm.is_live_api_ready else "離線"
            self.lbl_llm_status.config(text=f"🤖 {self.llm.model}({mode_tag})", fg=TEXT_TEAL)

        if self.lbl_autosave is not None and self.lbl_autosave.winfo_exists():
            txt = f"☁️ 自動存檔 {self._last_autosave_time}" if self._last_autosave_time else "☁️ 自動存檔 已啟用"
            self.lbl_autosave.config(text=txt, fg=TEXT_TEAL)

        self._render_left_party_panel()
        self._render_right_switcher_and_digest()

    def _render_left_party_panel(self) -> None:
        for w in self.left_panel.winfo_children():
            w.destroy()

        tk.Label(
            self.left_panel, text="⚔️ 出戰隊伍・頭像・武器外觀",
            font=FONT_H2, fg=TEXT_GOLD, bg=BG_PANEL,
        ).pack(anchor="w", padx=12, pady=(10, 5))

        elements: List[str] = []
        for slot_idx in range(2):
            card = tk.Frame(self.left_panel, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=8, pady=7)
            card.pack(fill=tk.X, padx=10, pady=4)

            if slot_idx < len(self.state.active_party):
                cid = self.state.active_party[slot_idx]
                c_data = self.db.char_by_id[cid]
                st = compute_character_stats(self.state, cid)
                elements.append(st["element"])

                wp_uid = self.state.equipped_weapons.get(cid)
                wp_data = (
                    self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
                    if wp_uid and wp_uid in self.state.weapon_inventory
                    else None
                )

                top_row = tk.Frame(card, bg=BG_CARD)
                top_row.pack(fill=tk.X)

                p_canvas = tk.Canvas(top_row, width=84, height=84, bg=BG_DARK, highlightthickness=0)
                p_canvas.pack(side=tk.LEFT)
                draw_character_portrait(p_canvas, c_data, size=84, unlocked=True)

                w_canvas = tk.Canvas(top_row, width=60, height=60, bg=BG_DARK, highlightthickness=0)
                w_canvas.pack(side=tk.LEFT, padx=(8, 6), pady=10)
                draw_weapon_icon(w_canvas, wp_data, size=60, unlocked=True)

                info = tk.Frame(top_row, bg=BG_CARD)
                info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                pal = ELEMENT_PALETTES.get(st["element"], ELEMENT_PALETTES["風"])
                tk.Label(info, text=st["name"], font=FONT_H2, fg=TEXT_MAIN, bg=BG_CARD).pack(anchor="w")
                elem_row = tk.Frame(info, bg=BG_CARD)
                elem_row.pack(anchor="w")
                self._make_element_badge(elem_row, st["element"], bg=BG_CARD, size=19).pack(side=tk.LEFT, padx=(0, 4))
                tk.Label(elem_row, text=st["weapon_type"], font=FONT_SMALL, fg=pal["mid"], bg=BG_CARD).pack(side=tk.LEFT)
                cur_hp, cur_mp = self.state.get_character_vitals(cid, st["max_hp"], st["max_mp"])
                hp_fg = TEXT_TEAL if cur_hp >= st["max_hp"] else TEXT_ROSE
                mp_fg = TEXT_SKY if cur_mp >= st["max_mp"] else TEXT_GOLD
                tk.Label(info, text=f"HP {cur_hp}/{st['max_hp']}  ATK {st['atk']}", font=("Microsoft JhengHei UI", 8, "bold"), fg=hp_fg, bg=BG_CARD).pack(anchor="w")
                hp_ratio = cur_hp / max(1, st["max_hp"])
                hp_c = tk.Canvas(info, width=118, height=6, bg=BG_DARK, highlightthickness=0)
                hp_c.pack(anchor="w", pady=(1, 2))
                hp_c.create_rectangle(0, 0, int(118 * hp_ratio), 6, fill="#16A34A" if hp_ratio > 0.5 else "#DC2626", outline="")

                tk.Label(info, text=f"MP {cur_mp}/{st['max_mp']}", font=("Microsoft JhengHei UI", 8, "bold"), fg=mp_fg, bg=BG_CARD).pack(anchor="w")
                mp_ratio = cur_mp / max(1, st["max_mp"])
                mp_c = tk.Canvas(info, width=118, height=5, bg=BG_DARK, highlightthickness=0)
                mp_c.pack(anchor="w", pady=(1, 0))
                mp_c.create_rectangle(0, 0, int(118 * mp_ratio), 5, fill="#2563EB", outline="")

                wp_label = wp_data["name"] if wp_data else "未裝備武器"
                set_label = st["active_4pc_set_name"] or f"聖遺物 {len(self.state.equipped_artifacts.get(cid, {}))}/5"
                tk.Label(
                    card, text=f"🗡️ {wp_label}  ｜  🏺 {set_label}",
                    font=("Microsoft JhengHei UI", 8), fg=TEXT_GOLD if st["active_4pc_set_name"] else TEXT_MUTED, bg=BG_CARD,
                ).pack(anchor="w", pady=(4, 0))
            else:
                tk.Label(
                    card, text=f"空出戰欄位 #{slot_idx + 1}\n前往「🌟 祈願」抽第二位夥伴，\n即可解鎖雙人元素反應！",
                    font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, justify=tk.LEFT, pady=16,
                ).pack(fill=tk.X)

        reaction = resolve_elemental_reaction(elements)
        rx_frame = tk.Frame(self.left_panel, bg=BG_CARD_ALT, highlightbackground=BORDER_GOLD if reaction else BORDER_SLATE, highlightthickness=1, padx=10, pady=6)
        rx_frame.pack(fill=tk.X, padx=10, pady=(4, 6))
        rx_hdr = tk.Frame(rx_frame, bg=BG_CARD_ALT)
        rx_hdr.pack(anchor="w", fill=tk.X)
        for el in dict.fromkeys(elements):
            self._make_element_badge(rx_hdr, el, bg=BG_CARD_ALT, size=17).pack(side=tk.LEFT, padx=(0, 3))
        if reaction:
            tk.Label(rx_hdr, text=f"共鳴：【{reaction['name']}】", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD_ALT).pack(side=tk.LEFT, padx=(2, 0))
            tk.Label(rx_frame, text=reaction["desc"], font=("Microsoft JhengHei UI", 8), fg=TEXT_MAIN, bg=BG_CARD_ALT, wraplength=270, justify=tk.LEFT).pack(anchor="w", pady=(2, 0))
        else:
            tk.Label(rx_hdr, text="元素共鳴：待解鎖", font=FONT_H2, fg=TEXT_MUTED, bg=BG_CARD_ALT).pack(side=tk.LEFT, padx=(2, 0))
            tk.Label(rx_frame, text="編制 2 名不同元素角色即可觸發。", font=("Microsoft JhengHei UI", 8), fg=TEXT_MUTED, bg=BG_CARD_ALT).pack(anchor="w")

        tk.Button(
            self.left_panel, text="🎒 隊伍・武器・聖遺物・角色故事", font=FONT_SMALL,
            bg=BTN_PRIMARY, fg="#FFFFFF", pady=5, cursor="hand2", relief=tk.FLAT,
            command=lambda: self.switch_center_tab("gear"),
        ).pack(fill=tk.X, padx=10, pady=(0, 6))

        paimon_card = tk.Frame(self.left_panel, bg=BG_CARD_ALT, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=8, pady=6)
        paimon_card.pack(fill=tk.X, padx=10, pady=(2, 8))
        pm_cv = tk.Canvas(paimon_card, width=72, height=72, bg=BG_DARK, highlightthickness=0, cursor="hand2")
        pm_cv.pack(side=tk.LEFT)
        draw_paimon_portrait(pm_cv, size=72)
        pm_cv.bind("<Button-1>", lambda _e: self.switch_center_tab("paimon"))

        pm_info = tk.Frame(paimon_card, bg=BG_CARD_ALT)
        pm_info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))
        tk.Label(pm_info, text="✨ 隨行夥伴：派蒙", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD_ALT).pack(anchor="w")
        tk.Label(pm_info, text="戰力診斷與變強建議", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD_ALT).pack(anchor="w")
        tk.Button(
            pm_info, text="詢問怎麼變更強", font=FONT_SMALL,
            bg="#4F46E5", fg="#FFFFFF", pady=3, cursor="hand2", relief=tk.FLAT,
            command=lambda: self.switch_center_tab("paimon"),
        ).pack(fill=tk.X, pady=(4, 0))

        # 左下角專屬空間：與 NPC 對話時動態展示該區 NPC 像素大立繪
        self._npc_chat_stage = tk.Frame(self.left_panel, bg=BG_PANEL)
        self._npc_chat_stage.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))
        self._refresh_left_npc_showcase()

    def _refresh_left_npc_showcase(self) -> None:
        stage = getattr(self, "_npc_chat_stage", None)
        if stage is None or not stage.winfo_exists():
            return
        for w in stage.winfo_children():
            w.destroy()
        if self.current_center_tab not in ("chat", "paimon", "companion", "battle") or not self.state:
            return
        if self.current_center_tab == "battle":
            if self.battle_session is None:
                return
            enemy = self.battle_session.enemy
            is_b = self.battle_session.is_boss
            npc_id = enemy["id"]
            npc_name = enemy["name"].split("・")[0]
            npc_title = f"HP {self.battle_session.enemy_hp}/{enemy['hp']}｜{enemy.get('element', '物理')}元素"
            badge_txt = f"👑 魔王 #{enemy.get('order', '')}" if is_b else "⚔️ 交戰強敵"
            img = SPRITE_CACHE.get_enemy_artwork(npc_id, target_size=215)
            card_border = BTN_DANGER if is_b else TEXT_SKY
            badge_bg = BTN_DANGER if is_b else BTN_PRIMARY
            badge_fg = "#FFFFFF"
            sub_fg = "#FCA5A5" if is_b else TEXT_SKY
        elif self.current_center_tab == "companion":
            cid = getattr(self, "_companion_chat_char_id", None)
            if not cid or cid not in self.state.owned_characters:
                cid = self.state.active_party[0] if self.state.active_party else self.state.owned_characters[0]
                self._companion_chat_char_id = cid
            ch = self.db.char_by_id[cid]
            aff = self.state.get_character_affection(cid)
            unlocked_bond = self.state.has_bond_atk_bonus(cid)
            npc_id = cid
            npc_name = ch["name"]
            npc_title = f"好感度 {aff}/{COMPANION_BOND_THRESHOLD}｜{'✨ 羈絆 ATK +10' if unlocked_bond else '聊天提升好感'}"
            badge_txt = "💖 夥伴互動"
            img = SPRITE_CACHE.get_full_body_sprite(cid, weapon_type=ch["weapon_type"], rarity=int(ch.get("rarity", 5)), zoom=2)
            card_border = "#F472B6"
            badge_bg = "#DB2777"
            badge_fg = "#FFFFFF"
            sub_fg = "#F9A8D4"
        elif self.current_center_tab == "paimon":
            npc_id = "paimon"
            npc_name = "派蒙"
            npc_title = "提瓦特最強隨行嚮導"
            badge_txt = "✨ 隨行嚮導"
            img = SPRITE_CACHE.get_npc_portrait(npc_id, target_size=215)
            card_border = BORDER_GOLD
            badge_bg = BTN_GOLD
            badge_fg = "#0B1120"
            sub_fg = TEXT_TEAL
        else:
            reg = self.db.region_by_id[self.state.current_region_id]
            npc = reg["chat_npc"]
            npc_id = npc["id"]
            npc_name = npc["name"]
            npc_title = npc["title"]
            badge_txt = "💬 正在對話"
            img = SPRITE_CACHE.get_npc_portrait(npc_id, target_size=215)
            card_border = BORDER_GOLD
            badge_bg = BTN_GOLD
            badge_fg = "#0B1120"
            sub_fg = TEXT_TEAL

        card = tk.Frame(
            stage, bg=BG_CARD,
            highlightbackground=card_border,
            highlightthickness=2,
            padx=8, pady=8,
        )
        card.pack(fill=tk.BOTH, expand=True)

        hdr_row = tk.Frame(card, bg=BG_CARD)
        hdr_row.pack(fill=tk.X, pady=(0, 4))
        tk.Label(
            hdr_row, text=badge_txt,
            font=("Microsoft JhengHei UI", 8, "bold"),
            fg=badge_fg, bg=badge_bg,
            padx=6, pady=1,
        ).pack(side=tk.LEFT)
        tk.Label(
            hdr_row, text=npc_name,
            font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD,
        ).pack(side=tk.LEFT, padx=(6, 0))

        if img is not None:
            p_lbl = tk.Label(card, image=img, bg=BG_DARK, bd=0, highlightbackground=BORDER_SLATE, highlightthickness=1)
            p_lbl.image = img  # type: ignore[attr-defined]
            p_lbl.pack(fill=tk.BOTH, expand=True, pady=(2, 4))
        else:
            fallback = SPRITE_CACHE.get_npc_sprite(npc_id, "chat_npc", zoom=2)
            p_lbl = tk.Label(card, image=fallback, bg=BG_DARK, bd=0)
            p_lbl.image = fallback  # type: ignore[attr-defined]
            p_lbl.pack(fill=tk.BOTH, expand=True, pady=(2, 4))

        tk.Label(
            card, text=f"「{npc_title}」",
            font=FONT_SMALL, fg=sub_fg,
            bg=BG_CARD, wraplength=255, justify=tk.CENTER,
        ).pack(pady=(2, 0))

    def _render_right_switcher_and_digest(self) -> None:
        for w in self.right_panel.winfo_children():
            w.destroy()

        tk.Label(
            self.right_panel, text="🗺️ 五國地區地圖切換（點擊傳送）",
            font=FONT_H2, fg=TEXT_GOLD, bg=BG_PANEL,
        ).pack(anchor="w", padx=12, pady=(10, 4))

        sw_box = tk.Frame(self.right_panel, bg=BG_PANEL)
        sw_box.pack(fill=tk.X, padx=10, pady=(0, 8))
        for idx, reg in enumerate(self.db.regions, start=1):
            rid = reg["id"]
            is_here = rid == self.state.current_region_id
            boss_id = reg.get("boss_id")
            if boss_id:
                b_tag = "✅" if boss_id in self.state.defeated_boss_ids else f"👑#{self.db.boss_by_id[boss_id]['order']}"
            else:
                b_tag = "🌿"
            row_bg = BTN_PRIMARY if is_here else BG_CARD
            row_fg = "#FFFFFF" if is_here else TEXT_MAIN
            row_border = BORDER_GOLD if is_here else BORDER_SLATE
            row_fr = tk.Frame(sw_box, bg=row_bg, highlightbackground=row_border, highlightthickness=1, cursor="hand2")
            row_fr.pack(fill=tk.X, pady=2)
            s_elem = REGION_WORLD_THEMES.get(rid, {}).get("statue_element", "風")
            badge_cv = self._make_element_badge(row_fr, s_elem, bg=row_bg, size=18)
            badge_cv.pack(side=tk.LEFT, padx=(6, 4), pady=4)
            prefix = "📍 " if is_here else f"{idx}. "
            btn = tk.Button(
                row_fr,
                text=f"{prefix}{reg['name']}   [{b_tag}]",
                font=FONT_SMALL, bg=row_bg, fg=row_fg,
                activebackground=row_bg, activeforeground=row_fg,
                anchor="w", padx=4, pady=3, cursor="hand2", relief=tk.FLAT, bd=0,
                command=lambda target=rid: self.on_map_teleport(target),
            )
            btn.pack(side=tk.LEFT, fill=tk.X, expand=True)
            badge_cv.bind("<Button-1>", lambda _e, target=rid: self.on_map_teleport(target))

        tk.Label(
            self.right_panel, text="📜 《旅行者見聞錄》（Task 2・四大卷宗）",
            font=FONT_H2, fg=TEXT_GOLD, bg=BG_PANEL,
        ).pack(anchor="w", padx=12, pady=(4, 4))

        digest_host = tk.Frame(self.right_panel, bg=BG_PANEL)
        digest_host.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        d_cv = tk.Canvas(digest_host, bg=BG_PANEL, highlightthickness=0)
        d_sb = tk.Scrollbar(digest_host, orient="vertical", command=d_cv.yview)
        d_inner = tk.Frame(d_cv, bg=BG_PANEL)
        d_inner.bind("<Configure>", lambda _e: d_cv.configure(scrollregion=d_cv.bbox("all")))
        d_win_id = d_cv.create_window((0, 0), window=d_inner, anchor="nw")
        d_cv.bind("<Configure>", lambda e: d_cv.itemconfigure(d_win_id, width=e.width))
        d_cv.configure(yscrollcommand=d_sb.set)
        d_sb.pack(side=tk.RIGHT, fill=tk.Y)
        d_cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._bind_mousewheel_scroll(d_cv, digest_host)

        def _draw_scroll_roller(roller_cv: tk.Canvas, side: str) -> None:
            roller_cv.delete("all")
            rw = max(14, roller_cv.winfo_width())
            rh = max(44, roller_cv.winfo_height())
            outline = "#2C2128"
            shadow = "#A6969C"
            mid = "#D8D3BE"
            hi = "#F5F3E4"
            # 捲軸上下圓蓋與軸身陰影（仿像素羊皮紙卷宗）
            roller_cv.create_rectangle(1, 5, rw - 1, rh - 5, fill=mid, outline=outline, width=1.5)
            roller_cv.create_rectangle(3, 6, 6, rh - 6, fill=hi, outline="")
            roller_cv.create_rectangle(rw - 5, 6, rw - 2, rh - 6, fill=shadow, outline="")
            # 頂部圓柱捲頭
            roller_cv.create_oval(1, 1, rw - 1, 9, fill=hi, outline=outline, width=1.5)
            roller_cv.create_line(3, 5, rw - 3, 5, fill=shadow, width=1)
            # 底部渦旋捲尾
            roller_cv.create_oval(1, rh - 10, rw - 1, rh - 1, fill=mid, outline=outline, width=1.5)
            roller_cv.create_oval(4, rh - 8, rw - 4, rh - 3, fill=shadow, outline=outline, width=1)

        def _add_parchment_scroll(title: str, accent_col: str, body_text: str) -> None:
            outer = tk.Frame(d_inner, bg=BG_PANEL)
            outer.pack(fill=tk.X, pady=(0, 8), padx=2)

            left_roll = tk.Canvas(outer, width=14, height=64, bg=BG_PANEL, highlightthickness=0)
            left_roll.pack(side=tk.LEFT, fill=tk.Y)
            left_roll.bind("<Configure>", lambda _e, cv=left_roll: _draw_scroll_roller(cv, "left"))

            # 中央暖色羊皮紙卷面（上下深墨線＋微舊邊緣折痕＋高對比深墨字體）
            paper_shell = tk.Frame(outer, bg="#2C2128", padx=0, pady=2)
            paper_shell.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            paper_shadow_top = tk.Frame(paper_shell, bg="#C8C1AA", height=2)
            paper_shadow_top.pack(fill=tk.X)

            paper = tk.Frame(paper_shell, bg="#EFEBD8", padx=9, pady=7)
            paper.pack(fill=tk.BOTH, expand=True)

            paper_shadow_bot = tk.Frame(paper_shell, bg="#B6A8AE", height=3)
            paper_shadow_bot.pack(fill=tk.X)

            tk.Label(
                paper, text=title,
                font=("Microsoft JhengHei UI", 9, "bold"),
                fg=accent_col, bg="#EFEBD8", anchor="w",
            ).pack(fill=tk.X)
            tk.Frame(paper, bg="#C7BA9B", height=1).pack(fill=tk.X, pady=(3, 5))
            tk.Label(
                paper, text=body_text,
                font=("Microsoft JhengHei UI", 9),
                fg="#1F1B17", bg="#EFEBD8",
                wraplength=200, justify=tk.LEFT, anchor="w",
            ).pack(fill=tk.X)

            right_roll = tk.Canvas(outer, width=14, height=64, bg=BG_PANEL, highlightthickness=0)
            right_roll.pack(side=tk.RIGHT, fill=tk.Y)
            right_roll.bind("<Configure>", lambda _e, cv=right_roll: _draw_scroll_roller(cv, "right"))

        d = self.state.memory_digest
        summary_txt = (d.get("digest_summary") or "尚無紀錄，快去與各國夥伴對話或探索吧！").strip()
        npc_txt = "\n".join(f"• {x}" for x in (d.get("npc_impressions") or ["尚無 NPC 對話印象"]))
        boss_txt = "\n".join(f"• {x}" for x in (d.get("boss_hints") or ["尚無魔王弱點情報"]))
        rumor_txt = "\n".join(f"• {x}" for x in (d.get("world_rumors") or ["尚無世界傳聞與戰果"]))

        _add_parchment_scroll("📜 卷宗一｜冒險總覽", "#7C2D12", summary_txt)
        _add_parchment_scroll("💬 卷宗二｜NPC 印象", "#5B21B6", npc_txt)
        _add_parchment_scroll("👑 卷宗三｜魔王弱點情報", "#991B1B", boss_txt)
        _add_parchment_scroll("🌍 卷宗四｜世界傳聞與戰果", "#0F5132", rumor_txt)

    def on_map_teleport(self, region_id: str) -> None:
        if self.battle_session is not None and not self.battle_session.finished:
            messagebox.showwarning("戰鬥進行中", "戰鬥尚未結束，請先完成戰鬥或撤退再切換地區地圖！")
            return
        if region_id == self.state.current_region_id:
            return
        self.state.current_region_id = region_id
        reg = self.db.region_by_id[region_id]
        self.state.log_event(f"切換區域地圖至「{reg['name']}」。")
        self._auto_save()
        self.refresh_surrounding_hud()
        if self.current_center_tab in ("hub", "chat", "advisor"):
            self.switch_center_tab(self.current_center_tab)

    # =========================================================================
    # 4. 第三人稱 WASD 探索操控與實體互動
    # =========================================================================
    def _get_player_pos(self) -> Tuple[float, float]:
        rid = self.state.current_region_id
        if rid not in self.state.region_positions:
            spawn = REGION_WORLD_THEMES[rid]["spawn"]
            self.state.region_positions[rid] = [spawn[0], spawn[1]]
        pos = self.state.region_positions[rid]
        return float(pos[0]), float(pos[1])

    def _find_nearby_entity(self, px: float, py: float) -> Optional[Dict[str, Any]]:
        entities = get_region_entities(self.state, self.state.current_region_id)
        closest = None
        min_d = 0.14
        for ent in entities:
            ex, ey = ent["pos"]
            d = math.hypot(px - ex, py - ey)
            if d < min_d:
                min_d = d
                closest = ent
        return closest

    def _move_player(self, dx: float, dy: float, facing: str) -> None:
        if self.current_center_tab != "hub" or self._world_canvas is None:
            return
        px, py = self._get_player_pos()
        nx = max(0.06, min(0.94, px + dx))
        ny = max(0.24, min(0.92, py + dy))
        self.state.region_positions[self.state.current_region_id] = [nx, ny]
        self.player_facing = facing
        self._redraw_world_map()

    def _redraw_world_map(self) -> None:
        if self._world_canvas is None:
            return
        px, py = self._get_player_pos()
        near = self._find_nearby_entity(px, py)
        self._nearby_entity = near
        draw_regional_third_person_map(
            self._world_canvas,
            self.state,
            player_pos=(px, py),
            facing=self.player_facing,
            nearby_entity_id=near["id"] if near else None,
        )
        if near:
            self._nearby_banner_var.set(f"✨ 已靠近【{near['label']}】 — 按 [E] 鍵或點擊下方按鈕立即互動！")
        else:
            self._nearby_banner_var.set("使用 [W/A/S/D] 或方向鍵在第三人稱地圖移動，靠近 NPC、怪物或魔王即可互動。")

    def _on_global_keypress(self, event: Any) -> None:
        if isinstance(event.widget, (tk.Entry, tk.Text)):
            return
        if self.current_center_tab != "hub" or self._world_canvas is None:
            return
        key = (event.keysym or "").lower()
        step_x, step_y = 0.032, 0.042
        if key in ("w", "up"):
            self._move_player(0.0, -step_y, "up")
        elif key in ("s", "down"):
            self._move_player(0.0, step_y, "down")
        elif key in ("a", "left"):
            self._move_player(-step_x, 0.0, "left")
        elif key in ("d", "right"):
            self._move_player(step_x, 0.0, "right")
        elif key == "e" and self._nearby_entity is not None:
            self._interact_with_entity(self._nearby_entity)

    def _interact_with_entity(self, ent: Dict[str, Any]) -> None:
        kind = ent["kind"]
        if kind == "statue":
            self._interact_statue_of_seven()
        elif kind == "chat_npc":
            self.switch_center_tab("chat")
        elif kind == "advisor_npc":
            self.switch_center_tab("advisor")
        elif kind == "monster":
            self.start_battle(ent["data"], is_boss=False)
        elif kind == "boss":
            allowed, reason = self.state.can_challenge_boss(ent["data"]["id"])
            if allowed:
                self.start_battle(ent["data"], is_boss=True)
            else:
                messagebox.showinfo("魔王挑戰限制", reason)

    def _interact_statue_of_seven(self) -> None:
        healed = heal_party_at_statue(self.state)
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        if self.current_center_tab == "hub":
            self.switch_center_tab("hub")
        lines = [
            f"• {row['name']}：HP {row['hp_before']} → {row['max_hp']}（+{row['hp_gain']}）｜MP {row['mp_before']} → {row['max_mp']}（+{row['mp_gain']}）"
            for row in healed
        ]
        messagebox.showinfo(
            "🗿 七天神像的恩澤",
            "神像柔和的星輝籠罩了隊伍，全隊 HP 與 MP 已恢復至 100%！\n\n" + "\n".join(lines),
        )

    # =========================================================================
    # 5. 中央舞台頁面切換
    # =========================================================================
    def switch_center_tab(self, tab_id: str) -> None:
        if self.battle_session is not None and not self.battle_session.finished and tab_id != "battle":
            messagebox.showwarning("戰鬥進行中", "請先完成當前戰鬥或選擇戰術撤退！")
            return
        self.current_center_tab = tab_id
        for tid, btn in self.nav_buttons.items():
            btn.config(
                bg=BTN_PRIMARY if tid == tab_id else BG_CARD_ALT,
                fg="#FFFFFF" if tid == tab_id else TEXT_MAIN,
            )
        self._refresh_left_npc_showcase()

        self._world_canvas = None
        for w in self.center_stage.winfo_children():
            w.destroy()

        if tab_id == "hub":
            self._render_hub_tab()
        elif tab_id == "chat":
            self._render_chat_tab()
        elif tab_id == "companion":
            self._render_companion_tab()
        elif tab_id == "paimon":
            self._render_paimon_tab()
        elif tab_id == "codex":
            self._render_codex_tab()
        elif tab_id == "advisor":
            self._render_advisor_tab()
        elif tab_id == "battle":
            self._render_battle_tab()
        elif tab_id == "gacha":
            self._render_gacha_tab()
        elif tab_id == "gear":
            self._render_gear_tab()

    # -------------------------------------------------------------------------
    # Tab A: 第三人稱 WASD 探索地圖舞台
    # -------------------------------------------------------------------------
    def _render_hub_tab(self) -> None:
        reg = self.db.region_by_id[self.state.current_region_id]

        # 區域標頭 + 描述
        top_card = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=7)
        top_card.pack(fill=tk.X, pady=(0, 6))
        tk.Label(top_card, text=f"{reg['name']} — {reg['subtitle']}", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(top_card, text=reg["description"], font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, wraplength=630, justify=tk.LEFT).pack(anchor="w")

        # 第三人稱探索地圖畫布（隨視窗寬高動態滿版延展）
        map_holder = tk.Frame(self.center_stage, bg=BG_DARK, highlightbackground=BORDER_SLATE, highlightthickness=2)
        map_holder.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        world_cv = tk.Canvas(map_holder, width=650, height=340, bg=BG_DARK, highlightthickness=0)
        world_cv.pack(fill=tk.BOTH, expand=True)
        self._world_canvas = world_cv
        world_cv.bind("<Configure>", lambda _e: self._redraw_world_map())

        # 綁定點擊地圖上的 NPC / 怪物 / 魔王直接互動
        for ent in get_region_entities(self.state, self.state.current_region_id):
            tag = f"entity_{ent['kind']}"
            world_cv.tag_bind(tag, "<Button-1>", lambda _e, target=ent: self._interact_with_entity(target))

        self._redraw_world_map()

        # 精美 RPG 探索操控主控台（左：感應提示＋互動捷徑；右：立體十字方向鍵盤 D-Pad）
        console_deck = tk.Frame(
            self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=10, pady=8
        )
        console_deck.pack(fill=tk.X, pady=(0, 6))

        console_left = tk.Frame(console_deck, bg=BG_CARD)
        console_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        # 1) 發光感應提示卡
        near_card = tk.Frame(console_left, bg=BG_CARD_ALT, highlightbackground=BORDER_SLATE, highlightthickness=1)
        near_card.pack(fill=tk.X, pady=(0, 6))
        tk.Frame(near_card, bg=BORDER_GOLD, width=5).pack(side=tk.LEFT, fill=tk.Y)
        near_inner = tk.Frame(near_card, bg=BG_CARD_ALT, padx=8, pady=5)
        near_inner.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            near_inner, textvariable=self._nearby_banner_var,
            font=("Microsoft JhengHei UI", 9, "bold"), fg=TEXT_GOLD, bg=BG_CARD_ALT, anchor="w", justify=tk.LEFT,
        ).pack(fill=tk.X)
        tk.Label(
            near_inner,
            text="⌨️ 鍵盤 WASD / 方向鍵移動 ・ 按 [E] 或右側金色按鈕互動 ・ 亦可直接點擊地圖目標",
            font=("Microsoft JhengHei UI", 8), fg=TEXT_MUTED, bg=BG_CARD_ALT, anchor="w",
        ).pack(fill=tk.X, pady=(1, 0))

        # 2) 本區快速互動捷徑列
        quick_hdr = tk.Frame(console_left, bg=BG_CARD)
        quick_hdr.pack(fill=tk.X, pady=(0, 3))
        tk.Label(quick_hdr, text="🧭 本區互動捷徑：", font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_MUTED, bg=BG_CARD).pack(side=tk.LEFT)

        quick_row = tk.Frame(console_left, bg=BG_CARD)
        quick_row.pack(fill=tk.X)
        for ent in get_region_entities(self.state, self.state.current_region_id):
            btn_col = (
                "#0D9488"
                if ent["kind"] == "statue"
                else ("#7E22CE" if ent["kind"] == "chat_npc" else ("#0284C7" if ent["kind"] == "advisor_npc" else (BTN_SUCCESS if ent["kind"] == "monster" else BTN_DANGER)))
            )
            tk.Button(
                quick_row, text=ent["label"], font=("Microsoft JhengHei UI", 8, "bold"),
                bg=btn_col, fg="#FFFFFF", activebackground=btn_col, activeforeground="#FFFFFF",
                padx=8, pady=4, cursor="hand2", relief=tk.FLAT,
                command=lambda target=ent: self._interact_with_entity(target),
            ).pack(side=tk.LEFT, padx=(0, 5), pady=1)

        # 3) 右側：立體 3×3 RPG 十字方向鍵盤 (D-Pad) + 中央金色 E 互動鍵
        dpad_shell = tk.Frame(
            console_deck, bg=BG_CARD_ALT, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=6, pady=5
        )
        dpad_shell.pack(side=tk.RIGHT, anchor="center")
        tk.Label(
            dpad_shell, text="🎮 探索操控盤", font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_GOLD, bg=BG_CARD_ALT
        ).pack(pady=(0, 3))
        dpad_grid = tk.Frame(dpad_shell, bg=BG_CARD_ALT)
        dpad_grid.pack()

        def _make_pad_btn(r: int, c: int, text: str, cmd: Any, is_action: bool = False) -> None:
            norm_bg = BTN_GOLD if is_action else BG_CARD
            hov_bg = "#F5B841" if is_action else "#2B3D66"
            b = tk.Button(
                dpad_grid, text=text,
                font=("Microsoft JhengHei UI", 8, "bold"),
                width=5, height=1,
                bg=norm_bg,
                fg="#0B1120" if is_action else TEXT_MAIN,
                activebackground=hov_bg,
                activeforeground="#0B1120" if is_action else "#FFFFFF",
                relief=tk.FLAT, bd=0, highlightbackground=BORDER_GOLD if is_action else BORDER_SLATE,
                highlightthickness=1, cursor="hand2",
                command=cmd,
            )
            b.grid(row=r, column=c, padx=2, pady=2)
            self._bind_hover(b, norm_bg, hov_bg)

        _make_pad_btn(0, 1, "▲ W", lambda: self._move_player(0, -0.042, "up"))
        _make_pad_btn(1, 0, "◀ A", lambda: self._move_player(-0.032, 0, "left"))
        _make_pad_btn(
            1, 1, "✦ E",
            lambda: self._interact_with_entity(self._nearby_entity) if self._nearby_entity else None,
            is_action=True,
        )
        _make_pad_btn(1, 2, "▶ D", lambda: self._move_player(0.032, 0, "right"))
        _make_pad_btn(2, 1, "▼ S", lambda: self._move_player(0, 0.042, "down"))

        # 冒險系統日誌（精簡高度，讓上方探索地圖滿版呈現）
        log_box = scrolledtext.ScrolledText(self.center_stage, wrap=tk.WORD, height=5, font=FONT_SMALL, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=8, pady=6)
        log_box.pack(fill=tk.X)
        log_box.insert("1.0", "\n".join(self.state.play_log[-20:]))
        log_box.see(tk.END)
        log_box.config(state=tk.DISABLED)

        # ---------------------------------------------------------------------
    # Tab B-2: 與自己擁有的夥伴角色 AI 聊天（好感度系統＋解鎖 ATK +10）
    # ---------------------------------------------------------------------
    def _render_companion_tab(self) -> None:
        cid = getattr(self, "_companion_chat_char_id", None)
        if not cid or cid not in self.state.owned_characters:
            cid = self.state.active_party[0] if self.state.active_party else self.state.owned_characters[0]
            self._companion_chat_char_id = cid
        ch = self.db.char_by_id[cid]
        story = ch.get("story", {})
        aff = self.state.get_character_affection(cid)
        has_bonus = self.state.has_bond_atk_bonus(cid)
        stats = compute_character_stats(self.state, cid)

        # 頂部角色切換列（可選擇任一已擁有夥伴）
        sel_bar = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=10, pady=6)
        sel_bar.pack(fill=tk.X, pady=(0, 8))
        tk.Label(sel_bar, text="💖 選擇聊天夥伴：", font=("Microsoft JhengHei UI", 9, "bold"), fg="#F9A8D4", bg=BG_CARD).pack(side=tk.LEFT, padx=(0, 6))

        name_to_id = {f"{self.db.char_by_id[c]['name']}（好感 {self.state.get_character_affection(c)}/{COMPANION_BOND_THRESHOLD}）": c for c in self.state.owned_characters}
        cur_label = f"{ch['name']}（好感 {aff}/{COMPANION_BOND_THRESHOLD}）"
        sel_var = tk.StringVar(value=cur_label)

        def _on_pick_char(choice: str) -> None:
            new_cid = name_to_id.get(choice)
            if new_cid and new_cid != self._companion_chat_char_id:
                self._companion_chat_char_id = new_cid
                self._refresh_left_npc_showcase()
                self.switch_center_tab("companion")

        opt = tk.OptionMenu(sel_bar, sel_var, *name_to_id.keys(), command=_on_pick_char)
        opt.config(
            font=FONT_SMALL, bg=BG_CARD_ALT, fg=TEXT_MAIN,
            activebackground="#2B3D66", activeforeground="#FFFFFF",
            highlightthickness=1, highlightbackground=BORDER_GOLD, relief=tk.FLAT,
        )
        opt["menu"].config(bg=BG_CARD, fg=TEXT_MAIN, font=FONT_SMALL)
        opt.pack(side=tk.LEFT, padx=(0, 10))

        # 快捷切換當前出戰隊伍角色按鈕
        for party_cid in self.state.active_party:
            pc = self.db.char_by_id[party_cid]
            is_me = party_cid == cid
            tk.Button(
                sel_bar, text=f"★ {pc['name']}",
                font=("Microsoft JhengHei UI", 8, "bold"),
                bg="#DB2777" if is_me else BG_CARD_ALT,
                fg="#FFFFFF" if is_me else TEXT_MAIN,
                relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
                command=lambda target=party_cid: (setattr(self, "_companion_chat_char_id", target), self._refresh_left_npc_showcase(), self.switch_center_tab("companion")),
            ).pack(side=tk.LEFT, padx=3)

        # 角色好感度資訊卡＋進度條
        hdr = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground="#F472B6" if has_bonus else BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill=tk.X, pady=(0, 8))
        top_info = tk.Frame(hdr, bg=BG_CARD)
        top_info.pack(fill=tk.X)
        self._make_element_badge(top_info, ch["element"], bg=BG_CARD, size=20).pack(side=tk.LEFT, padx=(0, 6))
        tk.Label(top_info, text=f"{ch['name']} — {ch['title']}", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(side=tk.LEFT)
        tk.Label(
            top_info,
            text=f"目前 ATK：{stats['atk']}" + (f"（含羈絆 +{COMPANION_BOND_ATK_BONUS}）" if has_bonus else ""),
            font=("Microsoft JhengHei UI", 9, "bold"),
            fg="#4ADE80" if has_bonus else TEXT_TEAL, bg=BG_CARD,
        ).pack(side=tk.RIGHT)

        # 好感度進度條 Canvas
        bar_row = tk.Frame(hdr, bg=BG_CARD)
        bar_row.pack(fill=tk.X, pady=(6, 2))
        tk.Label(bar_row, text=f"💖 好感度 {aff} / {COMPANION_BOND_THRESHOLD}", font=("Microsoft JhengHei UI", 9, "bold"), fg="#F9A8D4", bg=BG_CARD).pack(side=tk.LEFT, padx=(0, 8))
        bar_cv = tk.Canvas(bar_row, height=14, width=220, bg=BG_DARK, highlightthickness=1, highlightbackground="#F472B6")
        bar_cv.pack(side=tk.LEFT)
        fill_w = int(220 * (aff / max(1, COMPANION_BOND_THRESHOLD)))
        if fill_w > 0:
            bar_cv.create_rectangle(0, 0, fill_w, 14, fill="#EC4899" if not has_bonus else "#F59E0B", outline="")

        bond_msg = (
            f"✨ 羈絆已覺醒！已為「{ch['name']}」永久解鎖攻擊力 +{COMPANION_BOND_ATK_BONUS}！"
            if has_bonus
            else f"🔒 每次深度聊天 +{COMPANION_BOND_STEP} 好感度，滿 {COMPANION_BOND_THRESHOLD} 永久解鎖 ATK +{COMPANION_BOND_ATK_BONUS}！"
        )
        tk.Label(bar_row, text=bond_msg, font=FONT_SMALL, fg=TEXT_GOLD if has_bonus else TEXT_MUTED, bg=BG_CARD).pack(side=tk.LEFT, padx=(10, 0))

        # 聊天紀錄區
        chat_log = scrolledtext.ScrolledText(self.center_stage, wrap=tk.WORD, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=10, pady=10)
        chat_log.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        history = self.state.character_chat_history.get(cid, [])
        if not history:
            intro = story.get("voice_line") or f"「{self.state.player_name}，今天也一起在提瓦特冒險吧！」"
            chat_log.insert(tk.END, f"【{ch['name']}】\n{intro}\n\n（在下方自由輸入任何想對 {ch['name']} 說的話，AI 會依角色個性回覆並提升好感度！）\n")
        else:
            for item in history:
                prefix = f"【{self.state.player_name}】" if item.get("role") == "user" else f"【{ch['name']}】"
                chat_log.insert(tk.END, f"{prefix}\n{item.get('text', '')}\n\n")
        chat_log.see(tk.END)
        chat_log.config(state=tk.DISABLED)

        # 快速話題按鈕列
        quick_row = tk.Frame(self.center_stage, bg=BG_PANEL)
        quick_row.pack(fill=tk.X, pady=(0, 6))
        entry = tk.Entry(self.center_stage, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, insertbackground=TEXT_GOLD, relief=tk.FLAT)

        def send_companion_msg(preset: Optional[str] = None) -> None:
            if self.llm_busy:
                messagebox.showinfo("請稍候", "AI 正在思考回應中，請稍候片刻。")
                return
            msg = (preset if preset is not None else entry.get()).strip()
            if not msg:
                return
            entry.delete(0, tk.END)
            self.llm_busy = True

            hist_list = self.state.character_chat_history.setdefault(cid, [])
            hist_list.append({"role": "user", "text": msg})
            new_aff, just_unlocked = self.state.add_character_affection(cid, COMPANION_BOND_STEP)
            reg_name = self.db.region_by_id[self.state.current_region_id]["name"]

            chat_log.config(state=tk.NORMAL)
            chat_log.insert(tk.END, f"【{self.state.player_name}】\n{msg}\n\n（{ch['name']} 正在思索回應...）\n")
            chat_log.see(tk.END)
            chat_log.config(state=tk.DISABLED)

            def worker() -> None:
                res = self.llm.chat_with_character(
                    char_data=ch,
                    player_name=self.state.player_name,
                    user_message=msg,
                    affection=new_aff,
                    history=hist_list[:-1],
                    region_name=reg_name,
                    just_unlocked_bonus=just_unlocked,
                )
                self.root.after(0, lambda: _on_done(res, new_aff, just_unlocked))

            def _on_done(res: Dict[str, Any], aff_val: int, unlocked_now: bool) -> None:
                self.llm_busy = False
                reply = res["reply"]
                hist_list.append({"role": "assistant", "text": reply})
                self._auto_save()
                self.state.save_outputs(self.llm)
                self.refresh_surrounding_hud()
                if self.current_center_tab == "companion":
                    self.switch_center_tab("companion")
                if unlocked_now:
                    messagebox.showinfo(
                        "💖 羈絆覺醒！",
                        f"恭喜！你與「{ch['name']}」的好感度已達 {aff_val}/{COMPANION_BOND_THRESHOLD}！\n\n"
                        f"✨ 永久解鎖羈絆加成：【{ch['name']} 攻擊力 ATK +{COMPANION_BOND_ATK_BONUS}】！",
                    )

            threading.Thread(target=worker, daemon=True).start()

        for q_txt in ("今天冒險辛苦了！", "可以聊聊你的過去與夢想嗎？", "等一下要一起挑戰強敵喔！"):
            tk.Button(
                quick_row, text=f"💭 {q_txt}", font=FONT_SMALL,
                bg=BG_CARD_ALT, fg=TEXT_MAIN, relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
                command=lambda t=q_txt: send_companion_msg(t),
            ).pack(side=tk.LEFT, padx=(0, 6))

        in_row = tk.Frame(self.center_stage, bg=BG_PANEL)
        in_row.pack(fill=tk.X)
        entry.destroy()
        entry = tk.Entry(in_row, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, insertbackground=TEXT_GOLD, relief=tk.FLAT)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        entry.bind("<Return>", lambda _e: send_companion_msg())
        send_btn = tk.Button(
            in_row, text=f"💖 送出 (+{COMPANION_BOND_STEP} 好感)", font=("Microsoft JhengHei UI", 9, "bold"),
            bg="#DB2777", fg="#FFFFFF", activebackground="#EC4899", activeforeground="#FFFFFF",
            padx=14, pady=6, cursor="hand2", relief=tk.FLAT, command=send_companion_msg,
        )
        send_btn.pack(side=tk.RIGHT)
        self._bind_hover(send_btn, "#DB2777", "#EC4899")

    # -------------------------------------------------------------------------
    # Tab B: NPC 對話 (Task 1 -> Task 2)
    # -------------------------------------------------------------------------
    def _render_chat_tab(self) -> None:
        reg = self.db.region_by_id[self.state.current_region_id]
        npc = reg["chat_npc"]
        rewarded = self.state.npc_reward_counts.get(npc["id"], 0)

        hdr = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill=tk.X, pady=(0, 8))
        tk.Label(hdr, text=f"💬 {npc['name']}（{npc['title']}）", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(hdr, text=npc["greeting"], font=FONT_BODY, fg=TEXT_MAIN, bg=BG_CARD, wraplength=610, justify=tk.LEFT).pack(anchor="w", pady=(2, 2))
        tk.Label(
            hdr, text=f"🪙 本輪可領對話金幣：{rewarded}/{MAX_NPC_REWARD_CHATS_PER_CYCLE}（每次 +{NPC_CHAT_REWARD_COINS} 金幣，勝場後重置）｜自動串聯 Task 1 → Task 2",
            font=FONT_SMALL, fg=TEXT_TEAL, bg=BG_CARD,
        ).pack(anchor="w")

        chat_log = scrolledtext.ScrolledText(self.center_stage, wrap=tk.WORD, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=10, pady=10)
        chat_log.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        chat_log.insert("1.0", "\n\n".join(self.chat_history_lines) if self.chat_history_lines else "（在下方輸入任何你想問的問題或對話，NPC 會依人設回應並更新見聞錄！）")
        chat_log.see(tk.END)
        chat_log.config(state=tk.DISABLED)

        inp_row = tk.Frame(self.center_stage, bg=BG_PANEL)
        inp_row.pack(fill=tk.X)
        entry = tk.Entry(inp_row, font=FONT_BODY, bg=BG_CARD, fg=TEXT_MAIN, insertbackground=TEXT_MAIN, highlightbackground=BORDER_SLATE, highlightthickness=1, relief=tk.FLAT)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 8))
        entry.focus_set()

        def send_chat(_event: Any = None) -> None:
            if self.llm_busy:
                return
            msg = entry.get().strip()
            if not msg:
                return
            entry.delete(0, tk.END)
            self._run_npc_chat_async(npc, reg, msg)

        entry.bind("<Return>", send_chat)
        tk.Button(
            inp_row, text="發送對話 (Task 1 → 2)", font=FONT_SMALL,
            bg=BTN_PRIMARY, fg="#FFFFFF", padx=14, pady=6, cursor="hand2", command=send_chat,
        ).pack(side=tk.RIGHT)

    def _run_npc_chat_async(self, npc: Dict[str, Any], reg: Dict[str, Any], msg: str) -> None:
        self.llm_busy = True
        self.refresh_surrounding_hud()
        party_summary = "、".join(
            f"{self.db.char_by_id[c]['name']}({self.db.char_by_id[c]['element']})"
            for c in self.state.active_party
        )
        defeated_names = [self.db.boss_by_id[b]["name"] for b in self.state.defeated_boss_ids]
        digest_text = self.state.memory_digest.get("digest_summary", "")

        def worker() -> None:
            t1_res = self.llm.generate_npc_dialogue(
                npc=npc, region=reg, player_message=f"[{self.state.player_name}] {msg}",
                party_summary=party_summary, defeated_bosses=defeated_names,
                memory_digest_text=digest_text,
            )
            next_boss = self.state.get_next_boss()
            next_hint = (
                f"第 {next_boss['order']} 魔王「{next_boss['name']}」弱點為 {next_boss['weakness']}"
                if next_boss else "全部魔王已擊敗"
            )
            new_digest = self.llm.update_memory_digest(
                current_digest=self.state.memory_digest,
                source_type="NPC自由對話（來自 Task 1）",
                source_text=t1_res["raw_text"],
                next_boss_hint=next_hint,
            )
            self.root.after(0, lambda: self._on_npc_chat_done(npc, msg, t1_res, new_digest))

        threading.Thread(target=worker, daemon=True).start()

    def _on_npc_chat_done(
        self, npc: Dict[str, Any], player_msg: str, t1_res: Dict[str, Any], new_digest: Dict[str, Any]
    ) -> None:
        self.llm_busy = False
        self.state.memory_digest = new_digest
        earned = self.state.claim_npc_chat_reward(npc["id"])
        self.state.stats["npc_chats"] += 1
        reward_note = f"（+{earned} 金幣）" if earned > 0 else "（本輪領滿）"
        self.state.log_event(f"與「{npc['name']}」對話{reward_note}。")
        self.chat_history_lines.append(
            f"🧑 {self.state.player_name}：{player_msg}\n"
            f"💬 {npc['name']}（{t1_res['mood']}｜{t1_res['mode']}）：{t1_res['dialogue']}\n"
            f"📜 線索：{t1_res['world_event_hook']} {reward_note}"
        )
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        if self.current_center_tab == "chat":
            self.switch_center_tab("chat")

    # -------------------------------------------------------------------------
    # Tab B2: 派蒙隨行嚮導（根據提問分析戰力，提示如何變更強）
    # -------------------------------------------------------------------------
    def _render_paimon_tab(self) -> None:
        hdr = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill=tk.X, pady=(0, 8))

        pm_cv = tk.Canvas(hdr, width=78, height=78, bg=BG_DARK, highlightthickness=0)
        pm_cv.pack(side=tk.LEFT)
        draw_paimon_portrait(pm_cv, size=78)

        info = tk.Frame(hdr, bg=BG_CARD)
        info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=12)
        tk.Label(info, text=f"✨ 派蒙 — {self.state.player_name}的最強隨行嚮導！", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(
            info,
            text="「欸嘿！派蒙會即時查看你目前的隊伍、武器、聖遺物與下個魔王弱點，告訴你怎麼變更強喔！」",
            font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, wraplength=510, justify=tk.LEFT,
        ).pack(anchor="w", pady=(2, 6))

        quick_row = tk.Frame(info, bg=BG_CARD)
        quick_row.pack(fill=tk.X)
        for q_label, q_prompt in [
            ("💪 我現在怎麼變更強？", "以我目前的隊伍、武器與聖遺物狀況，現在最優先應該做什麼才能變更強？"),
            ("👑 怎麼打下個魔王？", "針對我下一個要挑戰的魔王，應該怎麼配隊和準備裝備？"),
            ("🪙 如何快速賺金幣抽卡？", "我現在要怎麼有效率地賺金幣和拿聖遺物？"),
        ]:
            tk.Button(
                quick_row, text=q_label, font=FONT_SMALL, bg="#4338CA", fg="#FFFFFF",
                padx=8, pady=3, cursor="hand2",
                command=lambda p=q_prompt: self._run_paimon_async(p) if not self.llm_busy else None,
            ).pack(side=tk.LEFT, padx=(0, 6))

        log_box = scrolledtext.ScrolledText(self.center_stage, wrap=tk.WORD, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=10, pady=10)
        log_box.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        log_box.insert(
            "1.0",
            "\n\n".join(self.paimon_history_lines)
            if self.paimon_history_lines
            else "（點擊上方快速提問按鈕，或在下方輸入任何問題向派蒙請教變強攻略！）",
        )
        log_box.see(tk.END)
        log_box.config(state=tk.DISABLED)

        inp_row = tk.Frame(self.center_stage, bg=BG_PANEL)
        inp_row.pack(fill=tk.X)
        entry = tk.Entry(inp_row, font=FONT_BODY, bg=BG_CARD, fg=TEXT_MAIN, insertbackground=TEXT_MAIN, highlightbackground=BORDER_SLATE, highlightthickness=1, relief=tk.FLAT)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 8))
        entry.focus_set()

        def send_paimon(_event: Any = None) -> None:
            if self.llm_busy:
                return
            q = entry.get().strip()
            if not q:
                return
            entry.delete(0, tk.END)
            self._run_paimon_async(q)

        entry.bind("<Return>", send_paimon)
        tk.Button(
            inp_row, text="詢問派蒙 ✨", font=FONT_SMALL,
            bg="#4F46E5", fg="#FFFFFF", padx=14, pady=6, cursor="hand2", command=send_paimon,
        ).pack(side=tk.RIGHT)

    def _run_paimon_async(self, question: str) -> None:
        # 隱藏彩蛋：向派蒙輸入「我是創作者」立即解鎖無限金幣！
        if question.strip() == "我是創作者":
            self.state.grant_infinite_coins()
            self.paimon_history_lines.append(
                f"🧑 {self.state.player_name}：{question}\n"
                "✨ 派蒙（🎉 隱藏彩蛋・創作者權限解鎖！）：\n"
                "「哇啊啊——！原來你就是創造這片提瓦特大陸的創作者大人！！\n"
                "派蒙立刻把天空島金庫的鑰匙雙手奉上！✨\n"
                "🪙 已為你開啟【無限金幣模式（∞）】，現在無論角色祈願或武器祈願都可以無限暢抽喔！欸嘿～」"
            )
            self._auto_save()
            self.state.save_outputs(self.llm)
            self.refresh_surrounding_hud()
            if self.current_center_tab == "paimon":
                self.switch_center_tab("paimon")
            return

        self.llm_busy = True
        self.refresh_surrounding_hud()
        ctx = build_paimon_context(self.state)

        def worker() -> None:
            res = self.llm.ask_paimon_coach(question, ctx)
            self.root.after(0, lambda: self._on_paimon_done(question, res))

        threading.Thread(target=worker, daemon=True).start()

    def _on_paimon_done(self, question: str, res: Dict[str, Any]) -> None:
        self.llm_busy = False
        self.paimon_history_lines.append(
            f"🧑 {self.state.player_name}：{question}\n"
            f"✨ 派蒙（{res['mode']}）：\n{res['answer']}"
        )
        self.state.log_event(f"向派蒙請教變強建議：「{question[:24]}」")
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        if self.current_center_tab == "paimon":
            self.switch_center_tab("paimon")

    # -------------------------------------------------------------------------
    # Tab B3: 角色與武器圖鑑（已獲得亮起 / 未獲得暗化）
    # -------------------------------------------------------------------------
    def _render_codex_tab(self) -> None:
        owned_c = len(self.state.owned_characters)
        total_c = len(self.db.characters)
        owned_w = len(self.state.discovered_weapon_ids)
        total_w = len(self.db.all_weapons)

        hdr = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill=tk.X, pady=(0, 8))
        tk.Label(hdr, text="📖 提瓦特萬象圖鑑（已獲得亮起 / 未獲得暗化）", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(
            hdr,
            text=f"角色收集進度：{owned_c} / {total_c}   ｜   武器圖鑑進度：{owned_w} / {total_w}",
            font=FONT_BODY, fg=TEXT_TEAL, bg=BG_CARD,
        ).pack(anchor="w", pady=(2, 6))

        filter_row = tk.Frame(hdr, bg=BG_CARD)
        filter_row.pack(fill=tk.X)

        grid_host = tk.Frame(self.center_stage, bg=BG_DARK)
        grid_host.pack(fill=tk.BOTH, expand=True)

        def make_scrollable_grid() -> Tuple[tk.Canvas, tk.Frame, int]:
            for w in grid_host.winfo_children():
                w.destroy()
            canvas = tk.Canvas(grid_host, bg=BG_DARK, highlightthickness=0)
            sb = tk.Scrollbar(grid_host, orient="vertical", command=canvas.yview)
            inner = tk.Frame(canvas, bg=BG_DARK)
            inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
            win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=sb.set)
            sb.pack(side=tk.RIGHT, fill=tk.Y)
            canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            self._bind_mousewheel_scroll(canvas, grid_host)
            return canvas, inner, win_id

        def bind_responsive_grid(
            canvas: tk.Canvas,
            inner: tk.Frame,
            win_id: int,
            cards: List[tk.Widget],
            min_card_w: int,
            min_cols: int = 4,
        ) -> None:
            state_cols = [0]

            def _reflow(width: int) -> None:
                avail = max(width, min_card_w * min_cols)
                canvas.itemconfigure(win_id, width=avail)
                new_cols = max(min_cols, avail // min_card_w)
                if new_cols == state_cols[0]:
                    return
                old_cols = state_cols[0]
                state_cols[0] = new_cols
                for col_i in range(max(old_cols, new_cols)):
                    if col_i < new_cols:
                        inner.grid_columnconfigure(col_i, weight=1, uniform="codex_card")
                    else:
                        inner.grid_columnconfigure(col_i, weight=0, uniform="")
                for i, w_card in enumerate(cards):
                    r_i, c_i = divmod(i, new_cols)
                    w_card.grid(row=r_i, column=c_i, padx=5, pady=5, sticky="nsew")

            canvas.bind("<Configure>", lambda e: _reflow(e.width))
            init_w = canvas.winfo_width()
            _reflow(init_w if init_w > 100 else max(660, self.center_stage.winfo_width() - 20))

        def show_char_codex() -> None:
            canvas, inner, win_id = make_scrollable_grid()
            cards: List[tk.Widget] = []
            for ch in self.db.characters:
                unlocked = ch["id"] in self.state.owned_characters
                card_bg = BG_CARD if unlocked else "#131B2E"
                border_col = BORDER_GOLD if unlocked else "#26324D"
                card = tk.Frame(inner, bg=card_bg, highlightbackground=border_col, highlightthickness=1, padx=8, pady=8)
                cards.append(card)

                bust_img = SPRITE_CACHE.get_bust_portrait_sprite(ch["id"], zoom=2, unlocked=unlocked)
                pal = ELEMENT_PALETTES.get(ch["element"], ELEMENT_PALETTES["風"])
                img_lbl = tk.Label(
                    card, image=bust_img, bg=BG_DARK,
                    highlightbackground=pal["main"] if unlocked else "#64748B", highlightthickness=2,
                )
                img_lbl.image = bust_img  # type: ignore[attr-defined]
                img_lbl.pack()

                name_col = TEXT_GOLD if unlocked else "#475569"
                sub_col = TEXT_MUTED if unlocked else "#64748B"
                tk.Label(card, text=ch["name"], font=FONT_H2, fg=name_col, bg=card_bg).pack(pady=(4, 0))
                elem_row = tk.Frame(card, bg=card_bg)
                elem_row.pack()
                tk.Label(
                    elem_row, text=ch["element"], font=("Microsoft JhengHei UI", 8, "bold"),
                    fg="#FFFFFF", bg=pal["main"] if unlocked else "#64748B", padx=5, pady=1,
                ).pack(side=tk.LEFT, padx=(0, 4))
                tk.Label(elem_row, text=ch["weapon_type"], font=FONT_SMALL, fg=sub_col, bg=card_bg).pack(side=tk.LEFT)
                status_txt = f"HP {ch['hp']} / ATK {ch['atk']}" if unlocked else "🔒 未獲得（角色祈願）"
                tk.Label(card, text=status_txt, font=FONT_SMALL, fg=TEXT_TEAL if unlocked else TEXT_MUTED, bg=card_bg).pack()

                if unlocked:
                    def inspect_char(char_obj: Dict[str, Any] = ch) -> None:
                        story = char_obj.get("story", {})
                        na = char_obj["normal_attack"]
                        sk = char_obj["skill"]
                        bu = char_obj["burst"]
                        messagebox.showinfo(
                            f"{char_obj['name']} — {char_obj['title']}",
                            f"所屬：{story.get('affiliation', '提瓦特')}｜命之座：{story.get('constellation', '未知')}\n"
                            f"武器：{char_obj['weapon_type']}｜★{char_obj['rarity']}\n"
                            f"基礎 HP：{char_obj['hp']}｜基礎 ATK：{char_obj['atk']}｜MP 上限：{char_obj['max_mp']}\n\n"
                            f"【戰鬥招式一覽】\n"
                            f"• 普攻「{na['name']}」（0 MP，+{na['mp_gain']} MP，{na['multiplier']}x）：{na['description']}\n"
                            f"• 元素戰技「{sk['name']}」（{sk['mp_cost']} MP，{sk['multiplier']}x）：{sk['description']}\n"
                            f"• 元素爆發「{bu['name']}」（{bu['mp_cost']} MP，{bu['multiplier']}x）：{bu['description']}\n\n"
                            f"【人物簡介】\n{story.get('overview', char_obj.get('title', ''))}\n\n"
                            f"【角色心聲】\n{story.get('voice_line', '')}",
                        )
                    tk.Button(card, text="介紹／招式", font=FONT_SMALL, bg=BG_CARD_ALT, fg=TEXT_MAIN, pady=1, command=inspect_char).pack(pady=(4, 0))
            bind_responsive_grid(canvas, inner, win_id, cards, min_card_w=148, min_cols=4)

        def show_weapon_codex() -> None:
            canvas, inner, win_id = make_scrollable_grid()
            cards: List[tk.Widget] = []
            tier_meta = {
                2: ("★★ 初始", "#94A3B8", "#475569"),
                3: ("★★★ 精良", "#38BDF8", "#0284C7"),
                4: ("★★★★ 史詩", "#C084FC", "#9333EA"),
                5: ("★★★★★ 傳說", "#FBBF24", "#D97706"),
            }
            sorted_wps = sorted(
                self.db.all_weapons,
                key=lambda w: (int(w.get("rarity", 2)), 1 if w.get("source") == "boss_drop" else 0, w.get("atk_bonus", 0)),
            )
            for wp in sorted_wps:
                unlocked = wp["id"] in self.state.discovered_weapon_ids
                r_val = int(wp.get("rarity", 2))
                is_boss_wp = wp.get("source") == "boss_drop"
                t_label, t_fg, t_border = tier_meta.get(r_val, tier_meta[2])
                if is_boss_wp:
                    t_label = "👑 5★ 魔王神兵"
                card_bg = BG_CARD if unlocked else "#131B2E"
                border_col = t_border if unlocked else "#26324D"
                card = tk.Frame(inner, bg=card_bg, highlightbackground=border_col, highlightthickness=2 if unlocked and r_val >= 4 else 1, padx=8, pady=8)
                cards.append(card)

                cv = tk.Canvas(card, width=76, height=76, bg=BG_DARK, highlightthickness=0)
                cv.pack()
                draw_weapon_icon(cv, wp, size=76, unlocked=unlocked)

                name_col = t_fg if unlocked else TEXT_MUTED
                sub_col = TEXT_MUTED if unlocked else "#64748B"
                tk.Label(card, text=wp["name"], font=FONT_H2, fg=name_col, bg=card_bg, wraplength=135).pack(pady=(4, 0))
                tk.Label(
                    card, text=t_label, font=("Microsoft JhengHei UI", 8, "bold"),
                    fg="#0B1120" if unlocked and r_val >= 5 else "#FFFFFF",
                    bg=t_border if unlocked else "#334155", padx=6, pady=1,
                ).pack(pady=(2, 2))
                tk.Label(card, text=wp["weapon_type"], font=FONT_SMALL, fg=sub_col, bg=card_bg).pack()

                src = wp.get("source", "gacha")
                src_hint = "開局贈送" if src == "starter" else ("魔王傳說掉落" if src == "boss_drop" else "武器祈願池")
                status_txt = f"✅ ATK +{wp['atk_bonus']}（{src_hint}）" if unlocked else f"🔒 {src_hint}"
                tk.Label(card, text=status_txt, font=FONT_SMALL, fg=TEXT_TEAL if unlocked else TEXT_MUTED, bg=card_bg, wraplength=135).pack()
            bind_responsive_grid(canvas, inner, win_id, cards, min_card_w=158, min_cols=4)

        tk.Button(filter_row, text=f"👥 角色圖鑑 ({owned_c}/{total_c})", font=FONT_SMALL, bg=BTN_PRIMARY, fg="#FFFFFF", padx=12, pady=4, command=show_char_codex).pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(filter_row, text=f"⚔️ 武器圖鑑 ({owned_w}/{total_w})", font=FONT_SMALL, bg=BTN_GOLD, fg="#FFFFFF", padx=12, pady=4, command=show_weapon_codex).pack(side=tk.LEFT)

        show_char_codex()

    # -------------------------------------------------------------------------
    # Tab C: 輔助型 NPC（情報攻略 — 冒險家協會像素羊皮紙公佈欄海報風格）
    # -------------------------------------------------------------------------
    def _render_advisor_tab(self) -> None:
        reg = self.db.region_by_id[self.state.current_region_id]
        adv = reg["advisor_npc"]

        hdr = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill=tk.X, pady=(0, 8))
        tk.Label(hdr, text=f"📚 {adv['name']}（{adv['title']}）— 冒險家協會情報公佈欄", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(hdr, text=adv["greeting"], font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD).pack(anchor="w", pady=(2, 0))

        btn_bar = tk.Frame(self.center_stage, bg=BG_PANEL)
        btn_bar.pack(fill=tk.X, pady=(0, 8))

        board_host = tk.Frame(self.center_stage, bg="#161210", highlightbackground="#5C442E", highlightthickness=2)
        board_host.pack(fill=tk.BOTH, expand=True)

        b_cv = tk.Canvas(board_host, bg="#1E1815", highlightthickness=0)
        b_sb = tk.Scrollbar(board_host, orient="vertical", command=b_cv.yview)
        b_inner = tk.Frame(b_cv, bg="#1E1815", padx=10, pady=10)
        b_inner.bind("<Configure>", lambda _e: b_cv.configure(scrollregion=b_cv.bbox("all")))
        b_win_id = b_cv.create_window((0, 0), window=b_inner, anchor="nw")
        b_cv.configure(yscrollcommand=b_sb.set)
        b_sb.pack(side=tk.RIGHT, fill=tk.Y)
        b_cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._bind_mousewheel_scroll(b_cv, board_host)

        active_cat = [getattr(self, "_advisor_cat", "bosses")]
        tab_btns: Dict[str, tk.Button] = {}

        def _make_pixel_poster(parent: tk.Widget, title: str, badge_txt: str, badge_bg: str, body_lines: List[str]) -> tk.Widget:
            """繪製仿附圖「像素釘針羊皮紙海報」資訊卡（深黑像素外框、內虛線框、左下／右上銅釘夾與底部缺口）。"""
            holder = tk.Frame(parent, bg="#1E1815")

            # 背景 Canvas 負責畫像素羊皮紙框、內虛線、銅色迴紋針／釘針與右下缺角
            bg_cv = tk.Canvas(holder, bg="#1E1815", highlightthickness=0, bd=0)
            bg_cv.place(x=0, y=0, relwidth=1.0, relheight=1.0)

            # 前景內容容器（透明視覺融入羊皮紙 #EEDAB3）
            body = tk.Frame(holder, bg="#EEDAB3", padx=18, pady=14)
            body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 16))

            top_r = tk.Frame(body, bg="#EEDAB3")
            top_r.pack(fill=tk.X, pady=(0, 5))
            tk.Label(
                top_r, text=title,
                font=("Microsoft JhengHei UI", 10, "bold"),
                fg="#3E1C0A", bg="#EEDAB3", anchor="w",
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)
            if badge_txt:
                tk.Label(
                    top_r, text=badge_txt,
                    font=("Microsoft JhengHei UI", 8, "bold"),
                    fg="#FFFFFF", bg=badge_bg, padx=7, pady=2,
                ).pack(side=tk.RIGHT, padx=(6, 0))

            tk.Frame(body, bg="#B8935B", height=1).pack(fill=tk.X, pady=(0, 6))

            for line in body_lines:
                tk.Label(
                    body, text=line,
                    font=("Microsoft JhengHei UI", 9),
                    fg="#241A12", bg="#EEDAB3",
                    justify=tk.LEFT, anchor="w", wraplength=320,
                ).pack(fill=tk.X, pady=1)

            def _redraw_poster_frame(_e: Any = None) -> None:
                bg_cv.delete("all")
                w = bg_cv.winfo_width()
                h = bg_cv.winfo_height()
                if w < 40 or h < 30:
                    return
                x0, y0, x1, y1 = 4, 6, w - 4, h - 10
                # 紙張柔和底影
                bg_cv.create_rectangle(x0 + 3, y0 + 3, x1 + 2, y1 + 3, fill="#0D0A08", outline="")
                # 像素羊皮紙主體＋底緣尖角缺口（對齊附圖底部向右偏的像素三角形）
                tx = int(x0 + (x1 - x0) * 0.64)
                pts = [
                    x0 + 3, y0, x1 - 3, y0,
                    x1, y0 + 3, x1, y1 - 3,
                    x1 - 3, y1, tx + 9, y1,
                    tx, y1 + 8, tx - 9, y1,
                    x0 + 3, y1, x0, y1 - 3,
                    x0, y0 + 3,
                ]
                bg_cv.create_polygon(*pts, fill="#EEDAB3", outline="#1A120B", width=2.5)
                # 內圈棕色分段虛線裝飾框（對齊附圖內框風格）
                bg_cv.create_rectangle(
                    x0 + 9, y0 + 8, x1 - 9, y1 - 8,
                    outline="#B8935B", width=2, dash=(14, 5),
                )
                # 紙面些微斑駁舊痕
                bg_cv.create_line(x0 + 28, y0 + 5, x0 + 42, y0 + 5, fill="#D5B98A", width=2)
                bg_cv.create_line(x1 - 46, y1 - 4, x1 - 24, y1 - 4, fill="#D5B98A", width=2)
                # 右上角銅橘色像素迴紋針／釘針
                px_r = x1 - 16
                bg_cv.create_rectangle(px_r - 3, y0 - 5, px_r + 4, y0 + 9, fill="#1A120B", outline="")
                bg_cv.create_rectangle(px_r - 1, y0 - 3, px_r + 2, y0 + 7, fill="#E07828", outline="")
                bg_cv.create_rectangle(px_r - 1, y0 - 3, px_r + 1, y0 + 1, fill="#FDE08D", outline="")
                # 左下角銅橘色像素迴紋針／釘針
                px_l = x0 + 10
                bg_cv.create_rectangle(px_l - 3, y1 - 9, px_l + 4, y1 + 5, fill="#1A120B", outline="")
                bg_cv.create_rectangle(px_l - 1, y1 - 7, px_l + 2, y1 + 3, fill="#E07828", outline="")
                bg_cv.create_rectangle(px_l - 1, y1 - 1, px_l + 1, y1 + 3, fill="#FDE08D", outline="")

            bg_cv.bind("<Configure>", _redraw_poster_frame)
            return holder

        def _render_posters(cat_key: str) -> None:
            active_cat[0] = cat_key
            self._advisor_cat = cat_key
            for k, btn in tab_btns.items():
                is_on = k == cat_key
                btn.config(
                    bg=BTN_GOLD if is_on else BG_CARD_ALT,
                    fg="#0B1120" if is_on else TEXT_MAIN,
                    highlightbackground=BORDER_GOLD if is_on else BORDER_SLATE,
                )

            for w in b_inner.winfo_children():
                w.destroy()

            items: List[Tuple[str, str, str, List[str]]] = []
            if cat_key == "bosses":
                for b in self.db.bosses:
                    defeated = b["id"] in self.state.defeated_boss_ids
                    wp = self.db.weapon_by_id[b["drop_weapon_id"]]
                    r_name = self.db.region_by_id[b["region_id"]]["name"]
                    items.append((
                        f"👑 第 {b['order']} 順位｜{b['name']}",
                        "✅ 已討伐" if defeated else f"⚔️ {b['element']}系魔王",
                        "#0F766E" if defeated else "#991B1B",
                        [
                            f"📍 鎮守地點：{r_name}",
                            f"📊 基礎數值：HP {b['hp']}　｜　ATK {b['atk']}",
                            f"🎯 弱點情報：{b['weakness']}",
                            f"🏆 掉落傳說：★{wp['rarity']} {wp['name']}（{wp['weapon_type']} ATK +{wp['atk_bonus']}）",
                        ],
                    ))
            elif cat_key == "monsters":
                for m in self.db.normal_monsters:
                    r_name = self.db.region_by_id[m["region_id"]]["name"]
                    pal = ELEMENT_PALETTES.get(m["element"], ELEMENT_PALETTES["物理"])
                    items.append((
                        f"👾 {m['name']}",
                        f"{m['element']}元素",
                        pal["main"],
                        [
                            f"📍 出沒地區：{r_name}",
                            f"📊 戰鬥數值：HP {m['hp']}　｜　ATK {m['atk']}",
                            f"🎁 討伐戰利品：🪙 {m['coin_reward']} 金幣 ＋ 🏺 {m['artifact_drops']} 件隨機聖遺物",
                        ],
                    ))
            elif cat_key == "artifacts":
                for s in self.db.artifact_sets:
                    a_pal = ARTIFACT_SET_PALETTES.get(s["id"], {"accent": "#92400E"})
                    items.append((
                        f"🏺 {s['name']}",
                        "四件套共鳴",
                        a_pal.get("accent", "#92400E"),
                        [
                            f"✨ 套裝效果：「{s['four_piece_name']}」",
                            f"📜 實戰加成：{s['four_piece_desc']}",
                        ],
                    ))
            else:
                for e in ELEMENT_REACTIONS_CATALOG:
                    pair_txt = " ＋ ".join(sorted(e["pair"]))
                    first_el = sorted(e["pair"])[0]
                    pal = ELEMENT_PALETTES.get(first_el, ELEMENT_PALETTES["火"])
                    items.append((
                        f"⚡ 【{e['name']}】",
                        pair_txt,
                        pal["main"],
                        [f"💥 反應效果：{e['desc']}"],
                    ))
                items.append(("🌪️ 【擴散】", "風 ＋ 火/水/雷/冰", ELEMENT_PALETTES["風"]["main"], ["💥 反應效果：傷害 ×1.35 並回復全隊 10 MP。"]))
                items.append(("🛡️ 【結晶】", "岩 ＋ 火/水/雷/冰", ELEMENT_PALETTES["岩"]["main"], ["💥 反應效果：傷害 ×1.20 並產生 25% 減傷護盾。"]))
                items.append(("✨ 【元素雙重共鳴】", "其餘雙不同元素", "#4338CA", ["💥 反應效果：傷害 ×1.20 並附帶 +15 共鳴傷害。"]))

            posters = [_make_pixel_poster(b_inner, t, b_txt, b_bg, ls) for (t, b_txt, b_bg, ls) in items]
            p_cols = [0]

            def _reflow_posters(width: int) -> None:
                avail = max(width, 360)
                b_cv.itemconfigure(b_win_id, width=avail)
                new_cols = 2 if avail >= 740 else 1
                if new_cols == p_cols[0]:
                    return
                old_cols = p_cols[0]
                p_cols[0] = new_cols
                for ci in range(max(old_cols, new_cols)):
                    if ci < new_cols:
                        b_inner.grid_columnconfigure(ci, weight=1, uniform="poster_col")
                    else:
                        b_inner.grid_columnconfigure(ci, weight=0, uniform="")
                for i, pw in enumerate(posters):
                    ri, ci = divmod(i, new_cols)
                    pw.grid(row=ri, column=ci, padx=6, pady=6, sticky="nsew")

            b_cv.bind("<Configure>", lambda e: _reflow_posters(e.width))
            init_w = b_cv.winfo_width()
            _reflow_posters(init_w if init_w > 100 else max(660, self.center_stage.winfo_width() - 30))
            b_cv.yview_moveto(0)

        for key, label in [
            ("bosses", "👑 魔王序列與弱點"),
            ("monsters", "👾 一般怪物掉落"),
            ("artifacts", "🏺 聖遺物四件套"),
            ("reactions", "⚡ 元素反應表"),
        ]:
            b = tk.Button(
                btn_bar, text=label, font=("Microsoft JhengHei UI", 9, "bold"),
                bg=BG_CARD_ALT, fg=TEXT_MAIN, relief=tk.FLAT, bd=0,
                highlightbackground=BORDER_SLATE, highlightthickness=1,
                padx=12, pady=6, cursor="hand2",
                command=lambda k=key: _render_posters(k),
            )
            b.pack(side=tk.LEFT, padx=(0, 6))
            tab_btns[key] = b

        _render_posters(active_cat[0])

    # -------------------------------------------------------------------------
    # Tab D: 回合制戰鬥競技場（含 Task 3 史詩敘事）
    # -------------------------------------------------------------------------
    def start_battle(self, enemy: Dict[str, Any], is_boss: bool) -> None:
        if is_boss:
            ok, reason = self.state.can_challenge_boss(enemy["id"])
            if not ok:
                messagebox.showwarning("無法挑戰魔王", reason)
                return
        self.battle_session = BattleSession(self.state, enemy, is_boss=is_boss)
        self.battle_session.start_turn()
        self.battle_actor_idx = self._find_next_alive_actor(0)
        self.switch_center_tab("battle")

    def _find_next_alive_actor(self, start_idx: int) -> int:
        if not self.battle_session:
            return 0
        for i in range(start_idx, len(self.battle_session.party_rt)):
            if self.battle_session.party_rt[i].is_alive:
                return i
        return len(self.battle_session.party_rt)

    def _render_battle_tab(self) -> None:
        if self.battle_session is None:
            reg = self.db.region_by_id[self.state.current_region_id]
            mon = self.db.monster_by_id[reg["normal_monster_id"]]
            boss = self.db.boss_by_id[reg["boss_id"]] if reg.get("boss_id") else None

            lobby = tk.Frame(self.center_stage, bg=BG_DARK)
            lobby.pack(fill=tk.BOTH, expand=True)

            hdr = tk.Frame(lobby, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=14, pady=10)
            hdr.pack(fill=tk.X, pady=(0, 10))
            tk.Label(hdr, text=f"⚔️ {reg['name']} — 戰鬥場出戰選擇", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w")
            tk.Label(
                hdr,
                text="點擊下方魔物或守護魔王大立繪卡片即可立即進入回合制戰鬥！（切換右側地區即可挑戰其他國家的強敵）",
                font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD,
            ).pack(anchor="w", pady=(2, 0))

            cards_stage = tk.Frame(lobby, bg=BG_DARK)
            cards_stage.pack(fill=tk.BOTH, expand=True)

            def _build_challenger_card(
                parent: tk.Widget,
                enemy_obj: Dict[str, Any],
                is_boss_card: bool,
                allowed: bool = True,
                lock_reason: str = "",
            ) -> tk.Frame:
                pal = ELEMENT_PALETTES.get(enemy_obj.get("element", "物理"), ELEMENT_PALETTES["物理"])
                defeated = is_boss_card and (enemy_obj["id"] in self.state.defeated_boss_ids)
                border_c = "#F59E0B" if defeated else (BTN_DANGER if (is_boss_card and allowed) else (pal["main"] if allowed else BORDER_SLATE))
                card = tk.Frame(parent, bg=BG_CARD, highlightbackground=border_c, highlightthickness=2, padx=14, pady=12)

                # 頂部角色／魔物標籤列
                top_r = tk.Frame(card, bg=BG_CARD)
                top_r.pack(fill=tk.X, pady=(0, 8))
                role_txt = (
                    f"👑 守護魔王 #{enemy_obj['order']}" if is_boss_card else "👾 區域魔物・刷裝刷幣"
                )
                tk.Label(
                    top_r, text=role_txt, font=("Microsoft JhengHei UI", 9, "bold"),
                    fg="#0B1120" if is_boss_card else "#FFFFFF",
                    bg=BTN_GOLD if is_boss_card else BTN_SUCCESS, padx=8, pady=2,
                ).pack(side=tk.LEFT)
                el_badge = tk.Label(
                    top_r, text=f"{enemy_obj.get('element', '物理')}元素",
                    font=("Microsoft JhengHei UI", 8, "bold"),
                    fg="#FFFFFF", bg=pal["main"], padx=7, pady=2,
                )
                el_badge.pack(side=tk.RIGHT)
                if defeated:
                    tk.Label(
                        top_r, text="✅ 已討伐", font=("Microsoft JhengHei UI", 8, "bold"),
                        fg="#FFFFFF", bg="#0F766E", padx=7, pady=2,
                    ).pack(side=tk.RIGHT, padx=(0, 6))

                # 中央超大型像素魔物立繪舞台（點擊直接開戰）
                art_frame = tk.Frame(card, bg=BG_DARK, highlightbackground=border_c, highlightthickness=1, padx=8, pady=8, cursor="hand2")
                art_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
                art_img = SPRITE_CACHE.get_enemy_artwork(enemy_obj["id"], target_size=235)
                if art_img is not None:
                    art_lbl = tk.Label(art_frame, image=art_img, bg=BG_DARK, cursor="hand2")
                    art_lbl.image = art_img  # type: ignore[attr-defined]
                    art_lbl.pack(expand=True)
                else:
                    fb_img = SPRITE_CACHE.get_enemy_sprite(enemy_obj["id"], is_boss=is_boss_card, zoom=2)
                    art_lbl = tk.Label(art_frame, image=fb_img, bg=BG_DARK, cursor="hand2")
                    art_lbl.image = fb_img  # type: ignore[attr-defined]
                    art_lbl.pack(expand=True)

                def _trigger() -> None:
                    if is_boss_card and not allowed:
                        messagebox.showinfo("無法挑戰魔王", lock_reason)
                    else:
                        self.start_battle(enemy_obj, is_boss=is_boss_card)

                art_frame.bind("<Button-1>", lambda _e: _trigger())
                art_lbl.bind("<Button-1>", lambda _e: _trigger())

                # 名稱與數值資訊
                tk.Label(card, text=enemy_obj["name"], font=FONT_H1, fg=TEXT_GOLD if is_boss_card else TEXT_MAIN, bg=BG_CARD).pack(anchor="w")
                tk.Label(
                    card,
                    text=f"❤️ HP {enemy_obj['hp']}   ｜   ⚔️ ATK {enemy_obj['atk']}",
                    font=("Microsoft JhengHei UI", 9, "bold"), fg=TEXT_TEAL, bg=BG_CARD,
                ).pack(anchor="w", pady=(2, 4))

                if is_boss_card:
                    drop_wp = self.db.weapon_by_id[enemy_obj["drop_weapon_id"]]
                    reward_txt = f"🎁 勝利獎勵：🪙 +{enemy_obj.get('coin_reward', 20)} 金幣 ＋ 🏆 ★{drop_wp['rarity']} {drop_wp['name']}"
                    hint_txt = f"🎯 弱點：{enemy_obj.get('weakness', '善用雙人元素反應')}"
                else:
                    reward_txt = f"🎁 勝利獎勵：🪙 +{enemy_obj.get('coin_reward', 20)} 金幣 ＋ 🏺 {enemy_obj.get('artifact_drops', 2)} 件隨機聖遺物"
                    hint_txt = "💡 適合刷金幣抽卡、累積聖遺物四件套與重置 NPC 對話獎勵"

                tk.Label(card, text=reward_txt, font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD, wraplength=340, justify=tk.LEFT).pack(anchor="w")
                tk.Label(card, text=hint_txt, font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, wraplength=340, justify=tk.LEFT).pack(anchor="w", pady=(2, 10))

                btn_bg = BTN_DANGER if (is_boss_card and allowed) else (BTN_SUCCESS if not is_boss_card else "#334155")
                btn_hov = "#DC2626" if (is_boss_card and allowed) else ("#059669" if not is_boss_card else "#475569")
                btn_txt = (
                    f"👑 挑戰魔王：{enemy_obj['name']}" if (is_boss_card and allowed)
                    else (f"🔒 尚不可挑戰" if is_boss_card else f"⚔️ 迎戰：{enemy_obj['name']}")
                )
                go_btn = tk.Button(
                    card, text=btn_txt, font=("Microsoft JhengHei UI", 10, "bold"),
                    bg=btn_bg, fg="#FFFFFF", activebackground=btn_hov, activeforeground="#FFFFFF",
                    relief=tk.FLAT, bd=0, pady=10, cursor="hand2", command=_trigger,
                )
                go_btn.pack(fill=tk.X)
                self._bind_hover(go_btn, btn_bg, btn_hov)
                return card

            if boss:
                cards_stage.grid_columnconfigure(0, weight=1, uniform="arena_col")
                cards_stage.grid_columnconfigure(1, weight=1, uniform="arena_col")
                cards_stage.grid_rowconfigure(0, weight=1)
                c_mon = _build_challenger_card(cards_stage, mon, is_boss_card=False)
                c_mon.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
                allowed, reason = self.state.can_challenge_boss(boss["id"])
                c_boss = _build_challenger_card(cards_stage, boss, is_boss_card=True, allowed=allowed, lock_reason=reason)
                c_boss.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
            else:
                cards_stage.grid_columnconfigure(0, weight=1)
                cards_stage.grid_rowconfigure(0, weight=1)
                c_mon = _build_challenger_card(cards_stage, mon, is_boss_card=False)
                c_mon.grid(row=0, column=0, padx=60, sticky="nsew")
            return

        bs = self.battle_session
        enemy = bs.enemy

        battle_body = tk.Frame(self.center_stage, bg=BG_DARK)
        battle_body.pack(fill=tk.BOTH, expand=True)

        # 左側主戰區：敵方狀態 + 指令輸入 + 戰鬥紀錄
        left_arena = tk.Frame(battle_body, bg=BG_DARK)
        left_arena.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 右側我方隊伍即時狀態欄
        ally_side = tk.Frame(battle_body, bg=BG_PANEL, width=224, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=8, pady=8)
        ally_side.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        ally_side.pack_propagate(False)

        tk.Label(ally_side, text="🛡️ 我方角色即時狀態", font=FONT_H2, fg=TEXT_GOLD, bg=BG_PANEL).pack(anchor="w", pady=(0, 6))
        if bs.reaction:
            rx_txt = f"✨ 共鳴：{bs.reaction['name']}"
            if bs.team_shield_ratio > 0:
                rx_txt += f"｜🛡️ 減傷 {int(bs.team_shield_ratio * 100)}%"
            tk.Label(
                ally_side, text=rx_txt, font=("Microsoft JhengHei UI", 8, "bold"),
                fg=TEXT_TEAL, bg=BG_CARD_ALT, padx=6, pady=3, wraplength=200, justify=tk.LEFT,
            ).pack(fill=tk.X, pady=(0, 6))
        elif bs.team_shield_ratio > 0:
            tk.Label(
                ally_side, text=f"🛡️ 護盾守護：減傷 {int(bs.team_shield_ratio * 100)}%",
                font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_TEAL, bg=BG_CARD_ALT, padx=6, pady=3,
            ).pack(fill=tk.X, pady=(0, 6))

        for m_idx, rt in enumerate(bs.party_rt):
            mst = rt.stats
            is_active = (not bs.is_over) and (m_idx == self.battle_actor_idx)
            m_border = BORDER_GOLD if is_active else ("#475569" if not rt.is_alive else BORDER_SLATE)
            m_bg = BG_CARD if rt.is_alive else "#1F1724"
            m_card = tk.Frame(ally_side, bg=m_bg, highlightbackground=m_border, highlightthickness=2 if is_active else 1, padx=7, pady=6)
            m_card.pack(fill=tk.X, pady=4)

            top_r = tk.Frame(m_card, bg=m_bg)
            top_r.pack(fill=tk.X)
            acv = tk.Canvas(top_r, width=54, height=54, bg=BG_DARK, highlightthickness=0)
            acv.pack(side=tk.LEFT)
            draw_character_portrait(acv, self.db.char_by_id[mst["char_id"]], size=54, unlocked=rt.is_alive)

            meta_col = tk.Frame(top_r, bg=m_bg)
            meta_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
            name_r = tk.Frame(meta_col, bg=m_bg)
            name_r.pack(anchor="w")
            self._make_element_badge(name_r, mst["element"], bg=m_bg, size=17).pack(side=tk.LEFT, padx=(0, 4))
            tk.Label(name_r, text=mst["name"], font=FONT_H2, fg=TEXT_MAIN, bg=m_bg).pack(side=tk.LEFT)
            state_tag = "▶ 行動中" if is_active else ("💀 陣亡" if not rt.is_alive else "⏸ 待機中")
            state_col = TEXT_GOLD if is_active else (TEXT_ROSE if not rt.is_alive else TEXT_TEAL)
            tk.Label(meta_col, text=f"{state_tag}｜{mst['weapon_type']}", font=("Microsoft JhengHei UI", 8, "bold"), fg=state_col, bg=m_bg).pack(anchor="w")
            tk.Label(meta_col, text=f"ATK {mst['atk']}", font=("Microsoft JhengHei UI", 8), fg=TEXT_MUTED, bg=m_bg).pack(anchor="w")

            # 即時 HP 條
            hp_r = rt.hp / max(1, mst["max_hp"])
            hp_col = "#10B981" if hp_r > 0.5 else ("#F59E0B" if hp_r > 0.25 else "#F43F5E")
            tk.Label(m_card, text=f"HP：{rt.hp} / {mst['max_hp']}", font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_MAIN, bg=m_bg).pack(anchor="w", pady=(4, 1))
            hp_bar = tk.Canvas(m_card, width=192, height=9, bg=BG_DARK, highlightthickness=1, highlightbackground=BORDER_SLATE)
            hp_bar.pack(fill=tk.X)
            hp_bar.create_rectangle(0, 0, int(192 * hp_r), 9, fill=hp_col, outline="")

            # 即時 MP 條
            mp_r = rt.mp / max(1, mst["max_mp"])
            tk.Label(m_card, text=f"MP：{rt.mp} / {mst['max_mp']}", font=("Microsoft JhengHei UI", 8, "bold"), fg=TEXT_SKY, bg=m_bg).pack(anchor="w", pady=(3, 1))
            mp_bar = tk.Canvas(m_card, width=192, height=8, bg=BG_DARK, highlightthickness=1, highlightbackground=BORDER_SLATE)
            mp_bar.pack(fill=tk.X)
            mp_bar.create_rectangle(0, 0, int(192 * mp_r), 8, fill="#38BDF8", outline="")

            if mst.get("active_4pc_set_name"):
                tk.Label(m_card, text=f"🏺 {mst['active_4pc_set_name']}", font=("Microsoft JhengHei UI", 8), fg=TEXT_GOLD, bg=m_bg).pack(anchor="w", pady=(3, 0))

        e_card = tk.Frame(left_arena, bg=BG_CARD, highlightbackground="#F43F5E" if bs.is_boss else BORDER_SLATE, highlightthickness=1, padx=12, pady=8)
        e_card.pack(fill=tk.X, pady=(0, 8))
        e_cv = tk.Canvas(e_card, width=82, height=82, bg=BG_DARK, highlightthickness=0)
        e_cv.pack(side=tk.LEFT)
        draw_enemy_portrait(e_cv, enemy, is_boss=bs.is_boss, size=82)

        e_info = tk.Frame(e_card, bg=BG_CARD)
        e_info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10)
        e_hdr = tk.Frame(e_info, bg=BG_CARD)
        e_hdr.pack(anchor="w")
        self._make_element_badge(e_hdr, enemy.get("element", "物理"), bg=BG_CARD, size=22).pack(side=tk.LEFT, padx=(0, 6))
        tk.Label(e_hdr, text=f"{'👑 ' if bs.is_boss else '👾 '}{enemy['name']}", font=FONT_H1, fg=TEXT_ROSE if bs.is_boss else TEXT_TEAL, bg=BG_CARD).pack(side=tk.LEFT)
        hp_ratio = bs.enemy_hp / max(1, bs.enemy_max_hp)
        tk.Label(e_info, text=f"HP：{bs.enemy_hp} / {bs.enemy_max_hp} ({int(hp_ratio * 100)}%)  ｜  ATK：{bs.enemy_atk}", font=FONT_BODY, fg=TEXT_MAIN, bg=BG_CARD).pack(anchor="w")
        bar_bg = tk.Canvas(e_info, width=260, height=13, bg=BG_DARK, highlightthickness=1, highlightbackground=BORDER_SLATE)
        bar_bg.pack(anchor="w", pady=3)
        bar_bg.create_rectangle(0, 0, int(260 * hp_ratio), 13, fill="#DC2626", outline="")
        if bs.is_boss:
            tk.Label(e_info, text=f"弱點：{enemy['weakness']}", font=FONT_SMALL, fg=TEXT_GOLD, bg=BG_CARD, wraplength=275, justify=tk.LEFT).pack(anchor="w")

        act_card = tk.Frame(left_arena, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=2, padx=12, pady=10)
        act_card.pack(fill=tk.X, pady=(0, 8))
        if not bs.is_over and self.battle_actor_idx < len(bs.party_rt):
            actor = bs.party_rt[self.battle_actor_idx]
            st = actor.stats

            actor_hdr = tk.Frame(act_card, bg=BG_CARD_ALT, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=8, pady=4)
            actor_hdr.pack(fill=tk.X, pady=(0, 7))
            self._make_element_badge(actor_hdr, st["element"], bg=BG_CARD_ALT, size=22).pack(side=tk.LEFT, padx=(0, 6))
            tk.Label(
                actor_hdr,
                text=f"第 {bs.turn_no} 回合｜輪到【{st['name']}】行動（HP {actor.hp}/{st['max_hp']}｜MP {actor.mp}/{st['max_mp']}）",
                font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD_ALT,
            ).pack(side=tk.LEFT)

            # 玩家自由輸入攻擊指令（不預先顯示各招式名稱與倍率）-> AI 自動感應並判招發動
            tk.Label(
                act_card,
                text="✍️ 戰鬥指令控制台 — 輸入攻擊動作描寫（由 AI 自動感應並判招出擊；輸入「撤退」可脫離戰鬥）：",
                font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD,
            ).pack(anchor="w", pady=(0, 6))

            inp_row = tk.Frame(act_card, bg=BG_CARD)
            inp_row.pack(fill=tk.X)
            atk_entry = tk.Entry(
                inp_row, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, insertbackground=TEXT_GOLD,
                highlightbackground=BORDER_GOLD, highlightthickness=2, relief=tk.FLAT,
            )
            atk_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 8))
            atk_entry.focus_set()

            def submit_free_attack(_event: Any = None) -> None:
                if self.llm_busy or self.burst_animating:
                    return
                txt = atk_entry.get().strip()
                if not txt:
                    messagebox.showinfo("請輸入攻擊內容", "請描寫你要使出的招式或攻擊動作（例如：「快速拔劍連砍回魔」或「釋放終極大招毀滅敵人！」）。")
                    return
                atk_entry.delete(0, tk.END)
                self._submit_battle_free_input(txt)

            atk_entry.bind("<Return>", submit_free_attack)
            tk.Button(
                inp_row, text="⚔️ AI 判招出擊", font=("Microsoft JhengHei UI", 9, "bold"),
                bg=BTN_PRIMARY, fg="#FFFFFF", activebackground="#1D4ED8", activeforeground="#FFFFFF",
                padx=14, pady=7, cursor="hand2", relief=tk.FLAT,
                command=submit_free_attack,
            ).pack(side=tk.LEFT, padx=(0, 6))
            tk.Button(
                inp_row, text="🏃 戰術撤退", font=("Microsoft JhengHei UI", 9, "bold"),
                bg="#64748B", fg="#FFFFFF", activebackground="#475569", activeforeground="#FFFFFF",
                padx=10, pady=7, cursor="hand2", relief=tk.FLAT,
                command=lambda: self._on_battle_action("flee"),
            ).pack(side=tk.RIGHT)
        else:
            tk.Label(act_card, text="🏁 本場戰鬥已結算完成", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD).pack(side=tk.LEFT)
            tk.Button(
                act_card, text="🗺️ 返回探索地圖", font=("Microsoft JhengHei UI", 9, "bold"),
                bg=BTN_SUCCESS, fg="#FFFFFF", padx=14, pady=6, cursor="hand2", relief=tk.FLAT,
                command=self._close_finished_battle,
            ).pack(side=tk.RIGHT)

        log_box = scrolledtext.ScrolledText(left_arena, wrap=tk.WORD, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=10, pady=8)
        log_box.pack(fill=tk.BOTH, expand=True)
        log_box.insert("1.0", "\n".join(bs.combat_lines))
        log_box.see(tk.END)
        log_box.config(state=tk.DISABLED)

    def _submit_battle_free_input(self, player_attack_text: str) -> None:
        bs = self.battle_session
        if bs is None or bs.is_over or self.llm_busy or self.burst_animating:
            return
        if self.battle_actor_idx >= len(bs.party_rt):
            return
        actor = bs.party_rt[self.battle_actor_idx]
        self.llm_busy = True
        self.refresh_surrounding_hud()

        def worker() -> None:
            judge = self.llm.classify_battle_action(
                player_input=player_attack_text,
                char_stats=actor.stats,
                enemy=bs.enemy,
                current_mp=actor.mp,
            )
            self.root.after(0, lambda: self._on_ai_move_classified(player_attack_text, judge))

        threading.Thread(target=worker, daemon=True).start()

    def _on_ai_move_classified(self, player_attack_text: str, judge: Dict[str, Any]) -> None:
        self.llm_busy = False
        self.refresh_surrounding_hud()
        bs = self.battle_session
        if bs is None or bs.is_over:
            return

        bs.combat_lines.append(
            f"  🗣️ 玩家描寫：「{player_attack_text}」\n"
            f"  🤖 AI 判招（{judge['mode']}）→ 最像【{judge['matched_move_name']}】（{judge['reason']}）"
        )
        if judge.get("mp_fallback_note"):
            bs.combat_lines.append(f"  ⚠️ {judge['mp_fallback_note']}")

        self._on_battle_action(judge["executed_action"])

    def _on_battle_action(self, action: str) -> None:
        bs = self.battle_session
        if bs is None or bs.is_over or self.burst_animating:
            return
        if action == "burst" and self.battle_actor_idx < len(bs.party_rt):
            actor = bs.party_rt[self.battle_actor_idx]
            if actor.mp >= actor.stats["burst"]["mp_cost"]:
                self._play_burst_cutscene(actor.stats, lambda: self._commit_battle_action("burst"))
                return
        self._commit_battle_action(action)

    def _play_burst_cutscene(self, char_stats: Dict[str, Any], on_complete: Any) -> None:
        """播放《原神》風格元素爆發大招過場動畫，播畢後自動結算傷害。"""
        self.burst_animating = True
        cid = char_stats["char_id"]
        char_data = self.db.char_by_id[cid]
        wp_uid = self.state.equipped_weapons.get(cid)
        wp_data = (
            self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
            if wp_uid and wp_uid in self.state.weapon_inventory
            else None
        )
        w_type = wp_data["weapon_type"] if wp_data else char_data["weapon_type"]
        w_rarity = int(wp_data["rarity"]) if wp_data else 1

        overlay = tk.Canvas(
            self.center_stage, width=740, height=290, bg=BG_DARK,
            highlightbackground=BORDER_GOLD, highlightthickness=2,
        )
        overlay.place(relx=0.5, rely=0.50, anchor="center")

        total_frames = 36

        def step(idx: int) -> None:
            if not overlay.winfo_exists():
                self.burst_animating = False
                on_complete()
                return
            if idx >= total_frames:
                overlay.destroy()
                self.burst_animating = False
                on_complete()
                return
            draw_burst_cutscene_frame(
                overlay, char_data, w_type, w_rarity, idx, total_frames=total_frames
            )
            self.root.after(32, lambda: step(idx + 1))

        step(0)

    def _commit_battle_action(self, action: str) -> None:
        bs = self.battle_session
        if bs is None or bs.is_over:
            return
        bs.apply_character_action(self.battle_actor_idx, action)

        if bs.is_over:
            self._finish_battle()
            return

        next_idx = self._find_next_alive_actor(self.battle_actor_idx + 1)
        if next_idx < len(bs.party_rt):
            self.battle_actor_idx = next_idx
        else:
            bs.resolve_enemy_turn()
            if bs.is_over:
                self._finish_battle()
                return
            bs.start_turn()
            self.battle_actor_idx = self._find_next_alive_actor(0)

        self.switch_center_tab("battle")

    def _finish_battle(self) -> None:
        bs = self.battle_session
        if bs is None:
            return
        report = bs.finalize()
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        self.switch_center_tab("battle")

        if bs.is_boss:
            self.llm_busy = True
            self.refresh_surrounding_hud()

            def boss_llm_worker() -> None:
                t3_res = self.llm.narrate_epic_battle(report, self.state.memory_digest)
                next_boss = self.state.get_next_boss()
                next_hint = (
                    f"下一位魔王為第 {next_boss['order']} 順位「{next_boss['name']}」，弱點：{next_boss['weakness']}"
                    if next_boss else "全部 4 位守護魔王皆已擊敗！"
                )
                new_digest = self.llm.update_memory_digest(
                    self.state.memory_digest, "魔王級戰鬥紀錄", t3_res["short_chronicle"], next_hint
                )
                self.root.after(0, lambda: self._on_boss_llm_done(report, t3_res, new_digest))

            threading.Thread(target=boss_llm_worker, daemon=True).start()
        elif report["victory"]:
            arts = report["rewards"]["artifacts"]
            art_txt = "\n".join(f"• {a['set_name']}・{a['slot']}（{a['main_label']} +{a['value']}）" for a in arts)
            messagebox.showinfo(
                "戰鬥勝利！",
                f"擊敗「{report['enemy_name']}」！\n獲得 +{report['rewards']['coins']} 金幣與 {len(arts)} 件聖遺物：\n{art_txt}",
            )

    def _on_boss_llm_done(
        self, report: Dict[str, Any], t3_res: Dict[str, Any], new_digest: Dict[str, Any]
    ) -> None:
        self.llm_busy = False
        self.state.battle_narratives.append(t3_res["short_chronicle"])
        self.state.memory_digest = new_digest
        if self.battle_session:
            self.battle_session.combat_lines.append(
                f"\n📜 【Task 3 史詩戰鬥敘事】\n{t3_res['narration']}\n🔖 摘要：{t3_res['short_chronicle']}"
            )
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        if self.current_center_tab == "battle":
            self.switch_center_tab("battle")

        if report["victory"]:
            wp = report["rewards"]["boss_weapon"]
            messagebox.showinfo(
                "👑 魔王討伐成功！",
                f"獲得 +{report['rewards']['coins']} 金幣與專屬傳說武器：★{wp['rarity']} {wp['name']}（{wp['weapon_type']} ATK +{wp['atk_bonus']}）！\n\n"
                f"【史詩戰況實錄】\n{t3_res['narration']}",
            )
            if len(self.state.defeated_boss_ids) >= len(self.db.bosses):
                self.state.ending_status = "全魔王討伐通關・提瓦特傳奇達成"
                self.battle_session = None
                self._trigger_ending_review_async()
        elif not report["fled"]:
            if messagebox.askyesno("💀 隊伍陣亡", "是否立即結束冒險並產生《提瓦特冒險回顧報（Task 4）》？\n（選「否」將回營地休整繼續挑戰）"):
                self.state.ending_status = f"挑戰「{report['enemy_name']}」時力竭陣亡"
                self.battle_session = None
                self._trigger_ending_review_async()

    def _close_finished_battle(self) -> None:
        self.battle_session = None
        self.switch_center_tab("hub")

    # -------------------------------------------------------------------------
    # Tab E: 原神風格・星輝祈願抽卡系統（活動海報切換＋右側結果展示）
    # -------------------------------------------------------------------------
    def _render_gacha_tab(self) -> None:
        active_banner = getattr(self, "active_gacha_banner", "char")
        hit_pct = int(round(PULL_HIT_RATE * 100))
        miss_pct = 100 - hit_pct

        # 1) 頂部：原神風格活動卡池切換列＋金幣／收集進度膠囊
        top_bar = tk.Frame(self.center_stage, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, padx=12, pady=8)
        top_bar.pack(fill=tk.X, pady=(0, 8))

        tabs_row = tk.Frame(top_bar, bg=BG_CARD)
        tabs_row.pack(fill=tk.X)

        def _select_banner(b_type: str) -> None:
            self.active_gacha_banner = b_type
            self.switch_center_tab("gacha")

        for b_key, b_title, b_accent in (
            ("char", f"✨ 角色活動祈願・群星盛典 ({len(self.state.owned_characters)}/{len(self.db.characters)})", "#F472B6"),
            ("weapon", f"⚔️ 武器活動祈願・神鑄賦形 ({len(self.state.discovered_weapon_ids)}/{len(self.db.all_weapons)})", TEXT_SKY),
        ):
            is_sel = active_banner == b_key
            btn_bg = BTN_GOLD if is_sel else BG_CARD_ALT
            btn_fg = "#0B1120" if is_sel else TEXT_MAIN
            b_btn = tk.Button(
                tabs_row, text=b_title,
                font=("Microsoft JhengHei UI", 10, "bold") if is_sel else FONT_BODY,
                bg=btn_bg, fg=btn_fg,
                activebackground=btn_bg, activeforeground=btn_fg,
                relief=tk.FLAT, bd=0,
                highlightbackground=BORDER_GOLD if is_sel else b_accent,
                highlightthickness=2 if is_sel else 1,
                padx=14, pady=6, cursor="hand2",
                command=lambda k=b_key: _select_banner(k),
            )
            b_btn.pack(side=tk.LEFT, padx=(0, 8))

        coin_pill = tk.Label(
            tabs_row, text=f"🪙 {self.state.format_coins()} 金幣",
            font=("Microsoft JhengHei UI", 10, "bold"),
            fg=TEXT_GOLD, bg=BG_DARK, padx=12, pady=5,
            highlightbackground=BORDER_GOLD, highlightthickness=1,
        )
        coin_pill.pack(side=tk.RIGHT)

        # 2) 主舞台左右分割：左＝原神活動海報與抽卡按鈕；右＝祈願結果展示區
        stage = tk.Frame(self.center_stage, bg=BG_PANEL)
        stage.pack(fill=tk.BOTH, expand=True)

        poster_pane = tk.Frame(
            stage, bg=BG_CARD,
            highlightbackground=BORDER_GOLD if active_banner == "char" else TEXT_SKY,
            highlightthickness=2, padx=10, pady=10,
        )
        poster_pane.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        poster_img = SPRITE_CACHE.get_banner_poster(active_banner)
        if poster_img is not None:
            p_lbl = tk.Label(poster_pane, image=poster_img, bg=BG_DARK, bd=0, highlightthickness=1, highlightbackground=BORDER_GOLD)
            p_lbl.image = poster_img  # type: ignore[attr-defined]
            p_lbl.pack()
        else:
            tk.Label(
                poster_pane,
                text="✨ 角色活動祈願" if active_banner == "char" else "⚔️ 神鑄賦形・武器祈願",
                font=FONT_H1, fg=TEXT_GOLD, bg=BG_DARK, width=28, height=16,
            ).pack()

        # 海報下方：原神風格單抽／十連抽按鈕列
        wish_bar = tk.Frame(poster_pane, bg=BG_CARD)
        wish_bar.pack(fill=tk.X, pady=(10, 0))

        btn_1 = tk.Button(
            wish_bar, text=f"✦ 祈願 1 次\n🪙 {SINGLE_PULL_COST} 金幣",
            font=("Microsoft JhengHei UI", 9, "bold"),
            bg=BG_CARD_ALT, fg=TEXT_MAIN, activebackground="#2B3D66", activeforeground="#FFFFFF",
            relief=tk.FLAT, bd=0, highlightbackground=BORDER_GOLD, highlightthickness=1,
            padx=14, pady=6, cursor="hand2",
            command=lambda: self._do_pull(active_banner, 1),
        )
        btn_1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self._bind_hover(btn_1, BG_CARD_ALT, "#2B3D66")

        btn_10 = tk.Button(
            wish_bar, text=f"✦ 祈願 10 次\n🪙 {TEN_PULL_COST} 金幣",
            font=("Microsoft JhengHei UI", 9, "bold"),
            bg=BTN_GOLD, fg="#0B1120", activebackground="#F5B841", activeforeground="#0B1120",
            relief=tk.FLAT, bd=0, highlightbackground="#FEF08A", highlightthickness=1,
            padx=14, pady=6, cursor="hand2",
            command=lambda: self._do_pull(active_banner, 10),
        )
        btn_10.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        self._bind_hover(btn_10, BTN_GOLD, "#F5B841")

        # 右側：星輝祈願結果與機率說明舞台（可捲動滿版展示）
        self.gacha_result_frame = tk.Frame(
            stage, bg=BG_DARK, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=12, pady=12
        )
        self.gacha_result_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        info_title = "🌟 角色活動祈願「群星盛典」" if active_banner == "char" else "⚔️ 武器活動祈願「神鑄賦形」"
        info_desc = (
            f"• 單抽 {SINGLE_PULL_COST} 金幣 ／ 十連 {TEN_PULL_COST} 金幣\n"
            f"• {hit_pct}% 機率中大獎，{miss_pct}% 贈 {CONSOLATION_COINS} 金幣安慰獎\n"
            + (
                f"• 角色池保證「絕不重複」，收齊全部 {len(self.db.characters)} 位夥伴後自動全額退費！\n"
                f"• 目前角色收集進度：{len(self.state.owned_characters)} / {len(self.db.characters)}"
                if active_banner == "char"
                else f"• 可抽出 3★ / 4★ / 5★ 專屬武器（霧切之回光、護摩之杖、若水等）大幅強化攻擊力！\n"
                f"• 目前武器圖鑑進度：{len(self.state.discovered_weapon_ids)} / {len(self.db.all_weapons)}"
            )
        )
        tk.Label(self.gacha_result_frame, text=info_title, font=FONT_H1, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", pady=(8, 6))
        tk.Label(self.gacha_result_frame, text=info_desc, font=FONT_BODY, fg=TEXT_MUTED, bg=BG_DARK, justify=tk.LEFT).pack(anchor="w", pady=(0, 14))
        tk.Label(
            self.gacha_result_frame,
            text="✨ 點擊左側海報下方的「祈願 1 次」或「祈願 10 次」，\n抽中的角色與傳說武器將在此以滿版星輝卡片華麗呈現！",
            font=FONT_BODY, fg=TEXT_TEAL, bg=BG_CARD, padx=16, pady=18,
            highlightbackground=BORDER_SLATE, highlightthickness=1, justify=tk.LEFT,
        ).pack(fill=tk.X, pady=8)

    def _do_pull(self, pool_type: str, count: int) -> None:
        self.active_gacha_banner = pool_type
        res = (
            self.state.pull_character_banner(count)
            if pool_type == "char"
            else self.state.pull_weapon_banner(count)
        )
        if not res.get("ok"):
            messagebox.showwarning("無法祈願", res.get("message", "金幣不足"))
            return

        self._auto_save()
        self.state.save_outputs(self.llm)
        self.refresh_surrounding_hud()
        self.switch_center_tab("gacha")

        for w in self.gacha_result_frame.winfo_children():
            w.destroy()

        tk.Label(self.gacha_result_frame, text=f"🎊 {res['banner']} 結果（剩餘 {self.state.format_coins()} 金幣）", font=FONT_H2, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", pady=(0, 8))
        grid = tk.Frame(self.gacha_result_frame, bg=BG_DARK)
        grid.pack(fill=tk.BOTH, expand=True)
        n_cols = 1 if len(res["results"]) == 1 else 5
        for c_i in range(n_cols):
            grid.grid_columnconfigure(c_i, weight=1, uniform="gacha_col")

        for idx, item in enumerate(res["results"]):
            r, c = divmod(idx, n_cols)
            cell = tk.Frame(grid, bg=BG_CARD, highlightbackground=BORDER_GOLD if item["type"] in ("character", "weapon") else BORDER_SLATE, highlightthickness=1, padx=6, pady=6)
            cell.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
            if item["type"] == "character":
                cv = tk.Canvas(cell, width=76, height=76, bg=BG_DARK, highlightthickness=0)
                cv.pack()
                draw_character_portrait(cv, item["character"], size=76, unlocked=True)
                tk.Label(cell, text=item["character"]["name"], font=FONT_SMALL, fg=TEXT_GOLD, bg=BG_CARD).pack()
            elif item["type"] == "weapon":
                cv = tk.Canvas(cell, width=60, height=60, bg=BG_DARK, highlightthickness=0)
                cv.pack()
                draw_weapon_icon(cv, item["weapon"], size=60, unlocked=True)
                tk.Label(cell, text=item["weapon"]["name"], font=FONT_SMALL, fg=TEXT_SKY, bg=BG_CARD).pack()
            else:
                tk.Label(cell, text=f"#{item['pull_no']}\n{item['label']}", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, wraplength=105, justify=tk.CENTER, pady=16).pack()

    # -------------------------------------------------------------------------
    # Tab F: 隊伍編制・武器・聖遺物穿脫與販售（含專屬聖遺物圖示）
    # -------------------------------------------------------------------------
    def _render_gear_tab(self) -> None:
        sub_nav = tk.Frame(self.center_stage, bg=BG_PANEL)
        sub_nav.pack(fill=tk.X, pady=(0, 8))
        sub_stage = tk.Frame(self.center_stage, bg=BG_DARK)
        sub_stage.pack(fill=tk.BOTH, expand=True)

        def clear_sub() -> None:
            for w in sub_stage.winfo_children():
                w.destroy()

        def show_party_editor() -> None:
            clear_sub()
            tk.Label(sub_stage, text="勾選 1~2 名已擁有角色作為出戰隊伍（雙人不同屬性可觸發元素反應）：", font=FONT_BODY, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", padx=10, pady=8)
            vars_map: Dict[str, tk.BooleanVar] = {}
            grid_host = tk.Frame(sub_stage, bg=BG_DARK)
            grid_host.pack(fill=tk.BOTH, expand=True, padx=10)
            p_cv = tk.Canvas(grid_host, bg=BG_DARK, highlightthickness=0)
            p_sb = tk.Scrollbar(grid_host, orient="vertical", command=p_cv.yview)
            grid = tk.Frame(p_cv, bg=BG_DARK)
            grid.bind("<Configure>", lambda _e: p_cv.configure(scrollregion=p_cv.bbox("all")))
            p_win_id = p_cv.create_window((0, 0), window=grid, anchor="nw")
            p_cv.configure(yscrollcommand=p_sb.set)
            p_sb.pack(side=tk.RIGHT, fill=tk.Y)
            p_cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            self._bind_mousewheel_scroll(p_cv, grid_host)
            party_cards: List[tk.Widget] = []
            for cid in self.state.owned_characters:
                c = self.db.char_by_id[cid]
                var = tk.BooleanVar(value=(cid in self.state.active_party))
                vars_map[cid] = var
                card = tk.Frame(grid, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=6, pady=6)
                party_cards.append(card)
                pal = ELEMENT_PALETTES.get(c["element"], ELEMENT_PALETTES["風"])
                bust_img = SPRITE_CACHE.get_bust_portrait_sprite(cid, zoom=2, unlocked=True)
                p_lbl = tk.Label(card, image=bust_img, bg=BG_DARK, highlightbackground=pal["main"], highlightthickness=1)
                p_lbl.image = bust_img  # type: ignore[attr-defined]
                p_lbl.pack(side=tk.LEFT)
                right_info = tk.Frame(card, bg=BG_CARD)
                right_info.pack(side=tk.LEFT, padx=6, fill=tk.Y)
                tk.Checkbutton(
                    right_info, text=c["name"],
                    variable=var, font=FONT_H2, bg=BG_CARD, fg=TEXT_MAIN, selectcolor=BG_CARD_ALT, anchor="w",
                ).pack(anchor="w")
                elem_row = tk.Frame(right_info, bg=BG_CARD)
                elem_row.pack(anchor="w", pady=(2, 0))
                tk.Label(
                    elem_row, text=c["element"], font=("Microsoft JhengHei UI", 8, "bold"),
                    fg="#FFFFFF", bg=pal["main"], padx=5, pady=1,
                ).pack(side=tk.LEFT, padx=(0, 4))
                tk.Label(elem_row, text=c["weapon_type"], font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD).pack(side=tk.LEFT)

            p_cols = [0]

            def _reflow_party(width: int) -> None:
                avail = max(width, 630)
                p_cv.itemconfigure(p_win_id, width=avail)
                new_cols = max(3, avail // 215)
                if new_cols == p_cols[0]:
                    return
                old_cols = p_cols[0]
                p_cols[0] = new_cols
                for ci in range(max(old_cols, new_cols)):
                    if ci < new_cols:
                        grid.grid_columnconfigure(ci, weight=1, uniform="party_card")
                    else:
                        grid.grid_columnconfigure(ci, weight=0, uniform="")
                for i, w_card in enumerate(party_cards):
                    ri, ci = divmod(i, new_cols)
                    w_card.grid(row=ri, column=ci, padx=4, pady=4, sticky="ew")

            p_cv.bind("<Configure>", lambda e: _reflow_party(e.width))
            init_pw = p_cv.winfo_width()
            _reflow_party(init_pw if init_pw > 100 else max(660, self.center_stage.winfo_width() - 30))

            def apply_party() -> None:
                chosen = [cid for cid, v in vars_map.items() if v.get()]
                ok, msg = self.state.set_active_party(chosen)
                if ok:
                    self._auto_save()
                    self.state.save_outputs(self.llm)
                    self.refresh_surrounding_hud()
                    messagebox.showinfo("隊伍更新", msg)
                else:
                    messagebox.showwarning("隊伍人數錯誤", msg)

            tk.Button(sub_stage, text="💾 套用出戰隊伍", font=FONT_H2, bg=BTN_SUCCESS, fg="#FFFFFF", pady=6, command=apply_party).pack(pady=10)

        def show_weapon_editor() -> None:
            clear_sub()
            tk.Label(sub_stage, text="點選角色與武器背包進行換裝（武器類型必須符合角色限定）：", font=FONT_BODY, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", padx=10, pady=6)
            row = tk.Frame(sub_stage, bg=BG_DARK)
            row.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

            selected_cid = tk.StringVar(value=self.state.active_party[0])
            left_host = tk.Frame(row, bg=BG_CARD, width=204, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=4, pady=4)
            left_host.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
            left_host.pack_propagate(False)
            l_cv = tk.Canvas(left_host, bg=BG_CARD, highlightthickness=0)
            l_sb = tk.Scrollbar(left_host, orient="vertical", command=l_cv.yview)
            left_list = tk.Frame(l_cv, bg=BG_CARD)
            left_list.bind("<Configure>", lambda _e: l_cv.configure(scrollregion=l_cv.bbox("all")))
            l_win = l_cv.create_window((0, 0), window=left_list, anchor="nw")
            l_cv.bind("<Configure>", lambda e: l_cv.itemconfigure(l_win, width=e.width))
            l_cv.configure(yscrollcommand=l_sb.set)
            l_sb.pack(side=tk.RIGHT, fill=tk.Y)
            l_cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            self._bind_mousewheel_scroll(l_cv, left_host)

            showcase_panel = tk.Frame(row, bg=BG_CARD, width=228, padx=8, pady=8)
            showcase_panel.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
            hero_canvas = tk.Canvas(showcase_panel, width=215, height=235, bg=BG_DARK, highlightthickness=0)
            hero_canvas.pack()
            hero_stat_lbl = tk.Label(showcase_panel, text="", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, justify=tk.LEFT)
            hero_stat_lbl.pack(anchor="w", pady=(6, 4))
            story_preview_lbl = tk.Label(
                showcase_panel, text="", font=("Microsoft JhengHei UI", 8),
                fg=TEXT_MAIN, bg=BG_CARD_ALT, wraplength=202, justify=tk.LEFT, padx=6, pady=5,
            )
            story_preview_lbl.pack(fill=tk.X, pady=(2, 4))
            tk.Button(
                showcase_panel, text="📜 查看完整角色故事", font=FONT_SMALL,
                bg=BTN_PRIMARY, fg="#FFFFFF", pady=3, cursor="hand2",
                command=lambda: show_story_editor(selected_cid.get()),
            ).pack(fill=tk.X)

            right_host = tk.Frame(row, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=8, pady=8)
            right_host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            wp_top_bar = tk.Frame(right_host, bg=BG_CARD)
            wp_top_bar.pack(fill=tk.X, pady=(0, 6))
            wp_hdr_lbl = tk.Label(wp_top_bar, text="", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD)
            wp_hdr_lbl.pack(side=tk.LEFT)
            only_matching_var = tk.BooleanVar(value=True)
            tk.Checkbutton(
                wp_top_bar, text="僅顯示可裝備（流暢）", variable=only_matching_var,
                font=FONT_SMALL, bg=BG_CARD, fg=TEXT_MUTED, selectcolor=BG_CARD_ALT,
                command=lambda: render_wp_choices(),
            ).pack(side=tk.RIGHT)
            wp_scroll_wrap = tk.Frame(right_host, bg=BG_CARD)
            wp_scroll_wrap.pack(fill=tk.BOTH, expand=True)
            r_cv = tk.Canvas(wp_scroll_wrap, bg=BG_CARD, highlightthickness=0)
            r_sb = tk.Scrollbar(wp_scroll_wrap, orient="vertical", command=r_cv.yview)
            right_list = tk.Frame(r_cv, bg=BG_CARD)
            right_list.bind("<Configure>", lambda _e: r_cv.configure(scrollregion=r_cv.bbox("all")))
            r_win = r_cv.create_window((0, 0), window=right_list, anchor="nw")
            r_cv.bind("<Configure>", lambda e: r_cv.itemconfigure(r_win, width=e.width))
            r_cv.configure(yscrollcommand=r_sb.set)
            r_sb.pack(side=tk.RIGHT, fill=tk.Y)
            r_cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            self._bind_mousewheel_scroll(r_cv, right_host)

            def render_wp_choices() -> None:
                for w in right_list.winfo_children():
                    w.destroy()
                r_cv.yview_moveto(0)
                cid = selected_cid.get()
                c = self.db.char_by_id[cid]
                st = compute_character_stats(self.state, cid)
                story = c.get("story", {})
                wp_uid = self.state.equipped_weapons.get(cid)
                wp_data = (
                    self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
                    if wp_uid and wp_uid in self.state.weapon_inventory
                    else None
                )
                draw_full_body_pixel_showcase(
                    hero_canvas, c, wp_data, st["active_4pc_set_name"], width=215, height=235
                )
                hero_stat_lbl.config(
                    text=f"總 HP：{st['max_hp']}  ｜  總 ATK：{st['atk']}\nMP 上限：{st['max_mp']}  ｜  4件套：{st['active_4pc_set_name'] or '無'}"
                )
                overview = story.get("overview", c.get("title", ""))
                short_over = (overview[:48] + "…") if len(overview) > 48 else overview
                story_preview_lbl.config(
                    text=f"◆ {story.get('constellation', '命之座')} ・ {story.get('affiliation', '提瓦特')}\n{short_over}"
                )
                # 優先排列可裝備武器＋高星級武器；流暢模式下只顯示同武器類型
                all_wps = list(self.state.weapon_inventory.values())
                if only_matching_var.get():
                    shown_wps = [
                        inst for inst in all_wps
                        if self.db.weapon_by_id[inst["weapon_id"]]["weapon_type"] == c["weapon_type"]
                    ]
                else:
                    shown_wps = all_wps
                sorted_weapons = sorted(
                    shown_wps,
                    key=lambda inst: (
                        0 if self.db.weapon_by_id[inst["weapon_id"]]["weapon_type"] == c["weapon_type"] else 1,
                        -int(self.db.weapon_by_id[inst["weapon_id"]]["rarity"]),
                        -int(self.db.weapon_by_id[inst["weapon_id"]]["atk_bonus"]),
                    ),
                )
                wp_hdr_lbl.config(
                    text=f"「{c['name']}」限定 {c['weapon_type']}（顯示 {len(sorted_weapons)}/{len(all_wps)} 把）"
                )
                for inst in sorted_weapons:
                    w = self.db.weapon_by_id[inst["weapon_id"]]
                    matched = w["weapon_type"] == c["weapon_type"]
                    owner = self.state.get_weapon_owner(inst["uid"])
                    owner_txt = f" [裝備中: {self.db.char_by_id[owner]['name']}]" if owner else ""
                    item_row = tk.Frame(right_list, bg=BG_CARD_ALT, pady=4, padx=6)
                    item_row.pack(fill=tk.X, pady=2)
                    wcv = tk.Canvas(item_row, width=46, height=46, bg=BG_DARK, highlightthickness=0)
                    wcv.pack(side=tk.LEFT)
                    draw_weapon_icon(wcv, w, size=46, unlocked=True)
                    tk.Label(
                        item_row, text=f"★{w['rarity']} {w['name']}（{w['weapon_type']} +{w['atk_bonus']} ATK）{owner_txt}",
                        font=FONT_SMALL, fg=TEXT_MAIN if matched else TEXT_MUTED, bg=BG_CARD_ALT,
                    ).pack(side=tk.LEFT, padx=8)
                    if matched:
                        tk.Button(
                            item_row, text="裝備", font=FONT_SMALL, bg=BTN_PRIMARY, fg="#FFFFFF",
                            command=lambda u=inst["uid"], c_id=cid: equip_wp_action(c_id, u),
                        ).pack(side=tk.RIGHT)

            def equip_wp_action(c_id: str, wp_uid: str) -> None:
                ok, msg = self.state.equip_weapon(c_id, wp_uid)
                if ok:
                    self._auto_save()
                    self.state.save_outputs(self.llm)
                    self.refresh_surrounding_hud()
                    render_wp_choices()
                else:
                    messagebox.showwarning("裝備失敗", msg)

            for cid in self.state.owned_characters:
                c = self.db.char_by_id[cid]
                tk.Radiobutton(
                    left_list, text=f"{c['name']} ({c['weapon_type']})",
                    variable=selected_cid, value=cid, font=FONT_SMALL, bg=BG_CARD, fg=TEXT_MAIN,
                    selectcolor=BG_CARD_ALT, command=render_wp_choices,
                ).pack(anchor="w")
            render_wp_choices()

        def show_artifact_editor() -> None:
            clear_sub()
            top_bar = tk.Frame(sub_stage, bg=BG_DARK)
            top_bar.pack(fill=tk.X, padx=10, pady=6)
            selected_cid = tk.StringVar(value=self.state.active_party[0])

            char_wrap = tk.Frame(top_bar, bg=BG_DARK)
            char_wrap.pack(side=tk.LEFT, fill=tk.X, expand=True)
            tk.Label(char_wrap, text="選擇角色：", font=FONT_SMALL, fg=TEXT_GOLD, bg=BG_DARK).grid(row=0, column=0, sticky="w")
            for idx, cid in enumerate(self.state.owned_characters):
                r_idx, c_idx = divmod(idx, 6)
                tk.Radiobutton(
                    char_wrap, text=self.db.char_by_id[cid]["name"], variable=selected_cid, value=cid,
                    font=FONT_SMALL, bg=BG_DARK, fg=TEXT_MAIN, selectcolor=BG_CARD_ALT,
                    command=lambda: render_art_area(),
                ).grid(row=r_idx, column=c_idx + 1, sticky="w", padx=3)

            def sell_all_action() -> None:
                cnt, total = self.state.sell_all_unequipped_artifacts()
                self._auto_save()
                self.state.save_outputs(self.llm)
                self.refresh_surrounding_hud()
                render_art_area()
                messagebox.showinfo("一鍵販售完成", f"共售出 {cnt} 件未裝備聖遺物，獲得 +{total} 金幣！")

            tk.Button(top_bar, text="💰 一鍵賣出未裝備聖遺物", font=FONT_SMALL, bg=BTN_GOLD, fg="#FFFFFF", command=sell_all_action).pack(side=tk.RIGHT, anchor="n")

            area = tk.Frame(sub_stage, bg=BG_DARK)
            area.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

            def render_art_area() -> None:
                for w in area.winfo_children():
                    w.destroy()
                cid = selected_cid.get()
                st = compute_character_stats(self.state, cid)

                eq_frame = tk.Frame(area, bg=BG_CARD, width=270, padx=8, pady=8)
                eq_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

                # 聖遺物裝備畫面同步顯示「大型全身像素版角色圖」
                c_data = self.db.char_by_id[cid]
                wp_uid = self.state.equipped_weapons.get(cid)
                wp_data = (
                    self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
                    if wp_uid and wp_uid in self.state.weapon_inventory
                    else None
                )
                art_hero_cv = tk.Canvas(eq_frame, width=215, height=222, bg=BG_DARK, highlightthickness=0)
                art_hero_cv.pack(pady=(0, 4))
                draw_full_body_pixel_showcase(
                    art_hero_cv, c_data, wp_data, st["active_4pc_set_name"], width=215, height=222
                )

                hdr_stat = tk.Frame(eq_frame, bg=BG_CARD)
                hdr_stat.pack(fill=tk.X, pady=(0, 4))
                tk.Label(hdr_stat, text=f"{st['name']} 4件套：{st['active_4pc_set_name'] or '未湊齊'}（ATK {st['atk']}）", font=FONT_SMALL, fg=TEXT_GOLD, bg=BG_CARD, justify=tk.LEFT).pack(side=tk.LEFT)
                tk.Button(
                    hdr_stat, text="📜故事", font=("Microsoft JhengHei UI", 8),
                    bg=BTN_PRIMARY, fg="#FFFFFF", padx=5, cursor="hand2",
                    command=lambda c_id=cid: show_story_editor(c_id),
                ).pack(side=tk.RIGHT)

                for slot in self.db.artifact_slots:
                    uid = self.state.equipped_artifacts.get(cid, {}).get(slot)
                    s_row = tk.Frame(eq_frame, bg=BG_CARD_ALT, padx=6, pady=2)
                    s_row.pack(fill=tk.X, pady=1)
                    if uid and uid in self.state.artifact_inventory:
                        a = self.state.artifact_inventory[uid]
                        acv = tk.Canvas(s_row, width=34, height=34, bg=BG_DARK, highlightthickness=0)
                        acv.pack(side=tk.LEFT, padx=(0, 6))
                        draw_artifact_icon(acv, a["set_id"], a["slot"], size=34)
                        tk.Label(s_row, text=f"{a['set_name']}\n{a['main_label']} +{a['value']}", font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD_ALT, justify=tk.LEFT).pack(side=tk.LEFT)
                        tk.Button(
                            s_row, text="卸下", font=FONT_SMALL, bg="#475569", fg="#FFFFFF",
                            command=lambda s=slot, c_id=cid: (self.state.unequip_artifact(c_id, s), self._auto_save(), self.state.save_outputs(self.llm), self.refresh_surrounding_hud(), render_art_area()),
                        ).pack(side=tk.RIGHT)
                    else:
                        tk.Label(s_row, text=f"[{slot}] （空）", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD_ALT).pack(side=tk.LEFT)

                bag_frame = tk.Frame(area, bg=BG_CARD, padx=8, pady=8)
                bag_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                tk.Label(bag_frame, text=f"聖遺物背包（共 {len(self.state.artifact_inventory)} 件）", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD).pack(anchor="w", pady=(0, 6))

                canvas = tk.Canvas(bag_frame, bg=BG_CARD, highlightthickness=0)
                sb = tk.Scrollbar(bag_frame, orient="vertical", command=canvas.yview)
                inner = tk.Frame(canvas, bg=BG_CARD)
                inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
                art_win = canvas.create_window((0, 0), window=inner, anchor="nw")
                canvas.bind("<Configure>", lambda e: canvas.itemconfigure(art_win, width=e.width))
                canvas.configure(yscrollcommand=sb.set)
                sb.pack(side=tk.RIGHT, fill=tk.Y)
                canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                self._bind_mousewheel_scroll(canvas, bag_frame)

                if not self.state.artifact_inventory:
                    tk.Label(inner, text="目前背包沒有聖遺物，請挑戰一般怪物獲取！", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD).pack(anchor="w")
                for a in self.state.artifact_inventory.values():
                    owner = self.state.get_artifact_owner(a["uid"])
                    owner_txt = f" [穿戴中: {self.db.char_by_id[owner]['name']}]" if owner else ""
                    arow = tk.Frame(inner, bg=BG_CARD_ALT, padx=6, pady=4)
                    arow.pack(fill=tk.X, pady=2)
                    acv = tk.Canvas(arow, width=42, height=42, bg=BG_DARK, highlightthickness=0)
                    acv.pack(side=tk.LEFT, padx=(0, 6))
                    draw_artifact_icon(acv, a["set_id"], a["slot"], size=42)
                    tk.Label(
                        arow, text=f"{a['set_name']}・{a['slot']}（{a['main_label']} +{a['value']}｜賣價 {a['sell_price']} 金幣）{owner_txt}",
                        font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD_ALT,
                    ).pack(side=tk.LEFT)
                    tk.Button(
                        arow, text="穿戴", font=FONT_SMALL, bg=BTN_PRIMARY, fg="#FFFFFF",
                        command=lambda u=a["uid"], c_id=cid: (self.state.equip_artifact(c_id, u), self._auto_save(), self.state.save_outputs(self.llm), self.refresh_surrounding_hud(), render_art_area()),
                    ).pack(side=tk.RIGHT, padx=(4, 0))
                    if owner is None:
                        tk.Button(
                            arow, text="賣出", font=FONT_SMALL, bg=BTN_GOLD, fg="#FFFFFF",
                            command=lambda u=a["uid"]: (self.state.sell_artifact(u), self._auto_save(), self.state.save_outputs(self.llm), self.refresh_surrounding_hud(), render_art_area()),
                        ).pack(side=tk.RIGHT)

            render_art_area()

        def show_story_editor(initial_cid: Optional[str] = None) -> None:
            """《原神》角色資料／故事圖誌頁：完整展示角色全身建模、元素符號、所屬、命之座與三篇角色故事。"""
            clear_sub()
            chosen_cid = initial_cid if initial_cid in self.state.owned_characters else self.state.active_party[0]
            selected_cid = tk.StringVar(value=chosen_cid)

            top_bar = tk.Frame(sub_stage, bg=BG_DARK)
            top_bar.pack(fill=tk.X, padx=10, pady=6)
            tk.Label(top_bar, text="📜 選擇已解鎖夥伴查看《原神》人物檔案與角色故事：", font=FONT_SMALL, fg=TEXT_GOLD, bg=BG_DARK).pack(anchor="w", pady=(0, 4))

            selector_wrap = tk.Frame(top_bar, bg=BG_DARK)
            selector_wrap.pack(fill=tk.X)

            area = tk.Frame(sub_stage, bg=BG_DARK)
            area.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

            left_profile = tk.Frame(area, bg=BG_CARD, highlightbackground=BORDER_GOLD, highlightthickness=1, width=240, padx=10, pady=10)
            left_profile.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
            left_profile.pack_propagate(False)

            story_hero_cv = tk.Canvas(left_profile, width=215, height=235, bg=BG_DARK, highlightthickness=0)
            story_hero_cv.pack(pady=(0, 8))

            meta_box = tk.Frame(left_profile, bg=BG_CARD_ALT, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=8, pady=8)
            meta_box.pack(fill=tk.X)

            right_story = tk.Frame(area, bg=BG_CARD, highlightbackground=BORDER_SLATE, highlightthickness=1, padx=10, pady=10)
            right_story.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            story_hdr = tk.Frame(right_story, bg=BG_CARD)
            story_hdr.pack(fill=tk.X, pady=(0, 6))

            story_text = scrolledtext.ScrolledText(
                right_story, wrap=tk.WORD, font=FONT_BODY, bg=BG_TEXTBOX, fg=TEXT_MAIN, relief=tk.FLAT, padx=12, pady=10,
            )
            story_text.pack(fill=tk.BOTH, expand=True)

            def render_story_view() -> None:
                cid = selected_cid.get()
                c = self.db.char_by_id[cid]
                st = compute_character_stats(self.state, cid)
                story = c.get("story", {})

                wp_uid = self.state.equipped_weapons.get(cid)
                wp_data = (
                    self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
                    if wp_uid and wp_uid in self.state.weapon_inventory
                    else None
                )
                draw_full_body_pixel_showcase(
                    story_hero_cv, c, wp_data, st["active_4pc_set_name"], width=215, height=235
                )

                for w in meta_box.winfo_children():
                    w.destroy()
                title_r = tk.Frame(meta_box, bg=BG_CARD_ALT)
                title_r.pack(fill=tk.X)
                self._make_element_badge(title_r, c["element"], bg=BG_CARD_ALT, size=24).pack(side=tk.LEFT, padx=(0, 6))
                tk.Label(title_r, text=f"{c['name']}・{'★' * c['rarity']}", font=FONT_H2, fg=TEXT_GOLD, bg=BG_CARD_ALT).pack(side=tk.LEFT)
                tk.Label(meta_box, text=c.get("title", ""), font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD_ALT, anchor="w").pack(fill=tk.X, pady=(2, 4))
                tk.Label(meta_box, text=f"所屬：{story.get('affiliation', '提瓦特自由旅行者')}", font=FONT_SMALL, fg=TEXT_MAIN, bg=BG_CARD_ALT, anchor="w", wraplength=195, justify=tk.LEFT).pack(fill=tk.X)
                tk.Label(meta_box, text=f"命之座：{story.get('constellation', '旅人座')}", font=FONT_SMALL, fg=TEXT_TEAL, bg=BG_CARD_ALT, anchor="w", wraplength=195, justify=tk.LEFT).pack(fill=tk.X, pady=(2, 0))
                tk.Label(meta_box, text=f"使用武器：{c['weapon_type']}（ATK {st['atk']}）", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD_ALT, anchor="w").pack(fill=tk.X, pady=(2, 0))

                for w in story_hdr.winfo_children():
                    w.destroy()
                self._make_element_badge(story_hdr, c["element"], bg=BG_CARD, size=24).pack(side=tk.LEFT, padx=(0, 8))
                tk.Label(story_hdr, text=f"《原神・人物圖誌》{c['name']} — {c['title']}", font=FONT_H1, fg=TEXT_GOLD, bg=BG_CARD).pack(side=tk.LEFT)

                na = c["normal_attack"]
                sk = c["skill"]
                bu = c["burst"]
                lines = [
                    "◆ 【角色詳細資料・人物簡介】",
                    story.get("overview", "一名活躍於提瓦特大陸的神秘旅伴。"),
                    "",
                    "◆ 【專屬戰鬥招式一覽（三招體系）】",
                    f"1. ⚔️ 普攻｜{na['name']}（0 MP，回復 +{na['mp_gain']} MP，倍率 {na['multiplier']}x）",
                    f"   {na['description']}",
                    f"2. ⚡ 元素戰技｜{sk['name']}（消耗 {sk['mp_cost']} MP，倍率 {sk['multiplier']}x）",
                    f"   {sk['description']}",
                    f"3. 💥 元素爆發・大招｜{bu['name']}（消耗 {bu['mp_cost']} MP，倍率 {bu['multiplier']}x）{bu.get('quote', '')}",
                    f"   {bu['description']}",
                    "",
                ]
                for chap in story.get("stories", []):
                    lines.append(f"◆ 【{chap.get('title', '角色故事')}】")
                    lines.append(chap.get("content", ""))
                    lines.append("")
                if story.get("voice_line"):
                    lines.append("◆ 【角色心聲・語音紀錄】")
                    lines.append(story["voice_line"])

                story_text.config(state=tk.NORMAL)
                story_text.delete("1.0", tk.END)
                story_text.insert("1.0", "\n".join(lines))
                story_text.config(state=tk.DISABLED)

            for idx, cid in enumerate(self.state.owned_characters):
                r_idx, c_idx = divmod(idx, 7)
                tk.Radiobutton(
                    selector_wrap, text=self.db.char_by_id[cid]["name"], variable=selected_cid, value=cid,
                    font=FONT_SMALL, bg=BG_DARK, fg=TEXT_MAIN, selectcolor=BG_CARD_ALT,
                    command=render_story_view,
                ).grid(row=r_idx, column=c_idx, sticky="w", padx=3, pady=1)

            render_story_view()

        for label, fn in [
            ("👥 切換 2 人出戰隊伍", show_party_editor),
            ("🗡️ 裝備武器（視覺化）", show_weapon_editor),
            ("🏺 聖遺物圖示穿脫與販售", show_artifact_editor),
            ("📜 角色故事（原神圖誌）", lambda: show_story_editor()),
        ]:
            tk.Button(sub_nav, text=label, font=FONT_SMALL, bg=BG_CARD_ALT, fg=TEXT_MAIN, padx=10, pady=5, cursor="hand2", command=fn).pack(side=tk.LEFT, padx=4)

        show_party_editor()

    # =========================================================================
    # 6. 遊戲結算與 Task 4 《提瓦特冒險回顧報》
    # =========================================================================
    def on_manual_finish(self) -> None:
        if not messagebox.askyesno("結束並結算冒險", "確定要結束本次冒險，由 Task 4 生成《提瓦特冒險回顧報》並匯出至 outputs/ 嗎？"):
            return
        self.state.ending_status = f"{self.state.player_name} 主動休整・提瓦特中場回顧"
        self._trigger_ending_review_async()

    def _trigger_ending_review_async(self) -> None:
        self.llm_busy = True
        self.refresh_surrounding_hud()
        summary = self.state.build_export_summary()

        def worker() -> None:
            review = self.llm.generate_adventure_review(
                ending_status=self.state.ending_status,
                memory_digest=self.state.memory_digest,
                battle_narratives=self.state.battle_narratives,
                final_summary=summary,
            )
            self.state.final_review = review
            paths = self.state.save_outputs(self.llm)
            self.root.after(0, lambda: self._show_ending_screen(review, paths))

        threading.Thread(target=worker, daemon=True).start()

    def _show_ending_screen(self, review: str, paths: Any) -> None:
        """以復古報紙版面《提瓦特每日報・冒險特刊》呈現結算回顧，並支援結算後繼續自由冒險。"""
        self.llm_busy = False
        self._auto_save()
        self._clear_container()

        paper_bg = "#FAF4E4"
        paper_alt = "#F2E9D2"
        ink_dark = "#1F1B18"
        ink_muted = "#574F45"
        crimson_ink = "#8B1E1E"
        rule_col = "#A89B86"

        outer = tk.Frame(self.main_container, bg=BG_DARK, padx=24, pady=14)
        outer.pack(fill=tk.BOTH, expand=True)

        # 報紙外紙張與雙重油墨邊框
        paper = tk.Frame(outer, bg=paper_bg, highlightbackground=ink_dark, highlightthickness=2, padx=18, pady=12)
        paper.pack(fill=tk.BOTH, expand=True)

        # 1. 報頭頂部資訊條 (Edition Strip)
        issue_date = datetime.now().strftime("%Y 年 %m 月 %d 日")
        top_strip = tk.Frame(paper, bg=paper_bg)
        top_strip.pack(fill=tk.X)
        tk.Label(top_strip, text="楓丹蒸汽鳥報社 × 蒙德吟遊詩人協會聯合發行", font=("Microsoft JhengHei UI", 8, "bold"), fg=ink_muted, bg=paper_bg).pack(side=tk.LEFT)
        tk.Label(top_strip, text="✦  號外・提瓦特冒險珍藏特刊  ✦", font=("Microsoft JhengHei UI", 8, "bold"), fg=crimson_ink, bg=paper_bg).pack(side=tk.LEFT, expand=True)
        tk.Label(top_strip, text=f"出刊日期：{issue_date} ｜ 售價：0 摩拉", font=("Microsoft JhengHei UI", 8), fg=ink_muted, bg=paper_bg).pack(side=tk.RIGHT)

        tk.Frame(paper, bg=ink_dark, height=2).pack(fill=tk.X, pady=(4, 2))
        tk.Frame(paper, bg=rule_col, height=1).pack(fill=tk.X, pady=(0, 6))

        # 2. 巨幅報頭 (Broadsheet Masthead)
        masthead = tk.Frame(paper, bg=paper_bg)
        masthead.pack(fill=tk.X)
        tk.Label(
            masthead, text="提  瓦  特  每  日  報",
            font=("DFKai-SB", 28, "bold"), fg=ink_dark, bg=paper_bg,
        ).pack()
        tk.Label(
            masthead, text="THE TEYVAT CHRONICLE  •  旅人史詩紀行與戰績專版",
            font=("Georgia", 10, "bold"), fg=ink_muted, bg=paper_bg,
        ).pack(pady=(0, 6))

        tk.Frame(paper, bg=ink_dark, height=2).pack(fill=tk.X)

        # 日期與頭條快訊帶
        dateline = tk.Frame(paper, bg=paper_alt, pady=4, padx=10)
        dateline.pack(fill=tk.X, pady=2)
        tk.Label(
            dateline,
            text=f"【本期封面人物】{self.state.player_name}   ｜   【結局紀要】{self.state.ending_status}   ｜   【討伐魔王】{len(self.state.defeated_boss_ids)} / {len(self.db.bosses)}",
            font=("Microsoft JhengHei UI", 9, "bold"), fg=ink_dark, bg=paper_alt,
        ).pack()
        tk.Frame(paper, bg=ink_dark, height=2).pack(fill=tk.X, pady=(0, 8))

        # 3. 報紙雙欄內文區：左欄（頭版英雄全身寫真＋戰績快報＋見聞短評）＋右欄（頭版頭條長篇紀實）
        cols = tk.Frame(paper, bg=paper_bg)
        cols.pack(fill=tk.BOTH, expand=True)

        left_col = tk.Frame(cols, bg=paper_bg, width=392)
        left_col.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        left_col.pack_propagate(False)

        # 頭版英雄全身寫真框（完整呈現出戰角色 84×90 全身持武立繪）
        photo_box = tk.Frame(left_col, bg=paper_alt, highlightbackground=ink_dark, highlightthickness=1, padx=8, pady=7)
        photo_box.pack(fill=tk.X, pady=(0, 8))
        tk.Label(photo_box, text="■ 頭版英雄全身寫真", font=("Microsoft JhengHei UI", 9, "bold"), fg=crimson_ink, bg=paper_alt).pack(anchor="w", pady=(0, 4))
        pic_row = tk.Frame(photo_box, bg=paper_alt)
        pic_row.pack()
        party_cids = self.state.active_party[:2]
        card_w = 176 if len(party_cids) >= 2 else 215
        card_h = 216
        for cid in party_cids:
            c_data = self.db.char_by_id[cid]
            st = compute_character_stats(self.state, cid)
            wp_uid = self.state.equipped_weapons.get(cid)
            wp_data = (
                self.db.weapon_by_id[self.state.weapon_inventory[wp_uid]["weapon_id"]]
                if wp_uid and wp_uid in self.state.weapon_inventory
                else None
            )
            fcv = tk.Canvas(pic_row, width=card_w, height=card_h, bg=paper_bg, highlightthickness=1, highlightbackground=ink_dark)
            fcv.pack(side=tk.LEFT, padx=3)
            draw_full_body_pixel_showcase(
                fcv, c_data, wp_data, st["active_4pc_set_name"], width=card_w, height=card_h
            )
        if len(party_cids) < 2:
            pm_wrap = tk.Frame(pic_row, bg=paper_alt)
            pm_wrap.pack(side=tk.LEFT, padx=(6, 2), anchor="s")
            pm_cv = tk.Canvas(pm_wrap, width=78, height=78, bg=paper_bg, highlightthickness=1, highlightbackground=ink_dark)
            pm_cv.pack()
            draw_paimon_portrait(pm_cv, size=78)
        party_names = "、".join(self.db.char_by_id[c]["name"] for c in self.state.active_party)
        tk.Label(
            photo_box,
            text=f"▲ 凱旋全身合影：{self.state.player_name} 率領「{party_names}」與隨行派蒙。",
            font=("Microsoft JhengHei UI", 8), fg=ink_muted, bg=paper_alt, wraplength=366, justify=tk.LEFT,
        ).pack(anchor="w", pady=(5, 0))

        # 冒險數據快報框 (Databox)
        stat_box = tk.Frame(left_col, bg=paper_bg, highlightbackground=rule_col, highlightthickness=1, padx=9, pady=6)
        stat_box.pack(fill=tk.X, pady=(0, 6))
        tk.Label(stat_box, text="■ 本期旅團戰績統計", font=("Microsoft JhengHei UI", 9, "bold"), fg=ink_dark, bg=paper_bg).pack(anchor="w", pady=(0, 3))
        summary = self.state.build_export_summary()
        stat_lines = [
            f"• 結伴夥伴：{summary['owned_characters_count']} / {len(self.db.characters)} 位  ｜  剩餘金幣：{self.state.format_coins()} 枚",
            f"• 戰鬥勝場：{self.state.stats['normal_wins'] + self.state.stats['boss_wins']} 場（魔王 {self.state.stats['boss_wins']}/4）  ｜  祈願 {summary['total_gacha_pulls']} 抽",
        ]
        for pd in summary["party_details"]:
            stat_lines.append(f"• {pd['name']}：{pd['equipped_weapon']}（{pd['active_4pc_set']}）")
        tk.Label(
            stat_box, text="\n".join(stat_lines),
            font=("Microsoft JhengHei UI", 8), fg=ink_muted, bg=paper_bg, justify=tk.LEFT, wraplength=366,
        ).pack(anchor="w")

        # 報紙花邊短訊欄（摘錄見聞錄世界傳聞）
        rumor_box = tk.Frame(left_col, bg=paper_alt, highlightbackground=rule_col, highlightthickness=1, padx=9, pady=6)
        rumor_box.pack(fill=tk.BOTH, expand=True)
        tk.Label(rumor_box, text="■ 提瓦特巷議花邊", font=("Microsoft JhengHei UI", 9, "bold"), fg=crimson_ink, bg=paper_alt).pack(anchor="w", pady=(0, 3))
        rumors = (self.state.memory_digest.get("world_rumors") or [])[:3] or ["各地酒館正傳頌著旅人的傳奇事蹟。"]
        tk.Label(
            rumor_box, text="\n".join(f"▪ {r}" for r in rumors),
            font=("Microsoft JhengHei UI", 8), fg=ink_dark, bg=paper_alt, justify=tk.LEFT, wraplength=366,
        ).pack(anchor="nw")

        # 中央報紙縱向分欄線
        tk.Frame(cols, bg=rule_col, width=1).pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))

        # 右側主報社專欄 (Main Lead Article)
        right_col = tk.Frame(cols, bg=paper_bg)
        right_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(
            right_col, text=f"【頭版頭條】「{self.state.player_name}」提瓦特奇幻紀行全錄",
            font=("DFKai-SB", 17, "bold"), fg=crimson_ink, bg=paper_bg, anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            right_col, text="特約戰地記者・吟遊詩人與派蒙聯合撰稿 ｜ 據史實戰報與《旅行者見聞錄》編印",
            font=("Microsoft JhengHei UI", 8, "italic"), fg=ink_muted, bg=paper_bg, anchor="w",
        ).pack(fill=tk.X, pady=(1, 6))
        tk.Frame(right_col, bg=rule_col, height=1).pack(fill=tk.X, pady=(0, 6))

        article_box = scrolledtext.ScrolledText(
            right_col, wrap=tk.WORD, font=("Microsoft JhengHei UI", 10),
            bg="#FDF9EE", fg=ink_dark, relief=tk.FLAT, padx=14, pady=12, spacing2=3,
        )
        article_box.pack(fill=tk.BOTH, expand=True)
        article_box.insert("1.0", review)
        article_box.config(state=tk.DISABLED)

        # 4. 報底典藏歸檔條與操作按鈕
        tk.Frame(paper, bg=ink_dark, height=1).pack(fill=tk.X, pady=(8, 6))
        footer = tk.Frame(paper, bg=paper_bg)
        footer.pack(fill=tk.X)
        state_path, log_md_path, log_txt_path = paths
        tk.Label(
            footer,
            text=f"💾 已自動存檔（saves/）並典藏至 outputs/：{state_path.name} ／ {log_md_path.name}",
            font=("Microsoft JhengHei UI", 8), fg=ink_muted, bg=paper_bg,
        ).pack(side=tk.LEFT)

        tk.Button(
            footer, text="🚪 關閉報紙", font=FONT_SMALL, bg="#334155", fg="#FFFFFF",
            padx=12, pady=5, cursor="hand2", relief=tk.FLAT, command=self._on_window_close,
        ).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(
            footer, text="🔄 回到開局封面重新冒險", font=FONT_SMALL, bg=BTN_PRIMARY, fg="#FFFFFF",
            padx=12, pady=5, cursor="hand2", relief=tk.FLAT, command=self._restart_new_game,
        ).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(
            footer, text="▶ 繼續留在提瓦特冒險", font=("Microsoft JhengHei UI", 9, "bold"),
            bg=BTN_SUCCESS, fg="#FFFFFF", activebackground="#1E6349", activeforeground="#FFFFFF",
            padx=14, pady=5, cursor="hand2", relief=tk.FLAT, command=self._continue_after_ending,
        ).pack(side=tk.RIGHT)

    def _continue_after_ending(self) -> None:
        """遊戲結束／結算後保留全部隊伍、裝備與進度，繼續在提瓦特自由探索。"""
        prev_status = self.state.ending_status
        all_cleared = len(self.state.defeated_boss_ids) >= len(self.db.bosses)
        self.state.ending_status = "通關後自由探索中" if all_cleared else "冒險進行中（結算後繼續探索）"
        # 若先前因陣亡進入結算（HP 被安全保底為 1）或瀕死，返回探索前自動透過七天神像恩澤恢復隊伍生命
        any_fallen = "陣亡" in prev_status
        if not any_fallen:
            for cid in self.state.active_party:
                st = compute_character_stats(self.state, cid)
                cur_hp, _ = self.state.get_character_vitals(cid, st["max_hp"], st["max_mp"])
                if cur_hp <= 1:
                    any_fallen = True
                    break
        if any_fallen:
            heal_party_at_statue(self.state)
        self.battle_session = None
        self.state.log_event("閱畢《提瓦特每日報》，旅人決定繼續留在提瓦特自由冒險！")
        self._auto_save()
        self.state.save_outputs(self.llm)
        self.enter_game_window()

    def _restart_new_game(self) -> None:
        self.state = GameState(self.db)
        self.llm = LLMEngine()
        self.battle_session = None
        self.chat_history_lines.clear()
        self.paimon_history_lines.clear()
        self.show_cover_screen()


def run_gui() -> None:
    root = tk.Tk()
    TeyvatRPGApp(root)
    root.mainloop()


if __name__ == "__main__":
    run_gui()
