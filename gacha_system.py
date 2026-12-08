"""
gacha_system.py
===============
管理遊戲資料載入、玩家狀態（角色、隊伍、武器、聖遺物背包、金幣）、
雙祈願卡池（角色活動池 / 武器鑄造池）、聖遺物穿脫與販售，以及自動存檔匯出至 `outputs/`。
所有數值與狀態皆由 Python 嚴格管理，LLM 無法修改任何遊戲數值。
"""

from __future__ import annotations

import json
import random
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUTS_DIR = BASE_DIR / "outputs"
SAVES_DIR = BASE_DIR / "saves"

STARTER_COINS = 100
SINGLE_PULL_COST = 5
TEN_PULL_COST = 50
CONSOLATION_COINS = 2
PULL_HIT_RATE = 0.20
MAX_NPC_REWARD_CHATS_PER_CYCLE = 3
NPC_CHAT_REWARD_COINS = 5
COMPANION_BOND_THRESHOLD = 100
COMPANION_BOND_STEP = 25
COMPANION_BOND_ATK_BONUS = 10


class GameDatabase:
    """載入並索引 data/ 下所有 JSON 遊戲靜態資料。"""

    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.characters: List[Dict[str, Any]] = json.loads(
            (data_dir / "characters.json").read_text(encoding="utf-8")
        )
        self.char_by_id: Dict[str, Dict[str, Any]] = {c["id"]: c for c in self.characters}

        weapons_raw = json.loads((data_dir / "weapons.json").read_text(encoding="utf-8"))
        self.starter_weapons: List[Dict[str, Any]] = weapons_raw["starter_weapons"]
        self.gacha_weapons: List[Dict[str, Any]] = weapons_raw["gacha_weapons"]
        self.boss_weapons: List[Dict[str, Any]] = weapons_raw["boss_weapons"]
        self.all_weapons: List[Dict[str, Any]] = (
            self.starter_weapons + self.gacha_weapons + self.boss_weapons
        )
        self.weapon_by_id: Dict[str, Dict[str, Any]] = {w["id"]: w for w in self.all_weapons}

        artifacts_raw = json.loads((data_dir / "artifacts.json").read_text(encoding="utf-8"))
        self.artifact_slots: List[str] = artifacts_raw["slots"]
        self.artifact_main_stats: List[Dict[str, Any]] = artifacts_raw["main_stat_pool"]
        self.artifact_sets: List[Dict[str, Any]] = artifacts_raw["sets"]
        self.artifact_set_by_id: Dict[str, Dict[str, Any]] = {
            s["id"]: s for s in self.artifact_sets
        }

        mb_raw = json.loads((data_dir / "monsters_bosses.json").read_text(encoding="utf-8"))
        self.normal_monsters: List[Dict[str, Any]] = mb_raw["normal_monsters"]
        self.monster_by_id: Dict[str, Dict[str, Any]] = {
            m["id"]: m for m in self.normal_monsters
        }
        self.bosses: List[Dict[str, Any]] = sorted(
            mb_raw["bosses"], key=lambda b: b["order"]
        )
        self.boss_by_id: Dict[str, Dict[str, Any]] = {b["id"]: b for b in self.bosses}

        map_raw = json.loads((data_dir / "npcs_map.json").read_text(encoding="utf-8"))
        self.regions: List[Dict[str, Any]] = map_raw["regions"]
        self.region_by_id: Dict[str, Dict[str, Any]] = {r["id"]: r for r in self.regions}


