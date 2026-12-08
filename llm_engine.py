"""
llm_engine.py
=============
封裝 OpenAI `gpt-5-nano` API 呼叫、tiktoken Token 預算控制，以及符合 Lab 2.2 規範的
「四階段串聯 LLM 任務架構（Task 1 -> Task 2 -> Task 3 -> Task 4）」。

任務流向總覽：
- Task 1 (NPC 對話與動態世界事件生成器)
    輸入：玩家自由輸入、NPC 人設、當前地圖與遊戲進度
    輸出：具提瓦特風格的 NPC 回應與世界事件伏筆
- Task 2 (旅行者見聞與情報提煉器 — 消化 Task 1 與戰鬥紀錄)
    輸入：既有《旅行者見聞錄》、Task 1 對話原文 與/或 Python 戰鬥結算紀錄
    輸出：結構化更新的《旅行者見聞錄（Memory Digest）》（NPC 印象、魔王弱點、世界傳聞）
- Task 3 (史詩戰鬥敘事與動態戰況解說員 — 消化 Task 2 與 Python 戰鬥數值)
    輸入：Python 戰鬥引擎算出的精確傷害/反應/套裝數據 + Task 2 提煉的見聞錄
    輸出：結合過往伏筆與真實戰況數字的熱血戰鬥描寫與戰報摘要
- Task 4 (冒險結算與吟遊詩人史詩回顧生成器 — 消化 Task 2 + Task 3 + 最終狀態)
    輸入：整局累積的見聞錄、Task 3 戰報摘要、最終隊伍與裝備經濟狀態
    輸出：幽默且具帶入感的《提瓦特冒險回顧報（Enjoyable Review）》
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import tiktoken

try:
    from dotenv import load_dotenv  # type: ignore
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    import openai  # type: ignore
except ImportError:  # pragma: no cover
    openai = None


DEFAULT_MODEL = "gpt-5-nano"
MAX_DIGEST_CONTEXT_TOKENS = 900
MAX_BATTLE_LOG_TOKENS = 700


def _load_env_file() -> None:
    """載入 .env 檔案（支援無 python-dotenv 環境）。"""
    if load_dotenv is not None:
        load_dotenv()
        return

    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


def get_tokenizer(model: str = DEFAULT_MODEL):
    """取得 tiktoken 編碼器，若未知模型名稱則優雅降級至 o200k_base / cl100k_base。"""
    try:
        return tiktoken.encoding_for_model(model)
    except Exception:
        try:
            return tiktoken.get_encoding("o200k_base")
        except Exception:
            return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str, model: str = DEFAULT_MODEL) -> int:
    """計算字串佔用的 token 數。"""
    if not text:
        return 0
    enc = get_tokenizer(model)
    return len(enc.encode(text))


def truncate_to_token_budget(text: str, max_tokens: int, model: str = DEFAULT_MODEL) -> str:
    """使用 tiktoken 將長文本裁切至指定 token 上限內。"""
    if not text or max_tokens <= 0:
        return ""
    enc = get_tokenizer(model)
    tokens = enc.encode(text)
    if len(tokens) <= max_tokens:
        return text
    truncated = enc.decode(tokens[:max_tokens])
    return truncated + "\n...(已依 token 預算精簡)"


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    """從模型回覆中安全萃取 JSON 物件。"""
    if not text:
        return None
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


class LLMEngine:
    """管理所有 OpenAI API 呼叫、Token 追蹤、重試與離線 Fallback。"""

    def __init__(self, model: Optional[str] = None) -> None:
        _load_env_file()
        self.model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
        self.api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        self.task_logs: List[Dict[str, Any]] = []
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self._client = None
        self._is_v1_sdk = bool(openai is not None and hasattr(openai, "OpenAI"))

        if self.api_key and openai is not None:
            if self._is_v1_sdk:
                self._client = openai.OpenAI(api_key=self.api_key)
            else:
                openai.api_key = self.api_key

    @property
    def is_live_api_ready(self) -> bool:
        return bool(self.api_key and openai is not None)

    def _call_openai_chat(
        self,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 550,
    ) -> Dict[str, Any]:
        """呼叫 OpenAI Chat API，相容 1.x 與 0.28.x SDK，並附帶重試機制。"""
        if not self.is_live_api_ready:
            return {
                "ok": False,
                "content": "",
                "mode": "offline_fallback",
                "error": "未設定 OPENAI_API_KEY，改用離線敘事引擎。",
                "prompt_tokens": count_tokens(system_prompt + user_prompt, self.model),
                "completion_tokens": 0,
            }

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        last_error = ""

        for attempt in range(3):
            try:
                if self._is_v1_sdk and self._client is not None:
                    kwargs: Dict[str, Any] = {
                        "model": self.model,
                        "messages": messages,
                    }
                    # gpt-5 / 推理系列優先使用 max_completion_tokens 且保留預設溫度
                    if attempt == 0:
                        kwargs["max_completion_tokens"] = max_output_tokens
                    resp = self._client.chat.completions.create(**kwargs)
                    content = (resp.choices[0].message.content or "").strip()
                    usage = getattr(resp, "usage", None)
                    p_tok = getattr(usage, "prompt_tokens", None)
                    c_tok = getattr(usage, "completion_tokens", None)
                else:
                    # openai 0.28.x 相容路徑
                    kwargs_legacy: Dict[str, Any] = {
                        "model": self.model,
                        "messages": messages,
                    }
                    if attempt == 0:
                        kwargs_legacy["max_tokens"] = max_output_tokens
                    resp = openai.ChatCompletion.create(**kwargs_legacy)
                    content = resp["choices"][0]["message"]["content"].strip()
                    usage = resp.get("usage", {})
                    p_tok = usage.get("prompt_tokens")
                    c_tok = usage.get("completion_tokens")

                prompt_tokens = int(p_tok) if p_tok is not None else count_tokens(
                    system_prompt + user_prompt, self.model
                )
                completion_tokens = int(c_tok) if c_tok is not None else count_tokens(
                    content, self.model
                )

                if content:
                    return {
                        "ok": True,
                        "content": content,
                        "mode": "openai_api",
                        "error": "",
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                    }
                last_error = "模型回傳空字串。"
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                # 若參數不相容（如 max_tokens / max_completion_tokens）則立即縮減參數重試
                if attempt < 2:
                    time.sleep(0.8 * (attempt + 1))

        return {
            "ok": False,
            "content": "",
            "mode": "offline_fallback",
            "error": last_error,
            "prompt_tokens": count_tokens(system_prompt + user_prompt, self.model),
            "completion_tokens": 0,
        }

    def _record_task(
        self,
        task_name: str,
        task_id: str,
        input_summary: str,
        output_text: str,
        result_meta: Dict[str, Any],
    ) -> None:
        p_tok = result_meta.get("prompt_tokens", 0)
        c_tok = result_meta.get("completion_tokens", 0)
        if not c_tok and output_text:
            c_tok = count_tokens(output_text, self.model)
        self.total_prompt_tokens += p_tok
        self.total_completion_tokens += c_tok

        self.task_logs.append(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "task_id": task_id,
                "task_name": task_name,
                "model": self.model,
                "mode": result_meta.get("mode", "offline_fallback"),
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "error": result_meta.get("error", ""),
                "input_preview": input_summary[:350],
                "output_text": output_text,
            }
        )

    # =========================================================================
    # Task 1: NPC 對話與動態世界事件生成器
    # =========================================================================
    def generate_npc_dialogue(
        self,
        npc: Dict[str, Any],
        region: Dict[str, Any],
        player_message: str,
        party_summary: str,
        defeated_bosses: List[str],
        memory_digest_text: str,
    ) -> Dict[str, Any]:
        """Task 1：與地圖上的聊天型 NPC 自由對話，產出角色回應與動態世界小事件。"""
        trimmed_digest = truncate_to_token_budget(
            memory_digest_text, MAX_DIGEST_CONTEXT_TOKENS // 2, self.model
        )

        system_prompt = (
            "你是《提瓦特奇幻冒險》RPG 的「Task 1：NPC 對話與動態世界事件生成器」。\n"
            "請嚴格扮演指定 NPC，使用繁體中文，語氣符合《原神》提瓦特世界觀。\n"
            "注意：你只負責劇情與角色互動，絕不可編造或竄改玩家的金幣、血量、裝備或通關判定。\n"
            "請以 JSON 格式回覆，包含三個欄位：\n"
            '{"dialogue": "NPC 的生動回應（80~150字，符合人設與玩家語氣）", '
            '"world_event_hook": "一句由這段對話帶出的提瓦特世界傳聞或魔王線索", '
            '"mood": "NPC 當前對玩家的情緒標籤（如：欣賞、警惕、興致盎然、敬佩）"}'
        )

        user_prompt = (
            f"【地點】{region['name']}（{region['subtitle']}）\n"
            f"【NPC】{npc['name']}（{npc['title']}）\n"
            f"【NPC 人設】{npc['persona']}\n"
            f"【玩家出戰隊伍】{party_summary}\n"
            f"【已擊敗魔王】{', '.join(defeated_bosses) if defeated_bosses else '尚未擊敗任何魔王'}\n"
            f"【過往見聞摘要】{trimmed_digest or '旅途剛剛開始'}\n"
            f"【玩家對 NPC 說】{player_message}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=450)
        parsed = _extract_json_block(api_res["content"]) if api_res["ok"] else None

        if parsed and parsed.get("dialogue"):
            dialogue = str(parsed.get("dialogue", "")).strip()
            hook = str(parsed.get("world_event_hook", "遠方地脈傳來微弱的元素回響。")).strip()
            mood = str(parsed.get("mood", "友善")).strip()
        elif api_res["ok"] and api_res["content"]:
            dialogue = api_res["content"]
            hook = f"{npc['name']}悄悄記下了你在{region['name']}的話語。"
            mood = "興致盎然"
        else:
            # 離線 Fallback（仍維持風格與連動）
            dialogue = (
                f"「哈哈，這番話真有意思！」{npc['name']}拍了拍衣袖，目光落在你身旁的夥伴身上。"
                f"「在{region['name']}的風裡，我聽見了旅人不凡的氣息。"
                f"記住，面對下一尊鎮守深處的強敵時，別忘了善用雙人不同元素的反應共鳴啊！」"
            )
            hook = f"在{region['name']}與{npc['name']}談論「{player_message[:18]}」，打聽到元素共鳴與魔王動向。"
            mood = "親切鼓舞"

        raw_combined = f"[{npc['name']}] {dialogue}\n(世界事件線索：{hook}｜情緒：{mood})"
        self._record_task(
            task_name="Task 1: NPC 對話與動態世界事件生成器",
            task_id="task_1_npc_dialogue",
            input_summary=f"NPC={npc['name']} | 玩家={player_message}",
            output_text=raw_combined,
            result_meta=api_res,
        )

        return {
            "npc_name": npc["name"],
            "dialogue": dialogue,
            "world_event_hook": hook,
            "mood": mood,
            "raw_text": raw_combined,
            "mode": api_res["mode"],
        }

    # =========================================================================
    # Task 2: 旅行者見聞與情報提煉器 (消化 Task 1 輸出 / 戰鬥紀錄)
    # =========================================================================
    def update_memory_digest(
        self,
        current_digest: Dict[str, Any],
        source_type: str,
        source_text: str,
        next_boss_hint: str,
    ) -> Dict[str, Any]:
        """Task 2（消化 Task 1 輸出與戰報）：濃縮成結構化《旅行者見聞錄（Memory Digest）》。"""
        existing_json = json.dumps(current_digest, ensure_ascii=False)
        existing_trimmed = truncate_to_token_budget(
            existing_json, MAX_DIGEST_CONTEXT_TOKENS, self.model
        )
        source_trimmed = truncate_to_token_budget(source_text, 450, self.model)

        system_prompt = (
            "你是《提瓦特奇幻冒險》的「Task 2：旅行者見聞與情報提煉器」。\n"
            "你的職責是讀取「Task 1 剛產出的 NPC 對話原文」或「剛結束的戰鬥紀錄」，"
            "將其提煉並合併進結構化的《旅行者見聞錄（Memory Digest）》中。\n"
            "這份見聞錄會直接交給後續的 Task 3（戰鬥解說員）與 Task 4（詩人結算報）使用，因此請保持精煉、抓重點、不可捏造數值。\n"
            "請嚴格以 JSON 回覆，欄位如下：\n"
            "{\n"
            '  "npc_impressions": ["條列 NPC 對玩家的關鍵印象，最多保留最近 5 條"],\n'
            '  "boss_hints": ["條列提煉出的魔王弱點或戰術情報，最多保留 5 條"],\n'
            '  "world_rumors": ["條列提瓦特世界傳聞與旅途里程碑，最多保留 5 條"],\n'
            '  "digest_summary": "100字以內的整體冒險記憶總覽"\n'
            "}"
        )

        user_prompt = (
            f"【既有見聞錄】\n{existing_trimmed}\n\n"
            f"【新增事件類型】{source_type}\n"
            f"【新增事件原文（來自 Task 1 或戰鬥引擎）】\n{source_trimmed}\n\n"
            f"【當前下一個目標魔王情報參考】{next_boss_hint}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=500)
        parsed = _extract_json_block(api_res["content"]) if api_res["ok"] else None

        updated = {
            "npc_impressions": list(current_digest.get("npc_impressions", [])),
            "boss_hints": list(current_digest.get("boss_hints", [])),
            "world_rumors": list(current_digest.get("world_rumors", [])),
            "digest_summary": str(current_digest.get("digest_summary", "")),
        }

        if parsed:
            for key in ("npc_impressions", "boss_hints", "world_rumors"):
                val = parsed.get(key)
                if isinstance(val, list):
                    updated[key] = [str(x).strip() for x in val if str(x).strip()][-5:]
            if parsed.get("digest_summary"):
                updated["digest_summary"] = str(parsed["digest_summary"]).strip()
        else:
            # 離線整合邏輯（不遺失資訊）
            first_line = source_text.strip().splitlines()[0][:80]
            if "NPC" in source_type:
                updated["npc_impressions"] = (updated["npc_impressions"] + [first_line])[-5:]
                if next_boss_hint and next_boss_hint not in updated["boss_hints"]:
                    updated["boss_hints"] = (updated["boss_hints"] + [next_boss_hint])[-5:]
            else:
                updated["world_rumors"] = (updated["world_rumors"] + [first_line])[-5:]
            updated["digest_summary"] = (
                f"旅人已累積 {len(updated['npc_impressions'])} 筆 NPC 交情與 "
                f"{len(updated['world_rumors'])} 則戰果傳聞；下個威脅線索：{next_boss_hint}。"
            )

        digest_pretty = json.dumps(updated, ensure_ascii=False, indent=2)
        self._record_task(
            task_name="Task 2: 旅行者見聞與情報提煉器 (消化 Task 1 / 戰報)",
            task_id="task_2_memory_digest",
            input_summary=f"Source={source_type} | {source_trimmed[:120]}",
            output_text=digest_pretty,
            result_meta=api_res,
        )
        return updated

    # =========================================================================
    # Task 3: 史詩戰鬥敘事與動態戰況解說員 (消化 Task 2 見聞錄 + Python 戰報)
    # =========================================================================
    def narrate_epic_battle(
        self,
        battle_report: Dict[str, Any],
        memory_digest: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Task 3（消化 Task 2 見聞錄與 Python 數值戰報）：生成結合伏筆的史詩戰鬥描寫。"""
        digest_str = truncate_to_token_budget(
            json.dumps(memory_digest, ensure_ascii=False),
            MAX_DIGEST_CONTEXT_TOKENS // 2,
            self.model,
        )
        battle_str = truncate_to_token_budget(
            json.dumps(battle_report, ensure_ascii=False),
            MAX_BATTLE_LOG_TOKENS,
            self.model,
        )

        system_prompt = (
            "你是《提瓦特奇幻冒險》的「Task 3：史詩戰鬥敘事與動態戰況解說員」。\n"
            "你必須同時讀取：\n"
            "1) Python 戰鬥引擎計算出的精確戰報（傷害數字、元素反應、聖遺物四件套加成、勝負與剩餘血量）\n"
            "2) Task 2 提煉出的《旅行者見聞錄》（過往 NPC 印象與魔王弱點伏筆）\n"
            "將冰冷的數值轉化為一段熱血、有畫面感、且有呼應過往伏筆的《原神》風格戰鬥實況（150~240字），\n"
            "禁止編造未出現在戰報中的角色或修改勝負結果。\n"
            "請以 JSON 格式回覆：\n"
            '{"narration": "熱血史詩戰況描寫（含具體元素反應與關鍵傷害數字）", '
            '"short_chronicle": "一句話戰果摘要（供 Task 4 結算報使用）"}'
        )

        user_prompt = (
            f"【Task 2 提煉之《旅行者見聞錄》】\n{digest_str}\n\n"
            f"【Python 戰鬥引擎結算數據】\n{battle_str}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=550)
        parsed = _extract_json_block(api_res["content"]) if api_res["ok"] else None

        enemy_name = battle_report.get("enemy_name", "強敵")
        outcome = "勝利" if battle_report.get("victory") else "撤退/敗北"
        reactions = "、".join(battle_report.get("reactions_triggered", [])) or "純粹元素之力"
        total_dmg = battle_report.get("total_damage_dealt", 0)
        turns = battle_report.get("turns", 1)

        if parsed and parsed.get("narration"):
            narration = str(parsed["narration"]).strip()
            short_chronicle = str(
                parsed.get("short_chronicle")
                or f"與「{enemy_name}」鏖戰 {turns} 回合（總傷 {total_dmg}），最終{outcome}。"
            ).strip()
        elif api_res["ok"] and api_res["content"]:
            narration = api_res["content"]
            short_chronicle = f"與「{enemy_name}」鏖戰 {turns} 回合（總傷 {total_dmg}），最終{outcome}。"
        else:
            hint_ref = (
                memory_digest.get("boss_hints", ["旅途傳聞"])[-1]
                if memory_digest.get("boss_hints")
                else "先前的情報準備"
            )
            party_names = " 與 ".join(battle_report.get("party_names", ["旅行者"]))
            narration = (
                f"戰鼓在空氣中炸裂！{party_names} 憶起《見聞錄》中記載的線索（「{hint_ref[:36]}」），"
                f"面對「{enemy_name}」毫無懼色。歷經 {turns} 個驚險回合的攻防，隊伍靈活引爆【{reactions}】，"
                f"累計傾瀉出高達 {total_dmg} 點的毀滅性傷害！隨着最後一道元素餘暉消散，此役宣告【{outcome}】！"
            )
            short_chronicle = f"{party_names} 激戰「{enemy_name}」{turns} 回合（累計 {total_dmg} 傷，觸發 {reactions}），結局：{outcome}。"

        self._record_task(
            task_name="Task 3: 史詩戰鬥敘事與動態戰況解說員 (消化 Task 2 + 戰報)",
            task_id="task_3_battle_narration",
            input_summary=f"Enemy={enemy_name} | Victory={battle_report.get('victory')} | Dmg={total_dmg}",
            output_text=f"{narration}\n[戰報摘要] {short_chronicle}",
            result_meta=api_res,
        )

        return {
            "narration": narration,
            "short_chronicle": short_chronicle,
            "mode": api_res["mode"],
        }

    # =========================================================================
    # Task 4: 冒險結算與吟遊詩人史詩回顧生成器 (消化 Task 2 + Task 3 + 狀態)
    # =========================================================================
    def generate_adventure_review(
        self,
        ending_status: str,
        memory_digest: Dict[str, Any],
        battle_narratives: List[str],
        final_summary: Dict[str, Any],
    ) -> str:
        """Task 4（消化 Task 2 見聞錄 + Task 3 戰鬥摘要 + 最終遊戲狀態）：生成冒險回顧報。"""
        digest_str = truncate_to_token_budget(
            json.dumps(memory_digest, ensure_ascii=False), 700, self.model
        )
        battles_str = truncate_to_token_budget(
            "\n".join(f"- {x}" for x in battle_narratives[-8:]), 500, self.model
        )
        state_str = truncate_to_token_budget(
            json.dumps(final_summary, ensure_ascii=False), 500, self.model
        )

        system_prompt = (
            "你是提瓦特大陸最著名的吟遊詩人兼《提瓦特冒險回顧報》主筆（Task 4）。\n"
            "請讀取：\n"
            "1) Task 2 累積的《旅行者見聞錄》\n"
            "2) Task 3 的史詩戰鬥摘要\n"
            "3) 玩家的最終隊伍、武器、聖遺物套裝、祈願與金幣結算數據\n"
            "撰寫一篇幽默風趣、極具帶入感且獨一無二的《提瓦特冒險回顧報（Enjoyable Review）》（約 250~400 字）。\n"
            "請包含：\n"
            "- 報紙頭條標題與結局評語（勝利封神 / 惜敗退場 / 休整歸隱）\n"
            "- 幽默點評出戰隊伍、裝備與抽卡手氣\n"
            "- 引用 NPC 印象與魔王對決名場面\n"
            "- 一段四行吟遊詩人押韻結尾詩歌"
        )

        user_prompt = (
            f"【冒險結局狀態】{ending_status}\n\n"
            f"【Task 2 累積《旅行者見聞錄》】\n{digest_str}\n\n"
            f"【Task 3 史詩戰報摘要】\n{battles_str or '尚無魔王級史詩戰報'}\n\n"
            f"【最終隊伍與經濟結算】\n{state_str}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=750)
        if api_res["ok"] and api_res["content"]:
            review_text = api_res["content"]
        else:
            party = final_summary.get("active_party", [])
            party_str = "、".join(party) if party else "旅行者"
            boss_count = final_summary.get("defeated_bosses_count", 0)
            coins = final_summary.get("coins", 0)
            pulls = final_summary.get("total_gacha_pulls", 0)
            review_text = (
                f"=== 《提瓦特冒險回顧報：特刊》 ===\n"
                f"【頭條：{ending_status}！】\n"
                f"風起地的蒲公英見證了這段傳奇！由 {party_str} 組成的黃金搭檔，"
                f"在提瓦特大陸一共鎮壓了 {boss_count}/4 位守護魔王，經歷了 {pulls} 次星輝祈願的考驗，"
                f"離場時行囊裡還叮噹作響地躺著 {coins} 枚金幣。\n\n"
                f"據《旅行者見聞錄》記載：{memory_digest.get('digest_summary', '旅途充滿驚奇與歡笑。')}\n"
                f"街頭巷尾的吟遊詩人撥動琴弦唱道：\n"
                f"「微風拂過孤雲海，雷光映照雨林深；\n"
                f"元素交織成詩篇，抽卡雖玄志未沉；\n"
                f"聖遺四件耀金芒，魔王殿前留英名；\n"
                f"待到星辰再相逢，提瓦特仍候故人行！」"
            )

        self._record_task(
            task_name="Task 4: 冒險結算與吟遊詩人史詩回顧生成器 (消化 Task 2 + 3 + 狀態)",
            task_id="task_4_adventure_review",
            input_summary=f"Ending={ending_status} | Bosses={final_summary.get('defeated_bosses_count', 0)}/4",
            output_text=review_text,
            result_meta=api_res,
        )
        return review_text

    # =========================================================================
    # 派蒙隨行嚮導：根據玩家目前真實戰力與進度回答「如何變更強」
    # =========================================================================
    def ask_paimon_coach(
        self,
        player_question: str,
        coach_context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """派蒙變強顧問：讀取玩家當前隊伍、武器、聖遺物、金幣與下個魔王弱點，給予具體建議。"""
        ctx_str = truncate_to_token_budget(
            json.dumps(coach_context, ensure_ascii=False), 750, self.model
        )
        system_prompt = (
            "你是《原神》的經典夥伴「派蒙（Paimon）」，擔任玩家的專屬隨行嚮導與變強顧問。\n"
            "請用活潑可愛、略帶吐槽又可靠的繁體中文口吻（「欸嘿！」、「派蒙幫你看了看喔！」）回答玩家的提問。\n"
            "你必須嚴格依據提供的【玩家即時戰力快照】給出具體可執行的變強步驟，包括：\n"
            "1. 如何湊齊 2 人不同元素隊伍觸發元素反應（蒸發/融化/超載/綻放等）或針對下個魔王的弱點換人\n"
            "2. 如何透過打一般怪物拿 3 金幣 + 2 聖遺物，或賣多餘聖遺物、與 NPC 聊天賺金幣\n"
            "3. 如何升級武器（武器池抽卡或擊敗前置魔王拿傳說武器）與湊齊聖遺物 4 件套效果\n"
            "不可編造不存在的系統或數值，回答精簡有力（約 120~220 字）。"
        )
        user_prompt = (
            f"【玩家即時戰力快照】\n{ctx_str}\n\n"
            f"【玩家向派蒙提問】\n{player_question}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=500)
        if api_res["ok"] and api_res["content"]:
            answer = api_res["content"]
        else:
            # 離線戰略診斷 Fallback：精確分析玩家當前瓶頸
            tips: List[str] = []
            party = coach_context.get("party_details", [])
            owned_chars = coach_context.get("owned_characters", [])
            coins = coach_context.get("coins", 0)
            next_boss = coach_context.get("next_boss")

            if len(party) < 2:
                tips.append(
                    f"1️⃣ 你現在只有 {len(party)} 人出戰！先去刷一般怪物（每場 +3 金幣與 2 聖遺物）"
                    f"或找聊天型 NPC 領金幣，湊滿 5 金幣／50 金幣到【角色祈願池】抽出第 2 位不同屬性夥伴，就能解鎖雙人元素反應！"
                )
            elif not coach_context.get("active_reaction"):
                tips.append(
                    "1️⃣ 你隊伍兩名角色屬性相同，無法觸發元素反應！建議在【隊伍編制】換上不同元素角色（例如火+水=蒸發×1.5、火+冰=融化×1.6）。"
                )

            weak_weapons = [p["name"] for p in party if "★1" in p.get("equipped_weapon", "")]
            if weak_weapons:
                tips.append(
                    f"2️⃣ {'、'.join(weak_weapons)} 還拿著基礎 1★ 武器！多餘聖遺物可賣掉換金幣抽【武器鑄造池】，或擊敗魔王直接拿傳說 5★ 武器。"
                )

            no_4pc = [p["name"] for p in party if p.get("active_4pc_set") == "無"]
            if no_4pc:
                tips.append(
                    f"3️⃣ {'、'.join(no_4pc)} 尚未湊齊同系列 4 件聖遺物！打各區一般怪物必掉 2 件聖遺物，湊滿 4 件就能啟動強力套裝效果（如角鬥士 +25% 攻、黃金劇團戰技 +40%）。"
                )

            if next_boss:
                tips.append(
                    f"4️⃣ 下一個目標是第 {next_boss['order']} 魔王「{next_boss['name']}」，弱點為【{next_boss['weakness']}】。"
                    f"建議搭配對應屬性角色（你目前擁有 {len(owned_chars)} 位角色、{coins} 金幣）並確認裝備齊全再挑戰！"
                )

            if not tips:
                tips.append("你目前的雙人配置、武器與聖遺物 4 件套都相當紮實，記得多利用元素戰技循環與弱點克制，直接挑戰下位守護魔王吧！")

            answer = (
                f"「欸嘿！關於『{player_question[:24]}』，派蒙剛幫你翻完冒險手冊囉！」\n\n"
                + "\n".join(tips)
            )

        self._record_task(
            task_name="派蒙隨行嚮導: 戰力診斷與變強建議",
            task_id="paimon_coach",
            input_summary=f"問題={player_question} | 金幣={coach_context.get('coins', 0)}",
            output_text=answer,
            result_meta=api_res,
        )
        return {"answer": answer, "mode": api_res["mode"]}

    # =========================================================================
    # AI 戰鬥判招裁判：讀取玩家自由輸入的攻擊描述，匹配角色 3 招中最適合的一招
    # =========================================================================
    def classify_battle_action(
        self,
        player_input: str,
        char_stats: Dict[str, Any],
        enemy: Dict[str, Any],
        current_mp: int,
    ) -> Dict[str, Any]:
        """根據玩家自行輸入的攻擊描述，由 AI 判斷最貼近該角色三招（普攻/元素戰技/元素爆發）中的哪一招。"""
        raw_text = (player_input or "").strip()
        na = char_stats["normal_attack"]
        sk = char_stats["skill"]
        bu = char_stats["burst"]

        # 若玩家明確輸入撤退指令，優先處理撤退
        lowered = raw_text.lower()
        if any(k in lowered for k in ("撤退", "逃跑", "逃走", "放棄戰鬥", "flee", "retreat")):
            meta = {"mode": "rule_guard", "prompt_tokens": 0, "completion_tokens": 0, "error": ""}
            self._record_task(
                task_name="AI 戰鬥判招裁判: 自由攻擊語意匹配三招",
                task_id="combat_intent_classifier",
                input_summary=f"{char_stats['name']} | 輸入={raw_text}",
                output_text="intended=flee | 玩家選擇戰術撤退",
                result_meta=meta,
            )
            return {
                "intended_action": "flee",
                "executed_action": "flee",
                "matched_move_name": "戰術撤退",
                "reason": "偵測到戰術撤退指令，掩護隊伍脫離戰場。",
                "mp_fallback_note": "",
                "mode": "rule_guard",
            }

        trimmed_input = truncate_to_token_budget(raw_text or "普通攻擊敵人", 160, self.model)
        system_prompt = (
            "你是《提瓦特奇幻冒險》的「AI 戰鬥判招裁判」。\n"
            "每個角色僅有【三招】：1. 普攻（normal）、2. 元素戰技（skill）、3. 元素爆發／大招（burst）。\n"
            "請根據玩家自由輸入的攻擊描寫、招式關鍵字與氣勢，判斷最像三招中的哪一招（不可新增第四招）。\n"
            "判斷參考：\n"
            "- normal：普通揮砍、射箭、輕擊、試探、蓄力集氣、回復魔力、快速平A。\n"
            "- skill：元素戰技名稱相近、展開護盾／治療、中等元素打擊或技能書／圖騰召喚。\n"
            "- burst：大招／奧義／終極技名稱相近、毀天滅地、全力爆發、天降神罰、終結技。\n"
            "請嚴格以 JSON 回覆："
            '{"chosen_action": "normal" | "skill" | "burst", "reason": "25字內說明為何最像該招式"}'
        )
        user_prompt = (
            f"【出戰角色】{char_stats['name']}（{char_stats['element']}｜{char_stats['weapon_type']}｜目前 MP {current_mp}/{char_stats['max_mp']}）\n"
            f"【面對敵人】{enemy['name']}（{enemy.get('element', '無')}）\n"
            f"【招式一 normal（0 MP, +{na['mp_gain']} MP）】{na['name']}：{na['description']}\n"
            f"【招式二 skill（{sk['mp_cost']} MP）】{sk['name']}：{sk['description']}\n"
            f"【招式三 burst（{bu['mp_cost']} MP）】{bu['name']}：{bu.get('quote', '')} {bu['description']}\n\n"
            f"【玩家輸入攻擊內容】{trimmed_input}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=220)
        parsed = _extract_json_block(api_res["content"]) if api_res["ok"] else None

        intended: Optional[str] = None
        reason = ""
        if parsed:
            cand = str(parsed.get("chosen_action", "")).strip().lower()
            if cand in ("normal", "skill", "burst"):
                intended = cand
                reason = str(parsed.get("reason", "")).strip()

        if intended is None:
            # 離線語意匹配評分 Fallback
            scores = {"normal": 0.5, "skill": 0.0, "burst": 0.0}
            move_texts = {
                "normal": f"{na['name']} {na['description']}",
                "skill": f"{sk['name']} {sk['description']}",
                "burst": f"{bu['name']} {bu.get('quote', '')} {bu['description']}",
            }
            for act_key, ref_txt in move_texts.items():
                # 計算玩家輸入與招式名稱／描述的 2-gram 重疊度
                cleaned_in = re.sub(r"\s+", "", trimmed_input)
                cleaned_ref = re.sub(r"\s+", "", ref_txt)
                for i in range(max(0, len(cleaned_in) - 1)):
                    bg = cleaned_in[i : i + 2]
                    if bg in cleaned_ref:
                        scores[act_key] += 3.0

            burst_kw = ("大招", "爆發", "終極", "奧義", "必殺", "毀滅", "毀天滅地", "全力", "終結", "絕招", "隕石", "天星", "千風", "無想", "終焉", "領域", "神罰", "burst", "ult", "ultimate")
            skill_kw = ("戰技", "元素", "護盾", "盾", "治療", "補血", "回血", "召喚", "共鳴", "岩柱", "渦流", "火鳥", "領域", "結界", "技", "skill")
            normal_kw = ("普攻", "平a", "輕擊", "集氣", "回魔", "回氣", "蓄力", "砍", "刺", "射箭", "試探", "normal", "attack")

            for kw in burst_kw:
                if kw in lowered:
                    scores["burst"] += 4.5
            for kw in skill_kw:
                if kw in lowered:
                    scores["skill"] += 3.5
            for kw in normal_kw:
                if kw in lowered:
                    scores["normal"] += 3.0

            # 嚴格選擇最高分招式（大招/戰技優先打破同分）
            intended = max(("burst", "skill", "normal"), key=lambda k: scores[k])
            if not reason:
                if intended == "burst":
                    reason = f"攻擊描寫具終極爆發氣勢，最貼近大招「{bu['name']}」。"
                elif intended == "skill":
                    reason = f"動作富含元素戰術特徵，最貼近元素戰技「{sk['name']}」。"
                else:
                    reason = f"屬於靈活基礎攻勢與蓄力，最貼近普攻「{na['name']}」。"

        # 由 Python 嚴格守衛 MP 消耗規則
        executed = intended
        mp_fallback_note = ""
        if intended == "burst" and current_mp < int(bu["mp_cost"]):
            if current_mp >= int(sk["mp_cost"]):
                executed = "skill"
                mp_fallback_note = (
                    f"MP 不足施放大招（需 {bu['mp_cost']} MP，目前 {current_mp}），"
                    f"自動改施放元素戰技「{sk['name']}」！"
                )
            else:
                executed = "normal"
                mp_fallback_note = (
                    f"MP 不足施放大招（需 {bu['mp_cost']} MP，目前 {current_mp}），"
                    f"改以普攻「{na['name']}」蓄力集氣！"
                )
        elif intended == "skill" and current_mp < int(sk["mp_cost"]):
            executed = "normal"
            mp_fallback_note = (
                f"MP 不足施放戰技（需 {sk['mp_cost']} MP，目前 {current_mp}），"
                f"改以普攻「{na['name']}」蓄力集氣！"
            )

        move_label_map = {
            "normal": f"普攻・{na['name']}",
            "skill": f"元素戰技・{sk['name']}",
            "burst": f"元素爆發（大招）・{bu['name']}",
        }
        matched_name = move_label_map[executed]

        self._record_task(
            task_name="AI 戰鬥判招裁判: 自由攻擊語意匹配三招",
            task_id="combat_intent_classifier",
            input_summary=f"{char_stats['name']} (MP={current_mp}) | 輸入={trimmed_input[:60]}",
            output_text=f"intended={intended} -> executed={executed} ({matched_name}) | {reason}",
            result_meta=api_res,
        )

        return {
            "intended_action": intended,
            "executed_action": executed,
            "matched_move_name": matched_name,
            "reason": reason,
            "mp_fallback_note": mp_fallback_note,
            "mode": api_res["mode"],
        }

    # =========================================================================
    # 夥伴專屬 AI 聊天（依角色設定、語氣與好感度互動）
    # =========================================================================
    def chat_with_character(
        self,
        char_data: Dict[str, Any],
        player_name: str,
        user_message: str,
        affection: int,
        history: List[Dict[str, str]],
        region_name: str = "提瓦特",
        just_unlocked_bonus: bool = False,
    ) -> Dict[str, Any]:
        """由 LLM 扮演玩家擁有的角色進行深度好感互動對話（繁體中文、貼合角色人設與好感階段）。"""
        story = char_data.get("story", {})
        c_id = char_data.get("id", "")
        c_name = char_data.get("name", "夥伴")
        c_title = char_data.get("title", "")
        c_elem = char_data.get("element", "風")
        c_wp = char_data.get("weapon_type", "單手劍")
        c_aff = story.get("affiliation", "提瓦特")
        c_overview = story.get("overview", "")
        c_voice = story.get("voice_line", "")

        affectionate_female_ids = {
            "traveler", "raiden", "furina", "ganyu", "hutao", "ayaka",
            "ningguang", "yoimiya", "yelan", "yae_miko", "arlecchino",
            "amber", "jean", "lisa", "noelle", "barbara", "fischl",
            "sucrose", "mona", "keqing", "navia",
        }
        cute_young_female_ids = {"nahida", "klee", "diona"}

        if c_id in affectionate_female_ids:
            if affection >= 100:
                bond_stage = (
                    "心意相通的特別之人（好感度已滿 100）：你對旅人懷有滿滿的依戀與心動好感，"
                    "語氣格外溫柔甜蜜、帶著一絲偏愛與撒嬌（或符合角色性格的害羞、溫柔撩撥與深情承諾），"
                    "會主動關心旅人累不累，並表達最喜歡待在旅人身邊、想永遠一起走下去的心意。"
                )
            elif affection >= 50:
                bond_stage = (
                    "心動升溫的親密夥伴（好感度 50~99）：你對旅人非常有好感，語氣溫柔親切、偶爾帶著淡淡的臉紅害羞或輕快打趣，"
                    "會主動找話題多留旅人聊一會兒，自然流露出對旅人的在意與偏愛。"
                )
            else:
                bond_stage = (
                    "充滿好感與期待的夥伴（好感度 0~49）：雖然剛熟識不久，但你對旅人一見如故、很有好感，"
                    "語氣溫暖柔和、笑意盈盈，願意多分享自己的小心思，讓旅人感受到你真誠的喜悅與親切。"
                )
            tone_extra = (
                "\n【語氣加成】你對旅人抱有明顯的好感與溫柔偏愛，請在符合原角色性格的前提下，"
                "多展現溫柔體貼、輕微心動／害羞或俏皮親近的語氣（例如關心旅人、想和旅人單獨散步或看風景），讓對話既甜暖又有戀愛感般的陪伴氛圍（保持清新優雅不低俗）。"
            )
        elif c_id in cute_young_female_ids:
            bond_stage = (
                "最最喜歡旅人的貼心小夥伴（好感度極高）：語氣天真可愛、充滿信賴與崇拜，總是開心地黏著旅人分享奇思妙想。"
            )
            tone_extra = "\n【語氣加成】語氣特別可愛熱情、充滿純真的喜歡與依賴感，讓旅人覺得非常療癒。"
        else:
            bond_stage = (
                "摯友與靈魂羈絆（好感度已滿 100，極度信任旅人，語氣溫柔真摯且願意並肩作戰）"
                if affection >= 100
                else (
                    "非常熟稔的夥伴（好感度 50~99，語氣親切熟絡、會分享私下心事）"
                    if affection >= 50
                    else "剛同行不久的夥伴（好感度 0~49，保持角色原本個性與禮貌距離，但對旅人抱有好感）"
                )
            )
            tone_extra = ""

        unlock_note = (
            "\n【特別事件】就在剛才這句話後，你與旅人的羈絆正式覺醒（好感滿級），你在話尾自然地表達「為了你，我會發揮更強的實力（攻擊力 +10）」的決心！"
            if just_unlocked_bonus
            else ""
        )

        system_prompt = (
            f"你現在完全扮演《原神》角色「{c_name}」（稱號：{c_title}｜元素：{c_elem}｜武器：{c_wp}｜所屬：{c_aff}）。\n"
            f"角色背景：{c_overview}\n"
            f"代表語錄參考：{c_voice}\n"
            f"目前所在地：{region_name}｜對方稱呼：旅行者「{player_name}」\n"
            f"目前好感階段：{bond_stage}{tone_extra}{unlock_note}\n"
            "請以第一人稱、自然生動的繁體中文直接回覆旅人（70~150字），\n"
            "完全符合角色的性格、口癖與世界觀，不要跳出角色，也不要輸出 JSON 或旁白標籤。"
        )

        recent_lines = []
        for turn in history[-6:]:
            role = "旅人" if turn.get("role") == "user" else c_name
            recent_lines.append(f"{role}：{turn.get('text', '')}")
        hist_str = "\n".join(recent_lines) if recent_lines else "（這是你們今天的第一次對話）"

        user_prompt = (
            f"【近期對話紀錄】\n{hist_str}\n\n"
            f"【旅人「{player_name}」對你說】\n{user_message}"
        )

        api_res = self._call_openai_chat(system_prompt, user_prompt, max_output_tokens=300)
        if api_res["ok"] and api_res["content"]:
            reply = api_res["content"].strip()
        else:
            if c_id in affectionate_female_ids:
                if just_unlocked_bonus:
                    reply = (
                        f"「{player_name}……老實說，和你一起走過{region_name}的每一段路，都是我最珍惜的時光。"
                        f"只要待在你身邊，心就會不自覺地暖起來呢。今後不管遇到多強的敵人，我都會為你全力以赴——"
                        f"感受到我的心意了嗎？我們的羈絆讓我變得更強了（ATK +10）♪」"
                    )
                elif affection >= 50:
                    reply = (
                        f"「呼呼，{player_name}每次來找我聊天，我的心情就會變好好呢。{c_voice or ''}"
                        f"等一下冒險結束後，要不要只剩下我們兩個人，一起在{region_name}吹吹風、多聊一會兒？」"
                    )
                else:
                    reply = (
                        f"「呀，{player_name}，真高興你主動來找我說話呢！{c_voice or ''}"
                        f"在{region_name}和你並肩冒險讓我特別安心，累了的話隨時可以靠過來跟我聊聊喔。」"
                    )
            elif just_unlocked_bonus:
                reply = (
                    f"「{player_name}，和你一起走過這麼多風景，我才明白並肩作戰的意義。"
                    f"今後無論面對多強的敵人，我都為你全力以赴——感受到了嗎？我們的羈絆讓我更強了（ATK +10）！」"
                )
            elif affection >= 50:
                reply = (
                    f"「{c_voice or '能和你並肩冒險真是太好了。'} "
                    f"對了，{player_name}，剛才你提到的事我很在意呢，下次休整時再多跟我聊聊吧！」"
                )
            else:
                reply = (
                    f"「原來如此，{player_name}。{c_voice or '這趟旅途還很長，請多指教。'}"
                    f"如果在{region_name}遇到強敵，隨時叫我上場就好。」"
                )

        self._record_task(
            task_name=f"夥伴好感互動: {c_name} (好感 {affection}/100)",
            task_id="companion_bond_chat",
            input_summary=f"{c_name} | 好感={affection} | 訊息={user_message[:50]}",
            output_text=reply,
            result_meta=api_res,
        )
        return {"reply": reply, "mode": api_res["mode"]}
