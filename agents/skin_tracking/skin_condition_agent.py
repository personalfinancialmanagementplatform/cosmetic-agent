"""
膚況分析 Subagent (Skin Condition Agent)
檔案路徑：agents/skin_tracking/skin_condition_agent.py
"""

import sys
import os
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field

# 🚀 自動掛載專案總目錄 /cosmetic-agent
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# 💡 載入 Neo4j Tool 與 TAIDE Prompt Tool
from tools.agent.tracking.skin_record_tool import (
    SkinRecordTool,
    SkinRecordCreateInput,
    FaceZoneEnum,
    SeverityEnum
)
from tools.agent.tracking.taide_prompt_tool import get_taide_followup_response


class SkinDraft(BaseModel):
    user_id: str
    issue: Optional[str] = Field(None, description="皮膚問題（如：長痘痘、乾癢、暗沉）")
    zone: Optional[FaceZoneEnum] = Field(None, description="發生位置")
    severity: Optional[SeverityEnum] = Field(None, description="嚴重程度")
    severity_description: Optional[str] = Field(None, description="嚴重程度詳細說明")
    occurrence_time: Optional[str] = Field(None, description="什麼時候發生（如：今天早上、昨天洗完臉後）")
    duration: Optional[str] = Field(None, description="持續時間或發生多久")
    products_used: Optional[List[str]] = Field(default_factory=list, description="使用保養品")


class SkinConditionAgent:
    def __init__(self, record_tool: SkinRecordTool = None):
        self.tool = record_tool or SkinRecordTool()

    

    def process_skin_draft(self, draft: SkinDraft) -> Dict[str, Any]:
        """ 功能一：檢查 Draft 槽位，欄位齊全則呼叫 Tool 寫入 Neo4j """
        missing_slots = []
        if not draft.issue:
            missing_slots.append("issue")
        if not draft.zone:
            missing_slots.append("zone")
        if not draft.severity:
            missing_slots.append("severity")
        if not draft.occurrence_time:
            missing_slots.append("occurrence_time")
        if not draft.duration:
            missing_slots.append("duration")

        # 1. 若缺欄位：直接連線 TAIDE 取得動態對話內容
        if missing_slots:
            taide_result = get_taide_followup_response(
                issue=draft.issue or "皮膚不適",
                missing_slots=missing_slots
            )
            return {
                "status": "NEED_MORE_INFO",
                "current_draft": draft.model_dump(),
                "missing_slots": missing_slots,
                "agent_response": taide_result["taide_response"] # 👈 這裡拿到的就會是 TAIDE 產出的真實對話！
            }

        # 1. 若缺欄位：呼叫 TAIDE Prompt Tool 產出引導 Prompt
   

        # 2. 欄位齊全：呼叫 Neo4j 寫入工具
        try:
            record_input = SkinRecordCreateInput(
                user_id=draft.user_id,
                issue=draft.issue,
                zone=draft.zone,
                severity=draft.severity,
                severity_description=draft.severity_description or "無特殊說明",
                occurrence_time=draft.occurrence_time,
                duration=draft.duration,
                products_used=draft.products_used
            )
            
            record_id = self.tool.create_skin_record_node(record_input)
            logged_days = self.tool.get_logged_days_count(draft.user_id)

            return {
                "status": "RECORD_SAVED",
                "record_id": record_id,
                "logged_days": logged_days,
                "agent_response": (
                    f"✅ 已成功為您記錄膚況！\n"
                    f"• 問題：{draft.issue}\n"
                    f"• 位置：{draft.zone.value if isinstance(draft.zone, FaceZoneEnum) else draft.zone}\n"
                    f"• 程度：{draft.severity.value if isinstance(draft.severity, SeverityEnum) else draft.severity} ({draft.severity_description or '無說明'})\n"
                    f"• 發生時間：{draft.occurrence_time}\n"
                    f"• 持續時間：{draft.duration}\n\n"
                    f"📊 目前累積紀錄天數：{logged_days}/5 天"
                    + ("（已解鎖分析表功能！）" if logged_days >= 5 else f"（還差 {5 - logged_days} 天可解鎖四大區塊分析表）")
                )
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "message": f"紀錄寫入失敗: {str(e)}",
                "agent_response": f"❌ 紀錄失敗，原因：{str(e)}"
            }

    def _build_fallback_prompt(self, missing_slots: List[str]) -> str:
        """ 備用靜態樣板 (當 LLM API 故障時使用) """
        slot_zh = {
            "zone": "具體位置（T字部位/左臉頰/右臉頰/下巴嘴周）",
            "severity": "嚴重程度（輕微/中度/嚴重）",
            "occurrence_time": "什麼時候發生的",
            "duration": "持續時間或發生多久了"
        }
        prompt = "收到！為了幫您做最準確的膚況紀錄，想跟您確認以下細節：\n"
        for idx, slot in enumerate(missing_slots, 1):
            prompt += f"{idx}. {slot_zh.get(slot, slot)}\n"
        return prompt.strip()


if __name__ == "__main__":
    agent = SkinConditionAgent()
    test_user = "user_mengchi_001"

    print("=== [1. 測試缺項追問：檢視 TAIDE 真實對話回覆] ===")
    res1 = agent.process_skin_draft(SkinDraft(user_id=test_user, issue="長痘痘"))
    print("💬 【TAIDE 回覆】:\n" + res1["agent_response"])

    print("\n" + "=" * 50)
    print("=== [2. 測試完整填寫並寫入 Neo4j] ===")
    res2 = agent.process_skin_draft(SkinDraft(
        user_id=test_user,
        issue="暗沉乾癢",
        zone=FaceZoneEnum.LEFT_CHEEK,
        severity=SeverityEnum.MODERATE,
        severity_description="摸起來粗糙且輕微脫皮",
        occurrence_time="昨天晚上",
        duration="持續2天"
    ))
    print(res2["agent_response"])