class GameState:
    """玩家完整遊戲狀態與背包/抽卡/裝備/存檔操作。"""

    def __init__(
        self,
        db: GameDatabase,
        rng: Optional[random.Random] = None,
        player_name: str = "旅行者",
    ) -> None:
        self.db = db
        self.rng = rng or random.Random()
        self.player_name: str = (player_name or "旅行者").strip()[:16] or "旅行者"

        self.coins: int = STARTER_COINS
        self.infinite_coins: bool = False
        self.owned_characters: List[str] = ["traveler"]
        self.active_party: List[str] = ["traveler"]

        self.weapon_inventory: Dict[str, Dict[str, Any]] = {}
        self.discovered_weapon_ids: List[str] = []
        self.equipped_weapons: Dict[str, str] = {}

        self.artifact_inventory: Dict[str, Dict[str, Any]] = {}
        self.equipped_artifacts: Dict[str, Dict[str, str]] = {"traveler": {}}

        self.current_region_id: str = self.db.regions[0]["id"]
        self.region_positions: Dict[str, List[float]] = {}
        self.character_vitals: Dict[str, Dict[str, int]] = {}
        self.defeated_boss_ids: List[str] = []
        self.npc_reward_counts: Dict[str, int] = {}
        self.character_affection: Dict[str, int] = {}
        self.character_chat_history: Dict[str, List[Dict[str, str]]] = {}

        self.memory_digest: Dict[str, Any] = {
            "npc_impressions": [],
            "boss_hints": [],
            "world_rumors": [],
            "digest_summary": f"旅人「{self.player_name}」剛領取新手大禮包踏上蒙德風起地，一切故事才正要開始。",
        }
        self.battle_narratives: List[str] = []
        self.final_review: str = ""
        self.ending_status: str = "冒險進行中"

        self.stats: Dict[str, int] = {
            "normal_wins": 0,
            "boss_wins": 0,
            "total_gacha_pulls": 0,
            "npc_chats": 0,
            "artifacts_sold": 0,
            "coins_earned": STARTER_COINS,
            "coins_spent": 0,
        }
        self.play_log: List[str] = []

        # 發放四把基礎一星武器，並自動幫旅行者裝備「無鋒劍」
        for wp in self.db.starter_weapons:
            uid = self.add_weapon_to_bag(wp["id"])
            if wp["id"] == "wp_sword_1":
                self.equipped_weapons["traveler"] = uid

        self.log_event(
            f"「{self.player_name}」開啟冒險：獲得初始角色「旅行者」、4 把基礎一星武器與新手禮包 {STARTER_COINS} 金幣！"
        )

    def get_character_vitals(self, char_id: str, max_hp: int, max_mp: int) -> Tuple[int, int]:
        """取得角色目前留存的 HP / MP（首次登場預設全滿）。"""
        v = self.character_vitals.get(char_id)
        if not isinstance(v, dict):
            return max_hp, max_mp
        hp = max(1, min(max_hp, int(v.get("hp", max_hp))))
        mp = max(0, min(max_mp, int(v.get("mp", max_mp))))
        return hp, mp

    def set_character_vitals(self, char_id: str, hp: int, mp: int, max_hp: int, max_mp: int) -> None:
        self.character_vitals[char_id] = {
            "hp": max(0, min(max_hp, int(hp))),
            "mp": max(0, min(max_mp, int(mp))),
        }

    def restore_all_vitals(self) -> None:
        """將全部已擁有角色重設為滿 HP 與滿 MP。"""
        self.character_vitals.clear()

    def log_event(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.play_log.append(f"[{ts}] {text}")

    # -------------------------------------------------------------------------
    # 角色與隊伍管理
    # -------------------------------------------------------------------------
    def add_character(self, char_id: str) -> None:
        if char_id not in self.owned_characters:
            self.owned_characters.append(char_id)
            self.equipped_artifacts.setdefault(char_id, {})
            # 若出戰隊伍未滿 2 人，貼心提示或自動補位皆可；這裡若目前僅 1 人出戰，自動協助編入第 2 人提升體驗
            if len(self.active_party) < 2 and char_id not in self.active_party:
                self.active_party.append(char_id)
                c_name = self.db.char_by_id[char_id]["name"]
                self.log_event(f"新角色「{c_name}」已自動編入 2 人出戰隊伍！")

    def set_active_party(self, char_ids: List[str]) -> Tuple[bool, str]:
        unique_ids = []
        for cid in char_ids:
            if cid not in self.owned_characters:
                return False, f"尚未擁有角色：{cid}"
            if cid not in unique_ids:
                unique_ids.append(cid)
        if not (1 <= len(unique_ids) <= 2):
            return False, "出戰隊伍人數必須為 1 至 2 名角色。"
        self.active_party = unique_ids
        names = "、".join(self.db.char_by_id[c]["name"] for c in unique_ids)
        self.log_event(f"更新出戰隊伍為：{names}")
        return True, f"已將出戰隊伍設為：{names}"

    # -------------------------------------------------------------------------
    # 武器管理
    # -------------------------------------------------------------------------
    def add_weapon_to_bag(self, weapon_id: str) -> str:
        uid = f"wp_{uuid.uuid4().hex[:8]}"
        self.weapon_inventory[uid] = {
            "uid": uid,
            "weapon_id": weapon_id,
        }
        if weapon_id not in self.discovered_weapon_ids:
            self.discovered_weapon_ids.append(weapon_id)
        return uid

    def get_weapon_owner(self, weapon_uid: str) -> Optional[str]:
        for cid, eq_uid in self.equipped_weapons.items():
            if eq_uid == weapon_uid:
                return cid
        return None

    def equip_weapon(self, char_id: str, weapon_uid: str) -> Tuple[bool, str]:
        if char_id not in self.owned_characters:
            return False, "尚未擁有該角色。"
        if weapon_uid not in self.weapon_inventory:
            return False, "背包中找不到該武器。"

        char_data = self.db.char_by_id[char_id]
        wp_id = self.weapon_inventory[weapon_uid]["weapon_id"]
        wp_data = self.db.weapon_by_id[wp_id]

        if char_data["weapon_type"] != wp_data["weapon_type"]:
            return (
                False,
                f"武器類型不符！「{char_data['name']}」僅能裝備【{char_data['weapon_type']}】，"
                f"但「{wp_data['name']}」是【{wp_data['weapon_type']}】。",
            )

        prev_owner = self.get_weapon_owner(weapon_uid)
        if prev_owner and prev_owner != char_id:
            del self.equipped_weapons[prev_owner]

        self.equipped_weapons[char_id] = weapon_uid
        self.log_event(f"「{char_data['name']}」裝備了武器「{wp_data['name']}」（ATK +{wp_data['atk_bonus']}）。")
        return True, f"「{char_data['name']}」已裝備「{wp_data['name']}」（+{wp_data['atk_bonus']} 攻擊力）。"

    # -------------------------------------------------------------------------
    # 聖遺物生成、穿脫與販售
    # -------------------------------------------------------------------------
    def generate_random_artifact(self) -> Dict[str, Any]:
        art_set = self.rng.choice(self.db.artifact_sets)
        slot = self.rng.choice(self.db.artifact_slots)
        stat_cfg = self.rng.choice(self.db.artifact_main_stats)
        value = self.rng.randint(stat_cfg["min_val"], stat_cfg["max_val"])
        # 詞條數值較高者賣價 2 金幣，其餘 1 金幣
        mid = (stat_cfg["min_val"] + stat_cfg["max_val"]) / 2
        sell_price = 2 if value >= mid else 1

        uid = f"art_{uuid.uuid4().hex[:8]}"
        artifact = {
            "uid": uid,
            "set_id": art_set["id"],
            "set_name": art_set["name"],
            "slot": slot,
            "main_stat": stat_cfg["stat"],
            "main_label": stat_cfg["label"],
            "value": value,
            "sell_price": sell_price,
        }
        self.artifact_inventory[uid] = artifact
        return artifact

    def get_artifact_owner(self, artifact_uid: str) -> Optional[str]:
        for cid, slots_map in self.equipped_artifacts.items():
            for slot_name, eq_uid in slots_map.items():
                if eq_uid == artifact_uid:
                    return cid
        return None

    def equip_artifact(self, char_id: str, artifact_uid: str) -> Tuple[bool, str]:
        if char_id not in self.owned_characters:
            return False, "尚未擁有該角色。"
        if artifact_uid not in self.artifact_inventory:
            return False, "背包中找不到該聖遺物。"

        art = self.artifact_inventory[artifact_uid]
        prev_owner = self.get_artifact_owner(artifact_uid)
        if prev_owner and prev_owner != char_id:
            self.equipped_artifacts[prev_owner].pop(art["slot"], None)

        self.equipped_artifacts.setdefault(char_id, {})[art["slot"]] = artifact_uid
        char_name = self.db.char_by_id[char_id]["name"]
        return (
            True,
            f"「{char_name}」於【{art['slot']}】裝備了「{art['set_name']}」（{art['main_label']} +{art['value']}）。",
        )

    def unequip_artifact(self, char_id: str, slot: str) -> Tuple[bool, str]:
        slots_map = self.equipped_artifacts.get(char_id, {})
        if slot not in slots_map:
            return False, f"該角色在【{slot}】部位沒有穿戴聖遺物。"
        uid = slots_map.pop(slot)
        art = self.artifact_inventory.get(uid, {})
        return True, f"已卸下【{slot}】的「{art.get('set_name', '聖遺物')}」。"

    def get_unequipped_artifacts(self) -> List[Dict[str, Any]]:
        equipped_uids = {
            uid
            for slots_map in self.equipped_artifacts.values()
            for uid in slots_map.values()
        }
        return [
            art
            for uid, art in self.artifact_inventory.items()
            if uid not in equipped_uids
        ]

    def sell_artifact(self, artifact_uid: str) -> Tuple[bool, str, int]:
        if artifact_uid not in self.artifact_inventory:
            return False, "找不到該聖遺物。", 0
        owner = self.get_artifact_owner(artifact_uid)
        if owner is not None:
            owner_name = self.db.char_by_id[owner]["name"]
            return False, f"該聖遺物正由「{owner_name}」穿戴中，請先卸下再販售。", 0

        art = self.artifact_inventory.pop(artifact_uid)
        price = int(art["sell_price"])
        self.add_coins(price)
        self.stats["artifacts_sold"] += 1
        self.log_event(f"售出聖遺物「{art['set_name']}・{art['slot']}」，獲得 {price} 金幣。")
        return True, f"已售出「{art['set_name']}・{art['slot']}」，獲得 {price} 金幣。", price

    def sell_all_unequipped_artifacts(self) -> Tuple[int, int]:
        unequipped = self.get_unequipped_artifacts()
        total_coins = 0
        count = 0
        for art in unequipped:
            ok, _, price = self.sell_artifact(art["uid"])
            if ok:
                count += 1
                total_coins += price
        return count, total_coins

    # -------------------------------------------------------------------------
    # 金幣與抽卡（祈願）系統
    # -------------------------------------------------------------------------
    def grant_infinite_coins(self) -> None:
        """觸發創作者彩蛋：開啟無限金幣模式。"""
        self.infinite_coins = True
        self.coins = max(self.coins, 999_999_999)
        self.log_event("✨ 觸發隱藏彩蛋【創作者權限】：獲得無限金幣（∞）！")

    def format_coins(self) -> str:
        """回傳金幣顯示字串（無限模式顯示 ∞）。"""
        return "∞" if self.infinite_coins else str(self.coins)

    def add_coins(self, amount: int) -> None:
        if amount > 0:
            self.stats["coins_earned"] += amount
            if self.infinite_coins:
                self.coins = max(self.coins, 999_999_999)
            else:
                self.coins += amount

    def spend_coins(self, amount: int) -> bool:
        if amount < 0:
            return False
        if self.infinite_coins:
            self.stats["coins_spent"] += amount
            self.coins = max(self.coins, 999_999_999)
            return True
        if self.coins < amount:
            return False
        self.coins -= amount
        self.stats["coins_spent"] += amount
        return True

    def pull_character_banner(self, count: int) -> Dict[str, Any]:
        """角色活動祈願池：20% 抽中未擁有角色（全滿自動退費），80% 給 2 金幣安慰獎。"""
        if count not in (1, 10):
            return {"ok": False, "message": "僅支援單抽（1）或十連抽（10）。"}

        cost = SINGLE_PULL_COST if count == 1 else TEN_PULL_COST
        if len(self.owned_characters) >= len(self.db.characters):
            return {
                "ok": False,
                "message": f"你已集齊全部 {len(self.db.characters)} 名提瓦特角色！本次祈願自動取消並保留金幣。",
                "results": [],
                "refunded": 0,
                "consolation": 0,
            }
        if not self.spend_coins(cost):
            return {
                "ok": False,
                "message": f"金幣不足！需要 {cost} 金幣，目前僅有 {self.coins} 金幣。",
            }

        results: List[Dict[str, Any]] = []
        consolation_total = 0
        refunded_total = 0

        for idx in range(1, count + 1):
            unowned = [
                c for c in self.db.characters if c["id"] not in self.owned_characters
            ]
            if not unowned:
                # 20 隻全滿後自動退還該抽費用
                self.add_coins(SINGLE_PULL_COST)
                refunded_total += SINGLE_PULL_COST
                results.append(
                    {
                        "pull_no": idx,
                        "type": "refund",
                        "label": f"全角色已集齊，自動退還 {SINGLE_PULL_COST} 金幣",
                    }
                )
                continue

            self.stats["total_gacha_pulls"] += 1
            if self.rng.random() < PULL_HIT_RATE:
                picked = self.rng.choice(unowned)
                self.add_character(picked["id"])
                results.append(
                    {
                        "pull_no": idx,
                        "type": "character",
                        "character": picked,
                        "label": f"★{picked['rarity']}【{picked['element']}】{picked['name']}（{picked['weapon_type']}）",
                    }
                )
            else:
                self.add_coins(CONSOLATION_COINS)
                consolation_total += CONSOLATION_COINS
                results.append(
                    {
                        "pull_no": idx,
                        "type": "consolation",
                        "coins": CONSOLATION_COINS,
                        "label": f"星塵安慰獎（+{CONSOLATION_COINS} 金幣）",
                    }
                )

        new_chars = [r["character"]["name"] for r in results if r["type"] == "character"]
        self.log_event(
            f"角色池 {count} 連祈願（花費 {cost} 金幣）：抽中角色 {new_chars or '無'}，"
            f"安慰獎 +{consolation_total} 金幣，退費 +{refunded_total} 金幣。"
        )
        return {
            "ok": True,
            "banner": "角色活動祈願池",
            "cost": cost,
            "results": results,
            "new_characters": new_chars,
            "consolation": consolation_total,
            "refunded": refunded_total,
        }

    def pull_weapon_banner(self, count: int) -> Dict[str, Any]:
        """武器鑄造祈願池：20% 抽中 3★/4★/5★ 進階武器，80% 給 2 金幣安慰獎。"""
        if count not in (1, 10):
            return {"ok": False, "message": "僅支援單抽（1）或十連抽（10）。"}

        cost = SINGLE_PULL_COST if count == 1 else TEN_PULL_COST
        if not self.spend_coins(cost):
            return {
                "ok": False,
                "message": f"金幣不足！需要 {cost} 金幣，目前僅有 {self.coins} 金幣。",
            }

        results: List[Dict[str, Any]] = []
        consolation_total = 0

        w_3 = [w for w in self.db.gacha_weapons if w["rarity"] == 3]
        w_4 = [w for w in self.db.gacha_weapons if w["rarity"] == 4]
        w_5 = [w for w in self.db.gacha_weapons if w["rarity"] == 5]

        for idx in range(1, count + 1):
            self.stats["total_gacha_pulls"] += 1
            if self.rng.random() < PULL_HIT_RATE:
                roll = self.rng.random()
                if roll < 0.15 and w_5:
                    picked = self.rng.choice(w_5)
                elif roll < 0.50 and w_4:
                    picked = self.rng.choice(w_4)
                else:
                    picked = self.rng.choice(w_3)
                uid = self.add_weapon_to_bag(picked["id"])
                results.append(
                    {
                        "pull_no": idx,
                        "type": "weapon",
                        "weapon": picked,
                        "uid": uid,
                        "label": f"★{picked['rarity']}【{picked['weapon_type']}】{picked['name']}（ATK +{picked['atk_bonus']}）",
                    }
                )
            else:
                self.add_coins(CONSOLATION_COINS)
                consolation_total += CONSOLATION_COINS
                results.append(
                    {
                        "pull_no": idx,
                        "type": "consolation",
                        "coins": CONSOLATION_COINS,
                        "label": f"鍛造安慰獎（+{CONSOLATION_COINS} 金幣）",
                    }
                )

        pulled_weapons = [r["weapon"]["name"] for r in results if r["type"] == "weapon"]
        self.log_event(
            f"武器池 {count} 連祈願（花費 {cost} 金幣）：抽中武器 {pulled_weapons or '無'}，"
            f"安慰獎 +{consolation_total} 金幣。"
        )
        return {
            "ok": True,
            "banner": "武器鑄造祈願池",
            "cost": cost,
            "results": results,
            "pulled_weapons": pulled_weapons,
            "consolation": consolation_total,
        }

    # -------------------------------------------------------------------------
    # NPC 獎勵冷卻與魔王進度檢查
    # -------------------------------------------------------------------------
    def claim_npc_chat_reward(self, npc_id: str) -> int:
        count = self.npc_reward_counts.get(npc_id, 0)
        if count >= MAX_NPC_REWARD_CHATS_PER_CYCLE:
            return 0
        self.npc_reward_counts[npc_id] = count + 1
        self.add_coins(NPC_CHAT_REWARD_COINS)
        return NPC_CHAT_REWARD_COINS

    def reset_npc_chat_rewards(self) -> None:
        self.npc_reward_counts.clear()

    # -------------------------------------------------------------------------
    # 角色好感度與羈絆攻擊加成 (+10 ATK)
    # -------------------------------------------------------------------------
    def get_character_affection(self, char_id: str) -> int:
        return max(0, min(COMPANION_BOND_THRESHOLD, int(self.character_affection.get(char_id, 0))))

    def has_bond_atk_bonus(self, char_id: str) -> bool:
        return self.get_character_affection(char_id) >= COMPANION_BOND_THRESHOLD

    def add_character_affection(
        self, char_id: str, delta: int = COMPANION_BOND_STEP
    ) -> Tuple[int, bool]:
        """增加角色好感度；首次達到門檻（100）時回傳 just_unlocked=True 並永久解鎖 ATK +10。"""
        prev = self.get_character_affection(char_id)
        was_unlocked = prev >= COMPANION_BOND_THRESHOLD
        new_val = max(0, min(COMPANION_BOND_THRESHOLD, prev + delta))
        self.character_affection[char_id] = new_val
        just_unlocked = (not was_unlocked) and (new_val >= COMPANION_BOND_THRESHOLD)
        if just_unlocked:
            c_name = self.db.char_by_id.get(char_id, {}).get("name", char_id)
            self.log_event(f"💖 與「{c_name}」的好感度達到 {COMPANION_BOND_THRESHOLD}，解鎖羈絆覺醒：永久 ATK +{COMPANION_BOND_ATK_BONUS}！")
        return new_val, just_unlocked

    def get_next_boss(self) -> Optional[Dict[str, Any]]:
        for boss in self.db.bosses:
            if boss["id"] not in self.defeated_boss_ids:
                return boss
        return None

    def can_challenge_boss(self, boss_id: str) -> Tuple[bool, str]:
        if boss_id in self.defeated_boss_ids:
            return False, "該守護魔王已被徹底擊敗，無法重複挑戰。"
        next_boss = self.get_next_boss()
        if next_boss is None:
            return False, "全部 4 位守護魔王皆已擊敗！"
        if boss_id != next_boss["id"]:
            return (
                False,
                f"必須依序挑戰魔王！目前應先前往挑戰第 {next_boss['order']} 順位魔王「{next_boss['name']}」。",
            )
        return True, "可以挑戰"

    # -------------------------------------------------------------------------
    # 存檔與輸出匯出 (outputs/)
    # -------------------------------------------------------------------------
    def build_export_summary(self) -> Dict[str, Any]:
        party_details = []
        for cid in self.active_party:
            c = self.db.char_by_id[cid]
            wp_uid = self.equipped_weapons.get(cid)
            wp_name = (
                self.db.weapon_by_id[self.weapon_inventory[wp_uid]["weapon_id"]]["name"]
                if wp_uid and wp_uid in self.weapon_inventory
                else "未裝備"
            )
            art_slots = self.equipped_artifacts.get(cid, {})
            set_counts: Dict[str, int] = {}
            for uid in art_slots.values():
                if uid in self.artifact_inventory:
                    s_name = self.artifact_inventory[uid]["set_name"]
                    set_counts[s_name] = set_counts.get(s_name, 0) + 1
            active_4pc = [s for s, cnt in set_counts.items() if cnt >= 4]
            party_details.append(
                {
                    "name": c["name"],
                    "element": c["element"],
                    "weapon_type": c["weapon_type"],
                    "equipped_weapon": wp_name,
                    "equipped_artifacts_count": len(art_slots),
                    "active_4pc_set": active_4pc[0] if active_4pc else "無",
                }
            )

        return {
            "player_name": self.player_name,
            "ending_status": self.ending_status,
            "coins": self.coins,
            "owned_characters_count": len(self.owned_characters),
            "owned_characters": [self.db.char_by_id[c]["name"] for c in self.owned_characters],
            "active_party": [self.db.char_by_id[c]["name"] for c in self.active_party],
            "party_details": party_details,
            "defeated_bosses_count": len(self.defeated_boss_ids),
            "defeated_bosses": [self.db.boss_by_id[b]["name"] for b in self.defeated_boss_ids],
            "weapons_owned_count": len(self.weapon_inventory),
            "artifacts_owned_count": len(self.artifact_inventory),
            "total_gacha_pulls": self.stats["total_gacha_pulls"],
            "stats": self.stats,
        }

    def save_outputs(self, llm_engine: Any, output_dir: Path = OUTPUTS_DIR) -> Tuple[Path, Path, Path]:
        """儲存最終遊戲狀態 JSON 與完整遊玩/LLM 任務紀錄（.md 與 .txt）。"""
        output_dir.mkdir(parents=True, exist_ok=True)
        state_path = output_dir / "final_game_state.json"
        log_md_path = output_dir / "game_run_log.md"
        log_txt_path = output_dir / "game_run_log.txt"

        payload = {
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "model_used": getattr(llm_engine, "model", "gpt-5-nano"),
            "summary": self.build_export_summary(),
            "current_region_id": self.current_region_id,
            "defeated_boss_ids": self.defeated_boss_ids,
            "discovered_weapon_ids": self.discovered_weapon_ids,
            "equipped_weapons": self.equipped_weapons,
            "equipped_artifacts": self.equipped_artifacts,
            "weapon_inventory": list(self.weapon_inventory.values()),
            "artifact_inventory": list(self.artifact_inventory.values()),
            "memory_digest": self.memory_digest,
            "battle_narratives": self.battle_narratives,
            "final_review": self.final_review,
            "llm_token_usage": {
                "prompt_tokens": getattr(llm_engine, "total_prompt_tokens", 0),
                "completion_tokens": getattr(llm_engine, "total_completion_tokens", 0),
                "total_tokens": getattr(llm_engine, "total_prompt_tokens", 0)
                + getattr(llm_engine, "total_completion_tokens", 0),
            },
        }
        state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        lines = [
            "# 提瓦特奇幻冒險 RPG — 遊玩紀錄與 LLM 四任務鏈日誌",
            f"- 玩家名稱：{self.player_name}",
            f"- 存檔時間：{payload['saved_at']}",
            f"- 預設 LLM 模型：{payload['model_used']}",
            f"- 冒險結局狀態：{self.ending_status}",
            f"- 已擊敗魔王：{len(self.defeated_boss_ids)} / {len(self.db.bosses)}",
            f"- 目前金幣：{self.coins}｜已擁有角色：{len(self.owned_characters)} / {len(self.db.characters)}",
            f"- 累計 LLM Token 消耗：Prompt {payload['llm_token_usage']['prompt_tokens']} + "
            f"Completion {payload['llm_token_usage']['completion_tokens']} = "
            f"{payload['llm_token_usage']['total_tokens']}",
            "",
            "## 一、出戰隊伍與裝備總覽",
        ]
        for p in payload["summary"]["party_details"]:
            lines.append(
                f"- **{p['name']}**（{p['element']}／{p['weapon_type']}）｜武器：{p['equipped_weapon']}｜"
                f"聖遺物：{p['equipped_artifacts_count']}/5 件（4件套：{p['active_4pc_set']}）"
            )

        lines.extend(["", "## 二、《旅行者見聞錄（Memory Digest）》（Task 2 輸出）"])
        lines.append("```json")
        lines.append(json.dumps(self.memory_digest, ensure_ascii=False, indent=2))
        lines.append("```")

        lines.extend(["", "## 三、系統與戰鬥行動日誌"])
        for entry in self.play_log:
            lines.append(f"- {entry}")

        lines.extend(["", "## 四、LLM 任務執行鏈紀錄（Task 1 → Task 2 → Task 3 → Task 4）"])
        task_logs = getattr(llm_engine, "task_logs", [])
        if not task_logs:
            lines.append("- 本次尚未觸發 LLM 任務。")
        else:
            for idx, item in enumerate(task_logs, start=1):
                lines.append(
                    f"### [{idx}] {item['task_name']} (`{item['task_id']}` | {item['mode']} | "
                    f"tokens: {item['prompt_tokens']}+{item['completion_tokens']})"
                )
                lines.append(f"- 時間：{item['timestamp']}")
                lines.append(f"- 輸入摘要：{item['input_preview']}")
                if item.get("error"):
                    lines.append(f"- API 備註：{item['error']}")
                lines.append("- 輸出內容：")
                lines.append(item["output_text"])
                lines.append("")

        if self.final_review:
            lines.extend(
                [
                    "## 五、《提瓦特冒險回顧報（Enjoyable Review）》（Task 4 輸出）",
                    self.final_review,
                ]
            )

        report_text = "\n".join(lines)
        log_md_path.write_text(report_text, encoding="utf-8")
        log_txt_path.write_text(report_text, encoding="utf-8")
        return state_path, log_md_path, log_txt_path

    # -------------------------------------------------------------------------
    # 玩家手動 / 自動存檔與讀檔系統 (saves/)
    # -------------------------------------------------------------------------
    def to_save_dict(self, llm_engine: Optional[Any] = None) -> Dict[str, Any]:
        return {
            "version": 2,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "player_name": self.player_name,
            "coins": self.coins,
            "infinite_coins": self.infinite_coins,
            "owned_characters": self.owned_characters,
            "active_party": self.active_party,
            "weapon_inventory": self.weapon_inventory,
            "discovered_weapon_ids": self.discovered_weapon_ids,
            "equipped_weapons": self.equipped_weapons,
            "artifact_inventory": self.artifact_inventory,
            "equipped_artifacts": self.equipped_artifacts,
            "current_region_id": self.current_region_id,
            "region_positions": self.region_positions,
            "character_vitals": self.character_vitals,
            "defeated_boss_ids": self.defeated_boss_ids,
            "npc_reward_counts": self.npc_reward_counts,
            "memory_digest": self.memory_digest,
            "battle_narratives": self.battle_narratives,
            "final_review": self.final_review,
            "ending_status": self.ending_status,
            "stats": self.stats,
            "character_affection": self.character_affection,
            "character_chat_history": {
                k: v[-24:] for k, v in self.character_chat_history.items()
            },
            "play_log": self.play_log[-100:],
            "llm_task_logs": getattr(llm_engine, "task_logs", [])[-40:] if llm_engine else [],
            "llm_prompt_tokens": getattr(llm_engine, "total_prompt_tokens", 0) if llm_engine else 0,
            "llm_completion_tokens": getattr(llm_engine, "total_completion_tokens", 0) if llm_engine else 0,
        }

    def save_to_slot(
        self,
        slot_name: Optional[str] = None,
        llm_engine: Optional[Any] = None,
        saves_dir: Path = SAVES_DIR,
        quiet: bool = False,
    ) -> Path:
        saves_dir.mkdir(parents=True, exist_ok=True)
        raw_name = (slot_name or self.player_name or "traveler").strip()
        safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", raw_name).strip("_") or "traveler"
        save_path = saves_dir / f"{safe_name}.json"
        payload = self.to_save_dict(llm_engine=llm_engine)
        save_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if not quiet:
            self.log_event(f"進度已儲存至存檔「{save_path.name}」。")
        return save_path

    def auto_save(
        self,
        llm_engine: Optional[Any] = None,
        saves_dir: Path = SAVES_DIR,
    ) -> Path:
        """靜默自動存檔至 saves/<玩家名稱>.json（不洗版冒險日誌）。"""
        return self.save_to_slot(llm_engine=llm_engine, saves_dir=saves_dir, quiet=True)

    @classmethod
    def from_save_dict(
        cls,
        db: GameDatabase,
        data: Dict[str, Any],
        rng: Optional[random.Random] = None,
    ) -> "GameState":
        state = cls(db=db, rng=rng, player_name=data.get("player_name", "旅行者"))
        state.coins = int(data.get("coins", STARTER_COINS))
        state.infinite_coins = bool(data.get("infinite_coins", False))
        if state.infinite_coins:
            state.coins = max(state.coins, 999_999_999)
        state.owned_characters = [
            c for c in data.get("owned_characters", ["traveler"]) if c in db.char_by_id
        ] or ["traveler"]
        state.active_party = [
            c for c in data.get("active_party", ["traveler"]) if c in state.owned_characters
        ][:2] or [state.owned_characters[0]]
        state.weapon_inventory = dict(data.get("weapon_inventory", state.weapon_inventory))
        state.discovered_weapon_ids = list(
            dict.fromkeys(data.get("discovered_weapon_ids", state.discovered_weapon_ids))
        )
        state.equipped_weapons = dict(data.get("equipped_weapons", {}))
        state.artifact_inventory = dict(data.get("artifact_inventory", {}))
        state.equipped_artifacts = dict(data.get("equipped_artifacts", {}))
        for cid in state.owned_characters:
            state.equipped_artifacts.setdefault(cid, {})
        rid = data.get("current_region_id", db.regions[0]["id"])
        state.current_region_id = rid if rid in db.region_by_id else db.regions[0]["id"]
        state.region_positions = dict(data.get("region_positions", {}))
        if isinstance(data.get("character_vitals"), dict):
            state.character_vitals = {
                k: dict(v) for k, v in data["character_vitals"].items() if isinstance(v, dict)
            }
        state.defeated_boss_ids = [
            b for b in data.get("defeated_boss_ids", []) if b in db.boss_by_id
        ]
        state.npc_reward_counts = dict(data.get("npc_reward_counts", {}))
        if isinstance(data.get("character_affection"), dict):
            state.character_affection = {
                k: int(v) for k, v in data["character_affection"].items() if k in db.char_by_id
            }
        if isinstance(data.get("character_chat_history"), dict):
            state.character_chat_history = {
                k: list(v)[-24:] for k, v in data["character_chat_history"].items() if isinstance(v, list)
            }
        if isinstance(data.get("memory_digest"), dict):
            state.memory_digest = dict(data["memory_digest"])
        state.battle_narratives = list(data.get("battle_narratives", []))
        state.final_review = str(data.get("final_review", ""))
        state.ending_status = str(data.get("ending_status", "冒險進行中"))
        if isinstance(data.get("stats"), dict):
            state.stats.update(data["stats"])
        state.play_log = list(data.get("play_log", []))
        state.log_event(f"讀取存檔成功，歡迎「{state.player_name}」回到提瓦特！")
        return state


def list_save_slots(db: GameDatabase, saves_dir: Path = SAVES_DIR) -> List[Dict[str, Any]]:
    """列出 saves/ 目錄下所有有效存檔摘要。"""
    if not saves_dir.exists():
        return []
    slots: List[Dict[str, Any]] = []
    for p in sorted(saves_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            rid = data.get("current_region_id", db.regions[0]["id"])
            reg_name = db.region_by_id.get(rid, db.regions[0])["name"]
            slots.append(
                {
                    "path": p,
                    "filename": p.name,
                    "player_name": data.get("player_name", p.stem),
                    "saved_at": data.get("saved_at", ""),
                    "region_name": reg_name,
                    "coins": "∞" if data.get("infinite_coins") else data.get("coins", 0),
                    "bosses_count": len(data.get("defeated_boss_ids", [])),
                    "chars_count": len(data.get("owned_characters", [])),
                    "raw_data": data,
                }
            )
        except Exception:
            continue
    return slots
