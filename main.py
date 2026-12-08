"""
main.py
=======
《提瓦特奇幻冒險 RPG》（Lab 2.2: Your own game）CLI 主程式入口。
支援 `rich` 美化介面與純終端機相容模式，串聯：
- 地圖探索（5 大提瓦特區域）
- 自由對話 NPC（Task 1 -> Task 2）與情報學者 NPC
- 2 人出戰隊伍、7 元素反應、武器/聖遺物 4 件套管理與販售
- 雙卡池抽卡祈願（角色池 / 武器池）
- 回合制怪物與 4 隻順序魔王戰（Task 3 -> Task 2）
- 遊戲結束自動觸發 Task 4《提瓦特冒險回顧報》並匯出至 `outputs/`
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional

from combat_engine import (
    ELEMENT_REACTIONS_CATALOG,
    CombatantRuntime,
    build_paimon_context,
    compute_character_stats,
    heal_party_at_statue,
    resolve_elemental_reaction,
    run_battle,
)
from gacha_system import (
    CONSOLATION_COINS,
    MAX_NPC_REWARD_CHATS_PER_CYCLE,
    NPC_CHAT_REWARD_COINS,
    PULL_HIT_RATE,
    SINGLE_PULL_COST,
    STARTER_COINS,
    TEN_PULL_COST,
    GameDatabase,
    GameState,
)
from llm_engine import LLMEngine

try:
    from rich.console import Console  # type: ignore
    from rich.panel import Panel  # type: ignore
    from rich.table import Table  # type: ignore

    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False
    console = None


def render_bar(current: int, maximum: int, width: int = 16, fill: str = "█", empty: str = "░") -> str:
    if maximum <= 0:
        return empty * width
    ratio = max(0.0, min(1.0, current / maximum))
    filled = int(round(ratio * width))
    return fill * filled + empty * (width - filled)


def print_banner(title: str, body: str, style: str = "cyan") -> None:
    if HAS_RICH and console is not None:
        console.print(Panel(body, title=title, border_style=style))
    else:
        print("=" * 68)
        print(f"【{title}】")
        print(body)
        print("=" * 68)


def prompt_input(msg: str) -> str:
    try:
        return input(msg).strip()
    except (EOFError, KeyboardInterrupt):
        return "0"


def show_status_header(state: GameState, llm: LLMEngine) -> None:
    region = state.db.region_by_id[state.current_region_id]
    next_boss = state.get_next_boss()
    next_boss_str = (
        f"第 {next_boss['order']} 魔王「{next_boss['name']}」"
        if next_boss
        else "全部 4 位魔王已鎮壓！"
    )
    api_status = "OpenAI API 已連線" if llm.is_live_api_ready else "離線敘事模式 (未設金鑰)"

    party_lines = []
    elements = []
    for cid in state.active_party:
        st = compute_character_stats(state, cid)
        elements.append(st["element"])
        cur_hp, cur_mp = state.get_character_vitals(cid, st["max_hp"], st["max_mp"])
        set_str = st["active_4pc_set_name"] or "未湊齊4件套"
        party_lines.append(
            f"  • {st['name']} [{st['element']}/{st['weapon_type']}] "
            f"HP:{cur_hp}/{st['max_hp']} ATK:{st['atk']} MP:{cur_mp}/{st['max_mp']} | "
            f"武器:{st['weapon_name']} | 套裝:{set_str}"
        )

    reaction = resolve_elemental_reaction(elements)
    reaction_str = (
        f"{reaction['name']}（{reaction['desc']}）"
        if reaction
        else "尚未觸發（需編制 2 名不同屬性角色）"
    )

    body = (
        f"📍 當前區域：{region['name']} — {region['subtitle']}\n"
        f"👑 魔王進度：{len(state.defeated_boss_ids)}/4 ｜ 下個目標：{next_boss_str}\n"
        f"🪙 金幣：{state.coins} ｜ 👥 角色：{len(state.owned_characters)}/{len(state.db.characters)} ｜ "
        f"🤖 模型：{llm.model}（{api_status}）\n"
        f"⚔️ 出戰隊伍（{len(state.active_party)}/2）：\n"
        + "\n".join(party_lines)
        + f"\n✨ 元素反應預覽：{reaction_str}"
    )
    print_banner("提瓦特奇幻冒險 RPG — 冒險者面板", body, style="bright_blue")


def handle_switch_region(state: GameState) -> None:
    lines = []
    for idx, reg in enumerate(state.db.regions, start=1):
        here = " ← [目前所在]" if reg["id"] == state.current_region_id else ""
        boss_info = "無魔王"
        if reg["boss_id"]:
            b = state.db.boss_by_id[reg["boss_id"]]
            status = "已擊敗" if b["id"] in state.defeated_boss_ids else f"順序 #{b['order']}"
            boss_info = f"魔王：{b['name']}（{status}）"
        lines.append(f"{idx}. {reg['name']}（{reg['subtitle']}）| {boss_info}{here}")
    print_banner("傳送錨點 — 選擇提瓦特探索區域", "\n".join(lines), style="green")

    choice = prompt_input("請輸入區域編號（輸入 0 返回）：")
    if choice.isdigit():
        idx = int(choice)
        if 1 <= idx <= len(state.db.regions):
            target = state.db.regions[idx - 1]
            state.current_region_id = target["id"]
            state.log_event(f"傳送至區域「{target['name']}」。")
            print_banner(target["name"], target["description"], style="green")


def handle_chat_npc(state: GameState, llm: LLMEngine) -> None:
    region = state.db.region_by_id[state.current_region_id]
    npc = region["chat_npc"]
    rewarded_so_far = state.npc_reward_counts.get(npc["id"], 0)

    print_banner(
        f"聊天型 NPC：{npc['name']}（{npc['title']}）",
        f"{npc['greeting']}\n\n"
        f"💡 提示：自由輸入任何對話內容，Task 1 將生成回應並由 Task 2 提煉進《旅行者見聞錄》。\n"
        f"🪙 本輪可領取對話獎勵：{rewarded_so_far}/{MAX_NPC_REWARD_CHATS_PER_CYCLE} 次（每次 +{NPC_CHAT_REWARD_COINS} 金幣，每場戰鬥勝利後重置）。",
        style="magenta",
    )
    player_msg = prompt_input("你對 NPC 說（直接按 Enter 取消）：")
    if not player_msg:
        return

    party_summary = "、".join(
        f"{state.db.char_by_id[c]['name']}({state.db.char_by_id[c]['element']})"
        for c in state.active_party
    )
    defeated_names = [state.db.boss_by_id[b]["name"] for b in state.defeated_boss_ids]

    print("\n⏳ [Task 1] 正在生成 NPC 對話與世界事件...")
    t1_res = llm.generate_npc_dialogue(
        npc=npc,
        region=region,
        player_message=player_msg,
        party_summary=party_summary,
        defeated_bosses=defeated_names,
        memory_digest_text=state.memory_digest.get("digest_summary", ""),
    )

    print_banner(
        f"{npc['name']} 的回應（{t1_res['mood']}｜{t1_res['mode']}）",
        f"{t1_res['dialogue']}\n\n📜 世界線索：{t1_res['world_event_hook']}",
        style="magenta",
    )

    earned = state.claim_npc_chat_reward(npc["id"])
    state.stats["npc_chats"] += 1
    if earned > 0:
        print(f"🪙 獲得談話謝禮：+{earned} 金幣！（目前共 {state.coins} 金幣）")
        state.log_event(f"與「{npc['name']}」對話，獲得 {earned} 金幣。")
    else:
        print("ℹ️ 已達本輪於該 NPC 領取金幣上限（打贏一場戰鬥後即可重置），仍可隨時暢聊！")
        state.log_event(f"與「{npc['name']}」自由對話。")

    next_boss = state.get_next_boss()
    next_boss_hint = (
        f"第 {next_boss['order']} 魔王「{next_boss['name']}」弱點為 {next_boss['weakness']}"
        if next_boss
        else "全部魔王已討伐完畢"
    )
    print("⏳ [Task 2] 正在消化 Task 1 對話原文，更新《旅行者見聞錄》...")
    state.memory_digest = llm.update_memory_digest(
        current_digest=state.memory_digest,
        source_type="NPC自由對話（來自 Task 1）",
        source_text=t1_res["raw_text"],
        next_boss_hint=next_boss_hint,
    )
    print(f"📖 見聞錄已更新：{state.memory_digest.get('digest_summary', '')}")
    state.save_outputs(llm)


def handle_advisor_npc(state: GameState) -> None:
    region = state.db.region_by_id[state.current_region_id]
    adv = region["advisor_npc"]
    while True:
        print_banner(
            f"輔助型 NPC：{adv['name']}（{adv['title']}）",
            f"{adv['greeting']}\n\n"
            "請選擇要查詢的提瓦特官方檔案：\n"
            "1. 👑 4 隻守護魔王挑戰順序與屬性弱點\n"
            "2. 👾 5 種一般怪物出沒區域與掉落物\n"
            "3. 🏺 5 系列聖遺物四件套效果圖鑑\n"
            "4. ⚡ 7 元素雙人反應與倍率表\n"
            "0. 返回探索選單",
            style="yellow",
        )
        sel = prompt_input("請輸入查詢項目：")
        if sel == "0":
            return
        elif sel == "1":
            lines = []
            for b in state.db.bosses:
                status = "✅ 已擊敗" if b["id"] in state.defeated_boss_ids else "⚔️ 待挑戰"
                wp = state.db.weapon_by_id[b["drop_weapon_id"]]
                reg_name = state.db.region_by_id[b["region_id"]]["name"]
                lines.append(
                    f"第 {b['order']} 順位｜{b['name']} [{b['element']}] ({status})\n"
                    f"   地點：{reg_name}｜HP：{b['hp']}｜ATK：{b['atk']}\n"
                    f"   弱點：{b['weakness']}\n"
                    f"   掉落傳說武器：★{wp['rarity']} {wp['name']}（{wp['weapon_type']} ATK +{wp['atk_bonus']}）"
                )
            print_banner("魔王序列與弱點檔案", "\n\n".join(lines), style="red")
        elif sel == "2":
            lines = []
            for m in state.db.normal_monsters:
                reg_name = state.db.region_by_id[m["region_id"]]["name"]
                lines.append(
                    f"• {m['name']} [{m['element']}]｜出沒：{reg_name}\n"
                    f"  HP：{m['hp']}｜ATK：{m['atk']}｜掉落：{m['coin_reward']} 金幣 + {m['artifact_drops']} 件隨機聖遺物"
                )
            print_banner("一般怪物與刷取掉落表", "\n\n".join(lines), style="green")
        elif sel == "3":
            lines = [
                f"• 【{s['name']}】\n  四件套「{s['four_piece_name']}」：{s['four_piece_desc']}"
                for s in state.db.artifact_sets
            ]
            print_banner("5 系列聖遺物四件套圖鑑", "\n\n".join(lines), style="cyan")
        elif sel == "4":
            lines = [f"• {' + '.join(sorted(e['pair']))} = 【{e['name']}】：{e['desc']}" for e in ELEMENT_REACTIONS_CATALOG]
            lines.append("• 風 + (火/水/雷/冰) = 【擴散】：傷害 ×1.35 並為全隊回復 10 MP。")
            lines.append("• 岩 + (火/水/雷/冰) = 【結晶】：傷害 ×1.20 並產生 25% 減傷晶片護盾。")
            lines.append("• 其餘雙不同元素 = 【元素雙重共鳴】：傷害 ×1.20 並附帶 +15 共鳴傷害。")
            print_banner("雙人元素反應攻略表", "\n".join(lines), style="bright_yellow")


def cli_battle_action_chooser(
    turn_no: int,
    party_rt: List[CombatantRuntime],
    enemy: Dict[str, Any],
    enemy_hp: int,
    llm: Optional[LLMEngine] = None,
) -> List[str]:
    print(f"\n====== 第 {turn_no} 回合（自由輸入攻擊 × AI 自動判招） ======")
    print(f"敵方：{enemy['name']} [{enemy.get('element', '無')}] HP {enemy_hp}/{enemy['hp']} {render_bar(enemy_hp, enemy['hp'])}")
    for p in party_rt:
        st = p.stats
        status = "陣亡" if not p.is_alive else f"HP {p.hp}/{st['max_hp']} | MP {p.mp}/{st['max_mp']}"
        print(f"  {st['name']} [{st['element']}]: {status}")

    active_llm = llm or LLMEngine()
    actions: List[str] = []
    for p in party_rt:
        if not p.is_alive:
            actions.append("dead")
            continue
        print(f"\n輪到【{p.stats['name']}】（HP：{p.hp}/{p.stats['max_hp']}｜MP：{p.mp}/{p.stats['max_mp']}）")

        player_desc = prompt_input("✍️ 請自由輸入攻擊指令或動作描寫（無招式提示，由 AI 自動判斷出招；輸入「撤退」可離戰）：")
        if not player_desc:
            player_desc = "普通揮擊敵人並回復魔力"

        judge = active_llm.classify_battle_action(
            player_input=player_desc,
            char_stats=p.stats,
            enemy=enemy,
            current_mp=p.mp,
        )
        print(f"  🤖 AI 判招（{judge['mode']}）→ 最像【{judge['matched_move_name']}】（{judge['reason']}）")
        if judge.get("mp_fallback_note"):
            print(f"  ⚠️ {judge['mp_fallback_note']}")

        act = judge["executed_action"]
        actions.append(act)
        if act == "flee":
            break
    return actions


def handle_battle_normal(state: GameState, llm: LLMEngine) -> None:
    region = state.db.region_by_id[state.current_region_id]
    monster = state.db.monster_by_id[region["normal_monster_id"]]
    print_banner(
        f"遭遇一般怪物：{monster['name']}",
        f"屬性：{monster['element']}｜HP：{monster['hp']}｜ATK：{monster['atk']}\n"
        f"{monster['description']}\n"
        f"勝利獎勵：{monster['coin_reward']} 金幣 + {monster['artifact_drops']} 件隨機聖遺物",
        style="green",
    )
    confirm = prompt_input("確認進入戰鬥？(Y/n)：").lower()
    if confirm == "n":
        return

    report = run_battle(
        state=state,
        enemy=monster,
        is_boss=False,
        action_chooser=lambda t, prt, e, ehp: cli_battle_action_chooser(t, prt, e, ehp, llm=llm),
        on_turn_log=lambda lines: print("\n".join(lines)),
    )

    if report["victory"]:
        arts = report["rewards"]["artifacts"]
        art_desc = "\n".join(
            f"  • 【{a['set_name']}】{a['slot']}（{a['main_label']} +{a['value']}｜賣價 {a['sell_price']} 金幣）"
            for a in arts
        )
        print_banner(
            "戰鬥勝利！",
            f"擊敗了「{monster['name']}」！（歷時 {report['turns']} 回合，總輸出 {report['total_damage_dealt']}）\n"
            f"🪙 獲得金幣：+{report['rewards']['coins']} 金幣（現有 {state.coins} 金幣）\n"
            f"🏺 獲得聖遺物：\n{art_desc}",
            style="green",
        )
        # 記錄於見聞錄（精簡戰果）
        next_boss = state.get_next_boss()
        next_hint = (
            f"第 {next_boss['order']} 魔王「{next_boss['name']}」弱點為 {next_boss['weakness']}"
            if next_boss
            else "全部魔王已擊敗"
        )
        summary_text = (
            f"於{region['name']}擊敗「{monster['name']}」，歷時 {report['turns']} 回合，"
            f"觸發反應：{', '.join(report['reactions_triggered']) or '無'}，總傷害 {report['total_damage_dealt']}。"
        )
        state.memory_digest = llm.update_memory_digest(
            state.memory_digest, "一般強敵戰果紀錄", summary_text, next_hint
        )
    elif report["fled"]:
        print_banner("戰術撤退", "隊伍安全撤回探索據點，未損失任何金幣或道具。", style="yellow")
    else:
        print_banner("戰鬥失利", "隊伍於野外力竭，七天神像已協助將眾人傳送回安全營地恢復體力。", style="red")

    state.save_outputs(llm)


def handle_battle_boss(state: GameState, llm: LLMEngine) -> bool:
    """回傳 True 表示遊戲已達成通關或玩家選擇結束冒險。"""
    region = state.db.region_by_id[state.current_region_id]
    boss_id = region.get("boss_id")
    if not boss_id:
        print_banner("區域情報", f"「{region['name']}」為學者研究與刷取聖遺物之森，此處無守護魔王駐守。", style="yellow")
        return False

    boss = state.db.boss_by_id[boss_id]
    allowed, reason = state.can_challenge_boss(boss_id)
    if not allowed:
        print_banner("無法挑戰魔王", reason, style="red")
        return False

    drop_wp = state.db.weapon_by_id[boss["drop_weapon_id"]]
    print_banner(
        f"⚠️ 守護魔王戰（第 {boss['order']} 順位）：{boss['name']}",
        f"屬性：{boss['element']}｜HP：{boss['hp']}｜ATK：{boss['atk']}\n"
        f"弱點建議：{boss['weakness']}\n"
        f"推薦戰力：{boss['recommended_power']}\n"
        f"首勝傳說掉落：★{drop_wp['rarity']} {drop_wp['name']}（{drop_wp['weapon_type']} ATK +{drop_wp['atk_bonus']}）\n\n"
        f"{boss['lore']}",
        style="red",
    )
    confirm = prompt_input("確定迎戰守護魔王？(Y/n)：").lower()
    if confirm == "n":
        return False

    report = run_battle(
        state=state,
        enemy=boss,
        is_boss=True,
        action_chooser=lambda t, prt, e, ehp: cli_battle_action_chooser(t, prt, e, ehp, llm=llm),
        on_turn_log=lambda lines: print("\n".join(lines)),
    )

    # Task 3：史詩戰鬥敘事與動態戰況解說員（結合 Task 2 見聞錄 + Python 真實戰報）
    print("\n⏳ [Task 3] 史詩戰鬥解說員正在結合《見聞錄》伏筆與戰況數據生成敘事...")
    t3_res = llm.narrate_epic_battle(report, state.memory_digest)
    state.battle_narratives.append(t3_res["short_chronicle"])
    print_banner(
        f"📜 史詩戰況實錄（Task 3｜{t3_res['mode']}）",
        f"{t3_res['narration']}\n\n🔖 戰報摘要：{t3_res['short_chronicle']}",
        style="bright_yellow",
    )

    # Task 2：將魔王戰果再提煉進見聞錄
    next_boss = state.get_next_boss()
    next_hint = (
        f"下一位魔王為第 {next_boss['order']} 順位「{next_boss['name']}」，弱點：{next_boss['weakness']}"
        if next_boss
        else "提瓦特四位守護魔王已全數討伐！"
    )
    print("⏳ [Task 2] 正在將本場魔王戰紀錄提煉進《旅行者見聞錄》...")
    state.memory_digest = llm.update_memory_digest(
        current_digest=state.memory_digest,
        source_type="魔王級戰鬥紀錄",
        source_text=t3_res["short_chronicle"],
        next_boss_hint=next_hint,
    )

    if report["victory"]:
        wp = report["rewards"]["boss_weapon"]
        print_banner(
            f"🏆 魔王討伐成功！獲得 +{report['rewards']['coins']} 金幣與傳說武器「{wp['name']}」",
            f"★{wp['rarity']}【{wp['weapon_type']}】{wp['name']}（ATK +{wp['atk_bonus']}）已自動放入武器背包！\n"
            f"🪙 獲得金幣：+{report['rewards']['coins']} 金幣（現有 {state.coins} 金幣）\n"
            f"目前通關進度：{len(state.defeated_boss_ids)}/{len(state.db.bosses)} 位魔王。",
            style="bright_green",
        )
        # 檢查是否全部 4 隻魔王都已擊敗！
        if len(state.defeated_boss_ids) >= len(state.db.bosses):
            state.ending_status = "全魔王討伐通關・提瓦特傳奇達成"
            trigger_game_ending(state, llm)
            cont = prompt_input("\n✨ 恭喜通關！輸入 C 繼續留在提瓦特自由冒險（已自動存檔），或直接按 Enter 結束離開：").lower()
            if cont == "c":
                state.ending_status = "通關後自由探索中"
                state.auto_save(llm_engine=llm)
                return False
            return True
    elif not report["fled"]:
        ans = prompt_input("\n💀 隊伍於魔王戰全軍覆沒！輸入 Y 結束冒險並產生結算回顧報，或按 Enter 回營地重整：").lower()
        if ans == "y":
            state.ending_status = f"挑戰「{boss['name']}」時力竭陣亡"
            trigger_game_ending(state, llm)
            cont = prompt_input("\n✨ 若想繼續留在提瓦特冒險請輸入 C（將自動存檔），或按 Enter 離開：").lower()
            if cont == "c":
                state.ending_status = "冒險進行中"
                state.auto_save(llm_engine=llm)
                return False
            return True

    state.save_outputs(llm)
    state.auto_save(llm_engine=llm)
    return False


def handle_gacha(state: GameState, llm: LLMEngine) -> None:
    while True:
        hit_pct = int(round(PULL_HIT_RATE * 100))
        miss_pct = 100 - hit_pct
        print_banner(
            "✨ 星輝祈願系統",
            f"目前持有金幣：{state.coins} ｜ 已收集角色：{len(state.owned_characters)}/{len(state.db.characters)}\n"
            f"抽卡規則：單抽 {SINGLE_PULL_COST} 金幣 / 十連 {TEN_PULL_COST} 金幣｜機率 {hit_pct}% 中大獎，{miss_pct}% 贈 {CONSOLATION_COINS} 金幣安慰獎。\n"
            f"• 角色活動池：絕不抽到重複角色；若 {len(state.db.characters)} 位全滿則自動退還金幣。\n"
            "• 武器鑄造池：可抽出三星 / 四星 / 五星強力武器。\n\n"
            "1. 角色活動祈願池 — 單抽（5 金幣）\n"
            "2. 角色活動祈願池 — 十連抽（50 金幣）\n"
            "3. 武器鑄造祈願池 — 單抽（5 金幣）\n"
            "4. 武器鑄造祈願池 — 十連抽（50 金幣）\n"
            "0. 返回主選單",
            style="bright_magenta",
        )
        choice = prompt_input("請選擇祈願項目：")
        if choice == "0":
            return
        elif choice == "1":
            res = state.pull_character_banner(1)
        elif choice == "2":
            res = state.pull_character_banner(10)
        elif choice == "3":
            res = state.pull_weapon_banner(1)
        elif choice == "4":
            res = state.pull_weapon_banner(10)
        else:
            continue

        if not res.get("ok"):
            print_banner("祈願失敗", res.get("message", "無法進行祈願"), style="red")
            continue

        lines = [f"第 {r['pull_no']:02d} 抽：{r['label']}" for r in res["results"]]
        lines.append(f"\n剩餘金幣：{state.coins} 金幣")
        print_banner(f"{res['banner']} 結果", "\n".join(lines), style="yellow")
        state.save_outputs(llm)


def handle_party_and_gear(state: GameState, llm: LLMEngine) -> None:
    while True:
        print_banner(
            "🎒 隊伍編制・武器・聖遺物管理",
            "1. 切換 2 人出戰隊伍（觸發雙人元素反應）\n"
            f"2. 查看角色詳細面板與 {len(state.db.characters)} 位角色圖鑑\n"
            "3. 裝備武器（嚴格限定對應武器類型）\n"
            "4. 穿戴 / 卸下聖遺物（湊齊同系列 4 件啟動套裝效果）\n"
            "5. 販售多餘聖遺物換取金幣（每件 1~2 金幣）\n"
            "0. 返回主選單",
            style="cyan",
        )
        sel = prompt_input("請選擇管理項目：")
        if sel == "0":
            return
        elif sel == "1":
            lines = []
            for idx, cid in enumerate(state.owned_characters, start=1):
                c = state.db.char_by_id[cid]
                in_party = " [出戰中]" if cid in state.active_party else ""
                lines.append(f"{idx}. {c['name']}（{c['element']}｜{c['weapon_type']}｜HP {c['hp']} ATK {c['atk']}）{in_party}")
            print_banner("已擁有角色清單", "\n".join(lines), style="cyan")
            raw = prompt_input("請輸入 1~2 個角色編號（以空白或逗號分隔，例如 `1 2`）：")
            tokens = [t.strip() for t in raw.replace(",", " ").split() if t.strip().isdigit()]
            picked_ids = []
            for t in tokens:
                idx = int(t)
                if 1 <= idx <= len(state.owned_characters):
                    picked_ids.append(state.owned_characters[idx - 1])
            if picked_ids:
                ok, msg = state.set_active_party(picked_ids)
                print_banner("隊伍調整", msg, style="green" if ok else "red")
                state.save_outputs(llm)
        elif sel == "2":
            lines = []
            for cid in state.owned_characters:
                st = compute_character_stats(state, cid)
                c_raw = state.db.char_by_id[cid]
                story = c_raw.get("story", {})
                bu = st["burst"]
                lines.append(
                    f"【{st['name']}】{st['element']} / {st['weapon_type']} | "
                    f"所屬：{story.get('affiliation', '提瓦特')} | 命之座：{story.get('constellation', '未知')}\n"
                    f"  總 HP:{st['max_hp']} 總 ATK:{st['atk']} 總 MP:{st['max_mp']} | "
                    f"武器:{st['weapon_name']} | 4件套:{st['active_4pc_set_name'] or '無'}\n"
                    f"  簡介：{story.get('overview', c_raw.get('title', ''))}\n"
                    f"  招式：\n"
                    f"    • 普攻「{st['normal_attack']['name']}」（0 MP，+{st['normal_attack']['mp_gain']} MP，{st['normal_attack']['multiplier']}x）\n"
                    f"    • 戰技「{st['skill']['name']}」（{st['skill']['mp_cost']} MP，{st['skill']['multiplier']}x）\n"
                    f"    • 大招「{bu['name']}」（{bu['mp_cost']} MP，{bu['multiplier']}x）{bu.get('quote', '')}"
                )
            unowned = [c["name"] for c in state.db.characters if c["id"] not in state.owned_characters]
            lines.append(f"\n尚未解鎖角色（{len(unowned)} 位）：{', '.join(unowned) or '已全數解鎖！'}")
            print_banner("角色面板與全角色圖鑑", "\n".join(lines), style="blue")
        elif sel == "3":
            for idx, cid in enumerate(state.owned_characters, start=1):
                c = state.db.char_by_id[cid]
                print(f"  {idx}. {c['name']}（限定：{c['weapon_type']}）")
            c_idx = prompt_input("請選擇要更換武器的角色編號（0 取消）：")
            if not c_idx.isdigit() or not (1 <= int(c_idx) <= len(state.owned_characters)):
                continue
            target_cid = state.owned_characters[int(c_idx) - 1]
            target_char = state.db.char_by_id[target_cid]

            wp_list = list(state.weapon_inventory.values())
            print(f"\n武器背包（角色「{target_char['name']}」限定【{target_char['weapon_type']}】）：")
            for idx, inst in enumerate(wp_list, start=1):
                w = state.db.weapon_by_id[inst["weapon_id"]]
                owner = state.get_weapon_owner(inst["uid"])
                owner_tag = f" [裝備中: {state.db.char_by_id[owner]['name']}]" if owner else ""
                match_tag = "✅" if w["weapon_type"] == target_char["weapon_type"] else "❌"
                print(f"  {idx}. {match_tag} ★{w['rarity']} {w['name']}（{w['weapon_type']}｜ATK +{w['atk_bonus']}）{owner_tag}")
            w_idx = prompt_input("請選擇武器編號（0 取消）：")
            if w_idx.isdigit() and 1 <= int(w_idx) <= len(wp_list):
                ok, msg = state.equip_weapon(target_cid, wp_list[int(w_idx) - 1]["uid"])
                print_banner("武器裝備結果", msg, style="green" if ok else "red")
                state.save_outputs(llm)
        elif sel == "4":
            for idx, cid in enumerate(state.owned_characters, start=1):
                c = state.db.char_by_id[cid]
                eq_cnt = len(state.equipped_artifacts.get(cid, {}))
                print(f"  {idx}. {c['name']}（已穿戴 {eq_cnt}/5 件聖遺物）")
            c_idx = prompt_input("請選擇角色編號（0 取消）：")
            if not c_idx.isdigit() or not (1 <= int(c_idx) <= len(state.owned_characters)):
                continue
            target_cid = state.owned_characters[int(c_idx) - 1]
            st = compute_character_stats(state, target_cid)
            print(f"\n「{st['name']}」目前聖遺物配置（4 件套：{st['active_4pc_set_name'] or '無'}）：")
            for s_idx, slot in enumerate(state.db.artifact_slots, start=1):
                uid = state.equipped_artifacts.get(target_cid, {}).get(slot)
                if uid and uid in state.artifact_inventory:
                    a = state.artifact_inventory[uid]
                    print(f"  {s_idx}. [{slot}] {a['set_name']}（{a['main_label']} +{a['value']}）")
                else:
                    print(f"  {s_idx}. [{slot}] （空）")

            act = prompt_input("\n輸入 E 穿戴背包聖遺物、U 卸下部位聖遺物，或 Enter 返回：").lower()
            if act == "u":
                s_idx = prompt_input("請輸入要卸下的部位編號 (1-5)：")
                if s_idx.isdigit() and 1 <= int(s_idx) <= 5:
                    ok, msg = state.unequip_artifact(target_cid, state.db.artifact_slots[int(s_idx) - 1])
                    print_banner("卸下結果", msg, style="green" if ok else "red")
                    state.save_outputs(llm)
            elif act == "e":
                all_arts = list(state.artifact_inventory.values())
                if not all_arts:
                    print("背包目前沒有聖遺物，請先挑戰一般怪物獲取！")
                    continue
                for idx, a in enumerate(all_arts, start=1):
                    owner = state.get_artifact_owner(a["uid"])
                    owner_tag = f" [裝備中: {state.db.char_by_id[owner]['name']}]" if owner else ""
                    print(
                        f"  {idx}. [{a['slot']}] {a['set_name']}（{a['main_label']} +{a['value']}）{owner_tag}"
                    )
                a_idx = prompt_input("請選擇要穿戴的聖遺物編號（0 取消）：")
                if a_idx.isdigit() and 1 <= int(a_idx) <= len(all_arts):
                    ok, msg = state.equip_artifact(target_cid, all_arts[int(a_idx) - 1]["uid"])
                    print_banner("穿戴結果", msg, style="green" if ok else "red")
                    state.save_outputs(llm)
        elif sel == "5":
            unequipped = state.get_unequipped_artifacts()
            if not unequipped:
                print_banner("販售聖遺物", "目前沒有未裝備的聖遺物可販售。", style="yellow")
                continue
            for idx, a in enumerate(unequipped, start=1):
                print(f"  {idx}. [{a['slot']}] {a['set_name']}（{a['main_label']} +{a['value']}）→ 賣價 {a['sell_price']} 金幣")
            cmd = prompt_input("輸入編號單獨販售，或輸入 ALL 一鍵賣出全部未裝備聖遺物（0 取消）：").lower()
            if cmd == "all":
                cnt, total = state.sell_all_unequipped_artifacts()
                print_banner("一鍵販售完成", f"共售出 {cnt} 件聖遺物，獲得 {total} 金幣！（現有 {state.coins} 金幣）", style="green")
                state.save_outputs(llm)
            elif cmd.isdigit() and 1 <= int(cmd) <= len(unequipped):
                ok, msg, _ = state.sell_artifact(unequipped[int(cmd) - 1]["uid"])
                print_banner("販售結果", msg, style="green" if ok else "red")
                state.save_outputs(llm)


def handle_view_digest(state: GameState, llm: LLMEngine) -> None:
    d = state.memory_digest
    body = (
        f"📝 總覽摘要：{d.get('digest_summary', '尚無')}\n\n"
        f"🗣️ NPC 對旅人的印象：\n"
        + ("\n".join(f"  • {x}" for x in d.get("npc_impressions", [])) or "  （尚無）")
        + "\n\n🔍 魔王弱點與戰術線索：\n"
        + ("\n".join(f"  • {x}" for x in d.get("boss_hints", [])) or "  （尚無）")
        + "\n\n🌍 世界傳聞與戰績里程碑：\n"
        + ("\n".join(f"  • {x}" for x in d.get("world_rumors", [])) or "  （尚無）")
        + f"\n\n📊 累計 LLM 任務呼叫次數：{len(llm.task_logs)}｜"
        f"Token 總計：{llm.total_prompt_tokens + llm.total_completion_tokens}"
    )
    print_banner("《旅行者見聞錄（Memory Digest）》（Task 2 輸出）", body, style="bright_cyan")


def trigger_game_ending(state: GameState, llm: LLMEngine) -> None:
    print("\n⏳ [Task 4] 吟遊詩人正在彙整《旅行者見聞錄》、史詩戰報與最終隊伍狀態，撰寫結算回顧報...")
    summary = state.build_export_summary()
    review = llm.generate_adventure_review(
        ending_status=state.ending_status,
        memory_digest=state.memory_digest,
        battle_narratives=state.battle_narratives,
        final_summary=summary,
    )
    state.final_review = review
    state.auto_save(llm_engine=llm)
    state_path, log_md_path, log_txt_path = state.save_outputs(llm)

    print_banner("📰 《提瓦特冒險回顧報（Enjoyable Review）》（Task 4 輸出）", review, style="bright_yellow")
    print_banner(
        "💾 冒險檔案已自動儲存至 outputs/",
        f"1. 最終遊戲狀態：{state_path}\n"
        f"2. 遊玩與 LLM 四任務鏈完整紀錄（Markdown）：{log_md_path}\n"
        f"3. 遊玩與 LLM 四任務鏈完整紀錄（TXT）：{log_txt_path}",
        style="green",
    )


def handle_paimon_coach(state: GameState, llm: LLMEngine) -> None:
    print_banner(
        "✨ 隨行夥伴：派蒙（戰力診斷與變強提示）",
        "「欸嘿！不管你是打不過魔王、想抽新夥伴還是不知道聖遺物怎麼搭，都可以問派蒙喔！」",
        style="bright_magenta",
    )
    question = prompt_input("你想問派蒙什麼（直接按 Enter 改問預設『我現在怎麼變更強？』）：")
    if not question:
        question = "以我目前的隊伍、武器與聖遺物狀況，現在最優先應該做什麼才能變更強？"
    ctx = build_paimon_context(state)
    res = llm.ask_paimon_coach(question, ctx)
    print_banner(f"派蒙的建議（{res['mode']}）", res["answer"], style="bright_yellow")
    state.save_outputs(llm)


def handle_codex(state: GameState) -> None:
    char_lines = []
    for ch in state.db.characters:
        unlocked = ch["id"] in state.owned_characters
        tag = "🔆 [已獲得]" if unlocked else "🌑 [未獲得]"
        char_lines.append(f"  {tag} {ch['name']}（{ch['element']}｜{ch['weapon_type']}｜★{ch['rarity']}）")
    wp_lines = []
    for wp in state.db.all_weapons:
        unlocked = wp["id"] in state.discovered_weapon_ids
        tag = "🔆 [已獲得]" if unlocked else "🌑 [未獲得]"
        wp_lines.append(f"  {tag} ★{wp['rarity']} {wp['name']}（{wp['weapon_type']}｜ATK +{wp['atk_bonus']}）")
    print_banner(
        f"📖 提瓦特萬象圖鑑（角色 {len(state.owned_characters)}/{len(state.db.characters)}｜武器 {len(state.discovered_weapon_ids)}/{len(state.db.all_weapons)}）",
        "【角色收集狀況】\n" + "\n".join(char_lines) + "\n\n【武器收集狀況】\n" + "\n".join(wp_lines),
        style="cyan",
    )


def main() -> None:
    if "--cli" not in sys.argv:
        try:
            from gui_app import run_gui

            run_gui()
            return
        except Exception as exc:
            print(f"⚠️ 無法啟動圖形視窗模式（{exc}），自動切換為終端機 CLI 模式。\n")

    run_cli()


def run_cli() -> None:
    db = GameDatabase()
    state = GameState(db)
    llm = LLMEngine()

    print_banner(
        "🌟 歡迎來到《提瓦特奇幻冒險 RPG》（Lab 2.2）",
        f"你作為異界降臨的「旅行者」，攜帶著四把基礎一星武器與新手禮包 {STARTER_COINS} 枚金幣踏上蒙德風起地。\n"
        "目標：與各國 NPC 交流、刷取聖遺物四件套、祈願招募強力夥伴與武器，\n"
        "依序擊敗鎮守提瓦特的四位守護魔王！\n\n"
        "🧠 本作內建四階段串聯 LLM 架構（Task 1 對話 -> Task 2 見聞提煉 -> Task 3 戰鬥敘事 -> Task 4 結算回顧）。",
        style="bright_yellow",
    )

    while True:
        show_status_header(state, llm)
        print(
            "\n請選擇行動：\n"
            "  1. 🗺️  切換提瓦特探索區域（5 大區域）\n"
            "  2. 💬  與「聊天型 NPC」自由對話（Task 1 → Task 2｜可獲金幣）\n"
            "  3. 📚  請教「輔助型 NPC」查閱情報圖鑑（魔王/怪物/聖遺物/元素反應）\n"
            "  4. ⚔️  挑戰本區域「一般怪物」（+20 金幣 & 2 件聖遺物）\n"
            "  5. 👑  挑戰本區域「守護魔王（Boss）」（Task 3 史詩敘事 & 傳說武器）\n"
            "  6. ✨  星輝祈願抽卡（角色活動池 / 武器鑄造池）\n"
            "  7. 🎒  隊伍編制・武器・聖遺物穿脫與販售\n"
            "  8. 📖  檢視《旅行者見聞錄》與 LLM 任務紀錄\n"
            "  9. ✨  詢問「派蒙嚮導」如何在遊戲中變更強\n"
            " 10. 🗂️  檢視角色與武器圖鑑（已獲得亮起 / 未獲得暗化）\n"
            " 11. 💾  手動儲存目前遊戲進度至 saves/\n"
            " 12. 🗿  參拜本區域「七天神像」（回復全隊 HP 與 MP）\n"
            "  0. 🏁  結束冒險並產生《提瓦特冒險回顧報》（Task 4 & 存檔）\n"
        )
        choice = prompt_input("請輸入選項編號：")

        if choice == "1":
            handle_switch_region(state)
        elif choice == "2":
            handle_chat_npc(state, llm)
        elif choice == "3":
            handle_advisor_npc(state)
        elif choice == "4":
            handle_battle_normal(state, llm)
        elif choice == "5":
            ended = handle_battle_boss(state, llm)
            if ended:
                break
        elif choice == "6":
            handle_gacha(state, llm)
        elif choice == "7":
            handle_party_and_gear(state, llm)
        elif choice == "8":
            handle_view_digest(state, llm)
        elif choice == "9":
            handle_paimon_coach(state, llm)
        elif choice == "10":
            handle_codex(state)
        elif choice == "11":
            p = state.save_to_slot(llm_engine=llm)
            print_banner("💾 存檔完成", f"進度已儲存至：{p}", style="green")
        elif choice == "12":
            healed = heal_party_at_statue(state)
            lines = [
                f"• {r['name']}：HP {r['hp_before']}→{r['max_hp']}（+{r['hp_gain']}）｜MP {r['mp_before']}→{r['max_mp']}（+{r['mp_gain']}）"
                for r in healed
            ]
            print_banner("🗿 七天神像的恩澤", "全隊 HP 與 MP 已回復至 100%！\n" + "\n".join(lines), style="green")
            state.save_outputs(llm)
            state.auto_save(llm_engine=llm)
        elif choice == "0":
            state.ending_status = "旅人主動休整・提瓦特中場回顧"
            trigger_game_ending(state, llm)
            cont = prompt_input("\n✨ 若想繼續留在提瓦特冒險請輸入 C（已自動存檔），或按 Enter 結束離開：").lower()
            if cont == "c":
                state.ending_status = "冒險進行中"
                state.auto_save(llm_engine=llm)
                continue
            break
        else:
            print("⚠️ 無效的選項，請重新輸入。")


if __name__ == "__main__":
    main()
