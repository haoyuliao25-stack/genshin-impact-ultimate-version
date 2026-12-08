"""
combat_engine.py
================
回合制戰鬥引擎：
- 嚴格計算角色基礎數值 + 武器攻擊加成 + 5 部位聖遺物詞條 + 4 件套裝共鳴效果
- 實作提瓦特 7 元素雙人組合反應（蒸發、融化、超載、綻放、凍結、感電、激化、燃燒、擴散、結晶等）
- 支援普通怪物（掉落 3 金幣 + 2 件隨機聖遺物）與 4 位順序守護魔王（掉落專屬傳說武器）
- 提供 `BattleSession` 供 CLI（`run_battle`）與 GUI 視窗版共用同一套精確數值邏輯
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from gacha_system import GameState


ELEMENT_REACTIONS_CATALOG: List[Dict[str, Any]] = [
    {
        "pair": frozenset({"火", "水"}),
        "name": "蒸發",
        "dmg_mult": 1.50,
        "flat_bonus": 0,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "水火交融引發劇烈水霧爆裂，本次傷害 ×1.50 倍。",
    },
    {
        "pair": frozenset({"火", "冰"}),
        "name": "融化",
        "dmg_mult": 1.60,
        "flat_bonus": 0,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "熾焰瞬間消融堅冰，本次傷害 ×1.60 倍。",
    },
    {
        "pair": frozenset({"火", "雷"}),
        "name": "超載",
        "dmg_mult": 1.15,
        "flat_bonus": 45,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "雷火劇烈震爆，傷害 ×1.15 並額外附帶 +45 固定爆破傷害。",
    },
    {
        "pair": frozenset({"水", "草"}),
        "name": "綻放",
        "dmg_mult": 1.15,
        "flat_bonus": 40,
        "heal_bonus": 18,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "生成草原核迸發，傷害 ×1.15、額外 +40 固定傷害，並回復隊伍 18 HP。",
    },
    {
        "pair": frozenset({"水", "冰"}),
        "name": "凍結",
        "dmg_mult": 1.25,
        "flat_bonus": 0,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.35,
        "shield_bonus": 0.0,
        "desc": "冰水凝結為霜鎖，傷害 ×1.25 且有 35% 機率凍結敵人使其跳過反擊！",
    },
    {
        "pair": frozenset({"水", "雷"}),
        "name": "感電",
        "dmg_mult": 1.30,
        "flat_bonus": 28,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "高壓電弧沿水花竄流，傷害 ×1.30 並追加 +28 固定雷擊傷害。",
    },
    {
        "pair": frozenset({"雷", "草"}),
        "name": "激化",
        "dmg_mult": 1.45,
        "flat_bonus": 0,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "草木與雷光深度共鳴，本次傷害 ×1.45 倍。",
    },
    {
        "pair": frozenset({"火", "草"}),
        "name": "燃燒",
        "dmg_mult": 1.25,
        "flat_bonus": 35,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "烈火引燃草藤持續炙烤，傷害 ×1.25 並附加 +35 固定灼燒傷害。",
    },
]


def resolve_elemental_reaction(party_elements: List[str]) -> Optional[Dict[str, Any]]:
    """當隊伍中有 2 名不同屬性角色時，判定觸發的元素反應。"""
    unique = list(dict.fromkeys(party_elements))
    if len(unique) < 2:
        return None
    pair = frozenset(unique[:2])

    for entry in ELEMENT_REACTIONS_CATALOG:
        if entry["pair"] == pair:
            return dict(entry)

    if "風" in pair and any(e in pair for e in ("火", "水", "雷", "冰")):
        return {
            "pair": pair,
            "name": "擴散",
            "dmg_mult": 1.35,
            "flat_bonus": 0,
            "heal_bonus": 0,
            "mp_restore": 10,
            "freeze_chance": 0.0,
            "shield_bonus": 0.0,
            "desc": "風暴捲動元素擴散，傷害 ×1.35 並為全隊回復 10 MP。",
        }

    if "岩" in pair and any(e in pair for e in ("火", "水", "雷", "冰")):
        return {
            "pair": pair,
            "name": "結晶",
            "dmg_mult": 1.20,
            "flat_bonus": 0,
            "heal_bonus": 0,
            "mp_restore": 0,
            "freeze_chance": 0.0,
            "shield_bonus": 0.25,
            "desc": "生成元素晶片護盾，傷害 ×1.20 並使下次受到傷害減少 25%。",
        }

    return {
        "pair": pair,
        "name": "元素雙重共鳴",
        "dmg_mult": 1.20,
        "flat_bonus": 15,
        "heal_bonus": 0,
        "mp_restore": 0,
        "freeze_chance": 0.0,
        "shield_bonus": 0.0,
        "desc": "雙屬性相互交輝，傷害 ×1.20 並附帶 +15 共鳴傷害。",
    }


def compute_character_stats(state: GameState, char_id: str) -> Dict[str, Any]:
    """精確計算單一角色含武器、聖遺物單件主詞條與 4 件套加成的總面板。"""
    base = state.db.char_by_id[char_id]
    hp = int(base["hp"])
    atk = int(base["atk"])
    max_mp = int(base["max_mp"])

    weapon_name = "空手"
    weapon_atk = 0
    wp_uid = state.equipped_weapons.get(char_id)
    if wp_uid and wp_uid in state.weapon_inventory:
        wp_id = state.weapon_inventory[wp_uid]["weapon_id"]
        wp_data = state.db.weapon_by_id[wp_id]
        weapon_name = f"★{wp_data['rarity']} {wp_data['name']}"
        weapon_atk = int(wp_data["atk_bonus"])
        atk += weapon_atk

    set_counts: Dict[str, int] = {}
    art_hp = 0
    art_atk = 0
    art_mp = 0

    for uid in state.equipped_artifacts.get(char_id, {}).values():
        art = state.artifact_inventory.get(uid)
        if not art:
            continue
        set_counts[art["set_id"]] = set_counts.get(art["set_id"], 0) + 1
        if art["main_stat"] == "HP":
            art_hp += int(art["value"])
        elif art["main_stat"] == "ATK":
            art_atk += int(art["value"])
        elif art["main_stat"] == "MAX_MP":
            art_mp += int(art["value"])

    hp += art_hp
    atk += art_atk
    max_mp += art_mp

    # 角色好感度羈絆覺醒加成（達到 100 好感度永久 ATK +10）
    bond_atk_bonus = 10 if state.has_bond_atk_bonus(char_id) else 0
    atk += bond_atk_bonus

    active_set = None
    bonuses = {
        "atk_pct": 0.0,
        "normal_dmg_pct": 0.0,
        "skill_dmg_pct": 0.0,
        "reaction_dmg_pct": 0.0,
        "max_mp_flat": 0,
        "mp_regen_per_turn": 0,
        "crit_rate_pct": 0.05,
        "dmg_reduction_pct": 0.0,
    }

    for set_id, cnt in set_counts.items():
        if cnt >= 4:
            set_data = state.db.artifact_set_by_id[set_id]
            active_set = set_data
            b = set_data["bonuses"]
            bonuses["atk_pct"] += float(b.get("atk_pct", 0.0))
            bonuses["normal_dmg_pct"] += float(b.get("normal_dmg_pct", 0.0))
            bonuses["skill_dmg_pct"] += float(b.get("skill_dmg_pct", 0.0))
            bonuses["reaction_dmg_pct"] += float(b.get("reaction_dmg_pct", 0.0))
            bonuses["max_mp_flat"] += int(b.get("max_mp_flat", 0))
            bonuses["mp_regen_per_turn"] += int(b.get("mp_regen_per_turn", 0))
            bonuses["crit_rate_pct"] += float(b.get("crit_rate_pct", 0.0))
            bonuses["dmg_reduction_pct"] += float(b.get("dmg_reduction_pct", 0.0))
            break

    total_atk = int(round(atk * (1.0 + bonuses["atk_pct"])))
    total_max_mp = max_mp + bonuses["max_mp_flat"]

    return {
        "char_id": char_id,
        "name": base["name"],
        "element": base["element"],
        "weapon_type": base["weapon_type"],
        "weapon_name": weapon_name,
        "weapon_atk": weapon_atk,
        "bond_atk_bonus": bond_atk_bonus,
        "max_hp": hp,
        "atk": total_atk,
        "max_mp": total_max_mp,
        "normal_attack": base["normal_attack"],
        "skill": base["skill"],
        "burst": base["burst"],
        "active_4pc_set_name": active_set["name"] if active_set else None,
        "active_4pc_desc": active_set["four_piece_desc"] if active_set else None,
        "bonuses": bonuses,
        "set_counts": set_counts,
    }


def build_paimon_context(state: GameState) -> Dict[str, Any]:
    """組裝派蒙嚮導所需的玩家即時戰力與目標魔王摘要。"""
    party_details = []
    elements = []
    for cid in state.active_party:
        st = compute_character_stats(state, cid)
        elements.append(st["element"])
        party_details.append(
            {
                "name": st["name"],
                "element": st["element"],
                "weapon_type": st["weapon_type"],
                "equipped_weapon": st["weapon_name"],
                "atk": st["atk"],
                "max_hp": st["max_hp"],
                "active_4pc_set": st["active_4pc_set_name"] or "無",
            }
        )
    rx = resolve_elemental_reaction(elements)
    next_boss = state.get_next_boss()
    return {
        "current_region": state.db.region_by_id[state.current_region_id]["name"],
        "coins": state.coins,
        "owned_characters": [
            f"{state.db.char_by_id[c]['name']}({state.db.char_by_id[c]['element']})"
            for c in state.owned_characters
        ],
        "party_details": party_details,
        "active_reaction": f"{rx['name']}：{rx['desc']}" if rx else None,
        "artifacts_in_bag": len(state.artifact_inventory),
        "defeated_bosses_count": len(state.defeated_boss_ids),
        "next_boss": (
            {
                "order": next_boss["order"],
                "name": next_boss["name"],
                "element": next_boss["element"],
                "weakness": next_boss["weakness"],
                "recommended_power": next_boss["recommended_power"],
            }
            if next_boss
            else None
        ),
        "memory_digest_summary": state.memory_digest.get("digest_summary", ""),
    }


def heal_party_at_statue(state: GameState) -> List[Dict[str, Any]]:
    """與地圖上的七天神像互動：回復出戰隊伍及所有已擁有角色的 HP 與 MP 至全滿。"""
    healed_rows: List[Dict[str, Any]] = []
    for cid in state.active_party:
        st = compute_character_stats(state, cid)
        hp_before, mp_before = state.get_character_vitals(cid, st["max_hp"], st["max_mp"])
        healed_rows.append(
            {
                "char_id": cid,
                "name": st["name"],
                "hp_before": hp_before,
                "max_hp": st["max_hp"],
                "hp_gain": max(0, st["max_hp"] - hp_before),
                "mp_before": mp_before,
                "max_mp": st["max_mp"],
                "mp_gain": max(0, st["max_mp"] - mp_before),
            }
        )
    state.restore_all_vitals()
    reg_name = state.db.region_by_id[state.current_region_id]["name"]
    state.log_event(f"在「{reg_name}」參拜七天神像，全隊 HP 與 MP 已完全回復！")
    return healed_rows


@dataclass
class CombatantRuntime:
    stats: Dict[str, Any]
    hp: int
    mp: int

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    def heal(self, amount: int) -> int:
        if not self.is_alive or amount <= 0:
            return 0
        before = self.hp
        self.hp = min(self.stats["max_hp"], self.hp + amount)
        return self.hp - before


class BattleSession:
    """逐步狀態機式的回合制戰鬥控制器，供 CLI 與 GUI 共用同一套運算規則。"""

    def __init__(
        self,
        state: GameState,
        enemy: Dict[str, Any],
        is_boss: bool,
        rng: Optional[random.Random] = None,
    ) -> None:
        self.state = state
        self.enemy = enemy
        self.is_boss = is_boss
        self.rng = rng or state.rng

        self.party_rt: List[CombatantRuntime] = []
        for cid in state.active_party:
            st = compute_character_stats(state, cid)
            cur_hp, cur_mp = state.get_character_vitals(cid, st["max_hp"], st["max_mp"])
            self.party_rt.append(
                CombatantRuntime(stats=st, hp=cur_hp, mp=cur_mp)
            )

        self.reaction = resolve_elemental_reaction(
            [p.stats["element"] for p in self.party_rt]
        )
        self.team_reaction_bonus_pct = max(
            (p.stats["bonuses"]["reaction_dmg_pct"] for p in self.party_rt), default=0.0
        )
        self.enemy_hp = int(enemy["hp"])
        self.enemy_max_hp = int(enemy["hp"])
        self.enemy_atk = int(enemy["atk"])
        self.weakness_elements = set(enemy.get("weakness_elements", []))

        self.turn_no = 0
        self.total_damage_dealt = 0
        self.total_damage_taken = 0
        self.reactions_triggered: List[str] = []
        self.skills_used: List[str] = []
        self.active_sets = [
            f"{p.stats['name']}:{p.stats['active_4pc_set_name']}"
            for p in self.party_rt
            if p.stats["active_4pc_set_name"]
        ]
        self.combat_lines: List[str] = []
        self.team_shield_ratio = 0.0
        self.enemy_frozen = False
        self.fled = False
        self.finished = False
        self._final_report: Optional[Dict[str, Any]] = None

    @property
    def is_over(self) -> bool:
        return (
            self.fled
            or self.enemy_hp <= 0
            or not any(p.is_alive for p in self.party_rt)
            or self.turn_no >= 40
        )

    def start_turn(self) -> List[str]:
        """開始新回合並結算聖遺物每回合回魔效果。"""
        self.turn_no += 1
        logs = [f"--- 第 {self.turn_no} 回合 ---"]
        for p in self.party_rt:
            if p.is_alive and p.stats["bonuses"]["mp_regen_per_turn"] > 0:
                regen = p.stats["bonuses"]["mp_regen_per_turn"]
                p.mp = min(p.stats["max_mp"], p.mp + regen)
                logs.append(
                    f"  [聖遺物] {p.stats['name']} 回復 {regen} MP（目前 {p.mp}/{p.stats['max_mp']}）。"
                )
        self.combat_lines.extend(logs)
        return logs

    def apply_character_action(self, member_idx: int, action: str) -> List[str]:
        """結算單一角色的行動（normal / skill / burst / flee）。"""
        logs: List[str] = []
        if member_idx >= len(self.party_rt):
            return logs
        p = self.party_rt[member_idx]
        if not p.is_alive or self.enemy_hp <= 0 or self.fled:
            return logs

        if action == "flee":
            self.fled = True
            logs.append(f"  {p.stats['name']} 掩護隊伍戰術撤退！")
            self.combat_lines.extend(logs)
            return logs

        bonuses = p.stats["bonuses"]
        active_move: Optional[Dict[str, Any]] = None
        action_prefix = "⚔️"

        if action == "burst" and p.mp >= p.stats["burst"]["mp_cost"]:
            burst = p.stats["burst"]
            p.mp -= int(burst["mp_cost"])
            base_mult = float(burst["multiplier"]) * (1.0 + bonuses["skill_dmg_pct"])
            move_name = burst["name"]
            self.skills_used.append(f"{p.stats['name']}・[大招]{move_name}")
            active_move = burst
            action_prefix = "🌟【元素爆發】"
        elif action == "skill" and p.mp >= p.stats["skill"]["mp_cost"]:
            skill = p.stats["skill"]
            p.mp -= int(skill["mp_cost"])
            base_mult = float(skill["multiplier"]) * (1.0 + bonuses["skill_dmg_pct"])
            move_name = skill["name"]
            self.skills_used.append(f"{p.stats['name']}・{move_name}")
            active_move = skill
            action_prefix = "⚡【元素戰技】"
        else:
            na = p.stats["normal_attack"]
            p.mp = min(p.stats["max_mp"], p.mp + int(na["mp_gain"]))
            base_mult = float(na["multiplier"]) * (1.0 + bonuses["normal_dmg_pct"])
            move_name = na["name"]

        raw_dmg = p.stats["atk"] * base_mult * self.rng.uniform(0.95, 1.05)

        is_crit = self.rng.random() < bonuses["crit_rate_pct"]
        if is_crit:
            raw_dmg *= 1.5

        reaction_tag = ""
        flat_extra = 0
        if self.reaction is not None:
            eff_mult = 1.0 + (self.reaction["dmg_mult"] - 1.0) * (1.0 + self.team_reaction_bonus_pct)
            raw_dmg *= eff_mult
            flat_extra = int(round(self.reaction["flat_bonus"] * (1.0 + self.team_reaction_bonus_pct)))
            if self.reaction["name"] not in self.reactions_triggered:
                self.reactions_triggered.append(self.reaction["name"])
            reaction_tag = f"【{self.reaction['name']}】"

            if self.reaction["heal_bonus"] > 0:
                for ally in self.party_rt:
                    ally.heal(self.reaction["heal_bonus"])
            if self.reaction["mp_restore"] > 0:
                for ally in self.party_rt:
                    if ally.is_alive:
                        ally.mp = min(ally.stats["max_mp"], ally.mp + self.reaction["mp_restore"])
            if self.reaction["shield_bonus"] > 0:
                self.team_shield_ratio = max(self.team_shield_ratio, float(self.reaction["shield_bonus"]))
            if self.reaction["freeze_chance"] > 0 and self.rng.random() < self.reaction["freeze_chance"]:
                self.enemy_frozen = True

        weak_tag = ""
        if p.stats["element"] in self.weakness_elements:
            raw_dmg *= 1.15
            weak_tag = "[弱點克制+15%]"

        final_dmg = max(1, int(round(raw_dmg)) + flat_extra)
        self.enemy_hp = max(0, self.enemy_hp - final_dmg)
        self.total_damage_dealt += final_dmg

        crit_tag = "💥暴擊!" if is_crit else ""
        logs.append(
            f"  {action_prefix} {p.stats['name']} 施放「{move_name}」{reaction_tag}{weak_tag}{crit_tag} "
            f"造成 {final_dmg} 點傷害！（敵方 HP：{self.enemy_hp}/{self.enemy_max_hp}）"
        )

        if active_move is not None:
            heal_ratio = float(active_move.get("heal_ratio", 0.0))
            if heal_ratio > 0:
                heal_amt = max(8, int(round(p.stats["atk"] * heal_ratio)))
                for ally in self.party_rt:
                    healed = ally.heal(heal_amt)
                    if healed > 0:
                        logs.append(
                            f"    💚 {ally.stats['name']} 回復 {healed} HP（{ally.hp}/{ally.stats['max_hp']}）。"
                        )
            shield_ratio = float(active_move.get("shield_ratio", 0.0))
            if shield_ratio > 0:
                self.team_shield_ratio = max(self.team_shield_ratio, shield_ratio)
                logs.append(f"    🛡️ 隊伍獲得 {int(shield_ratio * 100)}% 減傷護盾！")

        self.combat_lines.extend(logs)
        return logs

    def resolve_enemy_turn(self) -> List[str]:
        """結算敵方回合反擊或凍結跳過。"""
        logs: List[str] = []
        if self.fled or self.enemy_hp <= 0 or not any(p.is_alive for p in self.party_rt):
            return logs

        if self.enemy_frozen:
            logs.append(f"  ❄️ {self.enemy['name']} 陷入【凍結】狀態，本回合無法行動！")
            self.enemy_frozen = False
        else:
            alive_allies = [p for p in self.party_rt if p.is_alive]
            target = self.rng.choice(alive_allies)

            if self.is_boss and self.enemy.get("skills"):
                boss_skill = self.rng.choice(self.enemy["skills"])
                e_skill_name = boss_skill["name"]
                e_mult = float(boss_skill["multiplier"])
            else:
                e_skill_name = self.enemy.get("skill_name", "猛烈撞擊")
                e_mult = 1.15 if self.turn_no % 2 == 0 else 1.0

            raw_enemy_dmg = self.enemy_atk * e_mult * self.rng.uniform(0.92, 1.08)
            reduction = min(
                0.70, target.stats["bonuses"]["dmg_reduction_pct"] + self.team_shield_ratio
            )
            actual_enemy_dmg = max(1, int(round(raw_enemy_dmg * (1.0 - reduction))))
            self.team_shield_ratio = 0.0

            target.hp = max(0, target.hp - actual_enemy_dmg)
            self.total_damage_taken += actual_enemy_dmg
            logs.append(
                f"  🔥 {self.enemy['name']} 使用「{e_skill_name}」攻擊 {target.stats['name']}，"
                f"造成 {actual_enemy_dmg} 點傷害！（{target.stats['name']} HP：{target.hp}/{target.stats['max_hp']}）"
            )
            if not target.is_alive:
                logs.append(f"  💀 {target.stats['name']} 力竭倒下！")

        self.combat_lines.extend(logs)
        return logs

    def finalize(self) -> Dict[str, Any]:
        """結算戰鬥獎勵、更新 GameState 並回傳結構化戰報。"""
        if self._final_report is not None:
            return self._final_report

        self.finished = True
        victory = self.enemy_hp <= 0 and not self.fled and any(p.is_alive for p in self.party_rt)
        rewards: Dict[str, Any] = {
            "coins": 0,
            "artifacts": [],
            "boss_weapon": None,
        }

        if victory:
            self.state.reset_npc_chat_rewards()
            if self.is_boss:
                if self.enemy["id"] not in self.state.defeated_boss_ids:
                    self.state.defeated_boss_ids.append(self.enemy["id"])
                self.state.stats["boss_wins"] += 1
                coin_reward = int(self.enemy.get("coin_reward", 20))
                self.state.add_coins(coin_reward)
                rewards["coins"] = coin_reward
                drop_wp_id = self.enemy["drop_weapon_id"]
                self.state.add_weapon_to_bag(drop_wp_id)
                drop_wp = self.state.db.weapon_by_id[drop_wp_id]
                rewards["boss_weapon"] = drop_wp
                self.state.log_event(
                    f"【魔王討伐成功】擊敗第 {self.enemy['order']} 魔王「{self.enemy['name']}」，"
                    f"獲得 +{coin_reward} 金幣與專屬傳說武器「{drop_wp['name']}」（ATK +{drop_wp['atk_bonus']}）！"
                )
            else:
                coin_reward = int(self.enemy.get("coin_reward", 20))
                art_count = int(self.enemy.get("artifact_drops", 2))
                self.state.add_coins(coin_reward)
                dropped_arts = [self.state.generate_random_artifact() for _ in range(art_count)]
                self.state.stats["normal_wins"] += 1
                rewards["coins"] = coin_reward
                rewards["artifacts"] = dropped_arts
                art_names = "、".join(f"{a['set_name']}・{a['slot']}" for a in dropped_arts)
                self.state.log_event(
                    f"擊敗一般怪物「{self.enemy['name']}」，獲得 {coin_reward} 金幣與 2 件聖遺物（{art_names}）。"
                )
        else:
            outcome_label = "戰術撤退" if self.fled else "全軍覆沒"
            self.state.log_event(f"挑戰「{self.enemy['name']}」{outcome_label}（歷經 {self.turn_no} 回合）。")

        # 寫回戰後各出戰角色殘餘 HP / MP（倒下角色以微弱體力返回據點，需前往七天神像完全回復）
        for p in self.party_rt:
            cid = p.stats["char_id"]
            saved_hp = p.hp if p.hp > 0 else max(1, int(p.stats["max_hp"] * 0.25))
            self.state.set_character_vitals(
                cid, saved_hp, p.mp, p.stats["max_hp"], p.stats["max_mp"]
            )

        self._final_report = {
            "victory": victory,
            "fled": self.fled,
            "is_boss": self.is_boss,
            "enemy_id": self.enemy["id"],
            "enemy_name": self.enemy["name"],
            "enemy_element": self.enemy.get("element", "無"),
            "turns": self.turn_no,
            "total_damage_dealt": self.total_damage_dealt,
            "total_damage_taken": self.total_damage_taken,
            "party_names": [p.stats["name"] for p in self.party_rt],
            "party_remaining_hp": {
                p.stats["name"]: f"{p.hp}/{p.stats['max_hp']}" for p in self.party_rt
            },
            "reactions_triggered": self.reactions_triggered,
            "skills_used": list(dict.fromkeys(self.skills_used))[:8],
            "active_4pc_sets": self.active_sets,
            "rewards": rewards,
            "combat_lines": self.combat_lines,
        }
        return self._final_report


def run_battle(
    state: GameState,
    enemy: Dict[str, Any],
    is_boss: bool,
    action_chooser: Optional[
        Callable[[int, List[CombatantRuntime], Dict[str, Any], int], List[str]]
    ] = None,
    on_turn_log: Optional[Callable[[List[str]], None]] = None,
    rng: Optional[random.Random] = None,
) -> Dict[str, Any]:
    """執行完整回合制戰鬥（供 CLI 與自動化測試使用）。"""
    session = BattleSession(state=state, enemy=enemy, is_boss=is_boss, rng=rng)

    while not session.is_over:
        turn_logs = session.start_turn()

        if action_chooser is not None:
            chosen_actions = action_chooser(
                session.turn_no, session.party_rt, enemy, session.enemy_hp
            )
        else:
            chosen_actions = []
            for p in session.party_rt:
                if not p.is_alive:
                    chosen_actions.append("dead")
                elif p.mp >= p.stats["burst"]["mp_cost"]:
                    chosen_actions.append("burst")
                elif p.mp >= p.stats["skill"]["mp_cost"]:
                    chosen_actions.append("skill")
                else:
                    chosen_actions.append("normal")

        for idx, p in enumerate(session.party_rt):
            if not p.is_alive or session.enemy_hp <= 0:
                continue
            act = chosen_actions[idx] if idx < len(chosen_actions) else "normal"
            turn_logs.extend(session.apply_character_action(idx, act))
            if session.fled or session.enemy_hp <= 0:
                break

        if not session.fled and session.enemy_hp > 0:
            turn_logs.extend(session.resolve_enemy_turn())

        if on_turn_log:
            on_turn_log(turn_logs)

    return session.finalize()
