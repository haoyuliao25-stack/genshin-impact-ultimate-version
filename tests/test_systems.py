"""
tests/test_systems.py
=====================
驗證《提瓦特奇幻冒險 RPG》資料完整性、抽卡、裝備、戰鬥數值、魔王順序、
以及 LLM 四任務鏈（Task 1 -> Task 2 -> Task 3 -> Task 4）與 outputs 存檔輸出。
"""

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from combat_engine import (
    BattleSession,
    build_paimon_context,
    compute_character_stats,
    heal_party_at_statue,
    resolve_elemental_reaction,
    run_battle,
)
from gacha_system import PULL_HIT_RATE, GameDatabase, GameState, list_save_slots
from gui_app import TeyvatRPGApp
from llm_engine import LLMEngine, count_tokens, truncate_to_token_budget
from pixel_sprites import SPRITE_CACHE
from visual_assets import (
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


class TestTeyvatRPG(unittest.TestCase):
    def setUp(self) -> None:
        self.db = GameDatabase(ROOT / "data")
        self.state = GameState(self.db, rng=random.Random(42))

    def test_database_completeness(self) -> None:
        self.assertEqual(len(self.db.characters), 40)
        for ch in self.db.characters:
            self.assertIn("burst", ch)
            self.assertIn("quote", ch["burst"])
            self.assertGreater(ch["burst"]["multiplier"], ch["skill"]["multiplier"])
            self.assertIn("story", ch)
            story = ch["story"]
            self.assertTrue(story.get("affiliation"))
            self.assertTrue(story.get("constellation"))
            self.assertTrue(story.get("overview"))
            self.assertEqual(len(story.get("stories", [])), 3)
            self.assertTrue(story.get("voice_line"))
        elements = {c["element"] for c in self.db.characters}
        weapons = {c["weapon_type"] for c in self.db.characters}
        self.assertEqual(elements, {"火", "水", "風", "雷", "草", "冰", "岩"})
        self.assertEqual(weapons, {"單手劍", "法器", "弓", "長槍"})
        self.assertEqual(len(self.db.starter_weapons), 4)
        self.assertEqual(len(self.db.boss_weapons), 4)
        self.assertEqual(len(self.db.artifact_slots), 5)
        self.assertEqual(len(self.db.artifact_sets), 5)
        self.assertEqual(len(self.db.normal_monsters), 5)
        self.assertGreaterEqual(self.db.normal_monsters[0]["hp"], 200)
        self.assertGreaterEqual(self.db.boss_by_id["boss_1"]["hp"], 500)
        self.assertGreaterEqual(self.db.boss_by_id["boss_4"]["hp"], 2000)
        self.assertEqual([b["order"] for b in self.db.bosses], [1, 2, 3, 4])
        self.assertEqual(len(self.db.regions), 5)

    def test_weapon_type_restriction_and_artifact_4pc(self) -> None:
        # 旅行者是單手劍，不可裝備長槍
        polearm_uid = next(
            uid
            for uid, inst in self.state.weapon_inventory.items()
            if self.db.weapon_by_id[inst["weapon_id"]]["weapon_type"] == "長槍"
        )
        ok, _ = self.state.equip_weapon("traveler", polearm_uid)
        self.assertFalse(ok)

        # 給予旅行者 4 件「角鬥士的終幕禮」驗證 +25% 攻擊力加成
        slots = self.db.artifact_slots[:4]
        base_atk_only = compute_character_stats(self.state, "traveler")["atk"]
        added_atk_flat = 0
        for slot in slots:
            uid = f"test_art_{slot}"
            self.state.artifact_inventory[uid] = {
                "uid": uid,
                "set_id": "gladiator",
                "set_name": "角鬥士的終幕禮",
                "slot": slot,
                "main_stat": "ATK",
                "main_label": "基礎攻擊力",
                "value": 10,
                "sell_price": 2,
            }
            added_atk_flat += 10
            ok_art, _ = self.state.equip_artifact("traveler", uid)
            self.assertTrue(ok_art)

        stats_4pc = compute_character_stats(self.state, "traveler")
        self.assertEqual(stats_4pc["active_4pc_set_name"], "角鬥士的終幕禮")
        expected_atk = int(round((base_atk_only + added_atk_flat) * 1.25))
        self.assertEqual(stats_4pc["atk"], expected_atk)

    def test_gacha_no_duplicates_and_full_refund(self) -> None:
        self.assertAlmostEqual(PULL_HIT_RATE, 0.20)
        # 先把 39 隻角色設為已擁有，測試 40 隻全滿時再次抽卡會阻擋/保留金幣
        for c in self.db.characters[:39]:
            if c["id"] not in self.state.owned_characters:
                self.state.add_character(c["id"])
        self.state.coins = 100
        forced_state = GameState(self.db, rng=random.Random(1))
        for c in self.db.characters[:39]:
            if c["id"] not in forced_state.owned_characters:
                forced_state.add_character(c["id"])
        forced_state.coins = 100
        forced_state.add_character(self.db.characters[39]["id"])
        res_full = forced_state.pull_character_banner(10)
        self.assertFalse(res_full["ok"])
        self.assertEqual(forced_state.coins, 100)

        # 武器池測試
        self.state.coins = 50
        w_res = self.state.pull_weapon_banner(10)
        self.assertTrue(w_res["ok"])
        self.assertEqual(len(w_res["results"]), 10)

    def test_elemental_reactions_and_boss_sequence(self) -> None:
        r1 = resolve_elemental_reaction(["火", "水"])
        self.assertIsNotNone(r1)
        self.assertEqual(r1["name"], "蒸發")
        self.assertEqual(r1["dmg_mult"], 1.50)

        # 不可跳過第 1 魔王直接打第 2 魔王
        ok2, _ = self.state.can_challenge_boss("boss_2")
        self.assertFalse(ok2)
        ok1, _ = self.state.can_challenge_boss("boss_1")
        self.assertTrue(ok1)

        # 挑戰一般怪物獲得 20 金幣與 2 件聖遺物
        before_coins = self.state.coins
        before_arts = len(self.state.artifact_inventory)
        mon = self.db.normal_monsters[0]
        rep = run_battle(self.state, mon, is_boss=False)
        self.assertTrue(rep["victory"])
        self.assertEqual(self.state.coins, before_coins + 20)
        self.assertEqual(len(self.state.artifact_inventory), before_arts + 2)

    def test_llm_four_task_chain_and_outputs(self) -> None:
        llm = LLMEngine(model="gpt-5-nano")
        # 強制以離線模式測試四任務鏈資料流與 tiktoken 裁切
        llm.api_key = ""

        self.assertGreater(count_tokens("提瓦特奇幻冒險 RPG", "gpt-5-nano"), 0)
        trimmed = truncate_to_token_budget("風起地的冒險故事。" * 50, 20, "gpt-5-nano")
        self.assertLessEqual(count_tokens(trimmed, "gpt-5-nano"), 40)

        reg = self.db.regions[0]
        before_npc_coins = self.state.coins
        earned_npc = self.state.claim_npc_chat_reward(reg["chat_npc"]["id"])
        self.assertEqual(earned_npc, 5)
        self.assertEqual(self.state.coins, before_npc_coins + 5)

        t1 = llm.generate_npc_dialogue(
            npc=reg["chat_npc"],
            region=reg,
            player_message="請告訴我北風王狼的弱點與風起地的傳說！",
            party_summary="旅行者(風)",
            defeated_bosses=[],
            memory_digest_text=self.state.memory_digest["digest_summary"],
        )
        self.assertIn("dialogue", t1)

        self.state.memory_digest = llm.update_memory_digest(
            self.state.memory_digest,
            "NPC自由對話（來自 Task 1）",
            t1["raw_text"],
            "北風王狼弱點為火與雷元素",
        )
        self.assertTrue(self.state.memory_digest["digest_summary"])

        # 強化隊伍後擊敗第 1 魔王，測試 Task 3 + 20 金幣 + 傳說武器掉落
        self.state.add_character("diluc")
        self.state.set_active_party(["traveler", "diluc"])
        before_boss_coins = self.state.coins
        boss1 = self.db.boss_by_id["boss_1"]
        b_rep = run_battle(self.state, boss1, is_boss=True)
        self.assertTrue(b_rep["victory"])
        self.assertEqual(b_rep["rewards"]["coins"], 20)
        self.assertEqual(self.state.coins, before_boss_coins + 20)
        self.assertIn("boss_1", self.state.defeated_boss_ids)

        t3 = llm.narrate_epic_battle(b_rep, self.state.memory_digest)
        self.assertIn("narration", t3)
        self.state.battle_narratives.append(t3["short_chronicle"])

        # 驗證 AI 戰鬥判招裁判（自由輸入攻擊內容匹配角色三招 + 嚴格 MP 保護）
        t_stats = compute_character_stats(self.state, "traveler")
        j_na = llm.classify_battle_action("快速揮劍連擊並集氣回魔", t_stats, boss1, current_mp=20)
        self.assertEqual(j_na["executed_action"], "normal")
        j_sk = llm.classify_battle_action("施展風渦劍元素戰技撕裂敵人", t_stats, boss1, current_mp=40)
        self.assertEqual(j_sk["executed_action"], "skill")
        j_bu = llm.classify_battle_action("傾盡全力釋放毀天滅地的終極大招！", t_stats, boss1, current_mp=90)
        self.assertEqual(j_bu["executed_action"], "burst")
        j_bu_nomp = llm.classify_battle_action("釋放終極大招！", t_stats, boss1, current_mp=10)
        self.assertEqual(j_bu_nomp["intended_action"], "burst")
        self.assertEqual(j_bu_nomp["executed_action"], "normal")
        j_flee = llm.classify_battle_action("先戰術撤退！", t_stats, boss1, current_mp=50)
        self.assertEqual(j_flee["executed_action"], "flee")

        review = llm.generate_adventure_review(
            ending_status="測試結算",
            memory_digest=self.state.memory_digest,
            battle_narratives=self.state.battle_narratives,
            final_summary=self.state.build_export_summary(),
        )
        self.state.final_review = review
        self.assertGreater(len(llm.task_logs), 3)

        with tempfile.TemporaryDirectory() as tmpdir:
            s_path, md_path, txt_path = self.state.save_outputs(llm, Path(tmpdir))
            self.assertTrue(s_path.exists())
            self.assertTrue(md_path.exists())
            self.assertTrue(txt_path.exists())
            saved = json.loads(s_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["model_used"], "gpt-5-nano")
            self.assertEqual(saved["defeated_boss_ids"], ["boss_1"])

    def test_gui_cover_hud_and_visual_assets(self) -> None:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        tmp_autosave_ctx = tempfile.TemporaryDirectory()
        try:
            app = TeyvatRPGApp(root)
            app.llm.api_key = ""
            app.saves_dir = Path(tmp_autosave_ctx.name)

            # 驗證新手禮包 100 金幣與玩家自訂名稱、手動與自動存檔/讀檔功能
            self.assertEqual(app.state.coins, 100)
            named_state = GameState(self.db, player_name="星輝旅人")
            named_state.coins = 77
            with tempfile.TemporaryDirectory() as tmp_saves:
                save_file = named_state.save_to_slot(saves_dir=Path(tmp_saves))
                auto_file = named_state.auto_save(saves_dir=Path(tmp_saves))
                self.assertEqual(save_file, auto_file)
                slots = list_save_slots(self.db, saves_dir=Path(tmp_saves))
                self.assertEqual(len(slots), 1)
                self.assertEqual(slots[0]["player_name"], "星輝旅人")
                loaded = GameState.from_save_dict(self.db, slots[0]["raw_data"])
                self.assertEqual(loaded.player_name, "星輝旅人")
                self.assertEqual(loaded.coins, 77)
                self.assertTrue(save_file.exists())

            # 驗證所有 40 角色半身頭像（亮/暗）、派蒙頭像、7 元素符號徽章、全部武器、聖遺物、怪物/魔王、封面與 5 區像素地圖
            cv = tk.Canvas(root, width=650, height=330)
            draw_cover_art(cv, width=650, height=250, phase=2)
            draw_paimon_portrait(cv, size=76)
            for elem in ("火", "水", "風", "雷", "草", "冰", "岩", "物理"):
                draw_element_symbol(cv, 40, 40, elem, radius=14, with_badge=True)
                draw_element_symbol(cv, 80, 40, elem, radius=18, with_badge=False)

            # 驗證全部 40 位角色 + 派蒙（共 41 張）assets/portraits/*.png 已全數覆寫載入
            for ch_obj in self.db.characters:
                cid = ch_obj["id"]
                self.assertIsNotNone(SPRITE_CACHE.find_custom_sprite_path("portraits", cid))
                c_img = SPRITE_CACHE.get_bust_portrait_sprite(cid, zoom=2, unlocked=True)
                self.assertEqual(c_img.width(), 80)
                self.assertEqual(c_img.height(), 80)
                self.assertFalse(c_img.transparency_get(40, 40))
                if cid != "traveler":
                    self.assertTrue(c_img.transparency_get(0, 0))
            self.assertIsNotNone(SPRITE_CACHE.find_custom_sprite_path("portraits", "paimon"))
            pm_img = SPRITE_CACHE.get_bust_portrait_sprite("paimon", zoom=2, unlocked=True)
            self.assertEqual(pm_img.width(), 80)
            self.assertEqual(pm_img.height(), 80)

            for char in self.db.characters:
                bust_img = SPRITE_CACHE.get_bust_portrait_sprite(char["id"], zoom=2, unlocked=True)
                self.assertEqual(bust_img.width(), 80)
                self.assertEqual(bust_img.height(), 80)
                draw_character_portrait(cv, char, size=84, unlocked=True)
                draw_character_portrait(cv, char, size=84, unlocked=False)
            for wp in self.db.all_weapons:
                draw_weapon_icon(cv, wp, size=60, unlocked=True)
                draw_weapon_icon(cv, wp, size=60, unlocked=False)
            for art_set in self.db.artifact_sets:
                for slot_name in self.db.artifact_slots:
                    draw_artifact_icon(cv, art_set["id"], slot_name, size=48)
            for mon in self.db.normal_monsters:
                draw_enemy_portrait(cv, mon, is_boss=False, size=82)
            for boss in self.db.bosses:
                draw_enemy_portrait(cv, boss, is_boss=True, size=82)

            for reg in self.db.regions:
                app.state.current_region_id = reg["id"]
                ents = get_region_entities(app.state, reg["id"])
                self.assertGreaterEqual(len(ents), 4)
                self.assertTrue(any(e["kind"] == "statue" for e in ents))
                draw_regional_third_person_map(cv, app.state, player_pos=(0.3, 0.5), facing="right")
            app.state.current_region_id = self.db.regions[0]["id"]

            # 驗證圖鑑武器初始追蹤（開局 4 把基礎武器已亮起，其餘暗化）
            self.assertEqual(len(app.state.discovered_weapon_ids), 4)

            # 驗證派蒙變強顧問離線診斷分析
            ctx = build_paimon_context(app.state)
            p_res = app.llm.ask_paimon_coach("我現在要怎麼變更強？", ctx)
            self.assertIn("answer", p_res)
            self.assertIn("派蒙", p_res["answer"])

            # 驗證進入主視窗、切換地區地圖、WASD 第三人稱移動與全分頁切換
            app.enter_game_window()
            app.on_map_teleport("liyue_guyun")
            self.assertEqual(app.state.current_region_id, "liyue_guyun")
            before_pos = app._get_player_pos()
            app._move_player(0.032, -0.042, "up")
            after_pos = app._get_player_pos()
            self.assertNotEqual(before_pos, after_pos)

            for tab in ("hub", "chat", "paimon", "codex", "advisor", "gacha", "gear"):
                app.switch_center_tab(tab)
            # 逐一點擊「隊伍裝備」內的 4 個子分頁（含原神角色故事頁＋招式列表）確認正常渲染
            sub_nav = app.center_stage.winfo_children()[0]
            for sub_btn in sub_nav.winfo_children():
                sub_btn.invoke()
            # 確認最後一頁（角色故事圖誌）的文字框內包含角色招式列表
            import tkinter.scrolledtext as _st
            story_texts = []
            def find_texts(w):
                if isinstance(w, _st.ScrolledText):
                    story_texts.append(w.get("1.0", "end"))
                for cw in w.winfo_children():
                    find_texts(cw)
            find_texts(app.center_stage)
            self.assertTrue(any("戰鬥招式一覽" in t and "異邦鐵風" in t for t in story_texts))

            # 測試戰鬥競技場與元素爆發大招動畫影格及 84x90 高精細全身像素展示（2x = 168x180）
            full_img = SPRITE_CACHE.get_full_body_sprite("zhongli", weapon_type="長槍", rarity=5, zoom=2)
            self.assertEqual(full_img.width(), 168)
            self.assertEqual(full_img.height(), 180)
            draw_full_body_pixel_showcase(
                cv, self.db.char_by_id["zhongli"], self.db.weapon_by_id["wp_boss_2"], "角鬥士的終幕禮", width=215, height=235
            )
            draw_burst_cutscene_frame(cv, self.db.char_by_id["venti"], "弓", 5, frame_idx=14, total_frames=22)

            mon = self.db.normal_monsters[0]
            app.start_battle(mon, is_boss=False)
            self.assertIsInstance(app.battle_session, BattleSession)
            # 確認戰鬥介面不會預先暴露角色三招名稱或倍率提示
            def collect_texts(widget):
                texts = []
                try:
                    t = widget.cget("text")
                    if t:
                        texts.append(t)
                except Exception:
                    pass
                for ch_w in widget.winfo_children():
                    texts.extend(collect_texts(ch_w))
                return texts

            battle_labels = "\n".join(collect_texts(app.center_stage))
            self.assertIn("我方角色即時狀態", battle_labels)
            actor_stats = app.battle_session.party_rt[0].stats
            self.assertNotIn(actor_stats["normal_attack"]["name"], battle_labels)
            self.assertNotIn(actor_stats["skill"]["name"], battle_labels)
            self.assertNotIn(actor_stats["burst"]["name"], battle_labels)

            app.battle_session.party_rt[0].mp = 100
            judge = app.llm.classify_battle_action(
                "釋放元素戰技渦流攻擊！",
                actor_stats,
                mon,
                current_mp=100,
            )
            app._on_ai_move_classified("釋放元素戰技渦流攻擊！", judge)
            self.assertTrue(any("AI 判招" in line for line in app.battle_session.combat_lines))
            logs = app.battle_session.apply_character_action(0, "burst")
            self.assertTrue(any("元素爆發" in line for line in logs))
            app.battle_session.finalize()

            # 驗證七天神像附近感應互動可將受損／耗魔的隊伍回復至滿 HP / MP
            st_0 = compute_character_stats(app.state, app.state.active_party[0])
            app.state.set_character_vitals(
                app.state.active_party[0], 45, 10, st_0["max_hp"], st_0["max_mp"]
            )
            healed = heal_party_at_statue(app.state)
            self.assertEqual(healed[0]["hp_before"], 45)
            self.assertEqual(healed[0]["mp_before"], 10)
            after_hp, after_mp = app.state.get_character_vitals(
                app.state.active_party[0], st_0["max_hp"], st_0["max_mp"]
            )
            self.assertEqual(after_hp, st_0["max_hp"])
            self.assertEqual(after_mp, st_0["max_mp"])

            # 驗證角色靠近七天神像座標時 _find_nearby_entity 可感應到 statue
            statue_ent = next(
                e for e in get_region_entities(app.state, app.state.current_region_id) if e["kind"] == "statue"
            )
            near = app._find_nearby_entity(statue_ent["pos"][0], statue_ent["pos"][1])
            self.assertIsNotNone(near)
            self.assertEqual(near["kind"], "statue")

            # 驗證報紙風結尾介面《提瓦特每日報》、自動存檔與「結算後繼續遊玩」功能
            app.state.set_character_vitals(
                app.state.active_party[0], 0, 5, st_0["max_hp"], st_0["max_mp"]
            )
            with tempfile.TemporaryDirectory() as tmp_end:
                end_paths = app.state.save_outputs(app.llm, Path(tmp_end))
                app._show_ending_screen("旅人於蒙德與楓丹寫下傳奇篇章。", end_paths)
                end_labels = "\n".join(collect_texts(app.main_container))
                self.assertIn("提  瓦  特  每  日  報", end_labels)
                self.assertIn("頭版英雄全身寫真", end_labels)
                self.assertIn("頭版頭條", end_labels)
                self.assertIn("繼續留在提瓦特冒險", end_labels)

            # 驗證自動存檔已在暫存目錄寫入可讀取存檔
            auto_slots = list_save_slots(self.db, saves_dir=app.saves_dir)
            self.assertGreaterEqual(len(auto_slots), 1)

            # 驗證點擊「繼續留在提瓦特冒險」可保留進度、自動復活隊伍並回到新版 D-Pad 探索主舞台
            app._continue_after_ending()
            self.assertEqual(app.current_center_tab, "hub")
            self.assertIsNone(app.battle_session)
            revived_hp, _ = app.state.get_character_vitals(
                app.state.active_party[0], st_0["max_hp"], st_0["max_mp"]
            )
            self.assertEqual(revived_hp, st_0["max_hp"])
            hub_labels = "\n".join(collect_texts(app.center_stage))
            self.assertIn("探索操控盤", hub_labels)
            self.assertIn("✦ E", hub_labels)

            # 驗證派蒙隱藏彩蛋：輸入「我是創作者」解鎖無限金幣並可存讀檔保留
            app.switch_center_tab("paimon")
            app._run_paimon_async("我是創作者")
            self.assertTrue(app.state.infinite_coins)
            self.assertEqual(app.state.format_coins(), "∞")
            self.assertTrue(app.state.spend_coins(500_000))
            self.assertTrue(any("隱藏彩蛋" in line for line in app.paimon_history_lines))
            egg_save = app.state.save_to_slot(slot_name="creator_egg", saves_dir=app.saves_dir)
            egg_loaded = GameState.from_save_dict(
                self.db, json.loads(egg_save.read_text(encoding="utf-8"))
            )
            self.assertTrue(egg_loaded.infinite_coins)
            self.assertEqual(egg_loaded.format_coins(), "∞")
            root.update_idletasks()
        finally:
            tmp_autosave_ctx.cleanup()
            root.destroy()

    def test_companion_bond_chat_and_atk_bonus(self) -> None:
        state = GameState(self.db, rng=random.Random(7), player_name="羈絆旅人")
        cid = "traveler"
        base_atk = compute_character_stats(state, cid)["atk"]
        self.assertEqual(state.get_character_affection(cid), 0)
        self.assertFalse(state.has_bond_atk_bonus(cid))

        # 連聊 3 次：75/100 尚未解鎖
        for _ in range(3):
            aff, unlocked = state.add_character_affection(cid, 25)
            self.assertFalse(unlocked)
        self.assertEqual(aff, 75)
        self.assertEqual(compute_character_stats(state, cid)["atk"], base_atk)

        # 第 4 次聊天達到 100/100：永久解鎖 ATK +10
        aff, unlocked = state.add_character_affection(cid, 25)
        self.assertTrue(unlocked)
        self.assertEqual(aff, 100)
        self.assertTrue(state.has_bond_atk_bonus(cid))
        boosted = compute_character_stats(state, cid)
        self.assertEqual(boosted["bond_atk_bonus"], 10)
        self.assertEqual(boosted["atk"], base_atk + 10)

        # 驗證 AI 角色聊天回覆與存檔保留
        llm = LLMEngine()
        llm.api_key = ""
        res = llm.chat_with_character(
            char_data=self.db.char_by_id[cid],
            player_name=state.player_name,
            user_message="今天冒險辛苦了！",
            affection=aff,
            history=[],
            region_name="蒙德・風起地",
            just_unlocked_bonus=True,
        )
        self.assertTrue(res["reply"])
        state.character_chat_history[cid] = [{"role": "user", "text": "今天冒險辛苦了！"}, {"role": "assistant", "text": res["reply"]}]
        saved_dict = state.to_save_dict()
        loaded = GameState.from_save_dict(self.db, saved_dict)
        self.assertEqual(loaded.get_character_affection(cid), 100)
        self.assertTrue(loaded.has_bond_atk_bonus(cid))
        self.assertEqual(compute_character_stats(loaded, cid)["atk"], base_atk + 10)


if __name__ == "__main__":
    unittest.main()
