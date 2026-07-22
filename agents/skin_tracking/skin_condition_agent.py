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

# 💡 從專屬路徑載入獨立的 Neo4j Tool
from tools.agent.tracking.skin_record_tool import (
    SkinRecordTool,
    SkinRecordCreateInput,
    FaceZoneEnum,
    SeverityEnum
)


class SkinDraft(BaseModel):
    user_id: str
    issue: Optional[str] = Field(None, description="皮膚問題")
    zone: Optional[FaceZoneEnum] = Field(None, description="發生位置")
    severity: Optional[SeverityEnum] = Field(None, description="嚴重程度")
    duration: Optional[str] = Field(None, description="持續時間")
    products_used: Optional[List[str]] = Field(default_factory=list, description="使用保養品")


class SkinConditionAgent:
    def __init__(self, record_tool: SkinRecordTool = None):
        self.tool = record_tool or SkinRecordTool()

    def process_skin_draft(self, draft: SkinDraft) -> Dict[str, Any]:
        """ 功能一：檢查 Draft 槽位，欄位齊全則呼叫 Tool 寫入 """
        missing_slots = []
        if not draft.issue:
            missing_slots.append("主要皮膚問題（例如：長痘痘、乾癢、泛紅）")
        if not draft.zone:
            missing_slots.append("具體位置（1.額頭鼻子T字區 2.左臉頰區 3.右臉頰區 4.下巴嘴周區）")
        if not draft.severity:
            missing_slots.append("嚴重程度（輕微、中度、嚴重）")
        if not draft.duration:
            missing_slots.append("發生時間或持續時長（例如：持續3天了、今天剛發生）")

        if missing_slots:
            return {
                "status": "NEED_MORE_INFO",
                "current_draft": draft.model_dump(),  # Pydantic V2 標準寫法
                "missing_slots": missing_slots,
                "agent_response": self._build_followup_prompt(missing_slots)
            }

        try:
            record_input = SkinRecordCreateInput(
                user_id=draft.user_id,
                issue=draft.issue,
                zone=draft.zone,
                severity=draft.severity,
                duration=draft.duration,
                products_used=draft.products_used
            )
            
            # 🚀 呼叫 Tool 進行寫入與統計
            record_id = self.tool.create_skin_record_node(record_input)
            logged_days = self.tool.get_logged_days_count(draft.user_id)

            return {
                "status": "RECORD_SAVED",
                "record_id": record_id,
                "logged_days": logged_days,
                "agent_response": (
                    f"✅ 已成功為您記錄膚況！\n"
                    f"• 位置：{draft.zone.value if isinstance(draft.zone, FaceZoneEnum) else draft.zone}\n"
                    f"• 問題：{draft.issue} ({draft.severity.value if isinstance(draft.severity, SeverityEnum) else draft.severity})\n"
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
        

    def generate_analysis_report(self, user_id: str) -> Dict[str, Any]:
        """ 功能二：門檻檢查與四大區塊報表生成 """
        logged_days = self.tool.get_logged_days_count(user_id)
        if logged_days < 5:
            return {
                "status": "LOCKED",
                "logged_days": logged_days,
                "agent_response": f"🔒 膚況分析表尚未解鎖。目前已紀錄 {logged_days}/5 天，請持續紀錄滿 5 天後再來查看分析表喔！"
            }

        report_raw = self.tool.query_4zone_aggregate_data(user_id)
        formatted_report = self._format_4zone_report(report_raw)

        return {
            "status": "UNLOCKED",
            "logged_days": logged_days,
            "report_data": report_raw,
            "agent_response": formatted_report
        }

    def _build_followup_prompt(self, missing_slots: List[str]) -> str:
        prompt = "收到！為了幫您做最準確的膚況紀錄，想跟您確認以下細節：\n"
        for idx, slot in enumerate(missing_slots, 1):
            prompt += f"{idx}. {slot}\n"
        return prompt.strip()

    def _format_4zone_report(self, raw_data: Dict[str, List[Dict[str, Any]]]) -> str:
        report = "📋 【全臉四大區塊膚況分析總報表】\n" + "=" * 40 + "\n"
        zone_names = {
            "T_ZONE": "1️⃣ T字部位 (額頭/鼻子)",
            "LEFT_CHEEK": "2️⃣ 左臉頰區 (左眼周/左臉)",
            "RIGHT_CHEEK": "3️⃣ 右臉頰區 (右眼周/右臉)",
            "CHIN": "4️⃣ 下巴嘴周區 (嘴周/人中/下巴)"
        }
        for zone_key, zone_label in zone_names.items():
            report += f"\n{zone_label}：\n"
            issues = raw_data.get(zone_key, [])
            if not issues:
                report += "   └── 🟢 膚況良好，無異常紀錄\n"
            else:
                for item in issues:
                    severities_str = "/".join(set(item["severities"]))
                    report += f"   └── ⚠️ {item['issue']}：累積 {item['frequency']} 次 (程度：{severities_str})\n"
        report += "\n" + "=" * 40 + "\n💡 藥劑師小提醒：以上數據由您連續紀錄整合，若紅腫持續加劇請及時就醫諮詢。"
        return report


if __name__ == "__main__":
    agent = SkinConditionAgent()
    test_user = "user_mengchi_001"

    print("=== [1. 測試缺項追問] ===")
    res1 = agent.process_skin_draft(SkinDraft(user_id=test_user, issue="長痘痘"))
    print(res1["agent_response"])

    print("\n=== [2. 測試完整填寫並寫入 Neo4j] ===")
    res2 = agent.process_skin_draft(SkinDraft(
        user_id=test_user,
        issue="暗沉乾癢",
        zone=FaceZoneEnum.LEFT_CHEEK,
        severity=SeverityEnum.MODERATE,
        severity_description="摸起來粗糙且輕微脫皮",
        occurrence_time="昨天晚上", # 👈 補上這個必要欄位
        duration="持續2天"
    ))
    print(res2["agent_response"])